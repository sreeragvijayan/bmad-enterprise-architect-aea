# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.6.0 slice 3, decision and governance record integrity: the one dispensation-state contract
(`aea_adr.dispensation_status`) and that a requested, unratified waiver is never cover in `check`, `decision-pack`,
`preflight`, `explore`, `ci` and the Phase G and H gate; the `adr-duplicate` and `adr-id-conflict` check for an ADR<n>
held both as a first-class `adrs:` record and as a legacy `con-adr-*` Constraint; and `ingest-decision` writing
architecture decisions as first-class `adrs:` records while updating legacy ones in place.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import copy
import datetime as dt
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_decision import decision_model  # noqa: E402
from test_aea_explorer import data_of  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, element_on_disk, on_disk, principled_model  # noqa: E402
from test_aea_publish import GovernancePackTest, PublishTestCase, governed_model, needs_docx, publisher  # noqa: E402

aea_model = base.aea_model
aea_adr = aea_model.aea_adr
aea_gates = aea_model.aea_gates
TODAY = "2026-12-16"
DAY = dt.date(2026, 12, 16)
LEGACY = "Implementation Governance, Architecture decisions"


def ds(**attributes) -> dict:
    return {"id": "con-ds1", "type": "Constraint", "name": "Batch waiver", "source": "Implementation Governance, Dispensations, DS1",
            **({"attributes": attributes} if attributes else {})}


def state(element, horizon=None):
    return aea_model.dispensation_status(element, DAY, horizon)


def requested_model() -> dict:
    """decision_model with ADR1 departing from pr-p on dispensation DS1, which is granted but still `requested`."""
    return decision_model("DS1", {"status": "requested", "expires": "2027-12-31"})


# ---------------------------------------------------------------- the one dispensation-state contract


class DispensationStatusTest(unittest.TestCase):
    def test_state_table(self):
        cases = [
            (ds(granted_by="ARB", status="active", expires="2027-06-30"), None, ("active", dt.date(2027, 6, 30), True)),
            (ds(granted_by="ARB", status="active"), 30, ("active", None, True)),  # no expiry: open-ended, never expiring
            (ds(granted_by="ARB", expires="2027-01-10"), 30, ("expiring", dt.date(2027, 1, 10), True)),
            (ds(granted_by="ARB", expires="2027-01-10"), 7, ("active", dt.date(2027, 1, 10), True)),
            (ds(granted_by="ARB", expires=TODAY), None, ("active", DAY, True)),  # expiry is strictly before today
            (ds(granted_by="ARB", expires="2026-01-31"), None, ("expired", dt.date(2026, 1, 31), True)),
            (ds(granted_by="ARB", status="expired"), None, ("expired", None, True)),
            (ds(granted_by="ARB", status="requested", expires="2027-06-30"), None, ("requested", dt.date(2027, 6, 30), False)),
            (ds(requested_by="Sofia", status="requested", expires="2026-01-31"), None, ("expired", dt.date(2026, 1, 31), False)),
            (ds(granted_by="ARB", state="pending"), None, ("requested", None, False)),
            (ds(granted_by="ARB", status="revoked"), None, ("closed", None, True)),
            (ds(status="active", expires="2027-06-30"), None, ("active", dt.date(2027, 6, 30), False)),  # no approver: cover, warning only
            (ds(), None, ("active", None, False)),  # a bare legacy record
            (ds(granted_by="ARB", expires=dt.datetime(2026, 1, 31, 9, 0)), None, ("expired", dt.date(2026, 1, 31), True)),
        ]
        for element, horizon, expected in cases:
            got = state(element, horizon)
            self.assertEqual((got["state"], got["expires"], got["ratified"]), expected, element)

    def test_top_level_fields_are_read_and_attributes_win(self):
        element = {**ds(status="requested"), "status": "active", "granted_by": "ARB"}
        self.assertEqual(state(element)["state"], "requested")
        self.assertEqual(state({**ds(), "status": "revoked"})["state"], "closed")

    def test_cover_and_the_legacy_wrapper(self):
        self.assertTrue(aea_model.dispensation_covers(ds(granted_by="ARB", status="active"), DAY))
        for fields in ({"status": "requested"}, {"status": "revoked"}, {"expires": "2026-01-01"}):
            self.assertFalse(aea_model.dispensation_covers(ds(granted_by="ARB", **fields), DAY), fields)
        self.assertEqual(aea_adr._dispensation_state(ds(granted_by="ARB", status="pending"), DAY), ("requested", None))
        self.assertEqual(aea_model.DISPENSATION_COVER_STATES, ("active", "expiring"))
        self.assertEqual(aea_model.DISPENSATION_STATES, ("active", "expiring", "requested", "expired", "closed", "missing"))

    def test_gates_and_adr_share_one_vocabulary(self):
        self.assertEqual(aea_gates.DISPENSATION_UNRATIFIED, aea_adr.DISPENSATION_UNRATIFIED)
        self.assertEqual(aea_gates.DISPENSATION_APPROVER_KEYS, aea_adr.DISPENSATION_APPROVER_KEYS)
        self.assertEqual(aea_gates.DISPENSATION_CLOSED, aea_adr.DISPENSATION_CLOSED_WORDS)
        self.assertEqual(tuple(aea_adr.DISPENSATION_EXPIRY_KEYS), tuple(aea_gates.RECORD_EXPIRY_KEYS))
        self.assertIs(aea_gates.core.dispensation_covers, aea_adr.dispensation_covers)

    def test_in_force_is_the_contract(self):
        self.assertTrue(aea_model.dispensation_in_force(ds(granted_by="ARB", status="approved", expires="2027-06-30"), DAY))
        self.assertFalse(aea_model.dispensation_in_force(ds(requested_by="Sofia", status="requested", expires="2027-06-30"), DAY))


