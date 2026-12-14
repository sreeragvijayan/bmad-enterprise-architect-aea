# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.8.0 slice 2: PM/PO work-package handoffs (`handoff --target pm --work-package | --all | --list`), `--out`
naming the Markdown file of a single work-package handoff, mojibake arrows repaired in rendered text, Phase G trust-zone
items scoped to the work package's direct scope, and the change request view (`views/change-requests.md`) with each change
request's open questions and recorded answers.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_handoff_views.py"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_change_requests import without_recorded_change_requests  # noqa: E402
from test_aea_cr_questions import cr  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_handoff_ingest import principled_model  # noqa: E402
from test_aea_publish import PublishTestCase, publisher  # noqa: E402

aea_model = base.aea_model
ARROW = "→"
CP1252_MOJIBAKE = "â†’"  # "â†’"
LATIN1_MOJIBAKE = "â\u0086\u0092"


def cr_model() -> dict:
    """The principled model with its recorded CR1 replaced by two change requests: CR1, open and implemented by wp-kyc,
    with a linked open question and a recorded answer; CR2, implemented, with neither."""
    model = without_recorded_change_requests(principled_model())
    answers = [{"question": "Which sanctions list?", "answer": "OFSI", "closed_on": "2027-01-05", "closed_by": "Architecture Review Board"}]
    model["motivation"]["elements"] += [cr("cr-screen", "CR1", status="approved", work_package="wp-kyc", answers=answers),
                                        cr("cr-paper", "CR2", status="implemented", applies_to=["app-portal"])]
    model["motivation"].setdefault("open_questions", []).append({"about": "app-kyc", "question": "Does screening need SSO?", "change_request": "CR1", "owner": "CISO"})
    return model


