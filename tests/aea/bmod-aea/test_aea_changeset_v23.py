# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for Stage 2.3 (persistent provenance & reviewable change-sets) and Stage 2.4 (actionable relationship hints).

1. A non-dry-run `ingest` writes `changeset.json` into its snapshot folder: before/after model fingerprints, changed
   files, summary and the provenance (`source_excerpt`, `extraction_confidence`) of each entry, while model/*.yaml
   stays free of provenance keys.
2. `ingest --changeset-out <file.md>` writes a reviewable Markdown change-set (on a dry run too, without touching the repo).
3. `ingest-decision` writes `changeset.json` into its snapshot folder as well.
4. A `not-in-rule-pack` finding lists the relationship types the rule pack allows between the two types, or says none
   is allowed and suggests the direction or an intermediate element.
Run: .venv/Scripts/python.exe -m unittest tests/aea/bmod-aea/test_aea_changeset_v23.py"""

import contextlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import RECEIPT, IntakeMixin, model_bytes, on_disk, principled_model  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
PROVENANCE_KEYS = ("source_excerpt", "extraction_confidence", "incoming_excerpt", "provenance")

SOURCE = {
    "source": "Brownfield inventory, CMDB",
    "elements": [
        {"type": "Business Capability", "name": "Fraud Screening", "gap": "new",
         "source_excerpt": "Fraud screening is a new capability for 2027.", "extraction_confidence": 0.85},
        {"type": "Organization Unit", "name": "Fraud Office", "extraction_confidence": "high"},
    ],
    "relationships": [
        {"source": "ou-fraud-office", "type": "association", "target": "Fraud Screening", "label": "owns",
         "source_excerpt": "The Fraud Office owns fraud screening.", "extraction_confidence": 0.7},
    ],
}


def fingerprint_of(repo: Path) -> str:
    _, model, _ = aea_model.load(str(repo), None)
    return aea_model.model_fingerprint(model)


def provenance_keys_on_disk(repo: Path) -> list:
    found = []
    for layer, data in on_disk(repo).items():
        for section in ("elements", "relationships"):
            for item in data.get(section) or []:
                found += [(layer, k) for k in PROVENANCE_KEYS if k in item or k in (item.get("attributes") or {})]
    return found


class Case(IntakeMixin, unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    @contextlib.contextmanager
    def repository(self, model=None):
        with tempfile.TemporaryDirectory() as name:
            self.tmp = types.SimpleNamespace(name=name)
            self.repo = Path(name) / "architecture"
            self.repo.mkdir()
            self.write(model or base.valid_model())
            yield self.repo


class IngestChangesetJsonTest(Case):
    def test_real_ingest_writes_changeset_json_in_the_snapshot(self):
        with self.repository():
            before = fingerprint_of(self.repo)
            result = self.ingest(SOURCE)
            snapshot = Path(result["snapshot"])
            path = snapshot / "changeset.json"
            self.assertEqual(Path(result["changeset"]), path)
            self.assertTrue(path.is_file())
            changeset = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(changeset["prefix"], "pre-ingest")
            self.assertRegex(changeset["timestamp"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            self.assertEqual(changeset["source"], result["source"])
            self.assertEqual(changeset["before_fingerprint"], before)
            self.assertEqual(changeset["after_fingerprint"], fingerprint_of(self.repo))
            self.assertNotEqual(changeset["before_fingerprint"], changeset["after_fingerprint"])
            self.assertEqual(changeset["changed_files"], result["changed_files"])
            self.assertEqual(changeset["summary"], result["summary"])
            by_item = {p.get("id") or p.get("relationship"): p for p in changeset["provenance"]}
            self.assertEqual(by_item["cap-fraud-screening"], {"kind": "element", "action": "added", "id": "cap-fraud-screening",
                                                              "source_excerpt": "Fraud screening is a new capability for 2027.",
                                                              "extraction_confidence": 0.85})
            self.assertEqual(by_item["ou-fraud-office"]["extraction_confidence"], "high")
            self.assertNotIn("source_excerpt", by_item["ou-fraud-office"])
            rel = by_item["ou-fraud-office -[association:owns]-> cap-fraud-screening"]
            self.assertEqual((rel["kind"], rel["source_excerpt"], rel["extraction_confidence"]),
                             ("relationship", "The Fraud Office owns fraud screening.", 0.7))
            self.assertEqual(provenance_keys_on_disk(self.repo), [])
            self.assertTrue((snapshot / "model").is_dir())  # the archive sits beside the change-set

    def test_updated_element_provenance_is_kept(self):
        with self.repository():
            result = self.ingest({"elements": [{"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification",
                                                "description": "Verify who the customer is.", "source_excerpt": "KYC verifies identity."}]})
            changeset = json.loads(Path(result["changeset"]).read_text(encoding="utf-8"))
            self.assertEqual(changeset["provenance"], [{"kind": "element", "action": "updated", "id": "cap-kyc",
                                                        "source_excerpt": "KYC verifies identity."}])
            self.assertEqual(provenance_keys_on_disk(self.repo), [])

    def test_no_change_writes_no_snapshot_or_changeset(self):
        with self.repository():
            self.ingest(SOURCE)
            result = self.ingest(SOURCE)
            self.assertNotIn("changeset", result)
            self.assertNotIn("snapshot", result)

    def test_dry_run_writes_no_changeset_json(self):
        with self.repository():
            result = self.ingest(SOURCE, "--dry-run")
            self.assertNotIn("changeset", result)
            self.assertFalse((self.repo / "history").exists())


class IngestChangesetMarkdownTest(Case):
    def test_dry_run_markdown_changeset(self):
        with self.repository():
            before_bytes, before = model_bytes(self.repo), fingerprint_of(self.repo)
            out = Path(self.tmp.name) / "review" / "changeset.md"
            result = self.ingest(SOURCE, "--dry-run", "--changeset-out", str(out))
            self.assertEqual(Path(result["changeset_markdown"]), out)
            self.assertEqual(model_bytes(self.repo), before_bytes)
            self.assertFalse((self.repo / "history").exists())
            text = out.read_text(encoding="utf-8")
            self.assertIn("# Change-set:", text)
            self.assertIn("dry run (nothing written)", text)
            self.assertIn(result["source"], text)
            self.assertIn(f"**Model fingerprint before:** `{before}`", text)
            self.assertRegex(text, r"\*\*Model fingerprint after:\*\* `[0-9a-f]{12}`")
            self.assertNotIn(f"**Model fingerprint after:** `{before}`", text)
            self.assertIn("## Summary", text)
            self.assertIn("| elements added | 2 |", text)
            self.assertIn("## Provenance", text)
            self.assertIn("Fraud screening is a new capability for 2027.", text)
            self.assertIn("| 0.85 |", text)
            self.assertIn("## YAML diff", text)
            self.assertIn("```diff", text)
            self.assertIn("+++ b/model/strategy.yaml", text)
            self.assertIn("+    name: Fraud Screening", text)
            self.assertNotIn("## Contradictions", text)

    def test_real_run_markdown_and_json_agree(self):
        with self.repository():
            out = Path(self.tmp.name) / "changeset.md"
            result = self.ingest(SOURCE, "--changeset-out", str(out))
            changeset = json.loads(Path(result["changeset"]).read_text(encoding="utf-8"))
            text = out.read_text(encoding="utf-8")
            self.assertIn("- **Mode:** applied", text)
            self.assertIn(f"`{changeset['before_fingerprint']}`", text)
            self.assertIn(f"`{changeset['after_fingerprint']}`", text)
            self.assertEqual(changeset["after_fingerprint"], fingerprint_of(self.repo))

    def test_contradictions_and_warnings_are_listed(self):
        model = base.valid_model()
        for el in model["strategy"]["elements"]:
            if el["id"] == "cap-kyc":
                el["owner"] = "Group Operations"
        with self.repository(model):
            out = Path(self.tmp.name) / "changeset.md"
            self.ingest({"elements": [{"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification", "attributes": {"owner": "Retail Risk"},
                                       "validation": "confirmed"}]}, "--dry-run", "--changeset-out", str(out))
            text = out.read_text(encoding="utf-8")
            self.assertIn("## Contradictions", text)
            self.assertIn("`cap-kyc` owner: model `Group Operations` vs source `Retail Risk`", text)
            self.assertIn("## Warnings", text)
            self.assertIn("confirmed_by", text)


class DecisionChangesetTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def test_ingest_decision_writes_changeset_json(self):
        before = fingerprint_of(self.repo)
        result = self.ingest(RECEIPT, name="receipt.yaml", command="ingest-decision")
        path = Path(result["snapshot"]) / "changeset.json"
        self.assertEqual(Path(result["changeset"]), path)
        changeset = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(changeset["prefix"], "pre-decision")
        self.assertEqual(changeset["before_fingerprint"], before)
        self.assertEqual(changeset["after_fingerprint"], fingerprint_of(self.repo))
        self.assertEqual(changeset["changed_files"], result["changed_files"])
        self.assertEqual(changeset["summary"], result["summary"])
        self.assertEqual(changeset["provenance"], [])


class RelationshipHintTest(Case):
    def test_disallowed_relationship_lists_allowed_types(self):
        model = base.valid_model()
        model.setdefault("business", {}).setdefault("elements", []).append({"id": "actor-clerk", "type": "Actor", "name": "Clerk", "source": "test"})
        app = model.setdefault("application", {})
        app.setdefault("elements", []).append({"id": "app-crm", "type": "Physical Application Component", "name": "CRM", "source": "test"})
        app.setdefault("relationships", []).append({"source": "app-crm", "type": "composition", "target": "actor-clerk"})
        with self.repository(model):
            pack, loaded, findings = aea_model.load(str(self.repo), None)
            aea_model.run_checks(loaded, pack, None, findings)
            hits = [f for f in findings if f["rule"] == "not-in-rule-pack"]
            self.assertEqual(len(hits), 1, hits)
            hit = hits[0]
            self.assertEqual(hit["severity"], "error")
            expected = pack.allowed_relationship_types("Application Component", "Business Actor", "application")
            self.assertTrue(expected)
            self.assertNotIn("composition", expected)
            self.assertEqual(hit["allowed_types"], expected)
            self.assertIn(f"Allowed from Application Component to Business Actor: {', '.join(expected)}.", hit["message"])
            self.assertIn("is not in the rule pack", hit["message"])  # the existing text is kept

    def test_hint_when_no_direct_relationship_is_allowed(self):
        class Pack:
            def __init__(self, allowed):
                self.allowed = allowed

            def allowed_relationship_types(self, s, t, layer):
                return self.allowed.get((s, t), [])

        hint_fn = aea_model.aea_checks._relationship_hint
        hint, allowed, reverse = hint_fn(Pack({("B", "A"): ["serving"]}), "A", "B", "x", "y")
        self.assertEqual((allowed, reverse), ([], ["serving"]))
        self.assertIn("No direct relationship from A to B", hint)
        self.assertIn("check the direction (B to A allows: serving)", hint)
        hint, _, _ = hint_fn(Pack({}), "A", "B", "x", "y")
        self.assertIn("check the direction or connect them through an intermediate element", hint)


if __name__ == "__main__":
    unittest.main()
