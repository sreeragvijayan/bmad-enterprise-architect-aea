# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""v1.1 Milestone 4 regression suite: pilot re-verification findings and end-to-end `publish` + `handoff` flows.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_aea_diagrams import TRADEMARK_MISUSE  # noqa: E402
from test_aea_publish import PublishTestCase, docx, docx_text, governed_model, needs_docx, publisher  # noqa: E402

NOTICE = "TOGAF® and ArchiMate® are registered trademarks"


def strip_attributes(model: dict) -> dict:
    """The same model with every optional `attributes` map removed, from elements and relationships alike."""
    model = copy.deepcopy(model)
    for layer in model.values():
        for item in layer.get("elements", []) + layer.get("relationships", []):
            item.pop("attributes", None)
    return model


def with_disallowed_relationship(model: dict) -> dict:
    """A relationship the rule pack does not allow, so `check` reports `not-in-rule-pack` but `publish` still runs."""
    model = copy.deepcopy(model)
    model["implementation"]["relationships"].append({"source": "wp-kyc", "type": "serving", "target": "app-kyc"})
    return model


# ---------------------------------------------------------------- trademarks in rule-check findings


@needs_docx
class FindingTrademarkTest(PublishTestCase):
    """The pilot had no findings, so its packs were clean; finding messages reach check-report.md and the
    executive pack's rule-check appendix, and must mark TOGAF® and ArchiMate® like every other generated text."""

    def test_not_in_rule_pack_message_is_marked_in_the_check_report_and_the_pack(self):
        self.write(with_disallowed_relationship(governed_model()))
        report = self.repo / "views" / "check-report.md"
        rc, result = self.run_cli("check", "--repository", str(self.repo), "--report", str(report))
        self.assertEqual(rc, 1, result)
        self.assertIn("not-in-rule-pack", [f["rule"] for f in result["findings"]])
        message = next(f["message"] for f in result["findings"] if f["rule"] == "not-in-rule-pack")
        self.assertIn("ArchiMate® 3.2 relationship", message)
        self.assertEqual(TRADEMARK_MISUSE.findall(report.read_text(encoding="utf-8")), [])

        self.publish("--pack", "executive")
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        self.assertIn("ArchiMate® 3.2 relationship", text)  # the appendix carries the finding
        self.assertEqual(TRADEMARK_MISUSE.findall(text.replace(NOTICE, "")), [])

    def test_unknown_and_unmapped_type_messages_are_marked(self):
        model = governed_model()
        model["business"]["elements"].append({"id": "proc-odd", "type": "Gizmo", "name": "Odd", "source": "Business Architecture, Processes, P9"})
        self.write(model)
        rc, result = self.run_cli("check", "--repository", str(self.repo))
        self.assertEqual(rc, 1, result)
        message = next(f["message"] for f in result["findings"] if f["rule"] == "unknown-type")
        self.assertIn("TOGAF® entity type", message)
        self.assertEqual(TRADEMARK_MISUSE.findall(message), [])

    def test_checker_finding_messages_mark_the_names(self):
        """Every f-string message the checker builds marks the names (comments and docstrings are not output)."""
        import re
        scripts = Path(publisher.__file__).parent  # the check engine moved to aea_checks.py in v2.5.0 slice 12
        source = "\n".join((scripts / script).read_text(encoding="utf-8") for script in ("aea_model.py", "aea_checks.py"))
        messages = re.findall(r'finding\("[a-z]+", [^,]+, f?"([^"]*)"', source) + re.findall(r'InputError\(f?"([^"]*)"', source)
        self.assertGreater(len(messages), 20)
        for message in messages:
            self.assertEqual(TRADEMARK_MISUSE.findall(message), [], message)


# ---------------------------------------------------------------- page orientation for diagrams


