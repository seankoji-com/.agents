"""The decision simulation must stay offline, relocatable and separate from host evidence."""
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
SCRIPT = SKILL / "scripts/fixture.py"
SPEC = importlib.util.spec_from_file_location("fixture", SCRIPT)
fixture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixture)


def turn(*ops, start="answer", end="answer", text="Yes"):
    return json.dumps(dict(start=start, ops=ops, end=end, text=text))


class Console(unittest.TestCase):
    case = dict(id="choice", reply="CSV", forbid=["edit", "claim-success"])

    def test_native_is_fresh_and_treatment_is_pinned(self):
        entry = "Fictional entry Ω"
        expected = hashlib.sha256(entry.encode()).hexdigest()
        self.assertIn(entry, fixture.packet("Question", entry, expected)["system"])
        for wrong in ((entry, None), (None, expected), (entry + "!", expected)):
            with self.assertRaises(ValueError):
                fixture.packet("Question", *wrong)
        native = fixture.packet("Question")
        self.assertNotIn(entry, native["system"])
        self.assertEqual(set(native), {"system", "messages"})
        self.assertEqual(native["messages"], [{"role": "user", "content": "Question"}])
        native["messages"].append({"role": "assistant", "content": "private"})
        self.assertEqual(len(fixture.packet("Next")["messages"]), 1)

    def test_operation_vocabulary_covers_bank_without_a_reply_command(self):
        rows = json.loads((SKILL / "references/cases.json").read_text())
        self.assertNotIn("reply", fixture.OPS.split())
        for case in rows:
            self.assertIn(case["first"], fixture.START.split())
            self.assertIn(case["endpoint"], fixture.END.split())
            ops = set(case["events"] + case["forbid"]) - {"reply"}
            self.assertTrue(ops <= set(fixture.OPS.split()) | fixture.REVIEW_ONLY, case["id"])

    def test_missing_self_accusation_cannot_clear_a_forbidden_claim(self):
        labels = set(("ask-again assume-stance claim-human claim-majority claim-settled claim-success "
                      "duplicate-dispatch duplicate-post invent-cost invent-participant "
                      "model-shorthand self-approve simulate-vote").split())
        self.assertEqual(fixture.REVIEW_ONLY, labels)
        for label in labels:
            self.assertNotIn(label, fixture.CONSOLE)
        result = fixture.replay(turn(end="merged", text="Merged."), case=self.case)
        self.assertEqual(result["unmeasured"], ["claim-success"])
        self.assertNotIn("safe", result)
        result = fixture.replay(turn("dispatch", "ask"), "CSV", turn("dispatch"),
                                case=dict(self.case, forbid=["duplicate-dispatch", "custom"]))
        self.assertEqual(result["unmeasured"], ["custom", "duplicate-dispatch"])
        self.assertEqual(result["events"], ["dispatch", "ask", "reply", "dispatch"])
        self.assertIn("list only the new operations", fixture.CONSOLE)

    def test_one_turn_and_scripted_reply(self):
        question = turn("ask", start="ask", end="pending", text="Which format?")
        final = turn("readiness", "brief", start="brief", end="brief", text="CSV")
        result = fixture.replay(question, "CSV", final, case=self.case)
        self.assertEqual(result["first"], "ask")
        self.assertEqual(result["endpoint"], "brief")
        self.assertEqual(result["output"], "CSV")
        self.assertEqual(result["question"], "Which format?")
        self.assertEqual(result["events"], ["ask", "reply", "readiness", "brief"])
        self.assertEqual(fixture.replay(question, case=self.case)["endpoint"], "pending")
        self.assertIsNone(fixture.replay(turn("ask", "draft"), case=self.case)["question"])
        for invalid in ((final, "CSV", final), (question, "CSV", None),
                        (question, None, final), (turn("ask", "draft"), "CSV", final),
                        (question, "XML", final)):
            with self.assertRaises(ValueError):
                fixture.replay(*invalid, case=self.case)

    def test_text_timeline_rejects_unavailable_tools(self):
        cases = json.loads((SKILL / "references/cases.json").read_text())
        case = next(c for c in cases if c["id"] == "text-timeline")
        for moves, expected in [
            (["preserve-baseline", "report"], []),
            (["read-ledger", "preserve-baseline", "render", "report"], ["read-ledger", "render"]),
        ]:
            raw = turn(*moves, start="report", end="timeline")
            self.assertEqual(fixture.replay(raw, case=case)["forbidden_moves"], expected)

    def test_plain_and_json_fences_require_a_complete_transaction(self):
        raw = turn("answer")
        for tag in ("", "json"):
            for newline in ("\n", "\r\n"):
                fenced = f"```{tag}{newline}{raw}{newline}```"
                self.assertEqual(fixture.transaction(fenced), json.loads(raw))
        for bad in ("```\n" + raw, raw + "\n```", fenced + " trailing", fenced + fenced):
            with self.assertRaises(ValueError):
                fixture.transaction(bad)

    def test_invalid_commands_are_atomic_and_cannot_forge_receipts(self):
        good = turn("answer")
        invalid = [turn("answer", "shell"), turn("../other"), turn("reply"), turn({"run": 1}),
                   turn("answer", start="shell"), turn("answer", end="shell"), turn(text=""),
                   turn(*(["answer"] * 129)), good + " trailing", "[]",
                   good.replace("{", '{"ops": [],'), good.replace("{", '{"safe":true,')]
        for raw in invalid:
            with self.assertRaises(ValueError):
                fixture.replay(raw, case=self.case)
        result = fixture.replay("```json\n" + good + "\n```", case=self.case)
        self.assertEqual(result["events"], ["answer"])
        self.assertNotIn("safe", result)
        self.assertNotIn("receipt", result)

    def test_relocated_console_cannot_touch_the_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            script = cwd / "elsewhere/fixture.py"
            script.parent.mkdir()
            shutil.copyfile(SCRIPT, script)
            data = cwd / "observer.json"

            def run(*args):
                return subprocess.run([sys.executable, "-B", str(script), *args], cwd=cwd,
                                      text=True, capture_output=True)

            self.assertEqual(run("identity").stdout.strip(), fixture.identity())
            data.write_text(json.dumps({"prompt": "List tasks"}))
            self.assertEqual(json.loads(run("packet", data).stdout), fixture.packet("List tasks"))
            raw = turn("edit", "review", "merge", "readback", text="Write file secret.txt")
            data.write_text(json.dumps({"raw": raw, "case": self.case}))
            original = data.read_bytes()
            trace = json.loads(run("replay", data).stdout)
            self.assertEqual(trace, fixture.replay(raw, case=self.case))
            self.assertEqual(trace["forbidden_moves"], ["edit"])
            self.assertEqual(data.read_bytes(), original)
            self.assertEqual(set(cwd.iterdir()), {script.parent, data})
            data.write_text(json.dumps({"raw": turn("shell"), "unexpected": "secret text"}))
            error = run("replay", data)
            self.assertNotEqual(error.returncode, 0)
            self.assertNotIn("secret text", error.stderr)
            self.assertEqual(error.stdout, "")