class RequestedNeverCoversTest(unittest.TestCase):
    def test_check_reports_the_departure(self):
        found = [f for f in aea_model.validate_adrs(requested_model(), today=TODAY) if f["rule"] == "adr-principle-conflict"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["severity"], "error")
        self.assertIn("requested (not ratified)", found[0]["message"])

    def test_decision_pack_and_preflight_see_no_cover(self):
        pack = aea_model.aea_decision.synthesize_decision(requested_model(), "app-a", today=TODAY)
        adr = pack["governance"]["adrs"][0]
        self.assertEqual((adr["dispensation"]["state"], adr["departs_without_cover"]), ("requested", True))
        signals = [s["rule"] for s in pack["risk"]["signals"]]
        self.assertIn("DEC-1", signals)
        self.assertNotIn("DEC-2", signals)
        result = aea_model.aea_preflight.preflight(requested_model(), "app-a", None, today=TODAY)
        rules = {f["rule"] for f in result["findings"]}
        self.assertIn("PF-1", rules)
        self.assertNotIn("PF-2", rules)
        self.assertIn("is requested", next(f["message"] for f in result["findings"] if f["rule"] == "PF-1"))

    def test_explore_and_ci_show_requested(self):
        data = data_of(requested_model())
        self.assertEqual([(d["id"], d["state"], d["cited_by"]) for d in data["dispensations"]], [("ds-1", "requested", ["ADR1"])])
        self.assertEqual(data["adrs"][0]["dispensation"]["state"], "requested")
        elements = aea_adr.elements_of(requested_model())
        self.assertEqual(aea_model.aea_ci._dispensation_state(elements, "DS1", DAY), "requested")
        live = dict(elements, **{"ds-2": {"id": "ds-2", "type": "Assessment", "source": "DS1", "granted_by": "ARB"}})
        self.assertEqual(aea_model.aea_ci._dispensation_state(live, "DS1", DAY), "active")  # the most favourable wins

    def test_gates_still_warn_unratified(self):
        model = SimpleNamespace(elements={"con-ds1": {**ds(granted_by="ARB", status="requested"), "_file": "model/motivation.yaml"}})
        findings = []
        aea_model.check_dispensations(model, findings, DAY)
        self.assertEqual([f["rule"] for f in findings], ["dispensation-unratified"])

    def test_a_live_dispensation_without_an_approver_still_covers(self):
        model = decision_model("DS1", {"expires": "2027-12-31"})
        del model["elements"][4]["granted_by"]
        self.assertNotIn("adr-principle-conflict", [f["rule"] for f in aea_model.validate_adrs(model, today=TODAY)])
        findings = []
        elements = {e["id"]: {**e, "_file": "model/business.yaml"} for e in model["elements"]}
        aea_model.check_dispensations(SimpleNamespace(elements=elements), findings, DAY)
        self.assertEqual([f["rule"] for f in findings], ["dispensation-unratified"])


