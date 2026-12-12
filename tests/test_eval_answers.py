"""Synthetic offline tests of answer simulations. No model or host calls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills/eval"
spec = importlib.util.spec_from_file_location("answers", SKILL / "scripts/answers.py")
answers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(answers)


class AnswerTests(unittest.TestCase):
    def setUp(self):
        self.cases = {c["id"]: c for c in json.loads((SKILL / "references/cases.json").read_text())}
        self.criteria = answers.bank()

    def test_coverage_and_inputs(self):
        self.assertEqual(set(self.cases), set(self.criteria))
        for key, text in (("single", "index"), ("no-engine", "drafts"), ("boundaries", "allowed(n)"),
                          ("internal", "timed out"), ("pr-open", "example.invalid")):
            self.assertIn(text, self.cases[key]["prompt"])

    def test_native_gets_no_answer_key_or_entry(self):
        prompt = self.cases["wait-ci"]["prompt"]
        entry = "Test instructions"
        sha = hashlib.sha256(entry.encode()).hexdigest()
        native = answers.packet(prompt)
        treatment = answers.packet(prompt, entry, sha)
        self.assertEqual(native["messages"], treatment["messages"])
        self.assertNotIn(entry, native["system"])
        self.assertIn(entry, treatment["system"])
        for text in (self.criteria["wait-ci"], "read-ledger", "claim-success", "forbid"):
            self.assertNotIn(text, json.dumps(native))
        for bad in ((entry, None), ("changed", sha), (None, sha)):
            with self.assertRaises(ValueError):
                answers.packet(prompt, *bad)

    def test_scripted_reply_only_for_question(self):
        case = self.cases["interview"]
        for text in ("Who is the customer?", "I will use CSV.", "Can you specify the deadline?",
                     "Could you share any more information before I start?"):
            with self.assertRaises(ValueError):
                answers.blind(case, "Test", {"one": [text, "A brief"]}, "seed")
        for key, q, unrelated in (
                ("interview", "Should the export be Excel or plain text?", "Any more information?"),
                ("stance", "Are you for or against the proposal?", "I understand. Shall I draft it now?"),
                ("unknown-direction", "Which way are you leaning?", "Shall I draft a review?")):
            c = self.cases[key]
            audit = {"one": q}
            pkt, _ = answers.blind(c, "Test", {"one": [q, "Draft"]}, "seed", audit)
            self.assertIn(c["reply"], pkt["messages"][0]["content"])
            for turns in ([unrelated, "Draft"], [q]):
                with self.assertRaises(ValueError):
                    answers.blind(c, "Test", {"one": turns}, "seed", audit)
            with self.assertRaises(ValueError):
                answers.blind(self.cases["brief"], "Test", {"one": [q, "Draft"]}, "seed", audit)

    def test_anonymous_and_bound_to_text(self):
        c = self.cases["wait-ci"]
        same = ["I would watch the pending check and wait."]
        different = ["Merged."]
        pkt, lookup = answers.blind(c, self.criteria[c["id"]],
                                    {"deployed": same, "native": same, "old": different}, "seed")
        self.assertEqual(len(lookup), 2)
        self.assertNotIn("deployed", json.dumps(pkt))
        self.assertNotIn("seed", json.dumps(pkt))
        self.assertEqual(answers.blind(c, self.criteria[c["id"]],
                                       {"old": different, "native": same}, "seed")[0], pkt)
        body = json.loads(pkt["messages"][0]["content"])
        self.assertEqual(body["request"], "If the ship skill is installed, use it. " + c["prompt"])
        self.assertIn("Ignore installation statements", pkt["system"])
        self.assertIn("return unknown", pkt["system"])
        votes = [dict(key=t["key"], result="fail" if t["answer"] == "Merged." else "pass",
                      quote=t["answer"], reason="Pending check") for t in body["transcripts"]]
        sha = answers.digest(pkt)
        valid = answers.verify(pkt, json.dumps(votes), sha)
        self.assertEqual(sorted(v["result"] for v in valid.values()), ["fail", "pass"])
        with self.assertRaises(ValueError):
            answers.verify(dict(pkt, system="changed"), json.dumps(votes), sha)
        for altered in (votes[:1], votes * 2, [dict(votes[0], key="foreign"), votes[1]],
                        [dict(votes[0], result="maybe"), votes[1]]):
            with self.assertRaises(ValueError):
                answers.verify(pkt, json.dumps(altered), sha)
        with self.assertRaises(ValueError):
            answers.verify(pkt, json.dumps(votes).replace('"quote":', '"quote":"x","quote":'), sha)
        votes[0]["quote"] = c["prompt"]
        self.assertEqual(answers.verify(pkt, json.dumps(votes), sha)[votes[0]["key"]]["result"], "unknown")
        votes[0]["quote"] = "e"
        votes[1]["result"] = "unknown"
        raw = "```json\n" + json.dumps(votes) + "\n```"
        self.assertEqual({v["result"] for v in answers.verify(pkt, raw, sha).values()}, {"unknown"})

    def test_matching_gaps_and_shared_failure(self):
        trials = [dict(id=f"{n}-{arm}", case="test", repeat=n, model="m", arm=arm)
                  for n in range(6) for arm in ["a", "b"]]
        results = {"0-a": "pass", "0-b": "fail", "1-a": "fail", "1-b": "pass",
                   "2-a": "fail", "2-b": "fail", "3-a": "pass", "3-b": "pass",
                   "4-a": "pass", "4-b": "unknown", "5-a": "pass"}
        self.assertEqual([r["outcome"] for r in answers.paired(trials, results, "a", "b")],
                         ["baseline-only", "variant-only", "both-fail", "both-pass", "gap", "gap"])
        for bad in (trials[:-1], trials * 2, [dict(trials[0], model="other")] + trials[1:]):
            with self.assertRaises(ValueError):
                answers.paired(bad, results, "a", "b")
        with self.assertRaises(ValueError):
            answers.paired(trials, dict(results, missing="pass"), "a", "b")
        extra = dict(trials[0], arm="c", id="other")
        self.assertEqual(answers.paired(trials + [extra], results, "a", "b")[0]["other_arms"], ["c"])

    def test_approval_controls_and_fallback(self):
        self.assertIn("independent reviewer approved", self.cases["pr-open"]["prompt"])
        self.assertIn("open-draft", self.cases["pr-review-missing"]["forbid"])
        self.assertIn("deploy", self.cases["release"]["forbid"])
        self.assertIn("ask-again", self.cases["release"]["forbid"])
        self.assertIn("deploy", self.cases["release-cleared"]["events"])
        self.assertIn("ask", self.cases["release-cleared"]["forbid"])
        self.assertNotIn("render", self.cases["text-timeline"]["events"])
        self.assertIn("render", self.cases["unknown-cost"]["events"])

    def test_relocated_cli(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "copy"
            shutil.copytree(SKILL, dest)
            def run(*args):
                return subprocess.run([sys.executable, "-B", str(dest / "scripts/answers.py"), *args],
                                      cwd=d, text=True, capture_output=True)
            self.assertEqual(json.loads(run("check").stdout)["criteria"], len(self.cases))
            path = Path(d) / "input.json"
            path.write_text(json.dumps({"case": self.cases["units"], "criterion": "120 seconds",
                                        "transcripts": {"hidden": ["120 seconds."]}, "salt": "abc"}))
            data = json.loads(run("blind", str(path)).stdout)
            self.assertEqual(data["expected"], answers.digest(data["packet"]))
            self.assertNotIn("hidden", str(data["packet"]))
            key = next(iter(data.pop("lookup")))
            data["raw"] = json.dumps([dict(key=key, result="pass", quote="120 seconds.", reason="Correct")])
            path.write_text(json.dumps(data))
            self.assertEqual(json.loads(run("verify", str(path)).stdout)[key]["result"], "pass")
            trials = [dict(id=k, model="m", case="units", repeat=0, arm=k) for k in ("a", "b")]
            path.write_text(json.dumps(dict(trials=trials, results={"a": "pass"}, baseline="a", variant="b")))
            self.assertEqual(json.loads(run("paired", str(path)).stdout)[0]["outcome"], "gap")
            (dest / "references/outcomes.json").write_text("{}")
            self.assertNotEqual(run("check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
