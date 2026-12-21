# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v3.1.4 slice 2, flow-level security control attestation (Gap 4) across `ingest-decision`, `preflight` and `handoff`.

1. `ingest-decision` accepts a `flow_controls:` section: each entry names one relationship (`source`, `target`, optional
   `type`) and merges `encryption`, `tokenized`, `security_reviewed` (and a `note`) into its `attributes`, reported in
   `flow_controls` and the `### Flow controls updated` subsection of `--changeset-out`; an unknown or ambiguous
   relationship, or an entry attesting no control, is refused and nothing is written.
2. `preflight` PF-22 reads those controls on every crossing behind the sensitive path (a proposal's `add_relationships`
   included): unmitigated stays an error, encrypted or tokenized without a review is a warning, and encrypted or tokenized
   and reviewed is info, so the verdict passes.
3. `aea_portfolio.trust_zone_crossings` counts `tokenized: true` as a data-protection control, and the `handoff --target sa`
   Phase G checklist's trust-zone `PG-` row shows the controls attested after `ingest-decision`.
Run: .venv/Scripts/python.exe -m unittest tests/aea/bmod-aea/test_aea_flow_controls_v314.py"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_decision import decision_model  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, model_bytes, on_disk, principled_model  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
aea_preflight = aea_model.aea_preflight
aea_portfolio = aea_model.aea_portfolio
TODAY = "2026-12-16"
FLOW = {"source": "app-kyc", "target": "app-portal"}


def receipt(*entries, **extra) -> dict:
    return {"from": "sa", "by": "Winston", "date": "2026-12-18", "flow_controls": list(entries), **extra}


def verdict_flow(repo: Path) -> dict:
    return next(r for d in on_disk(repo).values() for r in d.get("relationships") or []
                if r.get("source") == "app-kyc" and r.get("target") == "app-portal" and r.get("type") == "flow")


def section(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end != -1 else len(text)]


# ---------------------------------------------------------------- ingest-decision flow_controls


class FlowControlsReceiptTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def decide(self, data, *extra, code=0):
        return self.ingest(data, *extra, name="receipt.yaml", command="ingest-decision", code=code)

    def test_dry_run_reports_the_update_in_json_and_changeset_markdown_and_writes_nothing(self):
        before = model_bytes(self.repo)
        out = Path(self.tmp.name) / "review" / "controls.md"
        result = self.decide(receipt({**FLOW, "type": "flow", "encryption": "TLS 1.3", "security_reviewed": "SR-42", "note": "mTLS via mesh"}),
                             "--dry-run", "--changeset-out", str(out))
        self.assertEqual(model_bytes(self.repo), before)
        self.assertEqual(result["summary"]["flow_controls"], 1)
        [update] = result["flow_controls"]
        self.assertEqual(update["relationship"], "app-kyc -[flow:verdict]-> app-portal")
        self.assertEqual(update["layer"], "application")
        self.assertEqual(update["changes"]["encryption"], {"from": None, "to": "TLS 1.3"})
        self.assertEqual(update["changes"]["security_reviewed"], {"from": None, "to": "SR-42"})
        self.assertEqual(update["controls"], ["encrypted", "security reviewed"])
        text = out.read_text(encoding="utf-8")
        self.assertNotIn("\r", out.read_bytes().decode("utf-8"))
        changes = section(text, "## Receipt changes")
        self.assertIn("### Flow controls updated", changes)
        self.assertIn("- `app-kyc -[flow:verdict]-> app-portal`: `controls_note` unset -> mTLS via mesh, `encryption` unset -> TLS 1.3, "
                      "`security_reviewed` unset -> SR-42 (attested: encrypted, security reviewed)", changes)
        self.assertLess(text.index("## Receipt changes"), text.index("## YAML diff"))

    def test_apply_merges_controls_without_clobbering_other_attributes(self):
        result = self.decide(receipt({**FLOW, "tokenized": True, "security_reviewed": True}))
        self.assertIn("snapshot", result)
        attrs = verdict_flow(self.repo)["attributes"]
        self.assertEqual(attrs["latency_ms"], 200)  # kept
        self.assertIs(attrs["tokenized"], True)
        self.assertIs(attrs["security_reviewed"], True)
        self.assertEqual((attrs["controls_attested_by"], attrs["controls_attested_on"]), ("Winston", "2026-12-18"))
        again = self.decide(receipt({**FLOW, "tokenized": True, "security_reviewed": True}), "--dry-run")
        self.assertEqual((again["summary"]["flow_controls"], again["unchanged"]), (0, ["app-kyc -[flow:verdict]-> app-portal"]))

    def test_an_existing_key_is_written_in_place_so_readers_see_the_new_value(self):
        model = principled_model()
        rel = next(r for r in model["application"]["relationships"] if r.get("label") == "verdict")
        rel["attributes"]["encrypted"] = False
        self.write(model)
        result = self.decide(receipt({**FLOW, "encryption": True}))
        self.assertEqual(result["flow_controls"][0]["changes"], {"encrypted": {"from": False, "to": True}})
        attrs = verdict_flow(self.repo)["attributes"]
        self.assertIs(attrs["encrypted"], True)
        self.assertNotIn("encryption", attrs)

    def test_receipt_without_flow_controls_keeps_its_summary_shape(self):
        result = self.decide({"from": "sa", "work_packages": [{"id": "wp-kyc", "status": "in_progress"}]}, "--dry-run")
        self.assertNotIn("flow_controls", result["summary"])
        self.assertNotIn("flow_controls", result)

    def test_unknown_relationship_is_refused(self):
        before = model_bytes(self.repo)
        problems = self.refused(receipt({"source": "app-portal", "target": "app-kyc", "encryption": True}), name="r.yaml", command="ingest-decision")
        self.assertTrue(any("flow_controls[0]: no relationship from 'app-portal' to 'app-kyc' is in the model" in p for p in problems), problems)
        problems = self.refused(receipt({**FLOW, "type": "serving", "encryption": True}), name="r.yaml", command="ingest-decision")
        self.assertTrue(any("of type 'serving'" in p for p in problems), problems)
        problems = self.refused(receipt({"source": "app-nope", "target": "app-kyc", "encryption": True}), name="r.yaml", command="ingest-decision")
        self.assertTrue(any("`source` names 'app-nope', which is not an element in the model" in p for p in problems), problems)
        self.assertEqual(model_bytes(self.repo), before)

    def test_ambiguous_relationship_is_refused_until_type_is_given(self):
        model = principled_model()
        model["application"]["relationships"].append({"source": "app-kyc", "type": "association", "target": "app-portal", "label": "audits"})
        self.write(model)
        problems = self.refused(receipt({**FLOW, "encryption": True}), name="r.yaml", command="ingest-decision")
        self.assertTrue(any("2 relationships run from 'app-kyc' to 'app-portal', so the entry is ambiguous; give `type`" in p for p in problems), problems)
        result = self.decide(receipt({**FLOW, "type": "flow", "encryption": True}), "--dry-run")
        self.assertEqual(result["flow_controls"][0]["relationship"], "app-kyc -[flow:verdict]-> app-portal")

    def test_bad_entries_are_refused(self):
        for entry, expected in (({**FLOW}, "attest at least one control"),
                                ({**FLOW, "tokenized": "yes"}, "`tokenized` must be true or false"),
                                ({**FLOW, "encryption": True, "cipher": "AES"}, "key 'cipher' is not allowed here"),
                                ({"target": "app-portal", "encryption": True}, "`source` is required")):
            problems = self.refused(receipt(entry), name="r.yaml", command="ingest-decision")
            self.assertTrue(any(expected in p for p in problems), (entry, problems))


# ---------------------------------------------------------------- preflight PF-22


def controlled(**attrs) -> dict:
    """decision_model with `attrs` on the app-a (internal) -[serving]-> app-b (dmz) crossing behind the path to data-c (PII)."""
    model = decision_model("DS1", {"expires": "2027-12-31"})
    model["relationships"][0]["attributes"] = attrs
    return model


def pf22(result) -> list[tuple]:
    return [(f["element"], f["severity"]) for f in result["findings"] if f["rule"] == "PF-22"]