class PmWorkPackageHandoffTest(PublishTestCase):
    def test_pm_work_package_handoff_is_scoped_and_carries_the_planning_focus(self):
        result = self.handoff("--target", "pm", "--work-package", "wp-kyc", "--markdown-only", model=cr_model())
        self.assertEqual(result["target"], "pm")
        self.assertEqual(list(result["handoffs"]), ["wp-kyc"])
        self.assertNotIn("conformance", result["handoffs"]["wp-kyc"])
        self.assertEqual(result["handoffs"]["wp-kyc"]["change_requests"], ["cr-screen"])
        path = self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md"
        self.assertEqual(result["written"], [str(path)])
        text = path.read_text(encoding="utf-8")
        self.assertIn("# Handoff: KYC automation", text)
        focus = text.split("## PM/PO planning focus", 1)[1].split("\n## Gaps it closes", 1)[0]
        for heading in ("### Scope boundaries", "### Dependencies and plateau", "### Open questions to settle", "### Tied change requests"):
            self.assertIn(heading, focus)
        self.assertIn("KYC Engine `app-kyc`", focus)
        self.assertIn("Hosting platform `wp-platform`", focus)  # starts after
        self.assertIn("Does screening need SSO?", focus)
        self.assertIn("Open: Does screening need SSO? (owner: CISO)", focus)
        self.assertIn(f"Answered: Which sanctions list? {ARROW} OFSI (2027-01-05)", focus)
        self.assertNotIn("cr-paper", focus)  # implemented, so not active
        self.assertNotIn("conformance checklist", text)
        self.assertNotIn("PG-01", text)

    def test_pm_all_and_list_route_to_work_packages(self):
        listed = self.handoff("--target", "pm", "--list", model=cr_model())
        self.assertEqual([w["id"] for w in listed["work_packages"]], ["wp-platform", "wp-kyc"])
        result = self.handoff("--target", "pm", "--all", "--markdown-only")
        self.assertEqual(sorted(result["handoffs"]), ["wp-kyc", "wp-platform"])
        self.assertTrue((self.repo / "handoff" / "wp-platform" / "Handoff-wp-platform.md").is_file())

    def test_pm_without_a_work_package_still_writes_the_guardrails(self):
        result = self.handoff("--target", "pm", model=cr_model())
        self.assertEqual(result["written"], [str(self.repo / "handoff" / "ea-guardrails.md")])

    def test_ba_still_refuses_a_work_package(self):
        self.handoff("--target", "ba", "--work-package", "wp-kyc", model=cr_model(), code=2)

    def test_default_and_sa_handoffs_have_no_planning_focus(self):
        self.handoff("--work-package", "wp-kyc", "--markdown-only", model=cr_model())
        self.assertNotIn("PM/PO planning focus", (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8"))
        self.handoff("--target", "sa", "--work-package", "wp-kyc", "--markdown-only")
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertNotIn("PM/PO planning focus", text)
        self.assertIn("PG-01", text)


class MarkdownOutTest(PublishTestCase):
    def test_out_naming_a_md_file_writes_there(self):
        out = Path(self.tmp.name) / "planning" / "kyc-handoff.md"
        result = self.handoff("--work-package", "wp-kyc", "--out", str(out), model=principled_model())
        self.assertTrue(out.is_file())
        self.assertIn("# Handoff: KYC automation", out.read_text(encoding="utf-8"))
        self.assertIn(str(out), result["written"])
        self.assertIn(str(out.with_suffix(".docx")), result["written"])
        self.assertEqual(result["handoffs"]["wp-kyc"]["file"], str(out))
        self.assertFalse((out.parent / "wp-kyc").exists())
        for slug in result["handoffs"]["wp-kyc"]["diagrams"]:
            self.assertTrue((out.parent / "diagrams" / f"{slug}.svg").is_file())

    def test_pm_handoff_to_a_md_file(self):
        out = Path(self.tmp.name) / "pm.md"
        self.handoff("--target", "pm", "--work-package", "wp-kyc", "--markdown-only", "--out", str(out), model=principled_model())
        self.assertIn("## PM/PO planning focus", out.read_text(encoding="utf-8"))

    def test_out_folder_and_all_keep_the_per_package_layout(self):
        out = Path(self.tmp.name) / "handoffs"
        self.handoff("--work-package", "wp-kyc", "--markdown-only", "--out", str(out), model=principled_model())
        self.assertTrue((out / "wp-kyc" / "Handoff-wp-kyc.md").is_file())
        self.handoff("--all", "--markdown-only", "--out", str(out))
        self.assertTrue((out / "wp-platform" / "Handoff-wp-platform.md").is_file())

    def test_all_to_a_md_file_is_refused(self):
        self.handoff("--all", "--markdown-only", "--out", str(Path(self.tmp.name) / "all.md"), model=principled_model(), code=2)


class MojibakeTest(unittest.TestCase):
    def test_attribute_value_repairs_arrows(self):
        for bad in (CP1252_MOJIBAKE, LATIN1_MOJIBAKE):
            self.assertEqual(aea_model.attribute_value(f"as-is {bad} to-be"), f"as-is {ARROW} to-be")
            self.assertEqual(aea_model.attribute_value([f"a {bad} b", "c"]), f"a {ARROW} b, c")
            self.assertEqual(aea_model.attribute_value({"path": f"a {bad} b"}), f'{{"path": "a {ARROW} b"}}')
            self.assertEqual(aea_model.cell_text(f"x {bad} y|z"), f"x {ARROW} y\\|z")
        self.assertEqual(aea_model.attribute_value("plain â text"), "plain â text")

    def test_markdown_documents_repair_arrows(self):
        doc = publisher.Doc("T", "", [("Flow", f"a {CP1252_MOJIBAKE} b")], "t")
        doc.p(f"p {LATIN1_MOJIBAKE} q")
        doc.table(["H"], [[f"c {CP1252_MOJIBAKE} d"]])
        text = publisher.to_markdown(doc)
        self.assertNotIn("â", text)
        for expected in (f"a {ARROW} b", f"p {ARROW} q", f"c {ARROW} d"):
            self.assertIn(expected, text)


class ScopedTrustZoneTest(PublishTestCase):
    def items(self, model):
        r = self.reader(model)
        return [i for i in publisher.conformance_checklist(r, publisher.work_package_scope(r, "wp-kyc")) if i["area"] == "Trust-zone boundary"]

    def test_crossings_between_context_nodes_only_are_left_out(self):
        model = principled_model()
        element(model, "app-kyc")["attributes"] = {}
        element(model, "data-customer")["attributes"] = {"trust_zone": "vault"}  # app-portal access data-customer: both neighbours only
        r = self.reader(model)
        scope = publisher.work_package_scope(r, "wp-kyc")
        self.assertIn("data-customer", scope.context)
        self.assertIn("app-portal", scope.context)
        self.assertTrue(any({c["source"], c["target"]} == {"data-customer", "app-portal"} for c in aea_model.trust_zone_crossings(r.model, r.pack)["crossings"]))
        self.assertEqual(self.items(model), [])

    def test_crossings_touching_what_it_realizes_stay(self):
        model = principled_model()
        element(model, "tsvc-hosting")["attributes"] = {"trust_zone": "core"}
        checks = [i["check"] for i in self.items(model)]
        self.assertTrue(any("`app-kyc` (restricted)" in c and "`app-portal` (dmz)" in c for c in checks), checks)
        self.assertTrue(any("`tsvc-hosting` (core)" in c and "`app-kyc` (restricted)" in c for c in checks), checks)
        self.assertFalse([c for c in checks if "`app-kyc`" not in c], checks)


class ChangeRequestViewTest(PublishTestCase):
    def loaded(self, model):
        self.write(model)
        return aea_model.load(str(self.repo), None)[:2]

    def test_rows_carry_open_questions_and_answers(self):
        _, model = self.loaded(cr_model())
        rows = aea_model.change_request_rows(model, aea_model.change_requests(model))
        self.assertTrue(rows[0].endswith("| Applies to | Open Questions & Answers |"))
        self.assertEqual(rows[1], "|---|---|---|---|---|---|---|---|")
        screen = next(r for r in rows if "`cr-screen`" in r)
        self.assertIn(f"Open: Does screening need SSO? (owner: CISO); Answered: Which sanctions list? {ARROW} OFSI (2027-01-05) |", screen)
        paper = next(r for r in rows if "`cr-paper`" in r)
        self.assertTrue(paper.endswith("|  |"), paper)

    def test_render_writes_the_change_request_view(self):
        self.write(cr_model())
        code, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams")
        self.assertEqual(code, 0, result)
        path = self.repo / "views" / "change-requests.md"
        self.assertIn(str(path), result["written"])
        text = path.read_text(encoding="utf-8")
        self.assertIn("# Change requests", text)
        self.assertIn("2 change requests: 1 open or active, 1 implemented or rejected; 1 linked open question, 1 recorded answer.", text)
        active = text.split("## Open / active", 1)[1].split("## Implemented or rejected", 1)
        self.assertIn("Open Questions & Answers", active[0])
        self.assertIn("Does screening need SSO?", active[0])
        self.assertIn(f"Which sanctions list? {ARROW} OFSI", active[0])
        self.assertIn("`cr-paper`", active[1])

    def test_no_change_request_writes_no_view(self):
        self.write(without_recorded_change_requests(principled_model()))
        code, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams")
        self.assertEqual(code, 0, result)
        self.assertFalse((self.repo / "views" / "change-requests.md").exists())


if __name__ == "__main__":
    unittest.main()