class DiagramOrientationTest(unittest.TestCase):
    """US Letter with 0.8 in margins, as write_docx lays it out: (usable width, height left under a caption)."""
    portrait, landscape = (6.9, 8.2), (9.4, 5.7)

    def fits(self, width_px, height_px):
        return publisher.landscape_fits_better((width_px, height_px), self.portrait, self.landscape)

    def test_wide_short_diagram_goes_landscape(self):
        self.assertTrue(self.fits(1600, 700))  # a migration roadmap or integration flow

    def test_narrow_diagram_stays_portrait(self):
        self.assertFalse(self.fits(640, 900))

    def test_tall_wide_diagram_stays_portrait(self):
        # the pilot's governance-and-drift diagram: 37 open questions made it 1680 x 2198 px, and on a landscape
        # page it shrank to a third of its size, too small to read in print
        self.assertFalse(self.fits(1680, 2198))

    def test_missing_height_keeps_the_width_rule(self):
        self.assertTrue(self.fits(1600, 0))


@needs_docx
class TallDiagramPageTest(PublishTestCase):
    def diagram_page(self, width_px: int, height_px: int):
        from types import SimpleNamespace
        from test_aea_publish import tiny_png
        d = SimpleNamespace(slug="governance-and-drift", title="Governance and drift", phase="Phases G and H", summary="",
                            svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_px}" height="{height_px}"></svg>')
        doc = publisher.Doc("Shape", "", [], "shape")
        doc.p("Before the figure.")
        doc.diagram(d)
        picture = self.repo / "shape.png"
        tiny_png(picture, 8, max(1, round(8 * height_px / width_px)))
        out = self.repo / "shape.docx"
        publisher.write_docx(doc, out, {d.slug: picture}, {})
        return docx.Document(str(out))

    def test_tall_diagram_is_embedded_on_a_portrait_page(self):
        document = self.diagram_page(1680, 2198)
        self.assertTrue(all(s.page_width < s.page_height for s in document.sections))
        self.assertEqual(len(document.inline_shapes), 1)

    def test_wide_short_diagram_still_gets_a_landscape_page(self):
        document = self.diagram_page(1600, 600)
        self.assertTrue(any(s.page_width > s.page_height for s in document.sections))


# ---------------------------------------------------------------- end-to-end publish + handoff


@needs_docx
class EndToEndFlowTest(PublishTestCase):
    def test_check_render_publish_handoff_all_in_one_repository(self):
        model = governed_model()
        self.write(model)
        rc, checked = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        self.assertEqual(rc, 0, checked)
        rc, rendered = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(rc, 0, rendered)
        self.assertTrue((self.repo / "views" / "diagrams.html").is_file())

        published = self.publish()
        listed = self.handoff("--list")
        handed = self.handoff("--all")
        order = [w["id"] for w in listed["work_packages"]]
        self.assertEqual(list(handed["handoffs"]), order)  # --all writes in the order --list names
        for wp in order:
            folder = self.repo / "handoff" / wp
            md = (folder / f"Handoff-{wp}.md").read_text(encoding="utf-8")
            self.assertIn(f"work_package: {wp}", md)
            other = [o for o in order if o != wp]
            manifest = md[md.index(f"work_package: {wp}"):]
            for o in other:  # a handoff's manifest never claims another Work Package's deliverables
                for dlv in publisher.work_package_scope(self.reader(model), o).deliverables:
                    self.assertNotIn(f"- {dlv}\n", manifest, (wp, dlv))
            self.assertTrue((folder / f"Handoff-{wp}.docx").is_file())
        # publishing and handing off share views/diagrams but write to their own folders
        self.assertTrue(all("publish" in Path(p).parts for p in published["written"]))
        self.assertTrue(all("handoff" in Path(p).parts for p in handed["written"]))

    def test_rerunning_publish_and_handoff_is_idempotent(self):
        first = self.publish(model=governed_model())
        first_h = self.handoff("--all")
        files = sorted(p.relative_to(self.repo) for p in self.repo.rglob("*") if p.is_file())
        second = self.publish()
        second_h = self.handoff("--all")
        self.assertEqual(sorted(p.relative_to(self.repo) for p in self.repo.rglob("*") if p.is_file()), files)
        self.assertEqual(first["packs"].keys(), second["packs"].keys())
        self.assertEqual({k: v["elements"] for k, v in first_h["handoffs"].items()}, {k: v["elements"] for k, v in second_h["handoffs"].items()})

    def test_markdown_only_handoff_writes_no_word_or_pdf(self):
        self.handoff("--all", "--markdown-only", model=governed_model())
        files = {p.suffix for p in (self.repo / "handoff").rglob("Handoff-*")}
        self.assertEqual(files, {".md"})