class Pf22ControlsTest(unittest.TestCase):
    def run_preflight(self, model, targets="app-a", proposal=None):
        return aea_preflight.preflight(model, targets, proposal, today=TODAY)

    def test_unmitigated_crossing_stays_an_error(self):
        for attrs in ({}, {"security_reviewed": True}, {"encryption": False, "security_reviewed": True}, {"tokenized": False}):
            result = self.run_preflight(controlled(**attrs))
            self.assertEqual(pf22(result), [("data-c", "error")], attrs)
            self.assertEqual(result["verdict"], "fail")
            self.assertNotIn("controls", next(f for f in result["findings"] if f["rule"] == "PF-22"))

    def test_encrypted_or_tokenized_without_review_is_a_warning(self):
        for attrs, controls in (({"encryption": "TLS 1.3"}, ["encrypted"]), ({"tokenized": True}, ["tokenized"]),
                                ({"tls": True, "security_review": "pending"}, ["encrypted"])):
            result = self.run_preflight(controlled(**attrs))
            self.assertEqual(pf22(result), [("data-c", "warning")], attrs)
            finding = next(f for f in result["findings"] if f["rule"] == "PF-22")
            self.assertEqual(finding["controls"], controls)
            self.assertIn("security review is pending", finding["message"])
            self.assertEqual(result["sections"]["boundaries"], "warn")

    def test_encrypted_or_tokenized_and_reviewed_is_info_and_passes(self):
        for attrs in ({"encryption": True, "security_reviewed": "SR-42"}, {"tokenized": True, "security_reviewed": True}):
            result = self.run_preflight(controlled(**attrs))
            self.assertEqual(pf22(result), [("data-c", "info")], attrs)
            finding = next(f for f in result["findings"] if f["rule"] == "PF-22")
            self.assertIn("every crossing attests", finding["message"])
            self.assertEqual(result["counts"]["error"], 0, result["findings"])
            self.assertEqual(result["verdict"], "pass")

    def test_error_and_warning_name_the_clearing_attributes(self):  # v3.1.5 self-documenting hint
        hint = "(attest `encryption`/`tokenized` and `security_reviewed` via `ingest-decision` `flow_controls` or relationship `attributes`)"
        for attrs, severity in (({}, "error"), ({"tokenized": True}, "warning"),
                                ({"encryption": True, "security_reviewed": True}, "info")):
            finding = next(f for f in self.run_preflight(controlled(**attrs))["findings"] if f["rule"] == "PF-22")
            self.assertEqual(finding["severity"], severity, attrs)
            if severity == "info":
                self.assertNotIn("attest `", finding["message"])
            else:
                self.assertTrue(finding["message"].endswith(hint), finding["message"])

    def test_proposal_add_relationships_attributes_are_read(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        del model["relationships"][0]
        added = {"source": "app-a", "type": "serving", "target": "app-b"}
        bare = self.run_preflight(model, (), {"targets": ["app-a"], "add_relationships": [added]})
        self.assertEqual(pf22(bare), [("data-c", "error")])
        attested = dict(added, attributes={"tokenized": True, "security_reviewed": True})
        result = self.run_preflight(model, (), {"targets": ["app-a"], "add_relationships": [attested]})
        self.assertEqual(pf22(result), [("data-c", "info")])
        self.assertEqual(result["verdict"], "pass")
        pending = dict(added, attributes={"encryption": "mTLS"})
        self.assertEqual(pf22(self.run_preflight(model, (), {"targets": ["app-a"], "add_relationships": [pending]})), [("data-c", "warning")])

    def test_every_relationship_on_the_crossing_must_attest(self):
        model = controlled(encryption=True, security_reviewed=True)
        model["relationships"].append({"source": "app-a", "type": "serving", "target": "app-b", "label": "batch"})
        self.assertEqual(pf22(self.run_preflight(model)), [("data-c", "error")])

    def test_controls_parity_with_portfolio_crossings(self):
        rel = {"source": "a", "type": "flow", "target": "b", "attributes": {"tokenized": True, "review_status": "approved"}}
        self.assertEqual(aea_portfolio._relationship_controls(rel),
                         {"encryption": "unknown", "tokenized": "yes", "review": "yes", "protected": "yes", "controls": ["tokenized", "security reviewed"]})


# ---------------------------------------------------------------- portfolio and handoff PG- rows


class AttestedControlsHandoffTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def boundary_row(self) -> str:
        self.handoff("--target", "sa", "--work-package", "wp-kyc", "--markdown-only")
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if "| Trust-zone boundary |" in line]
        self.assertEqual(len(rows), 1, rows)
        self.assertRegex(rows[0], r"\| PG-\d\d \|")
        return rows[0]

    def crossing(self) -> dict:
        pack, model, _ = aea_model.load(str(self.repo), None)
        return next(c for c in aea_model.trust_zone_crossings(model, pack)["crossings"] if c["source"] == "app-kyc")

    def test_pg_row_reflects_controls_attested_through_ingest_decision(self):
        before = self.boundary_row()
        self.assertIn("encryption not stated", before)
        self.assertNotIn("attested:", before)
        self.assertEqual(self.crossing()["controls"], [])
        self.ingest(receipt({**FLOW, "tokenized": True, "security_reviewed": "SR-42"}), name="receipt.yaml", command="ingest-decision")
        crossing = self.crossing()
        self.assertEqual((crossing["risk"], crossing["tokenized"], crossing["encryption"], crossing["review"]), ("low", "yes", "unknown", "yes"))
        self.assertNotIn("encryption not stated", crossing["flags"])
        self.assertIn("tokenized", crossing["flags"])
        after = self.boundary_row()
        self.assertIn("risk low", after)
        self.assertIn("attested: tokenized, security reviewed", after)
        self.assertNotIn("encryption not stated", after)

    def test_encryption_attested_without_review_is_medium(self):
        self.ingest(receipt({**FLOW, "encryption": "TLS 1.3"}), name="receipt.yaml", command="ingest-decision")
        crossing = self.crossing()
        self.assertEqual((crossing["risk"], crossing["controls"]), ("medium", ["encrypted"]))
        self.assertIn("attested: encrypted", self.boundary_row())


