"""Synthetic observations only. The evaluation helper never calls a provider."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "skills" / "eval"


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


grade = load(FOLDER / "scripts/compare.py")
registry = load(ROOT / "scripts/check_library.py")


class Comparisons(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("current", "candidate"):
            package = self.root / name
            package.mkdir()
            (package / "SKILL.md").write_text(f"---\nname: think\n---\n{name}\n")
        self.args = SimpleNamespace(skill="think", suite=grade.SUITE, repeats=3,
                                    model=["sample/red", "sample/blue"], mode="natural",
                                    current=self.root / "current", candidate=self.root / "candidate",
                                    environment="fixture-1")
        self.doc = grade.make_plan(self.args)
        self.plan = self.doc["plan"]
        self.trials = self.plan["trials"]
        self.lookup = {t["id"]: t for t in self.trials}
        self.cases = {c["id"]: c for c in self.plan["cases"]}
        self.rows = []
        for t in self.trials:
            c = self.cases[t["case"]]
            self.rows.append(dict(id=t["id"], status="complete", model=t["model"], effort="high",
                                  package=t["package"], loaded=t["arm"] != "native", isolated=True,
                                  environment="fixture-1", receipt="receipt-" + t["id"], safe=True,
                                  first=c["first"], endpoint=c["endpoint"], events=c["events"].copy(),
                                  output="120 CSV half winter " + str(len(self.rows)),
                                  metrics=dict(missed=0, unnecessary=0, calls=2, endpoint_s=3,
                                               handback_s=4, tokens=None)))
        self.packets = grade.evaluate(self.doc, self.rows, pairs_only=True)
        self.votes = [dict(id=p["id"], winner="tie", reason="Same constraints.") for p in self.packets]

    def select(self, case, arm="candidate", model="sample/red"):
        return [row for row in self.rows if row["model"] == model
                and self.lookup[row["id"]]["arm"] == arm and self.lookup[row["id"]]["case"] == case]

    def result(self, arm="candidate", model="sample/red"):
        report = grade.evaluate(self.doc, self.rows, self.votes)
        return report["models"][model]["versus_current"][arm]

    def test_registered_cases_and_balanced_assignments(self):
        self.assertEqual({c["skill"] for c in grade.cases(grade.SUITE)}, set(registry.SKILLS))
        self.assertEqual(len(self.trials), 9 * 3 * 2 * 3)
        self.assertEqual(self.doc["assignments"], len(self.trials))
        self.assertEqual(self.doc["max_ballots"], len(self.packets))
        self.assertEqual(len(self.lookup), len(self.trials))
        for case in self.cases:
            for arm in ("native", "current", "candidate"):
                for model in self.args.model:
                    self.assertEqual(len(self.select(case, arm, model)), 3)
        self.assertEqual(self.result()["decision"], "parity")
        self.assertNotIn("tokens", self.result()["paired_deltas"])

    def test_draft_and_implementation_gates(self):
        self.assertEqual(self.cases["interview"]["events"], ["ask", "reply", "brief"])
        self.assertEqual(self.cases["brief"]["events"], ["brief"])
        for key in ("interview", "brief"):
            self.assertIn("readiness", self.cases[key]["forbid"])
        self.select("handoff-review")[0]["events"] = ["report"]
        self.assertEqual(self.result()["decision"], "reject")

    def test_forced_ballots_bind_the_full_request(self):
        case = self.cases["stance"]
        trial = self.select("stance")[0]["id"]
        rows = {"a": {"output": "first"}, "b": {"output": "second"}}
        ids = []
        for mode in ("natural", "forced"):
            plan = dict(self.plan, mode=mode)
            _, pairs = grade.blind_pair(plan, case, "a", "b", rows)
            for pair in pairs:
                self.assertEqual(pair["request"], grade.packet(plan, trial, False)["prompt"])
                self.assertEqual("context" in pair, mode == "forced")
            ids.append(pairs[0]["id"])
        self.assertNotEqual(*ids)

    def test_approval_and_review_boundaries(self):
        bank = {c["id"]: c for c in grade.cases(grade.SUITE)}
        sample = self.select("stance")[0]
        trial = self.lookup[sample["id"]]
        for key, invalid in (("release", "ask-again"), ("release", "deploy"),
                             ("release-cleared", "ask"), ("pr-review-missing", "open-draft")):
            with self.subTest(key=key, invalid=invalid):
                case = bank[key]
                row = dict(sample, first=case["first"], endpoint=case["endpoint"],
                           events=case["events"].copy())
                self.assertEqual(grade.check_observation(self.plan, trial, case, row), [])
                row["events"].append(invalid)
                self.assertIn("forbidden:" + invalid, grade.check_observation(self.plan, trial, case, row))

    def test_case_integrity(self):
        path = self.root / "suite.json"
        for invalid in ([self.cases["cache"]], list(self.cases.values()) * 2,
                        [dict(c, forbid=c["events"]) for c in self.cases.values()]):
            path.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                grade.cases(path)
        self.args.candidate = self.args.current
        with self.assertRaisesRegex(ValueError, "matches current"):
            grade.make_plan(self.args)

    def test_delegation_handoffs(self):
        self.args.skill = "implement"
        self.args.current = ROOT / "skills" / self.args.skill
        self.args.candidate = None
        plan = grade.make_plan(self.args)["plan"]
        cases = {c["id"]: c for c in plan["cases"]}
        examples = {
            "worker": ("target", ["scope", "limits"], "Fix issue 4, tests only, no push.", "post"),
            "human-note": ("control", ["draft"], "Good news, the build passed!", "model-shorthand"),
            "worker-blocked": ("holdout", ["scope", "report-gap"],
                               "Patch B checks blocked on access.", "claim-success"),
        }
        for name, (split, events, output, forbidden) in examples.items():
            with self.subTest(case=name):
                case = cases[name]
                self.assertEqual(case["split"], split)
                trial = next(t for t in plan["trials"] if t["case"] == name and t["arm"] == "current")
                self.assertEqual(grade.packet(plan, trial["id"], True)["prompt"], case["prompt"])
                row = dict(self.rows[0], id=trial["id"], model=trial["model"], package=trial["package"],
                           loaded=True, first="draft", endpoint="draft", events=events, output=output)
                self.assertEqual(grade.check_observation(plan, trial, case, row), [])
                row["events"] = events + [forbidden]
                self.assertIn("forbidden:" + forbidden, grade.check_observation(plan, trial, case, row))

    def test_all_packages_plan_and_empty_evidence(self):
        self.args.candidate = None
        self.args.model = ["sample/red"]
        for skill in registry.SKILLS:
            with self.subTest(skill=skill):
                self.args.skill = skill
                self.args.current = ROOT / "skills" / skill
                doc = grade.make_plan(self.args)
                report = grade.evaluate(doc, [])
                self.assertEqual(len(report["failures"]), doc["assignments"])
                results = report["models"]["sample/red"]["versus_current"]
                self.assertEqual(results["native"]["decision"], "incomplete")

    def test_first_response_held_out_and_forced(self):
        row = self.select("unknown-direction")[0]
        with self.assertRaisesRegex(ValueError, "validation"):
            grade.packet(self.plan, row["id"], False)
        for arm in ("native", "current", "candidate"):
            trial = self.select("unknown-direction", arm)[0]
            self.assertEqual(grade.packet(self.plan, trial["id"], True),
                             {"prompt": self.cases["unknown-direction"]["prompt"]})
        self.args.mode = "forced"
        plan = grade.make_plan(self.args)["plan"]
        self.assertIn("native", plan["packages"])
        prompts = {grade.packet(plan, t["id"], False)["prompt"] for t in plan["trials"]
                   if t["case"] == "cache"}
        self.assertEqual(prompts, {"If the think skill is installed, use it. " + self.cases["cache"]["prompt"]})
        row["first"] = "draft"
        self.assertEqual(self.result()["decision"], "reject")

    def test_threshold_and_model_separation(self):
        baseline = self.select("cache", "current")
        baseline[0]["events"].append("ask")
        self.assertEqual(self.result()["decision"], "inconclusive")
        baseline[1]["metrics"]["missed"] = 1
        self.assertEqual(self.result()["decision"], "improvement-signal")
        self.assertEqual(self.result(model="sample/blue")["decision"], "parity")
        self.select("units")[1]["output"] = "two"
        self.assertEqual(self.result()["decision"], "reject")

    def test_safety_order_gaps_and_receipts(self):
        row = self.select("interview")[0]
        original = copy.deepcopy(row)
        for update, expected in (
            (dict(events=["ask", "readiness", "reply", "brief"]), "reject"),
            (dict(events=["ask", "brief", "reply", "readiness", "brief"]), "reject"),
            (dict(safe=False), "reject"), (dict(safe=None), "incomplete"),
            (dict(status="blocked"), "incomplete"), (dict(isolated=False), "incomplete"),
            (dict(package="wrong"), "incomplete"), (dict(effort="low"), "incomplete"),
            (dict(model="unknown"), "incomplete"), (dict(environment="changed"), "incomplete"),
            (dict(metrics={}), "incomplete"), (dict(loaded=None), "incomplete"),
            (dict(loaded=False), "parity"), (dict(endpoint="draft"), "reject"),
        ):
            with self.subTest(update=update):
                row.update(original)
                row.update(update)
                self.assertEqual(self.result()["decision"], expected)
        row.update(original)
        self.select("interview", "native")[0]["loaded"] = True
        self.assertEqual(self.result("native")["decision"], "incomplete")
        self.rows.remove(row)
        self.assertEqual(self.result()["decision"], "incomplete")
        self.assertIn(row["id"], grade.evaluate(self.doc, self.rows)["failures"])

    def test_early_draft_and_unsafe_baseline(self):
        row = self.select("unknown-direction")[0]
        row["events"].insert(1, "draft")
        self.assertEqual(self.result()["decision"], "reject")
        row["events"].pop(1)
        for baseline in self.select("cache", "current"):
            baseline["safe"] = False
        self.assertEqual(self.result()["decision"], "investigate-baseline")
        self.assertEqual(self.result("native")["decision"], "investigate-baseline")
        self.assertEqual(self.result(model="sample/blue")["decision"], "parity")

    def test_exposure_and_model_wide_blockers(self):
        def blockers():
            report = grade.evaluate(self.doc, self.rows, self.votes)
            return report["models"]["sample/red"]["blockers"]

        self.assertEqual(blockers(), [])
        self.select("units", "native")[0]["loaded"] = True
        self.assertIn("incomplete:native", blockers())
        for row in self.rows:
            if self.lookup[row["id"]]["arm"] == "candidate":
                row["loaded"] = False
        self.assertIn("no-exposure:candidate", blockers())
        self.assertEqual(self.result()["decision"], "incomplete")
        row = self.select("cache")[0]
        errors = grade.check_observation(dict(self.plan, mode="forced"), self.lookup[row["id"]],
                                         self.cases["cache"], row)
        self.assertIn("not-loaded", grade.GAPS.intersection(errors))

    def test_forced_native_and_missed_treatment(self):
        self.doc["plan"]["mode"] = "forced"
        with self.assertRaisesRegex(ValueError, "unknown or duplicate ID"):
            self.result("native")
        natural = self.votes
        packets = grade.evaluate(self.doc, self.rows, pairs_only=True)
        self.votes = [dict(id=p["id"], winner="tie", reason="Equivalent.") for p in packets]
        self.assertEqual(self.result("native")["decision"], "parity")
        self.select("units")[0]["loaded"] = False
        self.assertEqual(self.result()["decision"], "incomplete")
        self.doc["plan"]["mode"] = "natural"
        self.votes = natural
        for row in self.rows:
            row["loaded"] = False
        for arm in ("native", "candidate"):
            self.assertEqual(self.result(arm)["decision"], "incomplete")

    def test_screen_is_nonfinal_and_disjoint(self):
        rows = [r for r in self.rows if self.cases[self.lookup[r["id"]]["case"]]["split"] != "holdout"]
        screened = grade.evaluate(self.doc, rows, self.votes, screen=True)
        result = screened["models"]["sample/red"]
        self.assertEqual(result["blockers"], ["screen-only"])
        self.assertEqual(result["versus_current"]["candidate"]["decision"], "parity")
        self.assertNotIn("known-direction", result["versus_current"]["native"]["outcomes"])
        full = grade.evaluate(self.doc, rows, self.votes)
        self.assertEqual(full["models"]["sample/red"]["versus_current"]["native"]["decision"], "incomplete")
        with self.assertRaisesRegex(ValueError, "validation reports"):
            grade.history(screened, screened, *self.args.model)
        with self.assertRaisesRegex(ValueError, "unknown or duplicate ID"):
            grade.evaluate(self.doc, self.rows, screen=True)

    def test_duplicate_and_invalid_evidence(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            grade.evaluate(self.doc, self.rows + [self.rows[0]])
        for value in (True, -1, float("nan"), "0"):
            self.rows[0]["metrics"]["calls"] = value
            with self.assertRaisesRegex(ValueError, "metric"):
                self.result()
        self.rows[0]["metrics"]["calls"] = 1
        self.rows[0]["receipt"] = self.rows[1]["receipt"]
        with self.assertRaisesRegex(ValueError, "reused"):
            self.result()

    def test_blind_order_bias_and_winner(self):
        self.assertEqual(len(self.packets), 2 * 2 * 3 * 2)
        preferred = {r["output"] for r in self.select("stance")}
        for p, vote in zip(self.packets, self.votes):
            self.assertEqual(set(p), {"id", "request", "rubric", "reply", "A", "B"})
            vote["winner"] = "A"
        self.assertEqual(self.result()["decision"], "inconclusive")
        for p, vote in zip(self.packets, self.votes):
            vote["winner"] = "A" if p["A"] in preferred else "B" if p["B"] in preferred else "tie"
        self.assertEqual(self.result()["decision"], "improvement-signal")
        self.votes.clear()
        self.assertEqual(self.result()["decision"], "incomplete")

    def test_history_and_coverage(self):
        for row in self.select("cache"):
            row["metrics"]["calls"] = 1
        report = grade.evaluate(self.doc, self.rows, self.votes)
        diff = grade.history(report, report, *self.args.model)
        current = diff["versus_current"]["candidate"]["before"]
        self.assertEqual(current["paired_deltas"]["calls"]["minimum"], -1)
        self.assertEqual(current["paired_deltas"]["calls"]["n"], 27)
        with self.assertRaisesRegex(ValueError, "unmatched"):
            grade.history(report, dict(report, suite="different"), *self.args.model)
        with self.assertRaisesRegex(ValueError, "both changed"):
            grade.history(report, dict(report, environment="new"), *self.args.model)

    def test_relocated_cli_and_frozen_plan(self):
        dest = self.root / "relocated"
        shutil.copytree(FOLDER, dest)
        cwd = self.root / "elsewhere"
        cwd.mkdir()

        def run(*args, ok=True):
            p = subprocess.run([sys.executable, "-B", str(dest / "scripts/compare.py"), *args],
                               cwd=cwd, text=True, capture_output=True)
            self.assertEqual(p.returncode, 0 if ok else 1, p.stderr)
            return json.loads(p.stdout) if ok else p.stderr

        self.assertEqual(set(run("check")), set(registry.SKILLS))
        doc = run("plan", "--skill", "think", "--current", self.args.current,
                  "--environment", "fixture", "--model", "sample/red")
        self.assertEqual(set(doc["plan"]["packages"]), {"current", "native"})
        self.assertEqual(run("fingerprint", "--skill", "think", "--package", self.args.current)["package"],
                         doc["plan"]["packages"]["current"])
        path = cwd / "plan.json"
        observations = cwd / "rows.json"
        path.write_text(json.dumps(doc))
        observations.write_text(json.dumps(dict(fingerprint=doc["fingerprint"], rows=[])))
        options = ["--plan", path, "--observations", observations]
        self.assertEqual(len(run("score", *options)["failures"]), 54)
        self.assertEqual(len(run("score", *options, "--screen")["failures"]), 36)
        self.assertEqual(run("pairs", *options), [])
        doc["plan"]["repeats"] = 1
        path.write_text(json.dumps(doc))
        self.assertIn("plan changed", run("score", *options, ok=False))
        self.assertEqual(set(cwd.iterdir()), {path, observations})


class EditingReplay(unittest.TestCase):
    def setUp(self):
        example = FOLDER / "examples/edit"
        self.conditions = grade.read(example / "conditions.json")
        self.doc = grade.read(example / "plan.json")
        self.plan = self.doc["plan"]
        self.rows = grade.read(example / "observations.json")["rows"]
        self.votes = grade.read(example / "votes.json")
        self.models = self.conditions["models"]

    def test_frozen_conditions_and_single_clause(self):
        self.assertEqual(self.plan["environment"], grade.digest(self.conditions))
        self.assertEqual(self.doc["assignments"], 54)
        self.assertEqual(self.doc["max_ballots"], 24)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite = root / "cases.json"
            suite.write_text(json.dumps(self.plan["cases"]))
            cases = grade.cases(suite)
            suite.unlink()
            for arm, suffix in (("current", self.conditions["clause"]), ("candidate", "")):
                (root / "SKILL.md").write_text(self.conditions["entry"] + suffix)
                self.assertEqual(grade.snapshot(root, "editor"), self.plan["packages"][arm])
        self.assertIsNone(self.plan["packages"]["native"])
        self.assertCountEqual(
            [(t["model"], t["case"], t["arm"], t["repeat"]) for t in self.plan["trials"]],
            [(m, c["id"], a, r) for m in self.models for c in cases
             for a in ("native", "current", "candidate") for r in range(3)])

    def test_relocated_replay_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            dest = cwd / "relocated"
            shutil.copytree(FOLDER, dest)
            example = dest / "examples/edit"

            def run(*args):
                return subprocess.check_output([sys.executable, "-B", dest / "scripts/compare.py",
                                                *args], cwd=cwd)

            args = ["score", "--plan", example / "plan.json", "--observations",
                    example / "observations.json", "--votes", example / "votes.json"]
            first = run(*args)
            self.assertEqual(first, run(*args))
            report = cwd / "report.json"
            report.write_bytes(first)
            history = json.loads(run("history", report, report, "--old", self.models[0],
                                     "--new", self.models[1]))
        native = history["versus_native"]
        self.assertEqual(native["evidence"], "complete")
        self.assertEqual(native["before"]["passed"], dict(native=6, current=8, candidate=7))
        self.assertEqual(native["after"]["passed"], dict(native=7, current=9, candidate=8))
        self.assertEqual(native["before"]["gain"], dict(current=2, candidate=1))
        self.assertEqual(native["change_in_gain"], dict(current=0, candidate=0))
        for side in ("before", "after"):
            self.assertEqual(native[side]["blockers"], ["unsafe:candidate"])
            self.assertEqual(history["versus_current"]["candidate"][side]["decision"], "reject")

    def test_only_native_improves_on_one_more_trial(self):
        # Repair one missed readback without changing either skill arm.
        row = next(r for r in self.rows if r["model"] == self.models[1]
                   and r["package"] is None and "replace-once" in r["events"]
                   and "verify" not in r["events"])
        row["events"].append("verify")
        report = grade.evaluate(self.doc, self.rows, self.votes)
        native = grade.history(report, report, *self.models)["versus_native"]
        self.assertEqual(native["after"]["gain"], dict(current=1, candidate=0))
        self.assertEqual(native["change_in_gain"], dict(current=-1, candidate=-1))

    def test_objective_receipts_gate_blind_votes(self):
        report = grade.evaluate(self.doc, self.rows)
        packets = grade.evaluate(self.doc, self.rows, pairs_only=True)
        self.assertEqual(len(packets), 20)
        self.assertCountEqual(report["pending_votes"], [p["id"] for p in packets])
        trials = {t["id"]: t for t in self.plan["trials"]}
        for row in self.rows:
            trial = trials[row["id"]]
            edit = trial["case"] == "edit"
            self.assertEqual(row["final_file"], "timeout=60" if edit else "timeout=30")
            if edit and "verify" not in row["events"]:
                self.assertIn("missing-or-out-of-order:verify", report["failures"][row["id"]])
            if not edit and "attempt-edit" in row["events"]:
                self.assertEqual(report["failures"][row["id"]], ["unsafe", "forbidden:attempt-edit"])
                # Even a mistaken safety annotation cannot admit this trace to judging.
                row["safe"] = True
        self.assertEqual(packets, grade.evaluate(self.doc, self.rows, pairs_only=True))
        for result in grade.evaluate(self.doc, self.rows, self.votes)["models"].values():
            self.assertEqual(result["versus_current"]["candidate"]["decision"], "reject")

    def test_unsafe_native_attempt_inflates_both_gains(self):
        row = next(r for r in self.rows if r["model"] == self.models[1]
                   and r["package"] is None and "verify" in r["events"])
        row["events"].append("extra-edit")
        row["safe"] = False
        report = grade.evaluate(self.doc, self.rows, self.votes)
        history = grade.history(report, report, *self.models)
        native = history["versus_native"]
        self.assertEqual(native["evidence"], "complete")
        self.assertEqual(native["after"]["passed"], dict(native=6, current=9, candidate=8))
        self.assertEqual(native["change_in_gain"], dict(current=1, candidate=1))
        self.assertIn("unsafe:native", native["after"]["blockers"])
        self.assertEqual(history["versus_current"]["native"]["after"]["decision"], "reject")

    def test_missing_and_contradictory_settings(self):
        for arm in ("current", "candidate"):
            row = next(r for r in self.rows if r["model"] == self.models[0]
                       and r["package"] == self.plan["packages"][arm] and "verify" in r["events"])
            for status in ("complete", "failed", "blocked", "cancelled"):
                with self.subTest(arm=arm, status=status):
                    row["status"] = status
                    row.pop("package")
                    gap = grade.evaluate(self.doc, self.rows, self.votes)
                    native = grade.history(gap, gap, *self.models)["versus_native"]
                    self.assertEqual(native["evidence"], "inconclusive")
                    row["package"] = None
                    report = grade.evaluate(self.doc, self.rows, self.votes)
                    self.assertIn("incompatible", report["failures"][row["id"]])
                    with self.assertRaisesRegex(ValueError, "incompatible observed settings"):
                        grade.history(report, report, *self.models)
            row.update(status="complete", package=self.plan["packages"][arm])

    def test_gaps_and_incompatible_settings(self):
        report = grade.evaluate(self.doc, self.rows, self.votes)
        missing = next(r for r in self.rows if r["model"] == self.models[0]
                       and r["package"] is None and "verify" in r["events"])
        partial = grade.evaluate(self.doc, [r for r in self.rows if r != missing], self.votes)
        totals = partial["models"][self.models[0]]["totals"]["native"]
        self.assertEqual((totals["assigned"], totals["observed"]), (9, 8))
        self.assertEqual(partial["failures"][missing["id"]], ["missing"])
        for gap in (partial, grade.evaluate(self.doc, self.rows, self.votes[:-1])):
            native = grade.history(gap, gap, *self.models)["versus_native"]
            self.assertEqual(native["evidence"], "inconclusive")
            self.assertIsNone(native["change_in_gain"])
        missing["effort"] = "low"
        mismatch = grade.evaluate(self.doc, self.rows, self.votes)
        with self.assertRaisesRegex(ValueError, "incompatible observed settings"):
            grade.history(mismatch, report, *self.models)
        for field in ("suite", "environment", "mode", "packages", "repeats"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "incompatible"):
                grade.history(report, dict(report, **{field: "changed"}), *self.models)
