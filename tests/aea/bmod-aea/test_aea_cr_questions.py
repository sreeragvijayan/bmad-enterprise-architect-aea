# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.8.0 slice 1: open questions linked to Phase H change requests (an explicit `change_request`, then `about`,
then a `CR<n>` cited in the text; never `applies_to`), opt-in `close_questions` on change request receipts, `about`-only
matching in `questions_closed`, durable `attributes.answers` on change requests, forward-only change request status, and
`gate-check --gate gh` reading `attributes.status` first and warning on decided change requests with linked open questions.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_cr_questions.py"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_change_requests import without_recorded_change_requests  # noqa: E402
from test_aea_handoff_ingest import IntakeMixin, element_on_disk, model_bytes, on_disk, principled_model  # noqa: E402
from test_aea_publish import PublishTestCase  # noqa: E402

aea_model = base.aea_model
CM = "Change Management, Change requests"
SANCTIONS = "req-cr-add-sanctions-screening"


def cr(eid: str, ref: str, **attrs) -> dict:
    return {"id": eid, "type": "Requirement", "name": eid, "source": f"{CM}, {ref}", "attributes": attrs}


class LinkResolutionTest(unittest.TestCase):
    """question_change_request: field > about > text citation; applies_to and other words never link."""

    def setUp(self):
        elements = {"cr-alpha": cr("cr-alpha", "CR1"), "cr-beta": cr("cr-beta", "CR2"), "app-kyc": {"id": "app-kyc", "type": "Application Component", "name": "KYC"}}
        self.index = aea_model.change_request_index(elements.items())

    def link(self, **question):
        return aea_model.question_change_request(question, self.index)

    def test_index_holds_ids_and_refs_only_for_change_requests(self):
        self.assertEqual(self.index, {"cr-alpha": "cr-alpha", "cr1": "cr-alpha", "cr-beta": "cr-beta", "cr2": "cr-beta"})

    def test_explicit_field_wins_over_about_and_text(self):
        self.assertEqual(self.link(change_request="CR2", about="cr-alpha", question="Is this for CR1?"), "cr-beta")
        self.assertEqual(self.link(change_request="cr-beta", about="cr-alpha"), "cr-beta")
        self.assertEqual(self.link(change_request="cr-2", question="x"), "cr-beta")  # case ignored, CR-2 is CR2
        self.assertEqual(self.link(change_request="CR-ALPHA", question="x"), "cr-alpha")

    def test_an_explicit_field_that_names_no_change_request_links_none(self):
        self.assertIsNone(self.link(change_request="CR9", about="cr-alpha", question="(CR2)"))

    def test_about_wins_over_text(self):
        self.assertEqual(self.link(about="cr-alpha", question="Does CR2 cover this?"), "cr-alpha")
        self.assertEqual(self.link(about="CR2", question="x"), "cr-beta")

    def test_text_citation_is_last(self):
        self.assertEqual(self.link(about="app-kyc", question="Which list do we screen against (CR2)?"), "cr-beta")
        self.assertEqual(self.link(about="model", question="Is cr-1 still needed?"), "cr-alpha")
        self.assertEqual(self.link(about="model", question="CR7 or CR1?"), "cr-alpha")  # first cited that exists

    def test_applies_to_and_other_words_do_not_link(self):
        self.assertIsNone(self.link(about="app-kyc", question="Which list do we screen against?", applies_to=["cr-alpha"]))
        self.assertIsNone(self.link(about="model", question="Is the cr-alpha team staffed?"))  # an id in prose is not a citation
        self.assertIsNone(self.link(about="model", question="Is SCR1 relevant?"))


def linked_model() -> dict:
    """The principled model less its CR1 with open questions: one linked by field, one by about, one by citation, and one
    about an element the change request applies to (not linked)."""
    model = without_recorded_change_requests(principled_model())
    model["motivation"].setdefault("open_questions", []).extend([
        {"about": "app-kyc", "question": "Which sanctions list do we screen against?", "change_request": "CR1"},
        {"about": "app-portal", "question": "Does screening need SSO (CR1)?"},
        {"about": "app-kyc", "question": "Is the vendor contract renewed?"},
    ])
    return model


RAISE = {"from": "po", "date": "2026-12-01", "change_requests": [{"title": "Add sanctions screening", "applies_to": ["app-kyc"]}]}


def approve(**extra) -> dict:
    return {"from": "arb", "date": "2027-01-05", "change_requests": [{"title": "Add sanctions screening", "status": "approved", **extra}]}


class CloseQuestionsTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(linked_model())
        self.decide(RAISE)

    def decide(self, data, *extra):
        return self.ingest(data, *extra, name="receipt.yaml", command="ingest-decision")

    def refuse(self, data):
        return "\n".join(self.refused(data, name="receipt.yaml", command="ingest-decision"))

    def questions(self) -> list[str]:
        return [q["question"] for d in on_disk(self.repo).values() for q in d.get("open_questions") or []]

    def loaded(self):
        return aea_model.load(str(self.repo), None)[1]

    def test_model_keeps_the_change_request_field(self):
        model = self.loaded()
        linked = next(q for q in model.open_questions if q["question"].startswith("Which sanctions"))
        self.assertEqual(linked["change_request"], "CR1")
        self.assertNotIn("change_request", next(q for q in model.open_questions if q["question"].startswith("Is the vendor")))
        self.assertEqual({c: sorted(q["question"] for q in qs) for c, qs in aea_model.change_request_questions(model).items()},
                         {SANCTIONS: ["Does screening need SSO (CR1)?", "Which sanctions list do we screen against?"]})

    def test_a_change_request_field_that_is_not_text_is_a_schema_error(self):
        model = linked_model()
        model["motivation"]["open_questions"][0]["change_request"] = 1
        self.write(model)
        _, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertTrue(any("change_request" in f["message"] and f["severity"] == "error" for f in result["findings"]))

    def test_default_none_closes_nothing(self):
        before = self.questions()
        result = self.decide(approve())
        self.assertEqual(result["questions_closed"], [])
        self.assertEqual(self.questions(), before)
        self.assertNotIn("answers", element_on_disk(self.repo, SANCTIONS)["attributes"])
        self.assertEqual(self.decide(approve(close_questions="none"))["questions_closed"], [])

    def test_linked_closes_only_linked_questions_and_keeps_answers(self):
        result = self.decide(approve(close_questions="linked", rationale="Screen against the OFSI list."))
        self.assertEqual(sorted(q["question"] for q in result["questions_closed"]),
                         ["Does screening need SSO (CR1)?", "Which sanctions list do we screen against?"])
        self.assertTrue(all(q["change_request"] == SANCTIONS for q in result["questions_closed"]))
        self.assertIn("Is the vendor contract renewed?", self.questions())  # applies to app-kyc, but not linked
        self.assertIn("Is KYC owned centrally?", self.questions())
        answers = element_on_disk(self.repo, SANCTIONS)["attributes"]["answers"]
        self.assertEqual(len(answers), 2)
        self.assertEqual({(a["answer"], a["closed_on"], a["closed_by"]) for a in answers},
                         {("Screen against the OFSI list.", "2027-01-05", "Architecture Review Board")})
        update = next(u for u in result["records_updated"] if u["id"] == SANCTIONS)
        self.assertEqual(update["changes"]["attributes.status"]["to"], "approved")
        self.assertEqual(len(update["changes"]["attributes.answers"]["to"]), 2)
        row = next(c for c in aea_model.change_requests(self.loaded()) if c["id"] == SANCTIONS)
        self.assertEqual(sorted(a["question"] for a in row["answers"]), ["Does screening need SSO (CR1)?", "Which sanctions list do we screen against?"])

    def test_linked_without_a_rationale_names_the_change_request(self):
        self.decide(approve(close_questions="Linked"))
        answers = element_on_disk(self.repo, SANCTIONS)["attributes"]["answers"]
        self.assertTrue(all(a["answer"] == "Settled by change request CR1 (approved)." for a in answers))

    def test_a_list_closes_the_named_questions_onto_the_change_request(self):
        result = self.decide(approve(close_questions=[{"about": "app-kyc", "question": "Is the vendor contract renewed?"}]))
        self.assertEqual([(q["question"], q["change_request"]) for q in result["questions_closed"]], [("Is the vendor contract renewed?", SANCTIONS)])
        self.assertEqual([a["question"] for a in element_on_disk(self.repo, SANCTIONS)["attributes"]["answers"]], ["Is the vendor contract renewed?"])
        self.assertIn("Which sanctions list do we screen against?", self.questions())

    def test_closing_needs_a_decided_change_request(self):
        before = model_bytes(self.repo)
        for status in ("raised", "under_review", "deferred"):
            text = self.refuse({"from": "arb", "change_requests": [{"title": "Add sanctions screening", "status": status, "close_questions": "linked"}]})
            self.assertIn(f"needs a decided change request (approved, rejected or implemented), not one that is {status}", text)
        self.assertEqual(model_bytes(self.repo), before)

    def test_bad_close_questions_values_are_refused(self):
        for value, expected in (("all", "`close_questions` is 'all'"), ([], "each a mapping"), ([{"question": "x"}], "each a mapping"),
                                ([{"about": "app-kyc", "question": "x", "owner": "y"}], "each a mapping"), (3, "`close_questions` is 3")):
            self.assertIn(expected, self.refuse(approve(close_questions=value)), value)

    def test_rejected_and_implemented_may_close(self):
        self.assertEqual(len(self.decide({"from": "arb", "change_requests": [{"title": "Add sanctions screening", "status": "rejected", "close_questions": "linked"}]})
                             ["questions_closed"]), 2)

    def test_questions_closed_records_the_answer_on_the_linked_change_request(self):
        result = self.decide({"from": "sa", "date": "2027-02-01", "questions_closed": [
            {"about": "app-portal", "question": "Does screening need SSO (CR1)?", "answer": "No."},
            {"about": "app-kyc", "question": "Is the vendor contract renewed?", "answer": "Yes."}]})
        self.assertEqual([q.get("change_request") for q in result["questions_closed"]], [SANCTIONS, None])
        self.assertEqual(element_on_disk(self.repo, SANCTIONS)["attributes"]["answers"],
                         [{"question": "Does screening need SSO (CR1)?", "answer": "No.", "closed_on": "2027-02-01", "closed_by": "Winston (Solution Architect)"}])
        self.assertEqual([u["id"] for u in result["records_updated"]], [SANCTIONS])

    def test_about_alone_closes_the_one_open_question(self):
        result = self.decide({"from": "sa", "questions_closed": [{"about": "app-portal", "answer": "No."}]})
        self.assertEqual(result["questions_closed"][0]["question"], "Does screening need SSO (CR1)?")
        self.assertEqual(result["questions_closed"][0]["change_request"], SANCTIONS)
        result = self.decide({"from": "sa", "questions_closed": [{"about": "cap-kyc", "question": "", "answer": "Yes."}]})
        self.assertEqual(result["questions_closed"][0]["question"], "Is KYC owned centrally?")

    def test_about_alone_with_none_or_several_open_is_refused(self):
        before = model_bytes(self.repo)
        self.assertIn("no open question about 'app-platform' is open", self.refuse({"from": "sa", "questions_closed": [{"about": "app-platform"}]}))
        text = self.refuse({"from": "sa", "questions_closed": [{"about": "app-kyc"}]})
        self.assertIn("2 open questions are about 'app-kyc', so `about` alone is ambiguous", text)
        self.assertIn("Which sanctions list do we screen against?", text)
        self.assertIn("Is the vendor contract renewed?", text)
        self.assertEqual(model_bytes(self.repo), before)

    def test_an_answer_closed_again_replaces_the_earlier_one(self):
        self.decide(approve(close_questions="linked"))
        self.write_question({"about": "app-portal", "question": "Does screening need SSO (CR1)?"})
        self.decide({"from": "sa", "questions_closed": [{"about": "app-portal", "answer": "Yes, after all."}]})
        answers = element_on_disk(self.repo, SANCTIONS)["attributes"]["answers"]
        self.assertEqual(len(answers), 2)
        self.assertEqual(next(a["answer"] for a in answers if a["question"].startswith("Does screening")), "Yes, after all.")

    def write_question(self, question: dict):
        model = on_disk(self.repo)
        model["motivation"].setdefault("open_questions", []).append(question)
        self.write(model)


