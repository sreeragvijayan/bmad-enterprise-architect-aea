# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.6.0 slice 4: brownfield reconciliation in `ingest` and the public ADR helpers.

`ingest` resolves an element `type` through the rule pack's `entity_aliases` (and lenient spellings of a TOGAF® entity
name), matches incoming elements by id, then by a unique same-type name or element `aliases`, and reports ambiguity
(`multiple_matches`, skipped; `cross_type` and `id_collision`, added) instead of silently merging or minting `-2` ids.
`check` validates element `aliases` (schema error) and warns `alias-conflict`; a model without `aliases` checks as before.
`aea_adr.as_ids` and `aea_adr.adr_sort_key` are public, the private names kept as aliases, and no sibling module calls
the private ADR helpers. Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import copy
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, element_on_disk  # noqa: E402

aea_model = base.aea_model
aea_ingest = aea_model.aea_ingest
aea_adr = aea_model.aea_adr
SCRIPTS = Path(aea_model.__file__).resolve().parent


def brownfield_model() -> dict:
    """The valid test model plus two capabilities known by other names in brownfield sources."""
    model = base.valid_model()
    model["strategy"]["elements"] += [
        {"id": "cap-billing-engine", "type": "Business Capability", "name": "Billing Engine", "aliases": ["Core Billing"], "source": "Inventory"},
        {"id": "cap-legacy-billing", "type": "Business Capability", "name": "Legacy Billing", "aliases": ["Old Billing"], "source": "Inventory"},
    ]
    return model


def with_aliases(pack, aliases: dict):
    """A copy of `pack` with these `entity_aliases` (the loaded pack is left as it is)."""
    pack = copy.copy(pack)
    pack.entity_aliases = dict(aliases)
    return pack


