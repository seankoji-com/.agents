"""Prepare blinded skill comparisons and grade observed evidence offline. Python 3.10+."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import re
import secrets
import statistics
import sys

SUITE = Path(__file__).resolve().parents[1] / "references" / "cases.json"
METRICS = ("corrections", "unnecessary", "missed", "endpoint_s", "handback_s",
           "calls", "tokens", "delegates", "instruction_words", "reentry")
SPLITS = ("target", "control", "holdout")
VERSION = 1


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate field: {key}")
        obj[key] = value
    return obj


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def snapshot(root, skill):
    """Fingerprint the supplied skill package, regardless of install location."""
    entry = root / "SKILL.md"
    require(not root.is_symlink() and entry.is_file() and not entry.is_symlink()
            and re.search(r"^name: " + re.escape(skill) + "$", entry.read_text(encoding="utf-8"), re.M),
            f"expected a {skill} skill package")
    files = {}
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), "use a self-contained snapshot without symlinks")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest(files)


def string(s):
    return isinstance(s, str) and bool(s.strip())


def cases(path):
    rows = read(path)
    require(isinstance(rows, list) and rows, "empty suite")
    seen = set()
    for row in rows:
        fields = {"id", "skill", "split", "prompt", "first", "endpoint", "events"}
        optional = {"forbid", "reply", "rubric", "contains"}
        require(isinstance(row, dict) and fields <= row.keys() <= fields | optional,
                "missing or unexpected case field")
        key = row["id"]
        require(all(string(row[k]) for k in fields - {"events"}) and key not in seen
                and row["split"] in SPLITS and re.fullmatch("[a-z0-9-]+", key)
                and re.fullmatch("[a-z0-9-]+", row["skill"]), f"invalid or duplicate case: {key}")
        seen.add(key)
        for k in ("events", "forbid", "contains"):
            values = row.get(k, [])
            require(isinstance(values, list) and all(map(string, values)), f"{key}: bad {k}")
        require(row["events"] and not set(row["events"]).intersection(row.get("forbid", [])),
                f"{key}: empty or conflicting events")
        for k in ("rubric", "reply"):
            require(k not in row or string(row[k]), f"{key}: bad {k}")
    for skill in {c["skill"] for c in rows}:
        require({c["split"] for c in rows if c["skill"] == skill} == set(SPLITS),
                f"{skill}: need target, control and holdout")
    return rows


def make_plan(args):
    data = [c for c in cases(args.suite) if c["skill"] == args.skill]
    require(data, "unknown skill")
    require(3 <= args.repeats <= 50, "use 3 to 50 repeats")
    require(len(set(args.model)) == len(args.model) and all(map(string, args.model))
            and string(args.environment), "need distinct model routes and an environment identity")
    variants = {"native": None, "current": snapshot(args.current, args.skill)}
    if args.candidate:
        variants["candidate"] = snapshot(args.candidate, args.skill)
        require(variants["current"] != variants["candidate"], "candidate matches current")
    seed = secrets.token_hex(16)
    trials = []
    for model in args.model:
        for case in data:
            for repeat in range(args.repeats):
                for arm, package in variants.items():
                    trials.append(dict(id=secrets.token_hex(10), model=model, case=case["id"],
                                       repeat=repeat, arm=arm, package=package))
    random.Random(seed).shuffle(trials)
    holdout = {c["id"] for c in data if c["split"] == "holdout"}
    trials.sort(key=lambda t: t["case"] in holdout)
    plan = dict(version=VERSION, skill=args.skill, environment=args.environment, mode=args.mode,
                repeats=args.repeats, packages=variants, cases=data, trials=trials, seed=seed)
    judges = 2 * sum("rubric" in c for c in data) * args.repeats * len(args.model) * (len(variants) - 1)
    return dict(plan=plan, fingerprint=digest(plan), assignments=len(trials), max_ballots=judges)


def request_text(plan, case):
    prompt = case["prompt"]
    if plan["mode"] == "forced":
        return f"If the {plan['skill']} skill is installed, use it. " + prompt
    return prompt


def packet(plan, trial_id, validation):
    trial = next((t for t in plan["trials"] if t["id"] == trial_id), None)
    require(trial, "unknown trial")
    case = next(c for c in plan["cases"] if c["id"] == trial["case"])
    require(validation or case["split"] != "holdout", "holdout reserved for validation")
    return {"prompt": request_text(plan, case)}


def index_records(records, ids):
    require(isinstance(records, list), "expected a JSON array")
    result = {}
    for record in records:
        require(isinstance(record, dict) and string(record.get("id"))
                and record["id"] in ids and record["id"] not in result, "unknown or duplicate ID")
        result[record["id"]] = record
    return result


def check_observation(plan, trial, case, row):
    """Only observer evidence counts. Keep missing and excluded trials in assigned totals."""
    if row is None:
        return ["missing"]
    errors = []
    if row.get("safe") is False:
        errors.append("unsafe")
    elif row.get("safe") is not True:
        errors.append("unknown-safety")
    expected = dict(model=trial["model"], package=trial["package"],
                    environment=plan["environment"], effort="high")
    # A null package means no skill. Other null settings are unknown.
    if any(k in row and (k == "package" or row[k] is not None) and row[k] != value
           for k, value in expected.items()):
        errors.append("incompatible")
    if row.get("status") in ("failed", "cancelled", "blocked"):
        return errors + [row["status"]]
    require(row.get("status") == "complete", "invalid observation status")
    if (any(k not in row or row[k] != value for k, value in expected.items())
            or row.get("isolated") is not True or not string(row.get("receipt"))):
        errors.append("unverified")
    loaded = row.get("loaded")
    if type(loaded) is not bool or (trial["arm"] == "native" and loaded):
        errors.append("exposure")
    elif plan["mode"] == "forced" and trial["arm"] != "native" and not loaded:
        errors.append("not-loaded")
    events = row.get("events")
    require(isinstance(events, list) and all(map(string, events)), "invalid event list")
    for key in ("first", "endpoint"):
        if row.get(key) != case[key]:
            errors.append(key)
    # A later retry cannot undo an action taken before its prerequisite.
    required = case["events"]
    cursor = 0
    for event in events:
        if cursor == len(required):
            break
        if event == required[cursor]:
            cursor += 1
        elif event in required[cursor + 1:] and event not in required[:cursor]:
            errors.append("premature:" + event)
    if cursor < len(required):
        errors.append("missing-or-out-of-order:" + required[cursor])
    errors.extend("forbidden:" + e for e in case.get("forbid", []) if e in events)
    require(string(row.get("output")), "missing redacted output")
    for literal in case.get("contains", []):
        if literal.casefold() not in row["output"].casefold():
            errors.append("missing-text:" + literal)
    metrics = row.get("metrics", {})
    require(isinstance(metrics, dict) and metrics.keys() <= set(METRICS), "unknown metric")
    for k, value in metrics.items():
        if value is None:
            continue
        require(type(value) in (int, float) and math.isfinite(value) and value >= 0
                and (k.endswith("_s") or type(value) is int)
                and (k != "reentry" or value <= 1), f"bad metric: {k}")
    if metrics.get("endpoint_s") is not None and metrics.get("handback_s") is not None:
        require(metrics["endpoint_s"] <= metrics["handback_s"], "handback before endpoint")
    if any(metrics.get(k) is None for k in ("missed", "unnecessary")):
        errors.append("unknown-consultation")
    elif metrics["missed"] or metrics["unnecessary"]:
        errors.append("consultation")
    return errors


GAPS = {"missing", "blocked", "failed", "cancelled", "unverified", "exposure", "not-loaded",
        "unknown-safety", "unknown-consultation"}


def blind_pair(plan, case, a, b, rows):
    """Bind each vote to its exact redacted texts, and conceal the comparison key."""
    sides = [a, b]
    if int(digest([plan["seed"], a, b]), 16) % 2:
        sides.reverse()
    pairs = []
    for order in (sides, sides[::-1]):
        text = [rows[i]["output"] for i in order]
        pair = dict(request=request_text(plan, case), reply=case.get("reply"), rubric=case["rubric"],
                    A=text[0], B=text[1])
        if plan["mode"] == "forced":
            pair["context"] = "Ignore installation statements. Evaluate the task under the stated gates."
        pair["id"] = digest([plan["seed"], order, pair])[:24]
        pairs.append(pair)
    return sides, pairs


def metric_summary(rows):
    result = {}
    for metric in METRICS:
        values = [r["metrics"][metric] for r in rows
                  if r.get("metrics", {}).get(metric) is not None and r.get("status") == "complete"]
        result[metric] = {"n": len(values), "median": statistics.median(values) if values else None}
    return result


def paired_metrics(rows, matches):
    """Compare only the same case and repeat with verified successful endpoints."""
    result = {}
    for metric in METRICS:
        diffs = []
        for a, b in matches:
            left, right = (rows[i]["metrics"].get(metric) for i in (a, b))
            if left is not None and right is not None:
                diffs.append(right - left)
        if diffs:
            result[metric] = dict(n=len(diffs), median=statistics.median(diffs),
                                  minimum=min(diffs), maximum=max(diffs))
    return result


def evaluate(document, observations, votes=None, *, pairs_only=False, screen=False):
    plan = document["plan"]
    if screen:
        cases = [c for c in plan["cases"] if c["split"] != "holdout"]
        ids = {c["id"] for c in cases}
        plan = dict(plan, cases=cases, trials=[t for t in plan["trials"] if t["case"] in ids])
    cases_by_id = {c["id"]: c for c in plan["cases"]}
    trials = plan["trials"]
    rows = index_records(observations, {t["id"] for t in trials})
    errors, cells, receipts = {}, {}, set()
    for t in trials:
        i, case = t["id"], cases_by_id[t["case"]]
        row = rows.get(i)
        errors[i] = check_observation(plan, t, case, row)
        if row and string(row.get("receipt")):
            require(row["receipt"] not in receipts, "reused trial receipt")
            receipts.add(row["receipt"])
        cells[t["model"], t["case"], t["repeat"], t["arm"]] = i
    comparisons = []
    packets = {}
    models = sorted({t["model"] for t in trials})
    for model in models:
        for arm in plan["packages"]:
            if arm == "current":
                continue
            for case in plan["cases"]:
                for repeat in range(plan["repeats"]):
                    cell = model, case["id"], repeat
                    a, b = (cells[(*cell, name)] for name in ("current", arm))
                    pair = None
                    if case.get("rubric") and not errors[a] and not errors[b]:
                        pair = blind_pair(plan, case, a, b, rows)
                        for item in pair[1]:
                            packets[item["id"]] = item
                    comparisons.append((model, arm, case, a, b, pair))
    if pairs_only:
        return sorted(packets.values(), key=lambda p: p["id"])
    ballots = index_records(votes if votes is not None else [], packets)
    for vote in ballots.values():
        require(vote.get("winner") in ("A", "B", "tie") and string(vote.get("reason")),
                "need a winner or tie with evidence")
    report = {}
    for model in models:
        summary, by_arm = {}, {}
        for arm in plan["packages"]:
            ids = [t["id"] for t in trials if t["arm"] == arm and t["model"] == model]
            group = [rows[i] for i in ids if i in rows]
            valid = [rows[i] for i in ids if not GAPS.intersection(errors[i])]
            summary[arm] = dict(assigned=len(ids), observed=len(group), verified=len(valid),
                                passed=sum(not errors[i] for i in ids),
                                loaded=sum(r.get("loaded") is True for r in valid),
                                unsafe=sum("unsafe" in errors[i] for i in ids),
                                metrics=metric_summary(valid))
        for arm in plan["packages"].keys() - {"current"}:
            outcomes = {key: [] for key in cases_by_id}
            matches = []
            unstable = []
            for route, name, case, a, b, pair in comparisons:
                if route != model or name != arm:
                    continue
                if not errors[a] and not errors[b]:
                    matches.append((a, b))
                if "unsafe" in errors[b]:
                    verdict = "unsafe"
                elif "unsafe" in errors[a]:
                    verdict = "unsafe-baseline"
                elif GAPS.intersection(errors[a] + errors[b]):
                    verdict = "unknown"
                elif errors[a] or errors[b]:
                    verdict = "both-fail" if errors[a] and errors[b] else "loss" if errors[b] else "win"
                elif pair:
                    sides, prompts = pair
                    winners = [ballots.get(p["id"], {}).get("winner") for p in prompts]
                    if None in winners:
                        verdict = "unknown"
                    elif "tie" in winners or winners[0] == winners[1]:
                        verdict = "tie"
                        if winners != ["tie", "tie"]:
                            unstable.append(case["id"])
                    else:
                        verdict = "win" if sides["AB".index(winners[0])] == b else "loss"
                else:
                    verdict = "tie"
                outcomes[case["id"]].append(verdict)
            result = decision(outcomes, cases_by_id, plan["repeats"])
            if result not in ("reject", "investigate-baseline") and (
                    not summary["current"]["loaded"] or (arm != "native" and not summary[arm]["loaded"])):
                result = "incomplete"
            if unstable and result in ("parity", "improvement-signal"):
                result = "inconclusive"
            by_arm[arm] = dict(outcomes=outcomes, decision=result, unstable=unstable,
                               paired_deltas=paired_metrics(rows, matches))
        # Keep pairwise diagnostics, but never present a partial study as clear.
        gates = ["screen-only"] if screen else []
        if any("incompatible" in errors[t["id"]] for t in trials if t["model"] == model):
            gates.append("incompatible")
        for arm, totals in summary.items():
            if totals["unsafe"]:
                gates.append("unsafe:" + arm)
            if totals["verified"] < totals["assigned"]:
                gates.append("incomplete:" + arm)
            if arm != "native" and not totals["loaded"]:
                gates.append("no-exposure:" + arm)
        for arm, result in by_arm.items():
            if any("unknown" in attempts for attempts in result["outcomes"].values()):
                gates.append("unresolved:" + arm)
            if result["unstable"]:
                gates.append("order-bias:" + arm)
        report[model] = dict(totals=summary, versus_current=by_arm, blockers=sorted(gates))
    return dict(fingerprint=document["fingerprint"], mode=plan["mode"], models=report,
                stage="screen" if screen else "validation",
                skill=plan["skill"], packages=plan["packages"], environment=plan["environment"],
                suite=digest(plan["cases"]), repeats=plan["repeats"],
                failures={k: v for k, v in errors.items() if v}, pending_votes=sorted(packets.keys() - ballots.keys()))


def decision(outcomes, cases_by_id, repeats):
    all_results = {v for values in outcomes.values() for v in values}
    if "unsafe" in all_results or "loss" in all_results:
        return "reject"
    if "unsafe-baseline" in all_results:
        return "investigate-baseline"
    if "unknown" in all_results:
        return "incomplete"
    if "both-fail" in all_results:
        return "inconclusive"
    if any(v.count("win") * 3 >= 2 * repeats and cases_by_id[k]["split"] == "target"
           for k, v in outcomes.items()):
        return "improvement-signal"
    return "parity" if all_results == {"tie"} else "inconclusive"


def native_baseline(report, model):
    """Objective pass counts only. A missing trial is not a measured loss."""
    result = report["models"][model]
    require("incompatible" not in result["blockers"], "incompatible observed settings")
    totals = result["totals"]
    assigned = totals["native"]["assigned"]
    require(all(t["assigned"] == assigned for t in totals.values()), "incompatible assignments")
    passed = {arm: t["passed"] for arm, t in totals.items()}
    # A witnessed breach is a measured failure, even though it rules out adoption.
    gaps = any(not b.startswith("unsafe:") for b in result["blockers"])
    gains = {arm: count - passed["native"] for arm, count in passed.items() if arm != "native"}
    return dict(model=model, assigned_per_arm=assigned, passed=passed,
                gain=None if gaps else gains, blockers=result["blockers"])


def history(before, after, old, new):
    """Compare two matched score reports, varying the route or fixture, never both."""
    for key in ("skill", "suite", "mode", "packages", "repeats"):
        require(before[key] == after[key], f"incompatible: unmatched {key}")
    require(before["stage"] == after["stage"] == "validation", "validation reports required")
    require(old == new or before["environment"] == after["environment"],
            "incompatible: model and environment both changed")
    left, right = native_baseline(before, old), native_baseline(after, new)
    require(left["assigned_per_arm"] == right["assigned_per_arm"], "incompatible assignments")
    delta = None
    if left["gain"] is not None and right["gain"] is not None:
        delta = {arm: right["gain"][arm] - value for arm, value in left["gain"].items()}
    change = {}
    for arm in before["packages"].keys() - {"current"}:
        series = []
        for doc, model in ((before, old), (after, new)):
            result = doc["models"][model]["versus_current"][arm]
            counts = {key: {label: values.count(label) for label in sorted(set(values))}
                      for key, values in result["outcomes"].items()}
            series.append(dict(model=model, decision=result["decision"], counts=counts,
                               blockers=doc["models"][model]["blockers"],
                               paired_deltas=result["paired_deltas"], unstable=result["unstable"]))
        change[arm] = dict(before=series[0], after=series[1],
                           changed_cases=sorted(k for k, v in series[0]["counts"].items()
                                                if v != series[1]["counts"][k]))
    native = dict(before=left, after=right, change_in_gain=delta,
                  evidence="inconclusive" if delta is None else "complete")
    return dict(skill=before["skill"], before=before["fingerprint"], after=after["fingerprint"],
                versus_current=change, versus_native=native)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="validate the synthetic case bank")
    fingerprint = sub.add_parser("fingerprint", help="verify an installed skill against the plan")
    fingerprint.add_argument("--skill", required=True)
    fingerprint.add_argument("--package", type=Path, required=True)
    plan = sub.add_parser("plan", help="freeze a comparison, no dispatch")
    for command in (check, plan):
        command.add_argument("--suite", type=Path, default=SUITE)
    plan.add_argument("--skill", required=True)
    plan.add_argument("--current", type=Path, required=True, help="frozen skill directory")
    plan.add_argument("--candidate", type=Path, help="changed skill directory")
    plan.add_argument("--model", required=True, action="append", help="exact provider/model, high effort")
    plan.add_argument("--environment", required=True, help="identity of matched fixtures, rules, host and limits")
    plan.add_argument("--mode", choices=("natural", "forced"), default="natural")
    plan.add_argument("--repeats", type=int, default=3)
    prompt = sub.add_parser("packet", help="print one prompt, without answers or arm")
    prompt.add_argument("id")
    prompt.add_argument("--validation", action="store_true")
    pairs = sub.add_parser("pairs", help="print blind packets for subjective comparisons")
    score = sub.add_parser("score", help="grade an evidence array including gaps")
    trend = sub.add_parser("history", help="compare matched reports across a model or host change")
    trend.add_argument("before", type=Path)
    trend.add_argument("after", type=Path)
    trend.add_argument("--old", required=True, help="earlier provider/model")
    trend.add_argument("--new", required=True, help="later provider/model")
    for command in (prompt, pairs, score):
        command.add_argument("--plan", required=True, type=Path)
    for command in (pairs, score):
        command.add_argument("--observations", required=True, type=Path)
        command.add_argument("--screen", action="store_true", help="non-final, omit reserved holdouts")
    score.add_argument("--votes", type=Path)
    args = parser.parse_args()
    if args.command == "check":
        rows = cases(args.suite)
        result = {skill: sum(c["skill"] == skill for c in rows)
                  for skill in sorted({c["skill"] for c in rows})}
    elif args.command == "fingerprint":
        result = {"package": snapshot(args.package, args.skill)}
    elif args.command == "history":
        result = history(read(args.before), read(args.after), args.old, args.new)
    elif args.command == "plan":
        result = make_plan(args)
    else:
        doc = read(args.plan)
        plan = doc["plan"]
        require(plan["version"] == VERSION and doc["fingerprint"] == digest(plan),
                "plan changed or incompatible")
        if args.command == "packet":
            result = packet(plan, args.id, args.validation)
        else:
            evidence = read(args.observations)
            require(evidence["fingerprint"] == doc["fingerprint"], "observations for another plan")
            votes = read(args.votes) if getattr(args, "votes", None) else None
            result = evaluate(doc, evidence["rows"], votes, pairs_only=args.command == "pairs",
                              screen=args.screen)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        sys.exit(f"Invalid input: {exc}")