class StatusTransitionTest(IntakeMixin, PublishTestCase):
    def setUp(self):
        PublishTestCase.setUp(self)
        self.write(without_recorded_change_requests(principled_model()))
        self.decide({"from": "po", "change_requests": [{"title": "Retire the paper form", "applies_to": ["app-portal"]}]})

    def decide(self, data):
        return self.ingest(data, name="receipt.yaml", command="ingest-decision")

    def move(self, status):
        return self.decide({"from": "arb", "change_requests": [{"title": "Retire the paper form", "status": status}]})

    def refuse(self, status):
        return "\n".join(self.refused({"from": "arb", "change_requests": [{"title": "Retire the paper form", "status": status}]},
                                      name="receipt.yaml", command="ingest-decision"))

    def status(self):
        return element_on_disk(self.repo, "req-cr-retire-the-paper-form")["attributes"]["status"]

    def test_forward_path_through_deferral(self):
        for status in ("raised", "under_review", "deferred", "under_review", "approved", "approved", "implemented", "implemented"):
            self.move(status)
            self.assertEqual(self.status(), status)

    def test_raised_may_go_straight_to_any_decision(self):
        for status in ("approved", "rejected", "deferred", "under_review"):
            self.write(without_recorded_change_requests(principled_model()))
            self.decide({"from": "po", "change_requests": [{"title": "Retire the paper form"}]})
            self.move(status)
            self.assertEqual(self.status(), status)

    def test_backward_moves_are_refused(self):
        self.move("under_review")
        self.assertIn("cannot move from under_review to raised", self.refuse("raised"))
        self.move("deferred")
        for status in ("approved", "rejected", "raised"):
            self.assertIn(f"cannot move from deferred to {status}", self.refuse(status))
        self.move("under_review")
        self.move("approved")
        text = self.refuse("under_review")
        self.assertIn("req-cr-retire-the-paper-form is approved; a change request cannot move from approved to under_review", text)
        self.assertIn("(from approved it can move to implemented)", text)
        self.assertIn("cannot move from approved to rejected", self.refuse("rejected"))
        self.move("implemented")
        for status in ("raised", "approved", "under_review", "rejected", "deferred"):
            text = self.refuse(status)
            self.assertIn(f"cannot move from implemented to {status} (implemented is final)", text)
        self.assertEqual(self.status(), "implemented")

    def test_rejected_is_final(self):
        self.move("rejected")
        for status in ("deferred", "approved", "implemented", "raised", "under_review"):
            self.assertIn(f"cannot move from rejected to {status} (rejected is final)", self.refuse(status))
        self.assertEqual(self.move("rejected")["unchanged"], ["req-cr-retire-the-paper-form"])

    def test_an_omitted_status_is_raised_and_refused_once_decided(self):
        self.move("approved")
        text = "\n".join(self.refused({"from": "po", "change_requests": [{"title": "Retire the paper form"}]}, name="receipt.yaml", command="ingest-decision"))
        self.assertIn("cannot move from approved to raised", text)


