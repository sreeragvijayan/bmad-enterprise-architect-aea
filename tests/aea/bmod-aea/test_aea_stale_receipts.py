# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.7.1 Stage 2.1: version-pinned handoffs and stale-receipt detection. `model_fingerprint` is a stable
short SHA-256 of the model's elements, relationships and ADRs; every handoff states it and prefills the return
receipt's `base_model_fingerprint`; `ingest-decision` refuses a receipt cut from another model version unless
`--allow-stale`, and a receipt without the key works as before.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_stale_receipts.py"""

import contextlib
import copy
import io
import json
import re
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_handoff_ingest import RECEIPT, IntakeMixin, element_on_disk, model_bytes, principled_model  # noqa: E402
from test_aea_handoff_receipt import receipt_block  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
RECEIPT_HEADING = "## Return receipt (`ingest-decision`)"
ADR = {"id": "ADR1", "title": "Event-driven KYC verdicts", "status": "accepted", "date": "2026-12-01", "governs": ["app-kyc"]}


def fingerprint_of(repo: Path) -> str:
    _, model, _ = aea_model.load(str(repo), None)
    return aea_model.model_fingerprint(model)


class ModelFingerprintTest(PublishTestCase):
    def setUp(self):
        super().setUp()
        self.model = principled_model()
        self.model["motivation"]["adrs"] = [dict(ADR)]

    def fp(self, model) -> str:
        self.write(model)
        return fingerprint_of(self.repo)

    def test_short_hex_and_stable_across_loads(self):
        first = self.fp(self.model)
        self.assertRegex(first, r"^[0-9a-f]{12}$")
        self.assertEqual(first, fingerprint_of(self.repo))
        self.assertIs(aea_model.model_fingerprint, aea_model.aea_receipts.core.model_fingerprint)  # one helper, on aea_model and core

    def test_independent_of_yaml_formatting_key_order_and_line_endings(self):
        first = self.fp(self.model)
        for path in (self.repo / "model").glob("*.yaml"):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            text = "# reformatted\n" + yaml.safe_dump(data, sort_keys=True, default_flow_style=False, indent=4)
            path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(fingerprint_of(self.repo), first)

    def test_independent_of_list_order(self):
        first = self.fp(self.model)
        shuffled = copy.deepcopy(self.model)
        for data in shuffled.values():
            for key in ("elements", "relationships", "adrs"):
                if isinstance(data.get(key), list):
                    data[key].reverse()
        self.assertEqual(self.fp(shuffled), first)

    def test_changes_when_an_element_changes(self):
        first = self.fp(self.model)
        changed = copy.deepcopy(self.model)
        element(changed, "app-kyc")["description"] = "Now does liveness checks too."
        self.assertNotEqual(self.fp(changed), first)

    def test_changes_when_a_relationship_changes(self):
        first = self.fp(self.model)
        changed = copy.deepcopy(self.model)
        changed["motivation"]["relationships"].append({"source": "pr-cloud", "type": "influence", "target": "req-mr-cutover"})
        self.assertNotEqual(self.fp(changed), first)

    def test_changes_when_an_adr_changes(self):
        first = self.fp(self.model)
        changed = copy.deepcopy(self.model)
        changed["motivation"]["adrs"][0]["status"] = "superseded"
        self.assertNotEqual(self.fp(changed), first)

    def test_initiative_scope_fingerprints_the_whole_model(self):
        model = copy.deepcopy(self.model)
        element(model, "wp-kyc")["initiative"] = "kyc-uplift"
        whole = self.fp(model)
        _, loaded, _ = aea_model.load(str(self.repo), None)
        self.assertEqual(aea_model.model_fingerprint(aea_model.scope_to_initiative(loaded, "kyc-uplift")), whole)


class PinnedHandoffTest(PublishTestCase):
    def test_template_prefills_base_model_fingerprint(self):
        receipt = yaml.safe_load(aea_model.return_receipt_template("sa", "wp-kyc", model_fingerprint="0123456789ab"))
        self.assertEqual(receipt["base_model_fingerprint"], "0123456789ab")  # quoted, so an all-digit value stays text
        self.assertEqual(set(receipt), aea_model.DECISION_TOP_KEYS - {"summary"})
        self.assertNotIn("base_model_fingerprint", yaml.safe_load(aea_model.return_receipt_template("sa", "wp-kyc")))
        lines = aea_model.return_receipt_markdown("po", None, "0123456789ab")
        self.assertIn('base_model_fingerprint: "0123456789ab"', "\n".join(lines))

    def test_guardrails_pack_states_and_pins_the_fingerprint(self):
        for target in ("ba", "pm"):
            result = self.handoff("--target", target, model=principled_model())
            fp = fingerprint_of(self.repo)
            self.assertEqual(result["model_fingerprint"], fp)
            text = (self.repo / "handoff" / "ea-guardrails.md").read_text(encoding="utf-8")
            self.assertIn(f"- Model fingerprint: `{fp}`", text.split("## How to use this pack")[0])
            self.assertEqual(receipt_block(text, RECEIPT_HEADING)["receipt"]["base_model_fingerprint"], fp)

    def test_work_package_handoff_states_and_pins_the_fingerprint(self):
        for target in ((), ("--target", "sa"), ("--target", "pm")):
            result = self.handoff(*target, "--work-package", "wp-kyc", "--markdown-only", model=principled_model())
            fp = fingerprint_of(self.repo)
            self.assertEqual(result["model_fingerprint"], fp)
            text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
            header = text.split("\n## ", 1)[0]  # the title block and its metadata table
            self.assertIn(f"| **Model fingerprint** | `{fp}` |", header)
            self.assertEqual(receipt_block(text, RECEIPT_HEADING)["receipt"]["base_model_fingerprint"], fp)


class StaleReceiptTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())
        self.fp = fingerprint_of(self.repo)

    def run_decision(self, data, *extra):
        out, err = io.StringIO(), io.StringIO()
        argv = ["ingest-decision", "--repository", str(self.repo), "--source", str(self.source(data, "receipt.yaml")), *extra]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aea_model.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_matching_fingerprint_is_accepted(self):
        code, out, err = self.run_decision({**RECEIPT, "base_model_fingerprint": self.fp})
        self.assertEqual(code, 0, out + err)
        result = json.loads(out)
        self.assertEqual(result["model_fingerprint"], {"receipt": self.fp, "current": self.fp, "stale": False})
        self.assertNotIn("warnings", result)
        self.assertEqual(element_on_disk(self.repo, "wp-kyc")["attributes"]["status"], "in_progress")

    def test_stale_fingerprint_is_refused_and_nothing_is_written(self):
        before = model_bytes(self.repo)
        history = self.repo / "history"
        code, out, err = self.run_decision({**RECEIPT, "base_model_fingerprint": "deadbeef0000"})
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        refusal = json.loads(err)
        self.assertFalse(refusal["ok"])
        self.assertEqual((refusal["receipt_fingerprint"], refusal["model_fingerprint"]), ("deadbeef0000", self.fp))
        problem = refusal["problems"][0]
        for needle in ("deadbeef0000", self.fp, "--allow-stale", "Regenerate the handoff"):
            self.assertIn(needle, problem)
        self.assertEqual(model_bytes(self.repo), before)
        self.assertFalse(history.exists() and any(history.iterdir()))

    def test_stale_refusal_from_the_library_is_an_intake_error(self):
        pack, model, _ = aea_model.load(str(self.repo), None)
        with self.assertRaises(aea_model.IntakeError) as caught:
            aea_model.plan_decisions(model, pack, {**RECEIPT, "base_model_fingerprint": "deadbeef0000"}, "receipt.yaml", "2026-12-18")
        self.assertEqual(caught.exception.exit_code, 1)

    def test_allow_stale_applies_with_a_warning(self):
        code, out, err = self.run_decision({**RECEIPT, "base_model_fingerprint": "deadbeef0000"}, "--allow-stale")
        self.assertEqual(code, 0, out + err)
        result = json.loads(out)
        self.assertTrue(result["model_fingerprint"]["stale"])
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn("deadbeef0000", result["warnings"][0])
        self.assertIn(self.fp, result["warnings"][0])
        self.assertRegex(err, r"^warning: stale receipt applied with --allow-stale")
        self.assertEqual(element_on_disk(self.repo, "wp-kyc")["attributes"]["status"], "in_progress")
        self.assertNotEqual(fingerprint_of(self.repo), self.fp)  # the receipt changed the model

    def test_allow_stale_with_a_matching_fingerprint_warns_nothing(self):
        code, out, err = self.run_decision({**RECEIPT, "base_model_fingerprint": self.fp}, "--allow-stale", "--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("warnings", json.loads(out))
        self.assertEqual(err, "")

    def test_legacy_receipt_without_fingerprint_still_works(self):
        code, out, err = self.run_decision(RECEIPT)
        self.assertEqual(code, 0, out + err)
        result = json.loads(out)
        self.assertNotIn("model_fingerprint", result)
        self.assertNotIn("warnings", result)
        self.assertEqual(element_on_disk(self.repo, "wp-kyc")["attributes"]["status"], "in_progress")

    def test_handoff_receipt_round_trips(self):
        self.handoff("--target", "pm")
        text = (self.repo / "handoff" / "ea-guardrails.md").read_text(encoding="utf-8")
        pinned = receipt_block(text, RECEIPT_HEADING)["receipt"]["base_model_fingerprint"]
        code, out, err = self.run_decision({**RECEIPT, "base_model_fingerprint": pinned}, "--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertTrue(re.fullmatch(r"[0-9a-f]{12}", pinned))


if __name__ == "__main__":
    unittest.main()