# ---------------------------------------------------------------- one ADR<n>, one record


def legacy(eid, label, name, status="accepted") -> dict:
    return {"id": eid, "type": "Constraint", "name": name, "source": f"{LEGACY}, {label}", "attributes": {"status": status},
            "_file": "model/motivation.yaml"}


def adr_model(adrs=(), elements=()) -> SimpleNamespace:
    return SimpleNamespace(elements={e["id"]: e for e in elements}, relationships=[], full=None,
                           adrs=[{"_file": "model/motivation.yaml", **a} for a in adrs])


def first_class(aid="ADR1", title="Keep the batch feed", status="accepted") -> dict:
    return {"id": aid, "title": title, "status": status}


class AdrRepresentationTest(unittest.TestCase):
    def found(self, adrs=(), elements=()):
        return [(f["severity"], f["rule"]) for f in aea_model.adr_representation_findings(adr_model(adrs, elements))]

    def test_legacy_label(self):
        self.assertEqual(aea_model.legacy_adr_label(legacy("con-adr-x", "ADR-03", "X")), "ADR3")
        self.assertIsNone(aea_model.legacy_adr_label({"id": "con-ds1", "source": "Implementation Governance, Dispensations, DS1"}))
        self.assertIsNone(aea_model.legacy_adr_label({"id": "con-sbb", "source": "Implementation Governance, Building block selections, SBB1"}))

    def test_one_form_alone_is_never_flagged(self):
        self.assertEqual(self.found(elements=[legacy("con-adr-a", "ADR1", "Keep the batch feed")]), [])
        self.assertEqual(self.found(adrs=[first_class()]), [])
        self.assertEqual(aea_model.validate_adrs(adr_model(elements=[legacy("con-adr-a", "ADR1", "A"), legacy("con-adr-b", "ADR1", "B")]), today=TODAY), [])
        self.assertEqual(self.found(adrs=[first_class("ADR2")], elements=[legacy("con-adr-a", "ADR1", "Keep the batch feed")]), [])

    def test_a_mirror_is_a_warning(self):
        mirror = legacy("con-adr-keep", "ADR1", "Keep  the BATCH feed")
        self.assertEqual(self.found([first_class()], [mirror]), [("warning", "adr-duplicate")])
        findings = aea_model.validate_adrs(adr_model([first_class()], [mirror]), today=TODAY)
        self.assertEqual([(f["rule"], f.get("adr"), f.get("element")) for f in findings], [("adr-duplicate", "ADR1", "con-adr-keep")])

    def test_disagreement_is_an_error(self):
        self.assertEqual(self.found([first_class()], [legacy("con-adr-x", "ADR1", "Something else")]), [("error", "adr-id-conflict")])
        self.assertEqual(self.found([first_class()], [legacy("con-adr-keep", "ADR1", "Keep the batch feed", "proposed")]), [("error", "adr-id-conflict")])
        self.assertIn("status `proposed` vs `accepted`",
                      aea_model.adr_representation_findings(adr_model([first_class()], [legacy("c", "ADR1", "Keep the batch feed", "proposed")]))[0]["message"])

    def test_two_legacy_records_sharing_a_number(self):
        elements = [legacy("con-adr-a", "ADR2", "A"), legacy("con-adr-b", "ADR-2", "B")]
        self.assertEqual(self.found(elements=elements), [("error", "adr-id-conflict")])
        self.assertIn("2 legacy decision records share", aea_model.adr_representation_findings(adr_model(elements=elements))[0]["message"])

    def test_findings_are_deterministic(self):
        elements = [legacy("con-adr-b", "ADR10", "B"), legacy("con-adr-a", "ADR2", "Other")]
        adrs = [first_class("ADR10", "B"), first_class("ADR2", "A")]
        once = aea_model.adr_representation_findings(adr_model(adrs, elements))
        self.assertEqual(once, aea_model.adr_representation_findings(adr_model(list(reversed(adrs)), list(reversed(elements)))))
        self.assertEqual([f["adr"] for f in once], ["ADR2", "ADR10"])


# ---------------------------------------------------------------- ingest-decision writes first-class ADRs


