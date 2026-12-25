#!/usr/bin/env python3
"""List the T3 routes on this host that hit a usage limit which has not reset yet.

T3 records each limit with its reset time, but a new thread cannot see what another
thread ran into. This reads those records, so one refusal is enough for every thread.

Prints one line per exhausted provider instance and quota pool, or says there is
none. Limits T3 recorded without a reset time are left out. Read-only.
Exit 0: history read. Exit 2: unknown, never proof that a route has quota.
"""
import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

T = 'orchestration_v2_projection_'
DAYS = 35  # Longer than a monthly limit.
UNREADABLE = (ValueError, TypeError, AttributeError, KeyError, OverflowError)


def pool(instance, model):
    """The models that share one quota. A router's vendor prefix names another account."""
    vendor, slash, name = model.rpartition('/')
    family = name.removeprefix('agy-').split('-', 1)[0]
    if instance.startswith('antigravity') and family in ('claude', 'gpt'):
        family = 'claude and gpt'  # As in agy_quota.py.
    return vendor + slash + family


def instant(text):
    # Python 3.10 reads only 3 or 6 fraction digits, and no Z.
    text = re.sub(r'\.(\d+)', lambda m: '.' + m[1][:6].ljust(6, '0'), text).replace('Z', '+00:00')
    found = datetime.fromisoformat(text)
    if found.tzinfo is None:
        raise ValueError('no time zone')
    return found


def key(instance, run):
    return instance, pool(instance, json.loads(run)['modelSelection']['model'])


def exhausted(db, now):
    """Each exhausted (instance, pool) with its reset, and how many limit records were unreadable."""
    since = (now - timedelta(days=DAYS)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    limits, bad = {}, 0
    # CROSS JOIN keeps SQLite on the few unfinished runs instead of every item.
    for instance, run, item, at in db.execute(f"""SELECT r.provider_instance_id, r.payload_json, i.payload_json,
            i.updated_at FROM {T}runs r CROSS JOIN {T}turn_items i ON i.run_id = r.run_id AND i.type = 'error'
            WHERE r.requested_at >= ? AND r.status != 'completed'""", (since,)):
        if '"usage_limit"' not in (item or ''):
            continue
        try:
            failure = json.loads(item).get('failure') or {}
            if failure.get('class') == 'usage_limit' and failure.get('resetAt'):
                reset = instant(failure['resetAt'])
                if reset > now:
                    limits.setdefault(key(instance, run), []).append((instant(at), reset))
        except UNREADABLE:
            bad += 1  # One damaged record must not hide the others.
    out = []
    for (instance, name), found in sorted(limits.items()):
        # Bought credit or an early reset: a later run on this pool finished.
        for at, run in db.execute(f"SELECT requested_at, payload_json FROM {T}runs WHERE provider_instance_id = ? "
                                  "AND status = 'completed' AND requested_at >= ?",
                                  (instance, min(found)[0].astimezone(timezone.utc).strftime('%Y-%m-%d'))):
            try:
                if key(instance, run) == (instance, name):
                    found = [limit for limit in found if limit[0] >= instant(at)]
            except UNREADABLE:
                continue
        if found:
            # A short limit met later does not end a longer one.
            out.append((instance, name, max(reset for _, reset in found)))
    return out, bad


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--db', type=Path, default=Path.home() / '.t3/userdata/statev2.sqlite')
    args = parser.parse_args(argv)
    try:
        db = sqlite3.connect(args.db.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)
        try:
            db.execute('PRAGMA query_only=ON')
            found, bad = exhausted(db, datetime.now(timezone.utc))
        finally:
            db.close()
    except (sqlite3.Error, OSError, *UNREADABLE) as error:
        # Never print a record: it can hold private task text.
        print(f'T3 usage limits unknown ({type(error).__name__})')
        return 2
    for instance, name, reset in found:
        try:
            reset = reset.astimezone()
        except OverflowError:
            pass  # Too far ahead for this time zone. Its own offset is still right.
        print(f'{instance}: {name} models exhausted until {reset.isoformat(timespec="minutes")}')
    if not found:
        print('No unexpired usage limit recorded on this host')
    if bad:
        print(f'Skipped {bad} unreadable usage-limit records')
    return 0


if __name__ == '__main__':
    sys.exit(main())