class ReconciliationCase(IntakeMixin, unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "architecture"
        self.repo.mkdir()
        self.write(brownfield_model())

    def load(self):
        return aea_model.load(str(self.repo), None)

    def plan(self, data, entity_aliases: dict | None = None) -> dict:
        pack, model, _ = self.load()
        if entity_aliases is not None:
            pack = with_aliases(pack, entity_aliases)
        return aea_model.plan_ingest(model, pack, data, "intake")

    def plan_problems(self, data, entity_aliases: dict | None = None) -> list[str]:
        with self.assertRaises(aea_model.IntakeError) as caught:
            self.plan(data, entity_aliases)
        return caught.exception.problems


class EntityAliasTypeTest(ReconciliationCase):
    def test_an_entity_alias_resolves_the_type_and_is_listed(self):
        plan = self.plan({"elements": [{"type": "Team", "name": "Fraud Office"}]}, {"Team": "Organization Unit"})
        self.assertEqual(plan["added"], [{"id": "ou-fraud-office", "type": "Organization Unit", "name": "Fraud Office", "layer": "business"}])
        self.assertEqual(plan["types_resolved"], [{"at": "elements[0]", "from": "Team", "to": "Organization Unit", "via": "entity_aliases"}])

    def test_case_and_separators_resolve_names_and_aliases(self):
        plan = self.plan({"elements": [{"type": "business_capability", "name": "Payments"}, {"type": "TEAM", "name": "Fraud Office"}]}, {"Team": "Organization Unit"})
        self.assertEqual([a["type"] for a in plan["added"]], ["Business Capability", "Organization Unit"])
        self.assertEqual([r["via"] for r in plan["types_resolved"]], ["normalized", "entity_aliases"])

    def test_an_entity_name_wins_over_an_alias_spelt_the_same(self):
        resolve = aea_ingest.type_resolver(with_aliases(self.load()[0], {"Process": "Function"}))
        self.assertEqual(resolve("Process"), ("Process", None, None))

    def test_a_canonical_type_is_not_listed_as_resolved(self):
        plan = self.plan({"elements": [{"type": "Business Capability", "name": "Payments"}]}, {"Team": "Organization Unit"})
        self.assertEqual(plan["types_resolved"], [])

    def test_a_lenient_spelling_of_two_entities_aliases_is_a_problem(self):
        problems = self.plan_problems({"elements": [{"type": "SQUAD", "name": "Fraud Office"}]}, {"Squad": "Organization Unit", "squad ": "Actor"})
        self.assertEqual(len(problems), 1)
        self.assertIn("could be Actor, Organization Unit", problems[0])

    def test_an_alias_of_an_unmapped_entity_names_what_to_model_it_as(self):
        pack = self.load()[0]
        unmapped = sorted(pack.unmapped)[0]
        problems = self.plan_problems({"elements": [{"type": "Thingy", "name": "x"}]}, {"Thingy": unmapped})
        self.assertIn("'Thingy'", problems[0])
        self.assertIn(f"model it as {pack.unmapped[unmapped]['model_as']}", problems[0])

    def test_an_unknown_type_keeps_its_message(self):
        problems = self.plan_problems({"elements": [{"type": "Widget", "name": "x"}]}, {"Team": "Organization Unit"})
        self.assertEqual(problems, ["elements[0]: 'Widget' is not a TOGAF® entity type in the rule pack (`aea_model.py rules --entities` lists them)"])


class ElementIdentityTest(ReconciliationCase):
    def test_matched_by_an_existing_alias_keeps_the_element_name(self):
        result = self.ingest({"elements": [{"type": "Business Capability", "name": "core billing"}]})
        self.assertEqual(result["duplicates"][0]["existing"], "cap-billing-engine")
        self.assertEqual(result["duplicates"][0]["matched_by"], "alias")
        self.assertEqual(result["unchanged"], ["cap-billing-engine"])
        self.assertEqual(element_on_disk(self.repo, "cap-billing-engine")["name"], "Billing Engine")

    def test_an_incoming_alias_matching_a_name_learns_the_source_name(self):
        result = self.ingest({"elements": [{"type": "Business Capability", "name": "Billing Platform", "aliases": ["Billing Engine"]}]})
        self.assertEqual(result["updated"], [{"id": "cap-billing-engine", "type": "Business Capability", "layer": "strategy",
                                              "changes": {"aliases": {"from": ["Core Billing"], "to": ["Core Billing", "Billing Platform"]}}}])
        on_disk = element_on_disk(self.repo, "cap-billing-engine")
        self.assertEqual((on_disk["name"], on_disk["aliases"]), ("Billing Engine", ["Core Billing", "Billing Platform"]))
        self.assertEqual(result["summary"]["elements_added"], 0)

    def test_a_name_match_is_reported_as_before(self):
        result = self.ingest({"elements": [{"type": "Business Capability", "name": "identity verification"}]}, "--dry-run")
        self.assertEqual(result["duplicates"], [{"id": "cap-identity-verification", "existing": "cap-kyc",
                                                 "reason": "a Business Capability named 'identity verification' is already in the model", "matched_by": "name"}])
        self.assertEqual(result["ambiguous"], [])

    def test_multiple_matches_are_skipped_with_what_refers_to_them(self):
        before = {p.name: p.read_bytes() for p in (self.repo / "model").glob("*.yaml")}
        result = self.ingest({"elements": [{"type": "Business Capability", "name": "Core Billing", "aliases": ["Legacy Billing"]}],
                              "relationships": [{"from": "Core Billing", "type": "composition", "to": "cap-kyc"}],
                              "open_questions": [{"about": "cap-core-billing", "question": "Which billing is core?"}]})
        self.assertTrue(result["ok"])
        self.assertEqual(result["ambiguous"], [{"at": "elements[0]", "type": "Business Capability", "name": "Core Billing", "kind": "multiple_matches", "action": "skipped",
                                                "candidates": [{"id": "cap-billing-engine", "matched_by": "alias"}, {"id": "cap-legacy-billing", "matched_by": "name"}],
                                                "reason": "matches 2 existing Business Capability elements by name or alias; give `id` to choose one"}])
        self.assertEqual((result["summary"]["ambiguous"], result["summary"]["ambiguous_skipped"]), (1, 1))
        self.assertEqual((result["added"], result["updated"], result["relationships_added"], result["open_questions_added"]), ([], [], [], []))
        self.assertIn("refers to an ambiguous element", result["relationships_skipped"][0]["reason"])
        self.assertIn("elements[0]", result["open_questions_skipped"][0]["reason"])
        self.assertEqual({p.name: p.read_bytes() for p in (self.repo / "model").glob("*.yaml")}, before)

    def test_an_unresolved_reference_that_is_not_ambiguous_is_still_refused(self):
        problems = self.refused({"elements": [{"type": "Business Capability", "name": "Core Billing", "aliases": ["Legacy Billing"]}],
                                 "relationships": [{"from": "nowhere", "type": "composition", "to": "cap-kyc"}]})
        self.assertTrue(any("'nowhere' is not an element id or unique name" in p for p in problems), problems)

    def test_an_explicit_id_settles_an_ambiguity(self):
        result = self.ingest({"elements": [{"id": "cap-billing-engine", "type": "Business Capability", "name": "Billing Engine", "aliases": ["Legacy Billing"]}]}, "--dry-run")
        self.assertEqual(result["ambiguous"], [])
        self.assertEqual(result["updated"][0]["id"], "cap-billing-engine")
        self.assertEqual(result["updated"][0]["changes"]["aliases"]["to"], ["Core Billing", "Legacy Billing"])

    def test_a_cross_type_name_is_added_and_flagged(self):
        result = self.ingest({"elements": [{"type": "Process", "name": "Billing Engine"}]}, "--dry-run")
        self.assertEqual(result["added"][0]["id"], "proc-billing-engine")
        self.assertEqual(result["ambiguous"], [{"at": "elements[0]", "id": "proc-billing-engine", "type": "Process", "name": "Billing Engine", "kind": "cross_type", "action": "added",
                                                "candidates": [{"id": "cap-billing-engine", "type": "Business Capability", "matched_by": "name"}],
                                                "reason": "no Process has this name or alias, but 1 element(s) of another type do; added as a new Process"}])
        self.assertEqual(result["summary"]["ambiguous_skipped"], 0)

    def test_a_derived_id_collision_is_suffixed_and_flagged(self):
        model = brownfield_model()
        model["business"]["elements"].append({"id": "cap-fraud", "type": "Process", "name": "Fraud handling", "source": "x"})
        self.write(model)
        result = self.ingest({"elements": [{"type": "Business Capability", "name": "Fraud"}]}, "--dry-run")
        self.assertEqual(result["added"][0]["id"], "cap-fraud-2")
        self.assertEqual([(a["kind"], a["action"], a["collides_with"]) for a in result["ambiguous"]],
                         [("id_collision", "added", {"id": "cap-fraud", "type": "Process"})])

    def test_new_elements_store_aliases_as_a_list(self):
        self.ingest({"elements": [{"type": "Business Capability", "name": "Payments", "aliases": "Payment Hub"}]})
        self.assertEqual(element_on_disk(self.repo, "cap-payments")["aliases"], ["Payment Hub"])
        code, check = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(code, 0, check)

    def test_csv_aliases_column_splits_on_semicolons(self):
        self.ingest("type,name,aliases\nBusiness Capability,Payments,Payment Hub; Pay Hub ;\n", name="inventory.csv")
        self.assertEqual(element_on_disk(self.repo, "cap-payments")["aliases"], ["Payment Hub", "Pay Hub"])

    def test_malformed_intake_aliases_are_refused(self):
        problems = self.refused({"elements": [{"type": "Business Capability", "name": "Payments", "aliases": ["ok", 3]}]})
        self.assertEqual(problems, ["elements[0]: `aliases` must be a list of non-empty text (or one alias as text)"])

    def test_the_plan_is_deterministic(self):
        data = {"elements": [{"type": "Business Capability", "name": "Old Billing", "aliases": ["Core Billing"]}, {"type": "Process", "name": "Legacy Billing"}]}
        first, second = self.plan(data), self.plan(data)
        self.assertEqual(first["ambiguous"], second["ambiguous"])
        self.assertEqual([a["kind"] for a in first["ambiguous"]], ["multiple_matches", "cross_type"])


class AliasCheckTest(ReconciliationCase):
    def findings(self) -> list[dict]:
        pack, model, findings = self.load()
        aea_model.run_checks(model, pack, None, findings)
        return findings

    def test_a_model_without_aliases_has_no_alias_findings(self):
        self.write(base.valid_model())
        findings = self.findings()
        self.assertEqual([f for f in findings if f["rule"] == aea_ingest.ALIAS_CONFLICT_RULE or "`aliases`" in f["message"]], [])

    def test_the_brownfield_model_checks_clean_of_alias_findings(self):
        self.assertEqual([f for f in self.findings() if f["rule"] == "alias-conflict" or "`aliases`" in f["message"]], [])

    def test_malformed_aliases_are_a_schema_error(self):
        model = brownfield_model()
        model["strategy"]["elements"][-1]["aliases"] = "Old Billing"
        model["strategy"]["elements"][-2]["aliases"] = ["Core Billing", ""]
        self.write(model)
        errors = [f for f in self.findings() if f["rule"] == "schema" and "`aliases`" in f["message"]]
        self.assertEqual(sorted(f["element"] for f in errors), ["cap-billing-engine", "cap-legacy-billing"])
        self.assertTrue(all(f["severity"] == "error" for f in errors))

    def test_a_shared_alias_or_an_alias_naming_another_element_warns(self):
        model = brownfield_model()
        model["strategy"]["elements"][-1]["aliases"] = ["core billing", "Identity Verification"]
        self.write(model)
        conflicts = [f for f in self.findings() if f["rule"] == "alias-conflict"]
        self.assertEqual(sorted(f["element"] for f in conflicts), ["cap-billing-engine", "cap-legacy-billing", "cap-legacy-billing"])
        self.assertTrue(all(f["severity"] == "warning" for f in conflicts))
        self.assertTrue(any("is the name of cap-kyc" in f["message"] for f in conflicts))

    def test_aliases_shared_across_types_do_not_warn(self):
        model = brownfield_model()
        model["business"]["elements"].append({"id": "proc-billing", "type": "Process", "name": "Billing Run", "aliases": ["Core Billing"], "source": "x"})
        self.write(model)
        self.assertEqual([f for f in self.findings() if f["rule"] == "alias-conflict"], [])

    def test_helpers(self):
        self.assertEqual(aea_ingest.alias_list(["A", " a ", "", 3, "B"]), ["A", "B"])
        self.assertEqual(aea_ingest.alias_list("One"), ["One"])
        self.assertEqual(aea_ingest.alias_problems({}), [])
        self.assertEqual(aea_ingest.alias_problems({"aliases": None}), [])
        self.assertEqual(aea_ingest.alias_problems({"aliases": "x"}), ["`aliases` must be a list of non-empty text"])
        self.assertEqual(aea_ingest.alias_problems({"aliases": "x"}, allow_text=True), [])
        self.assertEqual(aea_ingest.norm_type(" Business_Capability-x "), "business capability x")
        item = {"name": "Billing Engine", "aliases": ["Core Billing"]}
        self.assertIsNone(aea_ingest.merge_aliases(item, ["core billing", "BILLING ENGINE"]))
        self.assertEqual(aea_ingest.merge_aliases(item, ["Legacy"]), {"from": ["Core Billing"], "to": ["Core Billing", "Legacy"]})


class PublicAdrHelperTest(unittest.TestCase):
    SIBLINGS = ("aea_ci.py", "aea_decision.py", "aea_explorer.py", "aea_preflight.py", "aea_publish.py", "aea_receipts.py")

    def test_promoted_helpers_keep_their_private_aliases(self):
        self.assertIs(aea_adr._as_ids, aea_adr.as_ids)
        self.assertIs(aea_adr._adr_sort_key, aea_adr.adr_sort_key)
        self.assertEqual(aea_adr.as_ids("ADR1"), ["ADR1"])
        self.assertIsNone(aea_adr.as_ids(["ADR1", 2]))
        self.assertEqual(sorted(["ADR10", None, "x", "ADR2"], key=aea_adr.adr_sort_key), ["ADR2", "ADR10", "x", None])

    def test_the_deprecated_dispensation_wrapper_reads_the_one_contract(self):
        import datetime as dt
        day = dt.date(2026, 12, 18)
        element = {"type": "Assessment", "name": "DS1 waiver", "status": "pending", "expires": "2027-01-31"}
        status = aea_adr.dispensation_status(element, day)
        self.assertEqual(aea_adr._dispensation_state(element, day), (status["state"], status["expires"]))

    def test_no_sibling_calls_the_private_adr_helpers(self):
        private = re.compile(r"\b(?:adr|adr_module|aea_adr)\._(?:as_ids|adr_sort_key|dispensation_state)\b")
        for name in self.SIBLINGS + ("aea_gates.py", "aea_checks.py", "aea_model.py"):
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            self.assertIsNone(private.search(source), name)

    def test_touched_modules_keep_lf_line_endings(self):
        for name in self.SIBLINGS + ("aea_adr.py", "aea_ingest.py", "aea_checks.py", "aea_model.py", "model-schema.yaml"):
            self.assertNotIn(b"\r", (SCRIPTS / name).read_bytes(), name)
        self.assertNotIn(b"\r", Path(__file__).read_bytes())


if __name__ == "__main__":
    unittest.main()