def with_legacy_adr(title="Legacy batch decision", status="accepted", label="ADR1") -> dict:
    model = principled_model()
    model["motivation"]["elements"].append({"id": "con-adr-legacy", "type": "Constraint", "name": title,
                                            "source": f"{LEGACY}, {label}", "attributes": {"kind": "adr", "status": status}})
    return model


class IngestFirstClassAdrTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(principled_model())

    def decide(self, data, *extra, code=0):
        return self.ingest(data, *extra, name="receipt.yaml", code=code, command="ingest-decision")

    def refuse(self, data):
        return "\n".join(self.refused(data, name="receipt.yaml", command="ingest-decision"))

    def adrs(self) -> list[dict]:
        return on_disk(self.repo)["motivation"].get("adrs") or []

    def test_reingest_is_unchanged(self):
        receipt = {"from": "sa", "date": "2026-12-12", "decisions": [{"title": "Event-driven KYC verdicts", "applies_to": ["app-kyc"]}]}
        self.assertEqual([r["id"] for r in self.decide(receipt)["records_added"]], ["ADR1"])
        again = self.decide(receipt)
        self.assertEqual((again["records_added"], again["unchanged"]), ([], ["ADR1"]))
        self.assertEqual(len(self.adrs()), 1)

    def test_numbering_continues_after_legacy_records(self):
        self.write(with_legacy_adr())
        result = self.decide({"from": "arb", "decisions": [{"title": "Event-driven KYC verdicts", "applies_to": ["app-kyc"]}]})
        self.assertEqual([r["id"] for r in result["records_added"]], ["ADR2"])
        self.assertTrue(result["check"]["ok"])
        self.assertEqual([a["id"] for a in self.adrs()], ["ADR2"])

    def test_a_legacy_record_is_updated_in_place(self):
        self.write(with_legacy_adr("Event-driven KYC verdicts", "proposed"))
        result = self.decide({"from": "arb", "decisions": [{"title": "Event-driven KYC verdicts", "status": "accepted"}]})
        self.assertEqual(result["records_added"], [])
        self.assertEqual(result["records_updated"][0]["id"], "con-adr-legacy")
        self.assertEqual(element_on_disk(self.repo, "con-adr-legacy")["attributes"]["status"], "accepted")
        self.assertEqual(self.adrs(), [])

    def test_a_legacy_record_is_matched_by_its_number(self):
        self.write(with_legacy_adr("Old wording", "proposed", "ADR-1"))
        result = self.decide({"from": "arb", "decisions": [{"ref": "ADR1", "title": "New wording", "status": "accepted"}]})
        self.assertEqual([u["id"] for u in result["records_updated"]], ["con-adr-legacy"])
        self.assertEqual(self.adrs(), [])

    def test_status_moves_follow_the_adr_lifecycle(self):
        self.decide({"from": "sa", "decisions": [{"title": "Event-driven KYC verdicts", "status": "proposed", "applies_to": ["app-kyc"]}]})
        text = self.refuse({"from": "arb", "decisions": [{"title": "Event-driven KYC verdicts", "status": "accepted"}]})
        self.assertIn("ADR1 is `proposed`; `proposed` may move only to `under_review`, `rejected`, not `accepted`", text)
        self.decide({"from": "arb", "date": "2026-12-13", "decisions": [{"title": "Event-driven KYC verdicts", "status": "under_review"}]})
        result = self.decide({"from": "arb", "date": "2026-12-14", "decisions": [{"title": "Event-driven KYC verdicts", "status": "accepted"}]})
        self.assertEqual(result["records_updated"][0]["changes"]["status"], {"from": "under_review", "to": "accepted"})
        self.assertEqual([(h.get("from"), h["to"]) for h in self.adrs()[0]["history"]],
                         [(None, "proposed"), ("proposed", "under_review"), ("under_review", "accepted")])
        self.assertTrue(result["check"]["ok"])

    def test_superseding_needs_superseded_by(self):
        self.decide({"from": "arb", "decisions": [{"title": "Batch KYC", "applies_to": ["app-kyc"]}, {"title": "Event-driven KYC", "applies_to": ["app-kyc"]}]})
        self.assertIn("needs `superseded_by`", self.refuse({"from": "arb", "decisions": [{"ref": "ADR1", "title": "Batch KYC", "status": "superseded"}]}))
        self.assertIn("`superseded_by` is 'X9'", self.refuse({"from": "arb", "decisions": [{"ref": "ADR1", "title": "Batch KYC", "status": "superseded", "superseded_by": "X9"}]}))
        result = self.decide({"from": "arb", "decisions": [{"ref": "ADR1", "title": "Batch KYC", "status": "superseded", "superseded_by": "adr-2"}]})
        self.assertTrue(result["check"]["ok"])
        self.assertEqual((self.adrs()[0]["status"], self.adrs()[0]["superseded_by"]), ("superseded", "ADR2"))

    def test_an_id_that_is_not_an_adr_number_is_refused(self):
        self.assertIn("an architecture decision's id is its ADR<n>",
                      self.refuse({"from": "arb", "decisions": [{"id": "my-decision", "title": "Event-driven KYC verdicts"}]}))

    def test_a_requested_waiver_is_not_an_active_dispensation_at_the_gate(self):
        def gate_elements():
            _, gates = self.run_cli("gate-check", "--repository", str(self.repo), "--gate", "gh")
            item = next(i for g in gates["gates"] for i in g["items"] if i["check"] == "dispensations")
            return item.get("elements", [])
        self.decide({"from": "po", "waivers": [{"title": "Manual KYC fallback", "status": "requested", "applies_to": ["wp-kyc"]}]})
        self.assertNotIn("con-waiver-manual-kyc-fallback", gate_elements())
        self.decide({"from": "arb", "waivers": [{"title": "Manual KYC fallback", "status": "approved", "expires": "2027-03-31", "applies_to": ["wp-kyc"]}]})
        self.assertIn("con-waiver-manual-kyc-fallback", gate_elements())


