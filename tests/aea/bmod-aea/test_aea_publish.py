# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.1 Milestone 3: consolidated Word and PDF packs (`aea_model.py publish`) and scoped work-package
handoffs (`aea_model.py handoff`), both from `aea_publish.py`.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import copy
import re
import struct
import sys
import tempfile
import tomllib
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import TRADEMARK_MISUSE, element  # noqa: E402
from test_aea_model_phase_d import phase_d_model  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402
from test_aea_model_phase_gh import IG, phase_h_model  # noqa: E402

try:
    import docx
except ImportError:  # the docx tests skip; the Markdown handoff tests still run
    docx = None

aea_model = base.aea_model
publisher = aea_model.load_publish_module()
ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "aea" / "bmod-aea" / "scripts"
needs_docx = unittest.skipUnless(docx is not None, "python-docx is not installed")


def tiny_png(path: Path, width: int = 8, height: int = 4):
    """A valid PNG, so python-docx can read its size, without any imaging library."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def fake_render(svg_path: Path, png_path: Path):
    assert svg_path.read_text(encoding="utf-8").startswith("<svg")
    tiny_png(png_path)


def fake_pdf(pairs):
    for _, pdf in pairs:
        pdf.write_bytes(b"%PDF-1.7\n% fake\n")


def docx_text(path: Path) -> str:
    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts += [cell.text for cell in row.cells]
    return "\n".join(parts)


def governed_model():
    """Phase H's model with dispensation and compliance records carrying status and expiry attributes, and
    non-functional attributes on the KYC slice."""
    model = phase_h_model()
    motivation = model["motivation"]["elements"]
    element(model, "con-ig-ds1")["attributes"] = {"status": "approved", "expires": "2999-09-30"}
    motivation += [
        {"id": "con-ig-ds2", "type": "Constraint", "name": "Legacy batch export tolerated", "source": f"{IG}, Dispensations, DS2", "attributes": {"expires": "2001-01-31"}},
        {"id": "con-ig-ds3", "type": "Constraint", "name": "Paper forms accepted", "source": f"{IG}, Dispensations, DS3", "attributes": {"status": "revoked"}},
        {"id": "req-ig-ca1", "type": "Requirement", "name": "KYC Engine review", "source": f"{IG}, Compliance assessments, CA1", "attributes": {"compliance": "compliant with conditions"}},
        {"id": "req-ig-cr1", "type": "Requirement", "name": "Add a fraud-score call", "source": f"{IG}, Change requests, CR1", "attributes": {"decision": "approved"}},
    ]
    impl = model["implementation"]["relationships"]
    impl += [{"source": "dlv-platform", "type": "realization", "target": "con-ig-ds2"}, {"source": "dlv-kyc", "type": "realization", "target": "con-ig-ds3"},
             {"source": "wp-kyc", "type": "realization", "target": "req-ig-ca1"}, {"source": "wp-kyc", "type": "realization", "target": "req-ig-cr1"}]
    element(model, "data-customer")["attributes"] = {"pci": True, "classification": "confidential"}
    model["application"]["relationships"].append({"source": "app-kyc", "type": "flow", "target": "app-portal", "label": "verdict", "attributes": {"latency_ms": 200}})
    return model


class PublishTestCase(unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli
    raster = {"cairosvg": True, "browser": False, "svglib": False}
    pdf = {"word": False, "libreoffice": False}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "architecture"
        self.repo.mkdir()
        self.patch(self.raster, self.pdf)

    def patch(self, raster: dict, pdf: dict, renderers: dict | None = None, converters: dict | None = None):
        """Never launch a browser, Word or LibreOffice from a unit test: probes and renderers are fakes."""
        for patcher in (mock.patch.dict(publisher.RASTER_PROBES, {k: (lambda v=v: v) for k, v in raster.items()}),
                        mock.patch.dict(publisher.RASTER_RENDERERS, renderers or {k: fake_render for k in raster}),
                        mock.patch.dict(publisher.PDF_PROBES, {k: (lambda v=v: v) for k, v in pdf.items()}),
                        mock.patch.dict(publisher.PDF_RENDERERS, converters or {k: fake_pdf for k in pdf})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def publish(self, *extra, model=None, code=0):
        if model is not None:
            self.write(model)
        rc, result = self.run_cli("publish", "--repository", str(self.repo), *extra)
        self.assertEqual(rc, code, result)
        return result

    def handoff(self, *extra, model=None, code=0):
        if model is not None:
            self.write(model)
        rc, result = self.run_cli("handoff", "--repository", str(self.repo), *extra)
        self.assertEqual(rc, code, result)
        return result

    def reader(self, model):
        self.write(model)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        return publisher.Reader(loaded, pack, aea_model.diagram_core(), aea_model.load_diagrams_module())


# ---------------------------------------------------------------- publish


@needs_docx
class PublishPackTest(PublishTestCase):
    def test_publish_writes_both_packs_with_every_diagram_embedded(self):
        result = self.publish(model=governed_model())
        out = self.repo / "publish"
        self.assertEqual(sorted(Path(p).name for p in result["written"]), ["Architecture-Definition-and-Roadmap.docx", "Executive-Decision-Brief.docx", "Governance-and-Change-Log.docx"])
        self.assertEqual(result["diagrams"], list(aea_model.load_diagrams_module().SLUGS))
        self.assertEqual(result["embedded"], len(result["diagrams"]))
        self.assertEqual(result["rasterizer"], ["cairosvg"])
        for slug in result["diagrams"]:
            self.assertTrue((out / "diagrams" / f"{slug}.svg").is_file(), slug)
            self.assertTrue((out / "diagrams" / f"{slug}.png").is_file(), slug)
        executive = docx.Document(str(out / "Architecture-Definition-and-Roadmap.docx"))
        self.assertEqual(len(executive.inline_shapes), len(result["diagrams"]))
        governance = docx.Document(str(out / "Governance-and-Change-Log.docx"))
        self.assertEqual(len(governance.inline_shapes), 1)  # governance and drift
        self.assertEqual(result["check"]["phase"], "ef")

    def test_executive_pack_sections_follow_the_phases_reached(self):
        result = self.publish(model=governed_model())
        sections = result["packs"]["executive"]["sections"]
        self.assertEqual(sections, ["Executive summary", "Open decisions by owner", "ARB gate readiness summary", "Baseline and target operating model", "Motivation and principles", "Capability heat map", "Value streams",
                                    "Organization, services and processes", "Applications and integration", "Deployment and trust zones",
                                    "Migration roadmap and plateaus", "Governance, waivers and change register", "Appendix: assumptions", "Appendix: rule-check findings"])
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        for expected in ("Architecture Definition and Roadmap", "Executive and architecture review board pack", "Phases E and F", "Figure 1: Operating model transition", "Figure 2: Motivation line of sight",
                         "KYC Engine", "Towards plateau", "registered trademarks of The Open Group"):
            self.assertIn(expected, text)

    def test_phase_d_model_has_no_migration_or_governance_and_skips_the_governance_pack(self):
        result = self.publish(model=phase_d_model())
        self.assertEqual(list(result["packs"]), ["executive", "brief"])
        self.assertIn("governance pack was not written", " ".join(result["notices"]))
        sections = result["packs"]["executive"]["sections"]
        self.assertIn("Deployment and trust zones", sections)
        self.assertNotIn("Migration roadmap and plateaus", sections)
        self.assertNotIn("Governance, waivers and change register", sections)
        self.assertEqual(result["check"]["phase"], "d")

    def test_asking_for_the_governance_pack_alone_writes_it_even_when_empty(self):
        result = self.publish("--pack", "governance", model=phase_d_model())
        self.assertEqual(list(result["packs"]), ["governance"])
        self.assertIn("No Phase G or Phase H record is in the model yet.", docx_text(self.repo / "publish" / "Governance-and-Change-Log.docx"))

    def test_open_decisions_are_grouped_by_owner_with_unowned_last(self):
        model = governed_model()
        model["strategy"].setdefault("open_questions", []).append({"about": "cap-kyc", "question": "Who funds the KYC uplift?"})
        r = self.reader(model)
        check = {"phase": "ef", "counts": {"error": 0, "warning": 0}, "findings": [], "gaps": {}}
        doc = publisher.executive_pack(r, {}, check, [])
        start = next(i for i, b in enumerate(doc.blocks) if b.kind == "h" and b.text == "Open decisions by owner")
        end = next(i for i, b in enumerate(doc.blocks) if i > start and b.kind == "h" and b.level == 1)
        owners = [b.text for b in doc.blocks[start:end] if b.kind == "h" and b.level == 2]
        self.assertEqual(owners[-1], "No owner yet")
        self.assertEqual(owners[:-1], sorted(owners[:-1], key=str.lower))
        self.assertLessEqual({"Architecture Review Board chair", "Chief Enterprise Architect"}, set(owners))
        self.assertIn("1 still need an owner", doc.text())
        self.assertIn("Not yet ready for the architecture review board", doc.text())

    def test_readiness_verdict_when_nothing_stands_in_the_way(self):
        model = governed_model()
        r = self.reader(model)
        doc = publisher.executive_pack(r, {}, {"phase": "ef", "counts": {"error": 0, "warning": 3}, "findings": [], "gaps": {}}, [])
        self.assertIn("**Ready for the architecture review board**", doc.text())

    def test_wide_diagrams_get_landscape_pages(self):
        self.publish(model=governed_model())
        sections = docx.Document(str(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")).sections
        self.assertGreater(len(sections), 1)
        self.assertTrue(any(s.page_width > s.page_height for s in sections))
        self.assertLess(sections[0].page_width, sections[0].page_height)
        self.assertLess(sections[-1].page_width, sections[-1].page_height)  # back to portrait for the appendices

    def test_schema_errors_refuse_to_publish(self):
        model = governed_model()
        model["business"]["elements"].append({"id": "Bad Id", "type": "Process"})
        result = self.publish(model=model, code=1)
        self.assertFalse(result["ok"])
        self.assertIn("schema errors", result["reason"])
        self.assertFalse((self.repo / "publish").exists())

    def test_out_and_name(self):
        out = Path(self.tmp.name) / "boardpack"
        self.publish("--out", str(out), "--name", "Northbridge onboarding", "--pack", "executive", model=governed_model())
        self.assertIn("Northbridge onboarding", docx_text(out / "Architecture-Definition-and-Roadmap.docx"))

    def test_default_model_name_comes_from_the_repository(self):
        self.write(governed_model())
        args = type("Args", (), {"name": None})
        model = aea_model.Model(self.repo)
        parent = Path(self.tmp.name).name.replace("-", " ").replace("_", " ")
        self.assertEqual(aea_model.model_label(args, model), parent[:1].upper() + parent[1:])  # `architecture` names its parent
        pilot = Path(self.tmp.name) / "PilotEnterprise"
        pilot.mkdir()
        self.assertEqual(aea_model.model_label(args, aea_model.Model(pilot, allow_missing=True)), "PilotEnterprise")


@needs_docx
class GovernancePackTest(PublishTestCase):
    def doc(self, model=None):
        r = self.reader(model or governed_model())
        return r, publisher.governance_pack(r, {}, None, [])

    def section_rows(self, doc, heading, level=1):
        blocks = doc.blocks
        start = next(i for i, b in enumerate(blocks) if b.kind == "h" and b.text == heading and b.level == level)
        for b in blocks[start + 1:]:
            if b.kind == "h" and b.level <= level:
                return []
            if b.kind == "table":
                return b.rows
        return []

    def test_records_are_classified_from_their_source(self):
        r, _ = self.doc()
        kinds = {e: rec.kind for e, rec in r.records.items()}
        self.assertEqual(kinds, {"req-ig-cc1": "Architecture contract", "con-ig-ds1": "Dispensation", "con-ig-ds2": "Dispensation",
                                 "con-ig-ds3": "Dispensation", "req-ig-ca1": "Compliance assessment", "req-ig-cr1": "Change request",
                                 "iev-ig-review": "Compliance assessment", "req-cm-hr1": "Change request"})
        self.assertEqual(r.records["req-cm-hr1"].origin, "Change Management (Phase H)")
        self.assertEqual(r.records["con-ig-ds1"].label, "DS1")

    def test_dispensations_split_by_status_and_expiry(self):
        _, doc = self.doc()
        active = [row[1] for row in self.section_rows(doc, "Active", 2)]
        inactive = [row[1] for row in self.section_rows(doc, "Not active", 2)]
        self.assertEqual(len(active), 1)
        self.assertIn("`con-ig-ds1`", active[0])
        self.assertEqual(sorted(re.findall(r"`([^`]+)`", " ".join(inactive))), ["con-ig-ds2", "con-ig-ds3"])
        status = self.section_rows(doc, "Active", 2)[0][2]
        self.assertIn("status: approved", status)
        self.assertIn("expires 2999-09-30", status)

    def test_compliance_and_change_requests_carry_status_and_scope(self):
        _, doc = self.doc()
        compliance = self.section_rows(doc, "Compliance assessments")
        self.assertTrue(any("compliance: compliant with conditions" in row[3] and "KYC automation" in row[4] for row in compliance), compliance)
        changes = self.section_rows(doc, "Change requests")
        self.assertEqual({row[0] for row in changes}, {"CR1", "HR1"})
        self.assertTrue(any(row[1] == "Change Management (Phase H)" for row in changes))

    def test_drift_summary_without_and_with_a_snapshot(self):
        model = governed_model()
        model["application"]["elements"].append({"id": "app-orphan", "type": "Logical Application Component", "name": "Orphan app", "gap": "new", "source": "Information Systems Architecture, Inventory, AP9"})
        _, doc = self.doc(model)
        drift = self.section_rows(doc, "Drift summary")
        self.assertIn("`app-orphan`", drift[0][2])
        self.assertIn("No snapshot", doc.text())
        # snapshot, change the model, then publish through the CLI
        self.write(governed_model())
        code, _ = self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(self.repo / "views" / ".snapshot.json"))
        self.assertEqual(code, 0)
        self.write(model)
        self.publish("--pack", "governance")
        text = docx_text(self.repo / "publish" / "Governance-and-Change-Log.docx")
        self.assertIn("Since the snapshot", text)
        self.assertRegex(text, r"Added\n1\napp-orphan")  # Word shows ids in a code font, without backticks


@needs_docx
class PictureAndPdfFallbackTest(PublishTestCase):
    def test_no_pdf_converter_writes_docx_only_with_a_notice(self):
        result = self.publish(model=governed_model())
        self.assertIsNone(result["pdf"])
        self.assertIn("no PDF converter found", " ".join(result["notices"]))
        self.assertFalse(list((self.repo / "publish").glob("*.pdf")))
        self.assertEqual(len(list((self.repo / "publish").glob("*.docx"))), 3)

    def test_word_converter_writes_pdfs(self):
        self.patch(self.raster, {"word": True, "libreoffice": True})
        result = self.publish(model=governed_model())
        self.assertEqual(result["pdf"], "word")
        self.assertEqual(sorted(Path(p).name for p in result["written"] if p.endswith(".pdf")), ["Architecture-Definition-and-Roadmap.pdf", "Executive-Decision-Brief.pdf", "Governance-and-Change-Log.pdf"])
        self.assertNotIn("notices", result)

    def test_failing_converter_falls_back_to_the_next(self):
        def broken(pairs):
            raise OSError("Word is not licensed")
        self.patch(self.raster, {"word": True, "libreoffice": True}, converters={"word": broken, "libreoffice": fake_pdf})
        result = self.publish("--pack", "executive", model=governed_model())
        self.assertEqual(result["pdf"], "libreoffice")

    def test_every_converter_failing_keeps_the_docx(self):
        self.patch(self.raster, {"word": True, "libreoffice": False}, converters={"word": lambda pairs: None, "libreoffice": fake_pdf})
        result = self.publish("--pack", "executive", model=governed_model())
        self.assertIsNone(result["pdf"])
        self.assertIn("PDF conversion with word failed", " ".join(result["notices"]))
        self.assertTrue((self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx").is_file())

    def test_pdf_never_skips_conversion(self):
        self.patch(self.raster, {"word": True, "libreoffice": True})
        result = self.publish("--pdf", "never", "--pack", "executive", model=governed_model())
        self.assertIsNone(result["pdf"])
        self.assertNotIn("notices", result)

    def test_no_rasterizer_names_the_svg_instead(self):
        self.patch({"cairosvg": False, "browser": False, "svglib": False}, self.pdf)
        result = self.publish("--pack", "executive", "--pdf", "never", model=governed_model())
        self.assertEqual(result["embedded"], 0)
        self.assertIn("no SVG rasterizer worked", " ".join(result["notices"]))
        path = self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx"
        self.assertEqual(len(docx.Document(str(path)).inline_shapes), 0)
        text = docx_text(path)
        self.assertIn("Diagram not embedded", text)
        self.assertIn("capability-heat-map.svg", text)
        self.assertTrue((self.repo / "publish" / "diagrams" / "capability-heat-map.svg").is_file())
        self.assertFalse((self.repo / "publish" / "diagrams" / "capability-heat-map.png").exists())

    def test_rasterizer_none_is_honoured(self):
        result = self.publish("--rasterizer", "none", "--pack", "executive", "--pdf", "never", model=governed_model())
        self.assertEqual(result["embedded"], 0)
        self.assertIn("--rasterizer none", " ".join(result["notices"]))

    def test_failing_rasterizer_falls_back_and_is_not_retried(self):
        calls = []

        def broken(svg_path, png_path):
            calls.append(svg_path.name)
            raise RuntimeError("cairo library missing")
        self.patch({"cairosvg": True, "browser": True, "svglib": False}, self.pdf, renderers={"cairosvg": broken, "browser": fake_render, "svglib": fake_render})
        result = self.publish("--pack", "executive", model=governed_model())
        self.assertEqual(result["rasterizer"], ["browser"])
        self.assertEqual(result["embedded"], len(result["diagrams"]))
        self.assertEqual(len(calls), 1)

    def test_unknown_rasterizer_choice_is_refused(self):
        with self.assertRaises(publisher.PublishError):
            publisher.Rasterizer("inkscape")

    def test_svg_size_reads_width_and_height(self):
        self.assertEqual(publisher.svg_size('<svg xmlns="x" width="828" height="286" viewBox="0 0 828 286">'), (828.0, 286.0))
        self.assertEqual(publisher.svg_size('<svg viewBox="0 0 400 200">'), (400.0, 200.0))


class RealRasterizerTest(unittest.TestCase):
    """Rasterizes one real diagram with whatever this machine has (cairosvg or a headless browser); skipped without."""

    def test_a_real_rasterizer_writes_a_png(self):
        raster = publisher.Rasterizer("auto")
        raster.order = [m for m in raster.order if m in ("cairosvg", "browser")]
        if not raster.order:
            self.skipTest("neither cairosvg nor a headless Edge or Chrome is available")
        with tempfile.TemporaryDirectory() as tmp:
            svg = Path(tmp) / "d.svg"
            svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="120" height="60" viewBox="0 0 120 60"><rect width="120" height="60" fill="#dbeefc"/>'
                           '<text x="10" y="35" font-size="14">aea</text></svg>', encoding="utf-8")
            png = Path(tmp) / "d.png"
            self.assertTrue(raster(svg, png), raster.order)
            self.assertEqual(png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


# ---------------------------------------------------------------- handoff


class HandoffScopeTest(PublishTestCase):
    def test_list_names_work_packages_in_roadmap_order(self):
        result = self.handoff("--list", model=governed_model())
        self.assertEqual([w["id"] for w in result["work_packages"]], ["wp-platform", "wp-kyc"])
        self.assertEqual({w["plateau"] for w in result["work_packages"]}, {"pl-target"})

    def test_kyc_slice_holds_only_what_is_tied_to_it(self):
        r = self.reader(governed_model())
        scope = publisher.work_package_scope(r, "wp-kyc")
        ids = set(scope.ids)
        self.assertEqual(scope.deliverables, ["dlv-kyc"])
        self.assertEqual(scope.plateau, "pl-target")
        self.assertEqual(scope.gaps, ["gap-kyc"])
        self.assertEqual(set(scope.realized), {"app-kyc", "cap-kyc", "proc-check-id"})
        self.assertLessEqual({"tsvc-hosting", "data-customer", "ou-ops"}, set(scope.context))
        self.assertIn("req-mr-cutover", scope.motivation)
        self.assertEqual(set(scope.governance), {"req-ig-cc1", "con-ig-ds1", "con-ig-ds3", "req-ig-ca1", "req-ig-cr1"})
        self.assertEqual(scope.predecessors, ["wp-platform"])
        self.assertEqual(scope.carried_by, ["ou-ops"])
        for outside in ("wp-platform", "dlv-platform", "req-cm-hr1", "con-ig-ds2", "node-platform", "asvc-intake", "pl-baseline", "con-tc-residency"):
            self.assertNotIn(outside, ids, outside)
        self.assertEqual(sorted(q["about"] for q in scope.questions), sorted(q["about"] for q in r.model.open_questions if q["about"] in ids))
        self.assertIn("Is the manual fallback extended past Q3?", [q["question"] for q in scope.questions])
        self.assertNotIn("Does a second identity provider need a new ADM cycle?", [q["question"] for q in scope.questions])
        self.assertTrue(all(x["source"] in ids and x["target"] in ids for x in scope.relationships))

    def test_platform_slice_gets_its_own_constraints_and_change_requirement(self):
        r = self.reader(governed_model())
        scope = publisher.work_package_scope(r, "wp-platform")
        self.assertEqual(scope.realized, ["tsvc-hosting"])
        self.assertIn("con-tc-residency", scope.motivation)
        self.assertEqual(set(scope.governance), {"req-cm-hr1", "con-ig-ds2"})
        self.assertEqual(scope.successors, ["wp-kyc"])
        self.assertEqual(scope.events, ["iev-contract"])
        self.assertNotIn("con-ig-ds1", scope.ids)
        self.assertEqual([q["question"] for q in scope.questions], ["Does a second identity provider need a new ADM cycle?"])

    def test_principles_tied_to_the_scope_and_enterprise_wide_ones(self):
        model = governed_model()
        model["motivation"]["elements"] += [
            {"id": "pr-reuse", "type": "Principle", "name": "Reuse before build", "description": "Prefer shared services.", "source": "Architecture Principles, Application principles, PR1"},
            {"id": "pr-cloud", "type": "Principle", "name": "Cloud first", "source": "Architecture Principles, Technology principles, PR2"},
        ]
        model["motivation"]["relationships"] = model["motivation"].get("relationships", []) + [{"source": "pr-reuse", "type": "influence", "target": "req-mr-cutover"}]
        r = self.reader(model)
        scope = publisher.work_package_scope(r, "wp-kyc")
        self.assertEqual(scope.principles, ["pr-reuse"])
        text = publisher.handoff_doc(r, scope, {}, []).text()
        self.assertIn("Enterprise-wide principles that still apply: Cloud first `pr-cloud`", text)

    def test_scoped_diagrams_draw_only_the_slice(self):
        r = self.reader(governed_model())
        scope = publisher.work_package_scope(r, "wp-kyc")
        sliced = publisher.scoped_model(r.model, scope)
        self.assertEqual(set(sliced.elements), set(scope.ids))
        built = aea_model.build_diagrams(sliced, r.pack)
        self.assertTrue(built)
        everything = " ".join(d.svg + d.mermaid for d in built)
        for name in ("KYC Engine", "KYC automation"):
            self.assertIn(name, everything)
        for name in ("Hosting live", "Container Runtime", "Application Intake", "Onboarding supports a second identity provider", "Legacy batch export tolerated"):
            self.assertNotIn(name, everything)

    def test_non_functional_and_compliance_attributes_are_pulled_out(self):
        r = self.reader(governed_model())
        rows = publisher.nfr_rows(r, publisher.work_package_scope(r, "wp-kyc"))
        keys = {row[1]: row[2] for row in rows}
        self.assertEqual(keys.get("pci"), "true")
        self.assertEqual(keys.get("classification"), "confidential")
        self.assertEqual(keys.get("latency_ms"), "200")  # on the flow from the KYC Engine to a neighbour
        model = governed_model()
        next(x for x in model["technology"]["relationships"] if x["target"] == "sys-runtime")["attributes"] = {"availability": "99.9%"}
        r = self.reader(model)
        self.assertNotIn("availability", {row[1] for row in publisher.nfr_rows(r, publisher.work_package_scope(r, "wp-kyc"))})  # two steps away

    def test_unknown_or_missing_work_packages_are_refused(self):
        self.handoff("--work-package", "wp-nope", model=governed_model(), code=2)
        self.handoff("--work-package", "app-kyc", code=2)
        self.handoff("--all", model=phase_d_model(), code=2)
        self.assertEqual(self.handoff("--list", model=phase_d_model())["work_packages"], [])

    def test_one_of_work_package_all_or_list_is_required(self):
        self.write(governed_model())
        with self.assertRaises(SystemExit):
            self.run_cli("handoff", "--repository", str(self.repo))


class HandoffFilesTest(PublishTestCase):
    def test_markdown_handoff_is_complete_and_llm_ready(self):
        result = self.handoff("--work-package", "wp-kyc", "--markdown-only", model=governed_model())
        folder = self.repo / "handoff" / "wp-kyc"
        self.assertEqual([Path(p).name for p in result["written"]], ["Handoff-wp-kyc.md"])
        text = (folder / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        for heading in ("# Handoff: KYC automation", "## Who takes what", "## Purpose and placement", "## Gaps it closes", "## Target-state elements it realizes",
                        "## Neighbouring elements", "## Requirements, constraints and motivation", "### Non-functional and compliance attributes", "## Principles",
                        "## Governance: dispensations, contracts and change requests", "## Open decisions in scope", "## Assumptions to confirm",
                        "## Relationships in scope", "## Diagrams of this scope", "## Boundary", "## Scope manifest"):
            self.assertIn(heading + "\n", text)
        for who in ("Sofia, the Product Owner", "Winston, the Solution Architect", "Amelia, the Developer", "`bmad-agent-po`", "`bmad-agent-dev`"):
            self.assertIn(who, text)
        self.assertIn("work_package: wp-kyc\nplateau: pl-target\ndeliverables: [dlv-kyc]", text)
        self.assertIn("```mermaid", text)
        self.assertIn("Generated by `aea_model.py handoff`", text)
        self.assertNotIn("Hosting live", text)
        self.assertNotIn("Legacy batch export tolerated", text)
        self.assertIn("Paper forms accepted `con-ig-ds3`", text)  # lapsed dispensation, named for history only
        self.assertIn("Dispensations no longer active", text)
        for picture in re.findall(r"\]\((diagrams/[^)]+\.svg)\)", text):
            self.assertTrue((folder / picture).is_file(), picture)
        self.assertFalse(list(folder.glob("*.docx")))
        self.assertFalse(list((folder / "diagrams").glob("*.png")))

    @needs_docx
    def test_docx_and_pdf_handoffs_for_every_work_package(self):
        self.patch(self.raster, {"word": True, "libreoffice": False})
        result = self.handoff("--all", model=governed_model())
        self.assertEqual(sorted(result["handoffs"]), ["wp-kyc", "wp-platform"])
        self.assertEqual(result["pdf"], "word")
        for wp in ("wp-kyc", "wp-platform"):
            folder = self.repo / "handoff" / wp
            for ext in (".md", ".docx", ".pdf"):
                self.assertTrue((folder / f"Handoff-{wp}{ext}").is_file(), (wp, ext))
            document = docx.Document(str(folder / f"Handoff-{wp}.docx"))
            self.assertEqual(len(document.inline_shapes), len(result["handoffs"][wp]["diagrams"]))
            self.assertNotIn("Scope manifest\nwork_package", docx_text(folder / f"Handoff-{wp}.docx"))  # the manifest is for Markdown readers
        self.assertIn("governance-and-drift", result["handoffs"]["wp-kyc"]["diagrams"])

    def test_without_python_docx_the_markdown_is_still_written(self):
        with mock.patch.object(publisher, "docx_available", lambda: False):
            result = self.handoff("--work-package", "wp-kyc", model=governed_model())
        self.assertEqual([Path(p).name for p in result["written"]], ["Handoff-wp-kyc.md"])
        self.assertIn("python-docx is not installed", " ".join(result["notices"]))
        with mock.patch.object(publisher, "docx_available", lambda: False):
            self.publish(code=2)

    def test_markdown_escapes_table_cells(self):
        doc = publisher.Doc("T", "", [], "t")
        doc.table(["A|B", "C"], [["x|y", "line\nbreak"]])
        self.assertIn("| A\\|B | C |", publisher.to_markdown(doc))
        self.assertIn("| x\\|y | line break |", publisher.to_markdown(doc))


# ---------------------------------------------------------------- engine, registration and trademarks


class EngineHelpersTest(PublishTestCase):
    def test_latest_phase_follows_the_layers_held(self):
        pack = aea_model.load_pack(None)
        for model, phase in ((governed_model(), "ef"), (phase_d_model(), "d"), (base.valid_model(), "b")):
            self.write(model)
            self.assertEqual(aea_model.latest_phase(aea_model.Model(self.repo), pack), phase)
        self.write({"motivation": {"layer": "motivation", "elements": []}})
        self.assertEqual(aea_model.latest_phase(aea_model.Model(self.repo), pack), "preliminary")

    def test_diff_still_reports_through_state_changes(self):
        self.write(phase_ef_model())
        snap = Path(self.tmp.name) / "snap.json"
        self.run_cli("snapshot", "--repository", str(self.repo), "--out", str(snap))
        self.write(governed_model())
        code, result = self.run_cli("diff", "--repository", str(self.repo), "--since", str(snap), "--phase", "g")
        self.assertEqual(code, 0)
        self.assertIn("con-ig-ds1", [e["id"] for e in result["added"]])
        self.assertEqual(result["added_outside_phase"], [])

    def test_module_ships_the_publisher_and_vijay_offers_it(self):
        manifest = tomllib.loads((ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml").read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_publish.py", manifest["scripts"])
        menu = {m["code"]: m for m in tomllib.loads((ROOT / "skills" / "aea" / "aea-agent-chief-architect" / "customize.toml").read_text(encoding="utf-8"))["agent"]["menu"]}
        self.assertIn("publish --repository", menu["PK"]["prompt"])
        self.assertIn("handoff --list", menu["HO"]["prompt"])
        vijay = (ROOT / "skills" / "aea" / "aea-agent-chief-architect" / "SKILL.md").read_text(encoding="utf-8")
        for text in ("views/diagrams.html", "offer PK", "offer HO", "aea_model.py\" handoff --work-package"):
            self.assertIn(text, vijay)
        for skill in ("aea-preliminary", "aea-phase-a-vision", "aea-phase-b-biz-arch", "aea-phase-c-info-systems", "aea-phase-d-tech-arch",
                      "aea-phase-ef-migration", "aea-phase-g-governance", "aea-phase-h-change-mgmt"):
            self.assertIn("views/diagrams.html", (ROOT / "skills" / "aea" / skill / "SKILL.md").read_text(encoding="utf-8"), skill)
        self.assertIn("handoff --work-package", (ROOT / "skills" / "aea" / "aea-phase-ef-migration" / "SKILL.md").read_text(encoding="utf-8"))
        for skill in ("aea-phase-g-governance", "aea-phase-h-change-mgmt"):
            self.assertIn("publish --pack governance", (ROOT / "skills" / "aea" / skill / "SKILL.md").read_text(encoding="utf-8"), skill)

    def test_script_header_installs_python_docx_for_uv(self):
        header = (SCRIPTS / "aea_model.py").read_text(encoding="utf-8").split("# ///", 2)[1]
        self.assertIn("python-docx", header)


class PublishTrademarkTest(PublishTestCase):
    def test_publisher_source_and_help_use_marks_as_adjectives(self):
        source = (SCRIPTS / "aea_publish.py").read_text(encoding="utf-8").replace("TOGAF® and ArchiMate® are registered trademarks", "")
        self.assertEqual(TRADEMARK_MISUSE.findall(source), [])
        doc = aea_model.__doc__.replace("TOGAF® and ArchiMate® are registered trademarks", "")
        self.assertEqual(TRADEMARK_MISUSE.findall(doc), [])

    @needs_docx
    def test_generated_packs_and_handoffs_use_marks_as_adjectives(self):
        self.publish(model=governed_model())
        self.handoff("--all")
        texts = {p.name: docx_text(p) for p in (self.repo / "publish").glob("*.docx")}
        texts |= {p.name: docx_text(p) for p in (self.repo / "handoff").rglob("*.docx")}
        texts |= {p.name: p.read_text(encoding="utf-8") for p in (self.repo / "handoff").rglob("*.md")}
        texts |= {p.name: p.read_text(encoding="utf-8") for p in (self.repo / "publish" / "diagrams").glob("*.svg")}
        self.assertGreaterEqual(len(texts), 15)
        for name, text in texts.items():
            self.assertEqual(TRADEMARK_MISUSE.findall(text.replace("TOGAF® and ArchiMate® are registered trademarks", "")), [], name)
        self.assertIn("TOGAF® and ArchiMate® are registered trademarks of The Open Group", texts["Architecture-Definition-and-Roadmap.docx"])

    def test_new_readme_and_skill_text_use_marks_as_adjectives(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8") + "\n" + (ROOT / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        for line in readme.splitlines():
            if any(k in line for k in ("`publish", "`handoff", "`PK`", "`HO`", "**Publish:**", "**Hand off:**")):
                self.assertEqual(TRADEMARK_MISUSE.findall(line), [], line)
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split("Milestone 3", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(TRADEMARK_MISUSE.findall(changelog), [])


if __name__ == "__main__":
    unittest.main()
