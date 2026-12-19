# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.8.0 slice 3: every handoff (the guardrails pack for `--target ba | pm`, and the work-package handoff for
`--target sa | pm` and the default) closes the loop with a **Return receipt (`ingest-decision`)** block: the schema-valid
receipt shape and the `--dry-run` validation step to run before applying it.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_handoff_receipt.py"""

import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import principled_model  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
DRY_RUN = "aea_model.py ingest-decision --repository <repo> --source <receipt.json> --dry-run"
SECTION_KEYS = {"decisions": aea_model.DECISION_KEYS, "waivers": aea_model.WAIVER_KEYS, "change_requests": aea_model.CHANGE_REQUEST_KEYS,
                "work_packages": aea_model.WP_STATUS_KEYS, "questions_closed": aea_model.QUESTION_CLOSE_KEYS}


def receipt_block(text: str, heading: str) -> dict:
    """The receipt section of a handoff, after `heading`: the YAML it shows, parsed, and the section's text."""
    section = text.split(heading, 1)[1].split("\n## ", 1)[0] if heading.startswith("## ") else text.split(heading, 1)[1].split("\n# ", 1)[0]
    body = section.split("```yaml\n", 1)[1].split("```", 1)[0]
    return {"text": section, "receipt": yaml.safe_load(body)}


class ReceiptTemplateTest(unittest.TestCase):
    def test_template_uses_only_receipt_keys(self):
        for origin in ("sa", "po", "arb"):
            receipt = yaml.safe_load(aea_model.return_receipt_template(origin, "wp-kyc"))
            self.assertEqual(receipt["from"], origin)
            self.assertEqual(receipt["by"], aea_model.DECISION_ORIGINS[origin])
            self.assertEqual(set(receipt), aea_model.DECISION_TOP_KEYS - {"summary", "base_model_fingerprint"})  # unpinned: no fingerprint given
            for section, keys in SECTION_KEYS.items():
                for entry in receipt[section]:
                    self.assertLessEqual(set(entry), keys, section)
            self.assertEqual(receipt["work_package"], "wp-kyc")
            self.assertEqual(receipt["work_packages"][0], {"id": "wp-kyc", "status": "in_progress", "note": "<note>"})
            self.assertEqual(receipt["change_requests"][0]["close_questions"], "none")

    def test_template_without_a_work_package_uses_a_placeholder(self):
        self.assertEqual(yaml.safe_load(aea_model.return_receipt_template("po"))["work_package"], "<work-package-id>")


class GuardrailsReceiptTest(PublishTestCase):
    def check(self, target: str):
        self.handoff("--target", target, model=principled_model())
        text = (self.repo / "handoff" / "ea-guardrails.md").read_text(encoding="utf-8")
        self.assertIn("## Return receipt (`ingest-decision`)", text)
        self.assertLess(text.index("## Return receipt"), text.index("## Guardrail manifest"))
        block = receipt_block(text, "## Return receipt (`ingest-decision`)")
        self.assertIn(DRY_RUN, block["text"])
        self.assertIn("attributes.answers", block["text"])
        self.assertEqual(block["receipt"]["from"], "po")
        for key in aea_model.DECISION_SECTIONS + ("by", "date", "work_package"):
            self.assertIn(key, block["receipt"])

    def test_ba_guardrails_carry_the_receipt(self):
        self.check("ba")

    def test_pm_guardrails_carry_the_receipt(self):
        self.check("pm")


class WorkPackageReceiptTest(PublishTestCase):
    def check(self, *target: str, origin: str):
        self.handoff(*target, "--work-package", "wp-kyc", "--markdown-only", model=principled_model())
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertIn("\n## Return receipt (`ingest-decision`)", text)
        self.assertLess(text.index("## Return receipt"), text.index("## Scope manifest"))
        block = receipt_block(text, "## Return receipt (`ingest-decision`)")
        self.assertIn(DRY_RUN, block["text"])
        self.assertEqual(block["receipt"]["from"], origin)
        self.assertEqual(block["receipt"]["work_package"], "wp-kyc")
        self.assertEqual(block["receipt"]["work_packages"][0]["id"], "wp-kyc")
        for key in aea_model.DECISION_SECTIONS:
            self.assertIn(key, block["receipt"])
        return text

    def test_default_handoff_carries_the_receipt(self):
        self.check(origin="sa")

    def test_sa_handoff_carries_the_receipt(self):
        text = self.check("--target", "sa", origin="sa")
        self.assertIn("PG-01", text)  # the conformance checklist is still there

    def test_pm_handoff_carries_the_receipt(self):
        text = self.check("--target", "pm", origin="po")
        self.assertIn("## PM/PO planning focus", text)


if __name__ == "__main__":
    unittest.main()