class GateStatusTest(PublishTestCase):
    def gate_item(self, model):
        self.write(model)
        _, gates = self.run_cli("gate-check", "--repository", str(self.repo), "--gate", "gh")
        return next(i for g in gates["gates"] for i in g["items"] if i["check"] == "change-requests")

    def model(self, *crs, questions=()):
        model = without_recorded_change_requests(principled_model())
        model["motivation"]["elements"] = [e for e in model["motivation"]["elements"] if "Change requests" not in str(e.get("source", ""))] + list(crs)
        model["motivation"].setdefault("open_questions", []).extend(questions)
        return model

    def test_status_attribute_is_the_primary_truth(self):
        item = self.gate_item(self.model(cr("cr-a", "CR1", status="approved", triage="new"), cr("cr-b", "CR2", status="raised", decision="approved"),
                                         cr("cr-c", "CR3", decision="pending"), cr("cr-d", "CR4", decision="approved"), cr("cr-e", "CR5", status="deferred")))
        self.assertNotIn("cr-a", item["elements"])  # approved, whatever its triage word says
        self.assertIn("cr-b", item["elements"])  # raised, whatever its decision word says
        self.assertIn("cr-c", item["elements"])  # no status: falls back to the record's words
        self.assertNotIn("cr-d", item["elements"])
        self.assertNotIn("cr-e", item["elements"])
        self.assertEqual(item["status"], "warn")

    def test_decided_change_request_with_linked_open_questions_warns(self):
        item = self.gate_item(self.model(cr("cr-a", "CR1", status="approved"), cr("cr-b", "CR2", status="raised", decision="x"),
                                         questions=[{"about": "app-kyc", "question": "Which list (CR1)?"},
                                                    {"about": "app-kyc", "question": "Who signs off?", "change_request": "cr-b"},
                                                    {"about": "app-kyc", "question": "Unlinked?"}]))
        self.assertEqual(item["status"], "warn")
        self.assertIn("cr-a", item["elements"])
        self.assertIn("Decided change request still with linked open questions: `cr-a` (approved): 'Which list (CR1)?'", item["detail"])
        self.assertNotIn("Who signs off?", item["detail"])  # cr-b is undecided, so its open question is expected

    def test_decided_change_requests_without_open_questions_pass(self):
        item = self.gate_item(self.model(cr("cr-a", "CR1", status="implemented"), cr("cr-b", "CR2", status="rejected"),
                                         questions=[{"about": "app-kyc", "question": "Unrelated?"}]))
        self.assertEqual(item["elements"], ["req-cm-hr1"])  # the fixture's undecided change requirement only
        self.assertNotIn("linked open questions", item["detail"])


if __name__ == "__main__":
    unittest.main()