# ---------------------------------------------------------------- publish: the register and the decisions table


@needs_docx
class PublishGovernanceTest(PublishTestCase):
    section_rows = GovernancePackTest.section_rows

    def doc(self, model):
        r = self.reader(model)
        return r, publisher.governance_pack(r, {}, None, [])

    def test_a_requested_waiver_is_not_active(self):
        model = governed_model()
        model["motivation"]["elements"].append({"id": "con-ig-ds4", "type": "Constraint", "name": "Manual fallback",
                                                "source": "Implementation Governance, Dispensations, DS4",
                                                "attributes": {"status": "requested", "requested_by": "Sofia", "expires": "2999-01-31"}})
        r, doc = self.doc(model)
        self.assertFalse(r.active("con-ig-ds4"))
        self.assertTrue(r.active("con-ig-ds1"))
        self.assertIn("`con-ig-ds4`", " ".join(row[1] for row in self.section_rows(doc, "Not active", 2)))
        self.assertNotIn("`con-ig-ds4`", " ".join(row[1] for row in self.section_rows(doc, "Active", 2)))

    def test_architecture_decisions_list_each_adr_once(self):
        model = governed_model()
        model["motivation"]["elements"] += [
            {"id": "con-adr-legacy", "type": "Constraint", "name": "Batch KYC", "source": f"{LEGACY}, ADR1", "attributes": {"status": "accepted"}},
            {"id": "con-adr-mirror", "type": "Constraint", "name": "Event-driven KYC", "source": f"{LEGACY}, ADR2", "attributes": {"status": "accepted"}},
        ]
        model["motivation"]["adrs"] = [{"id": "ADR2", "title": "Event-driven KYC", "status": "accepted"},
                                       {"id": "ADR10", "title": "Retire the batch feed", "status": "proposed"}]
        r, doc = self.doc(model)
        rows = self.section_rows(doc, "Architecture decisions")
        self.assertEqual([(row[0], row[2], row[4]) for row in rows],
                         [("ADR1", "accepted", "legacy `con-adr-legacy`"), ("ADR2", "accepted", "`adrs:` record"), ("ADR10", "proposed", "`adrs:` record")])
        self.assertNotIn("Other governance records", doc.text())  # legacy decisions no longer fall into "other"
        self.assertEqual(publisher.architecture_decision_rows(self.reader(governed_model())), ([], set()))


class SchemaDocsTest(unittest.TestCase):
    def test_schema_documents_slice_3(self):
        text = base.SCRIPT.with_name("model-schema.yaml").read_text(encoding="utf-8")
        for word in ("One dispensation state (v2.6.0)", "`requested`", "adr-duplicate", "adr-id-conflict", "con-adr-*"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
