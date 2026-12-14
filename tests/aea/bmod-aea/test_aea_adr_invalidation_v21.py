# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.1.0 slice 3 (aea_adr.py, re-exported by aea_model.py): principle conflict detection with DSn
dispensation awareness (`adr-principle-conflict`), material change tracking (`detect_material_changes`), ADR review
flagging (`flag_adrs_for_review`, `adr-review-required`) and its wiring into `check` and `diff`, and the shared
`load_yaml` handling of an unquoted impossible date.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_adr_invalidation_v21.py"""

import copy
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
TODAY = dt.date(2026, 12, 14)
ELEMENTS = [
    {"id": "app-kyc", "type": "Application Component", "name": "KYC service", "attributes": {"trust_zone": "internal"}},
    {"id": "app-crm", "type": "Application Component", "name": "CRM"},
    {"id": "pr-cloud-first", "type": "Principle", "name": "Cloud first"},
    {"id": "con-eu-data", "type": "Constraint", "name": "EU data residency"},
    {"id": "con-ds3", "type": "Constraint", "name": "Legacy batch waiver", "source": "Implementation Governance, Dispensations, DS3",
     "attributes": {"granted_by": "ARB", "status": "active", "expires": "2027-06-30"}},
    {"id": "con-ds4", "type": "Constraint", "name": "Expired waiver", "source": "Implementation Governance, Dispensations, DS4",
     "expires": dt.date(2026, 1, 31), "granted_by": "ARB"},
    {"id": "con-ds5", "type": "Constraint", "name": "Revoked waiver", "source": "Implementation Governance, Dispensations, DS5",
     "attributes": {"granted_by": "ARB", "status": "revoked"}},
]
RELATIONSHIPS = [{"source": "app-crm", "type": "serving", "target": "app-kyc", "label": "calls"}]


def adr_module():
    return sys.modules["aea_adr"]


def model_of(adrs=None, elements=None, relationships=None):
    elements = ELEMENTS if elements is None else elements
    return SimpleNamespace(elements={e["id"]: {"_file": "model/application.yaml", **copy.deepcopy(e)} for e in elements},
                           relationships=copy.deepcopy(RELATIONSHIPS if relationships is None else relationships),
                           adrs=[dict(a) for a in (adrs or [])], full=None)


def adr(aid="ADR1", status="accepted", **fields):
    return {"id": aid, "title": f"Decision {aid}", "status": status, **fields}


def check(*adrs, elements=None):
    return aea_model.validate_adrs(model_of(list(adrs), elements), today=TODAY)


def rules(findings):
    return [(f["severity"], f["rule"]) for f in findings]


def edited(model, eid, **changes):
    """A copy of `model` with element `eid` changed; `attributes` given are merged into its own."""
    out = copy.deepcopy(model)
    el = out.elements[eid]
    attrs = changes.pop("attributes", None)
    el.update(changes)
    if attrs is not None:
        el["attributes"] = {**(el.get("attributes") or {}), **attrs}
    return out


class ReExportTest(unittest.TestCase):
    def test_facade_parity(self):
        self.assertIs(aea_model.detect_material_changes, adr_module().detect_material_changes)
        self.assertIs(aea_model.flag_adrs_for_review, adr_module().flag_adrs_for_review)

    def test_schema_documents_slice_3(self):
        text = base.SCRIPT.with_name("model-schema.yaml").read_text(encoding="utf-8")
        for word in ("conflicts_with", "adr-principle-conflict", "adr-review-required", "material_changes", "adrs_requiring_review"):
            self.assertIn(word, text)


class PrincipleConflictTest(unittest.TestCase):
    def test_active_adr_without_dispensation_is_an_error(self):
        found = check(adr(conflicts_with=["con-eu-data", "pr-cloud-first"]))
        self.assertEqual(rules(found), [("error", "adr-principle-conflict")])
        self.assertIn("`con-eu-data`, `pr-cloud-first`", found[0]["message"])
        self.assertIn("missing", found[0]["message"])
        self.assertEqual(found[0]["adr"], "ADR1")

    def test_single_id_is_read_as_a_list(self):
        self.assertEqual(rules(check(adr(conflicts_with="con-eu-data"))), [("error", "adr-principle-conflict")])
        self.assertEqual(check(adr(conflicts_with="con-eu-data", dispensation="DS3")), [])

    def test_valid_unexpired_dispensation_governs_the_conflict(self):
        for label in ("DS3", "ds-3", "con-ds3"):
            self.assertEqual(check(adr(conflicts_with=["con-eu-data"], dispensation=label)), [], label)

    def test_expired_dispensation_is_an_error(self):
        found = check(adr(conflicts_with=["con-eu-data"], dispensation="DS4"))
        self.assertEqual(rules(found), [("error", "adr-principle-conflict")])
        self.assertIn("expired", found[0]["message"])
        self.assertIn("2026-01-31", found[0]["message"])

    def test_expiry_is_strictly_before_today(self):
        elements = [dict(e, expires=TODAY) if e["id"] == "con-ds4" else e for e in ELEMENTS]
        self.assertEqual(check(adr(conflicts_with=["con-eu-data"], dispensation="DS4"), elements=elements), [])

    def test_expired_status_and_closed_dispensations(self):
        elements = [dict(e, attributes={"granted_by": "ARB", "status": "expired"}) if e["id"] == "con-ds3" else e for e in ELEMENTS]
        found = check(adr(conflicts_with=["con-eu-data"], dispensation="DS3"), elements=elements)
        self.assertEqual(rules(found), [("error", "adr-principle-conflict")])
        self.assertIn("expired", found[0]["message"])
        found = check(adr(conflicts_with=["con-eu-data"], dispensation="DS5"))
        self.assertEqual(rules(found), [("error", "adr-principle-conflict")])
        self.assertIn("closed", found[0]["message"])

    def test_unknown_dispensation_is_a_broken_ref_and_a_conflict(self):
        found = check(adr(conflicts_with=["con-eu-data"], dispensation="DS99"))
        self.assertEqual(sorted(rules(found)), [("error", "adr-broken-ref"), ("error", "adr-principle-conflict")])

    def test_every_active_status_is_checked(self):
        for status in ("proposed", "under_review", "accepted", "review_required", "reaffirmed"):
            self.assertIn(("error", "adr-principle-conflict"), rules(check(adr(status=status, conflicts_with=["con-eu-data"]))), status)

    def test_inactive_adrs_raise_no_conflict(self):
        for status, extra in (("rejected", {}), ("deprecated", {}), ("superseded", {"superseded_by": "ADR2"})):
            found = check(adr(status=status, conflicts_with=["con-eu-data"], **extra), adr("ADR2"))
            self.assertNotIn("adr-principle-conflict", [f["rule"] for f in found], status)

    def test_broken_refs_in_conflicts_with(self):
        found = check(adr(status="rejected", conflicts_with=["con-missing", "app-kyc"]))
        self.assertEqual(rules(found), [("error", "adr-broken-ref"), ("error", "adr-broken-ref")])
        messages = " ".join(f["message"] for f in found)
        self.assertIn("'con-missing', which is not an element", messages)
        self.assertIn("'app-kyc', a Application Component", messages)

    def test_malformed_conflicts_with_is_a_schema_error(self):
        self.assertIn(("error", "schema"), rules(check(adr(conflicts_with={"a": 1}))))

    def test_no_conflicts_with_no_finding(self):
        self.assertEqual(check(adr(conflicts_with=[])), [])
        self.assertEqual(check(adr()), [])


class MaterialChangeTest(unittest.TestCase):
    def setUp(self):
        self.base = model_of([adr(governs=["app-kyc"])])
        self.detect = aea_model.detect_material_changes

    def test_identical_models(self):
        self.assertEqual(self.detect(self.base, copy.deepcopy(self.base)), {})

    def test_cosmetic_edits_are_ignored(self):
        current = edited(self.base, "app-kyc", description="New text", notes="n", gap_note="why", source="vision 9",
                         evidence="ev-1", evidence_date="2026-12-01", name="  kyc   SERVICE ", attributes={"evidence_ref": "x"})
        current.relationships[0]["label"] = "invokes"  # a relationship label is cosmetic
        current.elements = dict(reversed(list(current.elements.items())))  # key order
        self.assertEqual(self.detect(self.base, current), {})

    def test_material_field_edits(self):
        current = edited(self.base, "app-kyc", gap="enhanced", lifecycle="retiring", attributes={"trust_zone": "dmz", "sunset": dt.date(2027, 6, 30)})
        self.assertEqual(self.detect(self.base, current), {"app-kyc": ["gap", "lifecycle", "sunset", "trust_zone"]})

    def test_type_and_real_rename(self):
        current = edited(self.base, "app-crm", type="Application Service", name="Customer hub")
        self.assertEqual(self.detect(self.base, current), {"app-crm": ["name", "type"]})

    def test_top_level_and_attribute_values_compare_equal(self):
        moved = edited(self.base, "app-kyc")
        moved.elements["app-kyc"]["attributes"] = {}
        moved.elements["app-kyc"]["trust_zone"] = "internal"
        self.assertEqual(self.detect(self.base, moved), {})
        self.assertEqual(self.detect(self.base, edited(self.base, "app-kyc", attributes={"zone": "internal", "trust_zone": None})), {})

    def test_relationship_added_removed_and_changed(self):
        added = copy.deepcopy(self.base)
        added.relationships.append({"source": "app-kyc", "type": "flow", "target": "pr-cloud-first"})
        self.assertEqual(self.detect(self.base, added), {"app-kyc": ["relationships"], "pr-cloud-first": ["relationships"]})
        removed = copy.deepcopy(self.base)
        removed.relationships = []
        self.assertEqual(self.detect(self.base, removed), {"app-crm": ["relationships"], "app-kyc": ["relationships"]})
        retyped = copy.deepcopy(self.base)
        retyped.relationships[0]["type"] = "flow"
        self.assertEqual(self.detect(self.base, retyped), {"app-crm": ["relationships"], "app-kyc": ["relationships"]})
        retargeted = copy.deepcopy(self.base)
        retargeted.relationships[0]["target"] = "pr-cloud-first"
        self.assertEqual(self.detect(self.base, retargeted), {"app-crm": ["relationships"], "app-kyc": ["relationships"], "pr-cloud-first": ["relationships"]})

    def test_element_removed_and_added(self):
        current = copy.deepcopy(self.base)
        del current.elements["app-kyc"]
        current.relationships = []
        self.assertEqual(self.detect(self.base, current), {"app-crm": ["relationships"], "app-kyc": ["removed"]})
        current = copy.deepcopy(self.base)
        current.elements["app-new"] = {"id": "app-new", "type": "Application Component", "name": "New"}
        self.assertEqual(self.detect(self.base, current), {})  # not governed by any ADR
        current.adrs.append(adr("ADR2", governs=["app-new"]))
        self.assertEqual(self.detect(self.base, current), {"app-new": ["added"]})

    def test_mapping_models_and_sorted_output(self):
        before = {"elements": [{"id": "b", "type": "Node", "gap": "new"}, {"id": "a", "type": "Node"}], "relationships": []}
        after = {"elements": [{"id": "b", "type": "Node", "gap": "unchanged"}, {"id": "a", "type": "Device"}], "relationships": []}
        result = self.detect(before, after)
        self.assertEqual(list(result), ["a", "b"])
        self.assertEqual(result, {"a": ["type"], "b": ["gap"]})

    def test_old_snapshot_compares_only_what_it_holds(self):
        snapshot = {"elements": {"app-kyc": {"name": "KYC service", "type": "Application Component", "layer": "application", "gap": None, "digest": "x"}},
                    "relationships": []}
        current = {"elements": [{"id": "app-kyc", "type": "Application Component", "name": "KYC service", "trust_zone": "dmz"}], "relationships": []}
        self.assertEqual(self.detect(snapshot, current), {})  # trust_zone is not in a pre-v2.1 snapshot
        snapshot["material"] = {"app-kyc": {"trust_zone": "internal"}}
        self.assertEqual(self.detect(snapshot, current), {"app-kyc": ["trust_zone"]})


class FlagForReviewTest(unittest.TestCase):
    def flag(self, adrs, change=None, today=TODAY):
        baseline = model_of(adrs)
        current = change(copy.deepcopy(baseline)) if change else copy.deepcopy(baseline)
        return aea_model.flag_adrs_for_review(current, baseline, today=today)

    def test_material_change_to_a_governed_element(self):
        for status in ("accepted", "reaffirmed"):
            found = self.flag([adr(status=status, governs=["app-kyc", "app-crm"])], lambda m: edited(m, "app-kyc", gap="enhanced", attributes={"trust_zone": "dmz"}))
            self.assertEqual(rules(found), [("warning", "adr-review-required")], status)
            f = found[0]
            self.assertEqual((f["adr_id"], f["changed_elements"], f["reasons"]), ("ADR1", ["app-kyc"], {"app-kyc": ["gap", "trust_zone"]}))
            self.assertIn("review_required", f["message"])
            self.assertIn("not invalidated automatically", f["message"])

    def test_cosmetic_edit_flags_nothing(self):
        self.assertEqual(self.flag([adr(governs=["app-kyc"])], lambda m: edited(m, "app-kyc", description="d", notes="n", gap_note="g", source="s")), [])

    def test_change_to_an_ungoverned_element_flags_nothing(self):
        self.assertEqual(self.flag([adr(governs=["pr-cloud-first"])], lambda m: edited(m, "app-kyc", gap="new")), [])

    def test_only_decided_adrs_are_flagged(self):
        for status, extra in (("proposed", {}), ("under_review", {}), ("review_required", {}), ("rejected", {}), ("deprecated", {}),
                              ("superseded", {"superseded_by": "ADR2"})):
            found = self.flag([adr(status=status, governs=["app-kyc"], review_date="2020-01-01", **extra)], lambda m: edited(m, "app-kyc", gap="new"))
            self.assertEqual(found, [], status)

    def test_overdue_review_date(self):
        found = aea_model.flag_adrs_for_review(model_of([adr(review_date="2026-12-13")]), today=TODAY)
        self.assertEqual(rules(found), [("warning", "adr-review-required")])
        self.assertIn("2026-12-13", found[0]["message"])
        self.assertEqual(aea_model.flag_adrs_for_review(model_of([adr(review_date=TODAY)]), today=TODAY), [])
        self.assertEqual(aea_model.flag_adrs_for_review(model_of([adr(review_date="2027-01-01")]), today="2026-12-14"), [])

    def test_both_triggers_sorted(self):
        found = self.flag([adr("ADR10", governs=["app-kyc"]), adr("ADR2", governs=["app-kyc"], review_date="2026-01-01")],
                          lambda m: edited(m, "app-kyc", lifecycle="retiring"))
        self.assertEqual([(f["adr"], f["trigger"]) for f in found], [("ADR2", "material-change"), ("ADR2", "review-date"), ("ADR10", "material-change")])

    def test_check_reports_overdue_review_date(self):
        self.assertEqual(rules(check(adr(review_date="2026-01-01"))), [("warning", "adr-review-required")])
        self.assertEqual(check(adr(status="proposed", review_date="2026-01-01")), [])


class CliWiringTest(unittest.TestCase):
    write = base.AeaModelTest.write
    run_cli = base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self, model):
        self.write(model)
        snap = Path(self.tmp.name) / "snap.json"
        code, _ = self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        self.assertEqual(code, 0)
        return snap

    def diff(self, snap):
        code, result = self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap))
        self.assertEqual(code, 0)
        return result

    def test_diff_without_adrs_or_material_change_keeps_its_keys(self):
        snap = self.snapshot(base.valid_model())
        model = base.valid_model()
        model["business"]["elements"][0]["description"] = "cosmetic"
        self.write(model)
        result = self.diff(snap)
        self.assertNotIn("material_changes", result)
        self.assertNotIn("adrs_requiring_review", result)

    def test_diff_flags_an_adr_governing_a_materially_changed_element(self):
        model = base.valid_model()
        model["business"]["adrs"] = [adr("ADR1", governs=["ou-retail"], options_considered=[{"name": "x", "status": "selected", "rationale": "y"}]),
                                     adr("ADR2", "proposed", governs=["ou-retail"])]
        model["business"]["elements"][0]["attributes"] = {"trust_zone": "internal"}
        snap = self.snapshot(model)
        model["business"]["elements"][0]["attributes"] = {"trust_zone": "dmz"}
        self.write(model)
        result = self.diff(snap)
        self.assertEqual(result["material_changes"], {"ou-retail": ["trust_zone"]})
        self.assertEqual([(f["adr"], f["severity"], f["rule"], f["changed_elements"]) for f in result["adrs_requiring_review"]],
                         [("ADR1", "warning", "adr-review-required", ["ou-retail"])])
        for fmt, heading in (("text", "ADRs requiring review:"), ("md", "## ADRs requiring review")):
            out = Path(self.tmp.name) / f"diff.{fmt}"
            code, _ = self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap), "--format", fmt, "--out", str(out))
            self.assertEqual(code, 0)
            self.assertIn(heading, out.read_text(encoding="utf-8"))

    def test_diff_cosmetic_edit_to_governed_element_flags_nothing(self):
        model = base.valid_model()
        model["business"]["adrs"] = [adr("ADR1", governs=["ou-retail"])]
        snap = self.snapshot(model)
        model["business"]["elements"][0].update(description="d", notes="n", source="vision 99", name="retail  banking")
        self.write(model)
        result = self.diff(snap)
        self.assertEqual(result["material_changes"], {})
        self.assertEqual(result["adrs_requiring_review"], [])

    def test_check_reports_overdue_review_date(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [adr("ADR1", governs=["cap-onboarding"], review_date="2020-01-01")]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, result["findings"])  # a warning does not fail check
        self.assertEqual([(f.get("adr"), f["severity"]) for f in result["findings"] if f["rule"] == "adr-review-required"], [("ADR1", "warning")])

    def test_check_reports_principle_conflict(self):
        model = base.valid_model()
        model["motivation"]["elements"].append({"id": "pr-reuse", "type": "Principle", "name": "Reuse before buy", "source": "vision 5"})
        model["strategy"]["adrs"] = [adr("ADR1", "proposed", conflicts_with=["pr-reuse"])]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn(("ADR1", "error"), [(f.get("adr"), f["severity"]) for f in result["findings"] if f["rule"] == "adr-principle-conflict"])


class LoadYamlTest(unittest.TestCase):
    def test_unquoted_impossible_date_is_a_clean_input_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.yaml"
            path.write_text("adrs:\n  - {id: ADR1, title: T, status: accepted, review_date: 2027-02-30}\n", encoding="utf-8")
            with self.assertRaises(aea_model.InputError) as caught:
                aea_model.load_yaml(path)
            self.assertIn("invalid YAML", str(caught.exception))
            self.assertIn("bad.yaml", str(caught.exception))

    def test_check_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            holder = SimpleNamespace(repo=repo)
            base.AeaModelTest.write(holder, base.valid_model())
            layer = repo / "model" / "strategy.yaml"
            layer.write_text(layer.read_text(encoding="utf-8") + "adrs:\n  - {id: ADR1, title: T, status: accepted, review_date: 2027-02-30}\n", encoding="utf-8")
            code, _ = base.AeaModelTest.run_cli(holder, "check", "--repository", str(repo))
            self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
