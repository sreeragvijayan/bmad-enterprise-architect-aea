# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.1.0 slice 2: first-class ADRn records (aea_adr.py, re-exported by aea_model.py): the optional `adrs:`
list in any layer file, the lifecycle state machine, options and trade-off records, reference and supersession
integrity, the deterministic `check` findings and their wiring into `aea_model.py check`.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_adr_v21.py"""

import copy
import datetime as dt
import importlib.util
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
ADR_SCRIPT = base.SCRIPT.with_name("aea_adr.py")
BMOD_TOML = base.SCRIPT.parent.parent / "bmod.toml"
TODAY = dt.date(2026, 12, 14)
RE_EXPORTS = ("ADR_STATUSES", "ADR_TRANSITIONS", "OPTION_STATUSES", "validate_adr_transition", "validate_adrs", "transition_adr",
              "DISPENSATION_STATES", "DISPENSATION_COVER_STATES", "dispensation_status", "dispensation_covers",  # v2.6.0
              "legacy_adr_label", "legacy_adrs", "adr_representation_findings")
ELEMENTS = [
    {"id": "app-kyc", "type": "Application Component", "name": "KYC service"},
    {"id": "pr-cloud-first", "type": "Principle", "name": "Cloud first"},
    {"id": "con-eu-data", "type": "Constraint", "name": "EU data residency"},
    {"id": "con-waiver-legacy", "type": "Constraint", "name": "Legacy batch waiver", "source": "Implementation Governance, Dispensations, DS3"},
]


def adr_module():
    return sys.modules["aea_adr"]


def model_of(adrs=None, elements=None):
    """A minimal in-memory model: what validate_adrs reads."""
    elements = ELEMENTS if elements is None else elements
    return SimpleNamespace(elements={e["id"]: {"_file": "model/business.yaml", **e} for e in elements},
                           relationships=[], adrs=[dict(a) if isinstance(a, dict) else a for a in (adrs or [])], full=None)


def adr(aid="ADR1", status="accepted", **fields):
    return {"id": aid, "title": f"Decision {aid}", "status": status, **fields}


def check(*adrs, elements=None):
    return aea_model.validate_adrs(model_of(list(adrs), elements), today=TODAY)


def rules(findings, severity=None):
    return [(f["severity"], f["rule"]) for f in findings if severity is None or f["severity"] == severity]


def selected(name="Event streaming"):
    return {"name": name, "status": "selected", "rationale": "Near real time", "trade_offs": ["Needs skills", "Eventual consistency"]}


def rejected(name="Nightly batch"):
    return {"name": name, "status": "rejected", "rationale": "Keeps the one-day delay", "trade_offs": "Cheap"}


class ModuleTest(unittest.TestCase):
    def test_module_loads_on_its_own_and_never_imports_aea_model(self):
        spec = importlib.util.spec_from_file_location("aea_adr_standalone", ADR_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIsNone(module.core)  # nothing bound until aea_model calls bind()
        self.assertNotRegex(ADR_SCRIPT.read_text(encoding="utf-8"), r"(?m)^\s*(?:import|from)\s+aea_model\b")
        self.assertEqual(rules(module.validate_adrs(model_of([adr(status="nope")]), today=TODAY)), [("error", "schema")])  # pure, works unbound
        self.assertEqual(rules(module.validate_adrs(model_of([adr(dispensation="DS3")]), today=TODAY)), [])  # DS label read unbound too

    def test_constants(self):
        m = adr_module()
        self.assertEqual(m.ADR_STATUSES, ("proposed", "under_review", "accepted", "review_required", "reaffirmed", "superseded", "deprecated", "rejected"))
        self.assertEqual(m.ADR_TRANSITIONS, {
            "proposed": ("under_review", "rejected"),
            "under_review": ("accepted", "rejected", "proposed"),
            "accepted": ("review_required", "superseded", "deprecated"),
            "review_required": ("reaffirmed", "superseded", "deprecated"),
            "reaffirmed": ("review_required", "superseded", "deprecated"),
            "superseded": (),
            "deprecated": (),
            "rejected": ("proposed",),
        })
        self.assertEqual(set(m.ADR_TRANSITIONS), set(m.ADR_STATUSES))
        self.assertEqual(m.OPTION_STATUSES, ("selected", "rejected"))

    def test_aea_model_re_exports_the_public_names(self):
        m = adr_module()
        self.assertEqual(Path(m.__file__), ADR_SCRIPT)
        for name in RE_EXPORTS:
            self.assertIs(getattr(aea_model, name), getattr(m, name), name)
        self.assertIs(aea_model.validate_adrs, m.validate_adrs)
        self.assertIs(aea_model.validate_adr_transition, m.validate_adr_transition)
        self.assertEqual(m.core.finding, aea_model.finding)  # bound to the live aea_model namespace

    def test_bmod_toml_ships_the_module_at_the_module_version(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_adr.py", bmod["scripts"])
        self.assertEqual(bmod["version"], base.MODULE_VERSION)

    def test_schema_documents_the_adrs(self):
        text = base.SCRIPT.with_name("model-schema.yaml").read_text(encoding="utf-8")
        for key in ("adrs:", "options_considered", "superseded_by", "review_date", "trade_offs", "history", "adr-broken-ref",
                    "adr-superseded-link", "adr-options") + adr_module().ADR_STATUSES:
            self.assertIn(key, text)


class BackwardCompatibilityTest(unittest.TestCase):
    def test_no_adrs_no_findings(self):
        self.assertEqual(aea_model.validate_adrs(SimpleNamespace(elements={}, relationships=[]), today=TODAY), [])  # no attribute at all
        self.assertEqual(aea_model.validate_adrs(model_of([]), today=TODAY), [])
        self.assertEqual(aea_model.validate_adrs(SimpleNamespace(elements={}, adrs=None, full=None)), [])
        self.assertEqual(aea_model.validate_adrs({"elements": []}), [])

    def test_a_mapping_model_is_read_too(self):
        data = {"elements": ELEMENTS, "adrs": [adr(governs=["app-kyc"], principles=["pr-cloud-first"])]}
        self.assertEqual(aea_model.validate_adrs(data, today="2026-12-14"), [])
        data["adrs"][0]["governs"] = ["app-missing"]
        self.assertEqual(rules(aea_model.validate_adrs(data)), [("error", "adr-broken-ref")])

    def test_a_scoped_copy_reads_the_whole_model(self):
        whole = model_of([adr(governs=["app-kyc"])])
        scoped = SimpleNamespace(elements={}, relationships=[], adrs=[], full=whole)
        self.assertEqual(aea_model.validate_adrs(scoped, today=TODAY), [])
        whole.adrs[0]["governs"] = ["app-missing"]
        self.assertEqual(rules(aea_model.validate_adrs(scoped, today=TODAY)), [("error", "adr-broken-ref")])

    def test_invalid_today_is_refused(self):
        with self.assertRaises(ValueError):
            aea_model.validate_adrs(model_of([adr()]), today="yesterday")


class SchemaTest(unittest.TestCase):
    def test_a_full_valid_record(self):
        record = adr(decision="Publish KYC outcomes on the bus", context="Batch delays onboarding", date="2026-11-02",
                     review_date=dt.date(2027, 11, 2), governs=["app-kyc"], principles=["pr-cloud-first", "con-eu-data"],
                     dispensation="DS3", options_considered=[selected(), rejected()],
                     history=[{"from": "proposed", "to": "under_review", "date": "2026-10-20", "by": "Chief Architect"},
                              {"from": "under_review", "to": "accepted", "date": dt.date(2026, 11, 2), "note": "Unanimous"}])
        self.assertEqual(check(record), [])

    def test_invalid_id_formats(self):
        for bad in ("ADR0", "adr-1", "ADR-1", "ADR01", "adr1", "DS1", "", 7, None):
            found = check(adr(aid=bad))
            self.assertEqual(rules(found), [("error", "schema")], bad)
            self.assertIn("ADR<n>", found[0]["message"])
        missing = {"title": "No id", "status": "accepted"}
        self.assertEqual(rules(check(missing)), [("error", "schema")])
        for good in ("ADR1", "ADR10", "ADR123"):
            self.assertEqual(check(adr(aid=good)), [], good)

    def test_duplicate_ids(self):
        found = check(adr("ADR1", _file="model/business.yaml"), adr("ADR1", _file="model/technology.yaml"))
        self.assertEqual(rules(found), [("error", "schema")])
        self.assertIn("duplicate ADR id", found[0]["message"])
        self.assertIn("model/business.yaml", found[0]["message"])
        self.assertEqual((found[0]["adr"], found[0]["file"]), ("ADR1", "model/technology.yaml"))

    def test_missing_or_empty_title(self):
        for title in (None, "", "   ", 3):
            record = adr()
            record["title"] = title
            found = check(record)
            self.assertEqual(rules(found), [("error", "schema")], title)
            self.assertIn("`title` is required", found[0]["message"])

    def test_invalid_status(self):
        for status in ("Accepted", "approved", "", None):
            found = check(adr(status=status))
            self.assertEqual(rules(found), [("error", "schema")], status)
            self.assertIn("`status`", found[0]["message"])

    def test_dates(self):
        for good in ("2026-11-02", dt.date(2026, 11, 2), " 2026-11-02 "):
            # a valid date raises no schema finding; a review_date before TODAY is overdue (v2.1 slice 3)
            self.assertEqual(rules(check(adr(date=good, review_date=good))), [("warning", "adr-review-required")], good)
        for bad in ("2026-02-30", "02/11/2026", "2026-13-01", "soon", dt.datetime(2026, 11, 2, 9, 0), 20261102):
            found = check(adr(date=bad))
            self.assertEqual(rules(found), [("error", "schema")], bad)
            self.assertIn("`date`", found[0]["message"])
            self.assertEqual(rules(check(adr(review_date=bad))), [("error", "schema")], bad)

    def test_unquoted_yaml_dates_are_read(self):
        data = yaml.safe_load("adrs:\n  - {id: ADR1, title: T, status: accepted, date: 2026-11-02, review_date: '2027-02-30'}\n")
        self.assertIsInstance(data["adrs"][0]["date"], dt.date)  # unquoted: YAML parses it to a date, which is accepted
        self.assertEqual(check(dict(data["adrs"][0], review_date=None)), [])
        self.assertIsInstance(data["adrs"][0]["review_date"], str)  # quoted: an impossible date stays text and is refused
        found = check(*data["adrs"])
        self.assertEqual(rules(found), [("error", "schema")])
        self.assertIn("`review_date`", found[0]["message"])

    def test_other_field_shapes(self):
        cases = {"decision": 3, "context": ["x"], "governs": "app-kyc ok", "principles": {"a": 1}, "dispensation": "",
                 "superseded_by": "adr2", "options_considered": "pick one", "history": "none"}
        for key, value in cases.items():
            found = check(adr(**{key: value}))
            if key == "governs":  # one id given as text is read as a one-item list: here, an unknown element
                self.assertEqual(rules(found), [("error", "adr-broken-ref")], key)
                continue
            self.assertIn(("error", "schema"), rules(found), key)
            self.assertTrue(any(f"`{key}`" in f["message"] for f in found), (key, found))

    def test_a_non_mapping_record(self):
        found = check("ADR1", adr("ADR2"))
        self.assertEqual(rules(found), [("error", "schema")])
        self.assertIn("adrs[0] must be a mapping", found[0]["message"])


class LifecycleTest(unittest.TestCase):
    def test_every_listed_transition_is_valid(self):
        for current, targets in aea_model.ADR_TRANSITIONS.items():
            for target in targets:
                self.assertEqual(aea_model.validate_adr_transition(current, target), (True, None), (current, target))

    def test_every_unlisted_transition_is_refused_with_a_reason(self):
        for current in aea_model.ADR_STATUSES:
            for target in aea_model.ADR_STATUSES:
                if target in aea_model.ADR_TRANSITIONS[current]:
                    continue
                ok, reason = aea_model.validate_adr_transition(current, target)
                self.assertFalse(ok, (current, target))
                self.assertIsInstance(reason, str)

    def test_specific_moves(self):
        v = aea_model.validate_adr_transition
        self.assertEqual(v("proposed", "under_review"), (True, None))
        self.assertEqual(v("under_review", "proposed"), (True, None))  # sent back for rework
        self.assertEqual(v("rejected", "proposed"), (True, None))  # re-proposed
        self.assertEqual(v("review_required", "reaffirmed"), (True, None))
        self.assertEqual(v("reaffirmed", "review_required"), (True, None))
        self.assertFalse(v("proposed", "accepted")[0])  # must pass review first
        self.assertFalse(v("accepted", "accepted")[0])  # staying put is not a transition
        self.assertFalse(v("accepted", "reaffirmed")[0])
        self.assertFalse(v("rejected", "accepted")[0])

    def test_terminal_states(self):
        for terminal in ("superseded", "deprecated"):
            self.assertEqual(aea_model.ADR_TRANSITIONS[terminal], ())
            for target in aea_model.ADR_STATUSES:
                ok, reason = aea_model.validate_adr_transition(terminal, target)
                self.assertFalse(ok)
                self.assertIn("terminal", reason)

    def test_unknown_statuses(self):
        ok, reason = aea_model.validate_adr_transition("draft", "accepted")
        self.assertFalse(ok)
        self.assertIn("current status 'draft'", reason)
        ok, reason = aea_model.validate_adr_transition("accepted", "approved")
        self.assertFalse(ok)
        self.assertIn("target status 'approved'", reason)

    def test_transition_adr_appends_history_and_keeps_the_original(self):
        original = adr(status="proposed", history=[{"to": "proposed", "date": "2026-10-01", "by": "Jo", "note": "Raised"}])
        snapshot = copy.deepcopy(original)
        moved = aea_model.transition_adr(original, "under_review", date=dt.date(2026, 10, 20), by="Chief Architect")
        self.assertEqual(original, snapshot)  # never changed in place
        self.assertEqual(moved["status"], "under_review")
        self.assertEqual(moved["history"][0], snapshot["history"][0])  # earlier history intact
        self.assertEqual(moved["history"][1], {"from": "proposed", "to": "under_review", "date": "2026-10-20", "by": "Chief Architect"})
        self.assertEqual(check(moved), [])
        with self.assertRaises(ValueError):
            aea_model.transition_adr(moved, "deprecated")
        with self.assertRaises(ValueError):
            aea_model.transition_adr(moved, "accepted", date="2026-02-30")
        with self.assertRaises(ValueError):
            aea_model.transition_adr(adr(status="superseded"), "accepted")

    def test_history_entries_are_checked(self):
        self.assertEqual(check(adr(history=[{"to": "proposed"}, {"from": "proposed", "to": "under_review"}])), [])
        found = check(adr(history=[{"from": "proposed", "to": "accepted", "date": "2026-11-02"}]))
        self.assertEqual(rules(found), [("error", "adr-lifecycle")])
        self.assertIn("`proposed` -> `accepted`", found[0]["message"])
        found = check(adr(history=[{"from": "accepted", "to": "approved"}, "x", {"to": "accepted", "date": "2026-02-30", "by": 3}]))
        self.assertEqual(rules(found), [("error", "schema")] * 4)


class ReferenceTest(unittest.TestCase):
    def test_valid_references(self):
        self.assertEqual(check(adr(governs=["app-kyc", "pr-cloud-first"], principles=["pr-cloud-first", "con-eu-data"])), [])

    def test_missing_governs_id(self):
        found = check(adr(governs=["app-kyc", "app-missing"]))
        self.assertEqual(rules(found), [("error", "adr-broken-ref")])
        self.assertIn("`governs` names 'app-missing'", found[0]["message"])

    def test_missing_principles_id(self):
        found = check(adr(principles=["pr-missing"]))
        self.assertEqual(rules(found), [("error", "adr-broken-ref")])
        self.assertIn("`principles` names 'pr-missing'", found[0]["message"])

    def test_principles_naming_another_element_type(self):
        found = check(adr(principles=["app-kyc"]))
        self.assertEqual(rules(found), [("error", "adr-broken-ref")])
        self.assertIn("a Application Component, not a Principle or Constraint", found[0]["message"])

    def test_dispensation_references(self):
        for ok in ("DS3", "ds-3", "DS03", "con-waiver-legacy"):
            self.assertEqual(check(adr(dispensation=ok)), [], ok)
        found = check(adr(dispensation="DS9"))
        self.assertEqual(rules(found), [("error", "adr-broken-ref")])
        self.assertIn("`dispensation` names 'DS9'", found[0]["message"])


class SupersessionTest(unittest.TestCase):
    def test_superseded_without_superseded_by(self):
        found = check(adr("ADR1", "superseded"))
        self.assertEqual(rules(found), [("error", "adr-superseded-link")])
        self.assertIn("needs `superseded_by`", found[0]["message"])

    def test_self_supersession(self):
        found = check(adr("ADR1", "superseded", superseded_by="ADR1"))
        self.assertEqual(rules(found), [("error", "adr-superseded-link")])
        self.assertIn("by itself", found[0]["message"])

    def test_superseded_by_a_missing_adr(self):
        found = check(adr("ADR1", "superseded", superseded_by="ADR9"))
        self.assertEqual(rules(found), [("error", "adr-superseded-link")])
        self.assertIn("not an ADR in the model", found[0]["message"])

    def test_superseded_by_an_adr_not_in_force(self):
        for status in ("proposed", "rejected", "deprecated", "superseded", "review_required"):
            extra = {"superseded_by": "ADR3"} if status == "superseded" else {}
            found = [f for f in check(adr("ADR1", "superseded", superseded_by="ADR2"), adr("ADR2", status, **extra), adr("ADR3"))
                     if f["adr"] == "ADR1"]
            self.assertEqual(rules(found), [("error", "adr-superseded-link")], status)
            self.assertIn(f"`{status}`", found[0]["message"])

    def test_superseded_by_an_adr_in_force(self):
        for status in ("accepted", "reaffirmed", "under_review"):
            self.assertEqual(check(adr("ADR1", "superseded", superseded_by="ADR2"), adr("ADR2", status)), [], status)

    def test_superseded_by_on_an_adr_not_superseded_is_a_warning(self):
        found = check(adr("ADR1", "accepted", superseded_by="ADR2"), adr("ADR2"))
        self.assertEqual(rules(found), [("warning", "adr-superseded-link")])
        self.assertEqual(found[0]["adr"], "ADR1")


class OptionsTest(unittest.TestCase):
    def test_selected_and_rejected_with_rationale(self):
        self.assertEqual(check(adr(options_considered=[selected(), rejected()])), [])
        self.assertEqual(check(adr(options_considered=[selected("A"), selected("B")])), [])  # more than one may be selected

    def test_missing_rationale(self):
        for rationale in (None, "", "  "):
            option = rejected()
            option["rationale"] = rationale
            found = check(adr(options_considered=[selected(), option]))
            self.assertEqual(rules(found), [("error", "schema")], rationale)
            self.assertIn("options_considered[1]: `rationale` is required", found[0]["message"])

    def test_missing_name_and_bad_trade_offs(self):
        found = check(adr(options_considered=[selected(), {"status": "rejected", "rationale": "x", "trade_offs": [1]}]))
        self.assertEqual(rules(found), [("error", "schema")] * 2)
        self.assertEqual(sorted(f["message"].split(": ", 1)[1].split(":")[0] for f in found), ["options_considered[1]"] * 2)

    def test_invalid_option_status(self):
        found = check(adr(options_considered=[selected(), {**rejected(), "status": "maybe"}]))
        self.assertEqual(rules(found), [("error", "schema")])
        self.assertIn("`status` is 'maybe'", found[0]["message"])

    def test_decided_adr_must_select_an_option(self):
        for status in ("accepted", "reaffirmed"):
            found = check(adr(status=status, options_considered=[rejected("A"), rejected("B")]))
            self.assertEqual(rules(found), [("error", "adr-options")], status)
            self.assertIn("selects no option", found[0]["message"])

    def test_undecided_adrs_and_empty_lists_need_no_selection(self):
        for status in ("proposed", "under_review", "rejected", "deprecated", "review_required"):
            self.assertEqual(check(adr(status=status, options_considered=[rejected()])), [], status)
        self.assertEqual(check(adr(options_considered=[])), [])


class OrderingTest(unittest.TestCase):
    def test_findings_are_sorted_by_adr_number_rule_and_message(self):
        found = check(adr("ADR10", governs=["x-b", "x-a"]), adr("ADR2", "superseded"), adr("adr-x"), adr("ADR2"))
        self.assertEqual([(f.get("adr"), f["rule"]) for f in found], [
            ("ADR2", "adr-superseded-link"), ("ADR2", "schema"),
            ("ADR10", "adr-broken-ref"), ("ADR10", "adr-broken-ref"),
            ("adr-x", "schema"),
        ])
        self.assertLess(found[2]["message"], found[3]["message"])

    def test_output_is_stable_across_input_order(self):
        records = [adr("ADR3", "superseded"), adr("ADR1", governs=["x"]), adr("ADR2", options_considered=[rejected()])]
        self.assertEqual(check(*records), check(*reversed(records)))


class CheckWiringTest(unittest.TestCase):
    write = base.AeaModelTest.write
    run_cli = base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "a"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def adr_findings(self, result):
        return sorted((f.get("adr"), f["severity"], f["rule"], f.get("file")) for f in result["findings"] if f["rule"].startswith("adr") or f.get("adr"))

    def test_check_without_adrs_is_unchanged(self):
        self.write(base.valid_model())
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(self.adr_findings(result), [])

    def test_valid_adrs_in_layer_files_pass(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [adr("ADR1", governs=["cap-onboarding"], date=dt.date(2026, 11, 2), options_considered=[selected(), rejected()])]
        model["business"]["adrs"] = [adr("ADR2", "superseded", superseded_by="ADR1", governs=["ou-retail"])]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(self.adr_findings(result), [])
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertEqual(sorted(a["id"] for a in loaded.adrs), ["ADR1", "ADR2"])
        self.assertEqual({a["id"]: a["_file"] for a in loaded.adrs}, {"ADR1": "model/strategy.yaml", "ADR2": "model/business.yaml"})

    def test_check_reports_adr_findings(self):
        model = base.valid_model()
        # Layer files load in name order (business before strategy), so the strategy ADR1 is the duplicate.
        model["business"]["adrs"] = [adr("ADR1", governs=["cap-missing"]), adr("ADR2", superseded_by="ADR1")]
        model["strategy"]["adrs"] = [adr("ADR1"), adr("ADR3", "superseded", superseded_by="ADR1")]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        self.assertEqual(self.adr_findings(result), [
            ("ADR1", "error", "adr-broken-ref", "model/business.yaml"),
            ("ADR1", "error", "schema", "model/strategy.yaml"),
            ("ADR2", "warning", "adr-superseded-link", "model/business.yaml"),
        ])

    def test_malformed_adrs_section(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = {"ADR1": "x"}
        model["business"]["adrs"] = ["ADR1"]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 1)
        messages = sorted((f["file"], f["message"]) for f in result["findings"] if f["rule"] == "schema")
        self.assertEqual(messages, [("model/business.yaml", "adrs[0] must be a mapping"), ("model/strategy.yaml", "`adrs` must be a list")])

    def test_markdown_report_names_the_adr(self):
        model = base.valid_model()
        model["strategy"]["adrs"] = [adr("ADR7", governs=["cap-missing"])]
        self.write(model)
        code, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertIn("ADR7", aea_model.report_markdown(result))


if __name__ == "__main__":
    unittest.main()