class PreflightCliAfterReceiptTest(IntakeMixin, PublishTestCase):
    """End to end: a repository whose session record (PII), written only by the dmz portal, is reached over the restricted -> dmz verdict flow fails
    `preflight` until `ingest-decision` attests the flow's controls."""

    def setUp(self):
        PublishTestCase.setUp(self)
        model = principled_model()
        model["application"]["elements"].append({"id": "data-session", "type": "Data Entity", "name": "Session record", "attributes": {"pii": True}})
        model["application"]["relationships"].append({"source": "app-portal", "type": "access", "target": "data-session", "access": "write"})
        self.write(model)

    def preflight(self) -> tuple[int, dict]:
        return self.run_cli("preflight", "--repository", str(self.repo), "--target", "app-kyc", "--format", "json")

    def test_preflight_passes_once_controls_are_attested_and_reviewed(self):
        code, result = self.preflight()
        self.assertEqual(pf22(result), [("data-session", "error")])
        self.assertEqual(code, 1)
        self.ingest(receipt({**FLOW, "encryption": True}), name="r1.yaml", command="ingest-decision")
        code, result = self.preflight()
        self.assertEqual(pf22(result), [("data-session", "warning")])
        self.ingest(receipt({**FLOW, "security_reviewed": "SR-42"}), name="r2.yaml", command="ingest-decision")
        code, result = self.preflight()
        self.assertEqual(pf22(result), [("data-session", "info")])
        self.assertEqual((code, result["verdict"]), (0, "pass"), [f for f in result["findings"] if f["severity"] == "error"])


class SourceHygieneTest(unittest.TestCase):
    def test_files_are_lf_and_size_guarded(self):
        scripts = Path(aea_model.__file__).resolve().parent
        for name in ("aea_receipts.py", "aea_preflight.py", "aea_portfolio.py", "aea_handoffs.py"):
            raw = (scripts / name).read_bytes()
            self.assertNotIn(b"\r\n", raw, name)
        self.assertLessEqual((scripts / "aea_receipts.py").read_bytes().count(b"\n"), 720)
        self.assertNotIn(b"\r\n", Path(__file__).read_bytes())

    def test_return_receipt_template_offers_flow_controls(self):
        # test_aea_handoff_receipt parses the template and checks every DECISION_SECTIONS key is in it
        self.assertIn("flow_controls", aea_model.DECISION_SECTIONS)
        import yaml
        template = yaml.safe_load(aea_model.aea_handoffs.return_receipt_template("sa", "wp-kyc"))
        self.assertEqual(sorted(template["flow_controls"][0]), ["encryption", "security_reviewed", "source", "target", "tokenized", "type"])


if __name__ == "__main__":
    unittest.main()
