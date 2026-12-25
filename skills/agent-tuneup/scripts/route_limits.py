#!/usr/bin/env python3
"""List the T3 routes on this host that hit a usage limit which has not reset yet.

T3 records each limit with its reset time, but a new thread cannot see what another
thread ran into. This reads those records, so one refusal is enough for every thread.

Prints one line per exhausted provider instance and model family, or says there is
none. Limits T3 recorded without a reset time are left out. Read-only.
Exit 0: history read. Exit 2: unknown, never proof that a route has quota.
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

T = 'orchestration_v2_projection_'
DAYS = 35  # Longer than a monthly limit.


def family(model):
    """Models that share a quota pool: claude-opus-5 and claude-sonnet-5, agy-gemini-4 and gemini-3."""
    return model.rsplit('/', 1)[-1].removeprefix('agy-').split('-', 1)[0]


def instant(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def exhausted(db, now):
    since = (now - timedelta(days=DAYS)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    # CROSS JOIN keeps SQLite on the few unfinished runs instead of every item.
    rows = db.execute(f"""SELECT r.provider_instance_id, r.payload_json, i.payload_json, i.updated_at
        FROM {T}runs r CROSS JOIN {T}turn_items i ON i.run_id = r.run_id AND i.type = 'error'
        WHERE r.requested_at >= ? AND r.status != 'completed'""", (since,))
    limits = {}
    for instance, run, item, at in rows:
        failure = json.loads(item).get('failure') or {}
        model = (json.loads(run).get('modelSelection') or {}).get('model')
        if failure.get('class') != 'usage_limit' or not failure.get('resetAt') or not model:
            continue
        found = (at, instant(failure['resetAt']))
        key = (instance, family(model))
        limits[key] = max(limits.get(key, found), found)  # The newest record wins.
    out = []
    for (instance, pool), (at, reset) in sorted(limits.items()):
        if reset <= now:
            continue
        later = db.execute(f"SELECT payload_json FROM {T}runs WHERE provider_instance_id = ? "
                           "AND status = 'completed' AND requested_at > ?", (instance, at))
        # Bought credit or an early reset: a later run on this pool finished.
        if any(family((json.loads(p).get('modelSelection') or {}).get('model') or '') == pool for (p,) in later):
            continue
        out.append((instance, pool, reset))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--db', type=Path, default=Path.home() / '.t3/userdata/statev2.sqlite')
    args = parser.parse_args(argv)
    try:
        db = sqlite3.connect(args.db.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)
        try:
            db.execute('PRAGMA query_only=ON')
            found = exhausted(db, datetime.now(timezone.utc))
        finally:
            db.close()
    except (sqlite3.Error, ValueError, TypeError, AttributeError, OSError) as error:
        # Never print a record: it can hold private task text.
        print(f'T3 usage limits unknown ({type(error).__name__})')
        return 2
    for instance, pool, reset in found:
        print(f'{instance}: {pool} models exhausted until {reset.astimezone().isoformat(timespec="minutes")}')
    if not found:
        print('No unexpired usage limit recorded on this host')
    return 0


if __name__ == '__main__':
    sys.exit(main())