# ---------------------------------------------------------------- edge cases: optional data missing


@needs_docx
class MissingOptionalDataTest(PublishTestCase):
    def test_model_without_any_attributes_publishes_and_hands_off(self):
        model = strip_attributes(governed_model())
        result = self.publish(model=model)
        self.assertTrue(result["ok"])
        self.assertEqual(result["embedded"], len(result["diagrams"]))
        handed = self.handoff("--all")
        self.assertEqual(sorted(handed["handoffs"]), ["wp-kyc", "wp-platform"])
        md = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertNotIn("None", md.replace("None of", ""))  # no Python None leaks into the text

    def test_work_package_without_deliverables_or_owner_is_not_placed(self):
        model = governed_model()
        model["implementation"]["elements"].append(
            {"id": "wp-orphan", "type": "Work Package", "name": "Unplanned clean-up", "source": "Migration Plan, Work packages, WP9"})
        listed = self.handoff("--list", model=model)
        orphan = next(w for w in listed["work_packages"] if w["id"] == "wp-orphan")
        self.assertIsNone(orphan["plateau"])
        self.handoff("--work-package", "wp-orphan")
        folder = self.repo / "handoff" / "wp-orphan"
        md = (folder / "Handoff-wp-orphan.md").read_text(encoding="utf-8")
        self.assertIn("not placed on a plateau", md)
        self.assertIn("plateau: null", md)
        self.assertTrue((folder / "Handoff-wp-orphan.docx").is_file())

    def test_no_open_questions_still_publishes_a_ready_verdict(self):
        model = governed_model()
        for layer in model.values():
            layer.pop("open_questions", None)
        result = self.publish("--pack", "executive", model=model)
        text = docx_text(Path(result["written"][0]))
        self.assertIn("Open decisions by owner", text)
        self.assertEqual(TRADEMARK_MISUSE.findall(text.replace(NOTICE, "")), [])


# ---------------------------------------------------------------- IP and AI usage notice


class IpNoticeTest(unittest.TestCase):
    root = Path(__file__).resolve().parents[3]

    def test_readme_and_notice_carry_the_ip_and_ai_usage_notice(self):
        for name in ("README.md", "NOTICE"):
            raw = (self.root / name).read_bytes()
            self.assertNotIn(b"\r", raw, name)  # LF line endings
            text = raw.decode("utf-8")
            self.assertIn("Intellectual Property & AI Usage Notice", text, name)
            section = text.split("Intellectual Property & AI Usage Notice", 1)[1]
            flat = " ".join(section.split())
            for phrase in ("clean-room metamodel and rule pack", "does not distribute copyrighted Open Group publications",
                           "TOGAF® and ArchiMate® names strictly as adjectives",
                           "Do not upload, attach or paste copyrighted Open Group specifications, standards PDFs or licensed training materials",
                           "context window", "The Open Group's licensing and AI terms"):
                self.assertIn(phrase, flat, (name, phrase))
            self.assertEqual(TRADEMARK_MISUSE.findall(section), [], name)

    def test_cli_reference_exists_with_lf_and_marks_as_adjectives(self):
        path = self.root / "docs" / "cli-reference.md"
        self.assertTrue(path.is_file(), path)
        raw = path.read_bytes()
        self.assertNotIn(b"\r", raw)  # LF line endings
        text = raw.decode("utf-8")
        self.assertIn("](../README.md)", text)  # links back to the README
        for heading in ("## `aea_model.py`", "## The rule pack", "## Known limits (v3.1.3)"):
            self.assertIn(heading, text)
        self.assertEqual(TRADEMARK_MISUSE.findall(text), [])
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/cli-reference.md", readme)


if __name__ == "__main__":
    unittest.main()
