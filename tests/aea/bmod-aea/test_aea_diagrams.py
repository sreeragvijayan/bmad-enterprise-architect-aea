# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v1.1 Milestone 2: phase-appropriate diagrams (`aea_diagrams.py`, written by `aea_model.py render`).
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import copy
import re
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_model_phase_d import phase_d_model  # noqa: E402
from test_aea_model_phase_gh import phase_h_model  # noqa: E402
from test_aea_model_phase_c import phase_c_model  # noqa: E402
from test_aea_model_phase_ef import phase_ef_model  # noqa: E402

aea_model = base.aea_model
diagrams = aea_model.load_diagrams_module()
ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "aea" / "bmod-aea" / "scripts"
EXAMPLES = [ROOT / "examples" / "messy-memo" / "architecture", ROOT / "examples" / "northbridge-business-architecture" / "architecture"]
SVG_NS = "{http://www.w3.org/2000/svg}"
PHASE_B = ["motivation-line-of-sight", "scope-and-context", "capability-heat-map", "value-stream-flow"]
ALL = list(diagrams.SLUGS)


def element(model, eid):
    return next(el for layer in model.values() for el in layer.get("elements", []) if el["id"] == eid)


def svg_texts(svg: str) -> list[str]:
    """Visible text of an SVG: <text> contents, without the <title> tooltips."""
    root = ET.fromstring(svg)
    out = []
    for node in root.iter(f"{SVG_NS}text"):
        out.append("".join([node.text or ""] + [child.tail or "" for child in node]).strip())
    return out


def mermaid_labels(mermaid: str) -> list[str]:
    return re.findall(r'\["([^"]*)"\]', mermaid) + re.findall(r'>"([^"]*)"\]', mermaid) + re.findall(r"\|([^|]*)\|", mermaid)


class DiagramTest(unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "architecture"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, model=None, *extra):
        if model is not None:
            self.write(model)
        code, result = self.run_cli("render", "--repository", str(self.repo), *extra)
        self.assertEqual(code, 0, result)
        return result

    def built(self, model) -> dict:
        self.write(model)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        return {d.slug: d for d in aea_model.build_diagrams(loaded, pack)}


# ---------------------------------------------------------------- phase gating and files


class PhaseGatingTest(DiagramTest):
    def test_motivation_only_model_draws_only_the_line_of_sight(self):
        model = {"motivation": base.valid_model()["motivation"]}
        self.assertEqual(self.render(model)["diagrams"], ["motivation-line-of-sight"])

    def test_phase_b_model_draws_preliminary_to_phase_b_diagrams(self):
        self.assertEqual(self.render(base.valid_model())["diagrams"], PHASE_B)

    def test_phase_c_adds_the_application_flow(self):
        self.assertEqual(self.render(phase_c_model())["diagrams"], PHASE_B + ["application-integration-flow"])

    def test_phase_d_adds_the_deployment_topology(self):
        self.assertEqual(self.render(phase_d_model())["diagrams"], PHASE_B + ["application-integration-flow", "deployment-and-trust-zones"])

    def test_phases_e_to_h_add_plateaus_roadmap_and_governance(self):
        self.assertEqual(self.render(phase_ef_model())["diagrams"], ALL)
        self.assertEqual(self.render(phase_h_model())["diagrams"], ALL)

    def test_render_writes_mermaid_svg_markdown_and_html(self):
        result = self.render(phase_ef_model())
        views = self.repo / "views"
        for slug in result["diagrams"]:
            for ext in (".mmd", ".svg"):
                path = views / "diagrams" / f"{slug}{ext}"
                self.assertIn(str(path), result["written"])
                self.assertNotIn(b"\r", path.read_bytes(), path)
        markdown = (views / "diagrams.md").read_text(encoding="utf-8")
        for slug in result["diagrams"]:
            self.assertIn(f"![", markdown)
            self.assertIn(f"(diagrams/{slug}.svg)", markdown)
            self.assertIn(f"(diagrams/{slug}.mmd)", markdown)
        self.assertEqual(markdown.count("```mermaid"), len(result["diagrams"]))
        self.assertIn(aea_model.GENERATED_NOTE.format(command="render"), markdown)
        page = (views / "diagrams.html").read_text(encoding="utf-8")
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertEqual(page.count("<svg "), len(result["diagrams"]))
        self.assertNotIn("<script", page)
        self.assertNotIn("http://", page.replace("http://www.w3.org/2000/svg", ""))
        self.assertNotIn("https://", page)

    def test_markdown_anchors_match_headings(self):
        self.render(phase_ef_model())
        markdown = (self.repo / "views" / "diagrams.md").read_text(encoding="utf-8")
        headings = {diagrams.slugify(h) for h in re.findall(r"^## (.+)$", markdown, re.M)}
        self.assertEqual(set(re.findall(r"\]\(#([a-z0-9-]+)\)", markdown)), headings)

    def test_no_diagrams_flag_writes_views_only(self):
        result = self.render(phase_ef_model(), "--no-diagrams")
        self.assertNotIn("diagrams", result)
        self.assertFalse((self.repo / "views" / "diagrams").exists())
        self.assertFalse((self.repo / "views" / "diagrams.md").exists())
        self.assertTrue((self.repo / "views" / "roadmap.md").exists())

    def test_rendering_is_byte_for_byte_repeatable(self):
        self.render(phase_h_model())
        folder = self.repo / "views"
        first = {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        self.render()
        self.assertEqual(first, {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()})

    def test_stale_diagrams_are_removed_and_other_files_kept(self):
        self.render(phase_ef_model())
        keep = self.repo / "views" / "diagrams" / "my-sketch.svg"
        keep.write_text("<svg/>", encoding="utf-8")
        result = self.render(base.valid_model())
        self.assertEqual(result["diagrams"], PHASE_B)
        left = sorted(p.name for p in (self.repo / "views" / "diagrams").iterdir())
        self.assertEqual(left, sorted([f"{s}.{e}" for s in PHASE_B for e in ("mmd", "svg")] + ["my-sketch.svg"]))

    def test_empty_model_writes_no_diagram_pages(self):
        self.render(phase_ef_model())
        empty = {layer: {"layer": layer, "elements": [], "relationships": [], "open_questions": []} for layer in ("motivation", "strategy")}
        self.assertEqual(self.render(empty)["diagrams"], [])
        self.assertFalse((self.repo / "views" / "diagrams.md").exists())
        self.assertFalse((self.repo / "views" / "diagrams.html").exists())

    def test_missing_diagram_module_still_renders_views(self):
        saved = aea_model.DIAGRAMS_SCRIPT
        aea_model.load_diagrams_module.cache_clear()
        try:
            aea_model.DIAGRAMS_SCRIPT = Path(self.tmp.name) / "absent.py"
            result = self.render(base.valid_model())
            self.assertRegex(result["notice"], r"^absent\.py is not beside aea_model\.py; diagrams were not written$")
            self.assertNotIn("diagrams", result)
            self.assertTrue((self.repo / "views" / "capability-map.md").exists())
            self.assertEqual(aea_model.build_diagrams(*reversed(aea_model.load(str(self.repo), None)[:2])), [])
        finally:
            aea_model.DIAGRAMS_SCRIPT = saved
            aea_model.load_diagrams_module.cache_clear()

    def test_pack_view_may_not_take_the_diagrams_page_name(self):
        with self.assertRaises(aea_model.InputError):
            aea_model.parse_views([{"file": "diagrams.md", "kind": "catalog", "title": "x", "rows": ["Goal"], "columns": [{"heading": "Name", "field": "name"}]}], Path("pack.yaml"))

    def test_module_ships_with_the_checker(self):
        import tomllib
        manifest = tomllib.loads((SCRIPTS.parent / "bmod.toml").read_text(encoding="utf-8"))
        self.assertIn("scripts/aea_diagrams.py", manifest["bmod"]["scripts"])
        self.assertNotRegex((SCRIPTS / "aea_diagrams.py").read_text(encoding="utf-8"), r"(?m)^\s*(?:import|from)\s+(?:yaml|aea_model)\b")


# ---------------------------------------------------------------- output formats


class FormatTest(DiagramTest):
    def test_every_svg_is_well_formed_and_self_contained(self):
        for slug, d in self.built(phase_h_model()).items():
            root = ET.fromstring(d.svg)
            self.assertEqual(root.tag, f"{SVG_NS}svg", slug)
            self.assertEqual(root.get("role"), "img")
            self.assertIsNotNone(root.find(f"{SVG_NS}title"), slug)
            width, height = int(root.get("width")), int(root.get("height"))
            self.assertEqual(root.get("viewBox"), f"0 0 {width} {height}")
            self.assertNotRegex(d.svg, r"<(?:script|image|foreignObject)\b|href=", slug)
            marker_ids = {m.get("id") for m in root.iter(f"{SVG_NS}marker")}
            self.assertTrue(all(i.startswith(f"{slug}-") for i in marker_ids), slug)
            for ref in re.findall(r"url\(#([^)]+)\)", d.svg):
                self.assertIn(ref, marker_ids, slug)

    def test_mermaid_is_structurally_valid(self):
        for slug, d in self.built(phase_h_model()).items():
            lines = d.mermaid.splitlines()
            self.assertIn(lines[0], ("flowchart LR", "flowchart TB", "gantt"), slug)
            if lines[0] == "gantt":
                continue
            self.assertEqual(sum(1 for l in lines if l.strip().startswith("subgraph ")), sum(1 for l in lines if l.strip() == "end"), slug)
            defined = set(re.findall(r"^\s*([A-Za-z0-9_]+)(?:\[|>)", d.mermaid, re.M)) | set(re.findall(r"^\s*subgraph ([A-Za-z0-9_]+)\[", d.mermaid, re.M))
            for a, b in re.findall(r"^\s*([A-Za-z0-9_]+) (?:-->|-\.->|==>)(?:\|[^|]*\|)? ([A-Za-z0-9_]+)\s*$", d.mermaid, re.M):
                self.assertIn(a, defined, f"{slug}: {a}")
                self.assertIn(b, defined, f"{slug}: {b}")
            for members in re.findall(r"^\s*class ([A-Za-z0-9_,]+) (?:c\d+|tier[A-Z][a-z]+)$", d.mermaid, re.M):
                for member in members.split(","):
                    self.assertIn(member, defined, f"{slug}: {member}")
            for label in mermaid_labels(d.mermaid):
                self.assertNotIn('"', label, slug)

    def test_dark_fills_get_white_text_in_mermaid(self):
        mermaid = self.built(base.valid_model())["value-stream-flow"].mermaid
        self.assertIn("fill:#334e68,stroke:#334e68,color:#ffffff", mermaid)
        self.assertEqual(diagrams.text_on("#ffffff"), diagrams.INK)

    def test_awkward_names_are_escaped(self):
        model = base.valid_model()
        element(model, "cap-kyc")["name"] = 'Identity "Verify" <KYC> & #1 | checks'
        found = self.built(model)
        svg, mermaid = found["capability-heat-map"].svg, found["capability-heat-map"].mermaid
        self.assertIn('Identity "Verify" <KYC> & #1 | checks', " ".join(svg_texts(svg)))  # parsed back from escaped XML
        self.assertIn("Identity #quot;Verify#quot; #lt;KYC#gt; & #35;1 #124; checks", mermaid)

    def test_wrap_and_clip(self):
        self.assertEqual(diagrams.wrap("Customer Identity Management", 12), ["Customer", "Identity", "Management"])
        self.assertEqual(diagrams.wrap("one two three four", 7, 2), ["one two", "three…"])
        self.assertEqual(diagrams.wrap("Supercalifragilistic", 8), ["Superca-", "lifragi-", "listic"])
        self.assertEqual(diagrams.clip("abcdefghij", 5), "abcd…")


# ---------------------------------------------------------------- labels


class LabelTest(DiagramTest):
    def test_primary_labels_are_display_names_not_ids(self):
        model = phase_h_model()
        ids = {el["id"] for layer in model.values() for el in layer.get("elements", [])}
        for slug, d in self.built(model).items():
            visible = " ".join(svg_texts(d.svg)) + " " + " ".join(mermaid_labels(d.mermaid))
            leaked = sorted(i for i in ids if re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", visible))
            self.assertEqual(leaked, [], slug)

    def test_ids_stay_available_as_tooltips(self):
        d = self.built(base.valid_model())["capability-heat-map"]
        self.assertIn("<title>Identity Verification (Business Capability, id cap-kyc)</title>", d.svg)

    def test_element_without_name_gets_a_readable_label(self):
        model = base.valid_model()
        del element(model, "cap-kyc")["name"]
        self.write(model)
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        ctx = diagrams.Context(loaded, pack, aea_model.diagram_core())
        self.assertEqual(ctx.name("cap-kyc"), "Cap kyc")


# ---------------------------------------------------------------- Preliminary and Phase A


class PhaseADiagramTest(DiagramTest):
    def test_line_of_sight_runs_driver_goal_objective_capability(self):
        d = self.built(base.valid_model())["motivation-line-of-sight"]
        texts = svg_texts(d.svg)
        for heading in ("Drivers and assessments", "Goals", "Objectives", "Capabilities"):
            self.assertIn(heading, texts)
        self.assertLess(texts.index("Drivers and assessments"), texts.index("Goals"))
        self.assertIn("n_drv_churn -.-> n_goal_growth", d.mermaid)
        self.assertIn("n_obj_faster -.-> n_goal_growth", d.mermaid)
        self.assertIn("n_cap_onboarding -.-> n_obj_faster", d.mermaid)
        self.assertIn("measures: 90% within 24h", " ".join(texts))

    def test_line_of_sight_falls_back_to_top_level_capabilities(self):
        model = base.valid_model()
        model["strategy"]["relationships"] = [r for r in model["strategy"]["relationships"] if r["target"] != "obj-faster"]
        mermaid = self.built(model)["motivation-line-of-sight"].mermaid
        self.assertIn('n_cap_onboarding["Customer Onboarding', mermaid)
        self.assertNotIn("n_cap_kyc[", mermaid)

    def test_scope_shows_top_level_capabilities_and_streams(self):
        d = self.built(base.valid_model())["scope-and-context"]
        texts = svg_texts(d.svg)
        for item in ("Capabilities in scope", "Value streams", "Organization units", "Customer Onboarding", "Acquire Customer", "Retail Banking"):
            self.assertIn(item, texts)
        self.assertNotIn("Apply", texts)  # a stage, not a stream
        self.assertNotIn("Identity Verification", texts)  # a child capability


# ---------------------------------------------------------------- Phase B


class PhaseBDiagramTest(DiagramTest):
    def test_heat_map_colours_by_maturity_gap_and_shows_owner(self):
        model = base.valid_model()
        element(model, "cap-onboarding")["attributes"] = {"baseline_maturity": 1, "target_maturity": 4}
        element(model, "cap-kyc")["attributes"] = {"baseline_maturity": "Level 3", "target_maturity": "Level 3"}
        d = self.built(model)["capability-heat-map"]
        texts = " ".join(svg_texts(d.svg))
        self.assertIn("maturity 1 → 4", texts)
        self.assertIn("maturity Level 3 → Level 3", texts)
        self.assertIn("owner: Retail Banking", texts)
        self.assertIn("owner: Group Operations", texts)
        self.assertRegex(d.svg, r'<title>Customer Onboarding \(Business Capability, id cap-onboarding\)</title><rect [^>]*fill="#f9c0c0"')
        self.assertRegex(d.svg, r'<title>Identity Verification \(Business Capability, id cap-kyc\)</title><rect [^>]*fill="#d3f0dc"')
        self.assertIn("Maturity gap of 3 or more levels", texts)
        self.assertIn("At or above target maturity", texts)
        self.assertNotIn("Maturity not rated", texts)
        self.assertIn("classDef c0 fill:#f9c0c0", d.mermaid)

    def test_heat_bands(self):
        self.write(base.valid_model())
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        ctx = diagrams.Context(loaded, pack, aea_model.diagram_core())
        for baseline, target, band in ((None, 3, "unrated"), (3, 2, "0"), (2, 3, "1"), (2, 4, "2"), (1, 5, "3"), ("2.5", "4", "2"), (True, 3, "unrated")):
            loaded.elements["cap-kyc"]["attributes"] = {"baseline_maturity": baseline, "target_maturity": target}
            self.assertEqual(diagrams.heat_band(ctx, "cap-kyc"), band, (baseline, target))

    def test_heat_map_nests_children_under_their_top_level_capability(self):
        d = self.built(base.valid_model())["capability-heat-map"]
        texts = svg_texts(d.svg)
        self.assertEqual(texts.count("Customer Onboarding"), 2)  # column heading and its own card
        self.assertGreater(texts.index("Identity Verification"), texts.index("Customer Onboarding"))
        self.assertIn('subgraph g1["Customer Onboarding"]', d.mermaid)

    def test_eliminated_capability_is_dashed_and_badged(self):
        model = base.valid_model()
        element(model, "cap-kyc")["gap"] = "eliminated"
        d = self.built(model)["capability-heat-map"]
        self.assertRegex(d.svg, r'id cap-kyc\)</title><rect [^>]*stroke-dasharray="5 3"')
        self.assertIn("eliminated", svg_texts(d.svg))
        self.assertIn("Being eliminated", svg_texts(d.svg))

    def test_value_stream_stages_in_order_with_enabling_capabilities(self):
        model = base.valid_model()
        element(model, "vs-acquire-apply")["order"], element(model, "vs-acquire-verify")["order"] = 2, 1
        d = self.built(model)["value-stream-flow"]
        texts = svg_texts(d.svg)
        self.assertIn("Acquire Customer", texts)
        self.assertLess(texts.index("1. Verify"), texts.index("2. Apply"))
        self.assertIn("n_vs_acquire_verify --> n_vs_acquire_apply", d.mermaid)
        self.assertIn("n_cap_kyc -.->|serves| n_vs_acquire_verify", d.mermaid)
        self.assertIn("n_cap_onboarding -.->|serves| n_vs_acquire_apply", d.mermaid)

    def test_stage_attributes_become_the_stage_note(self):
        model = base.valid_model()
        element(model, "vs-acquire-apply")["attributes"] = {"stakeholders": ["Applicant"]}
        self.assertIn("stakeholders: Applicant", svg_texts(self.built(model)["value-stream-flow"].svg))


# ---------------------------------------------------------------- Phases C and D


class PhaseCDDiagramTest(DiagramTest):
    def test_application_flow_lays_out_flows_and_data_access(self):
        model = phase_c_model()
        model["application"]["relationships"].append({"source": "app-portal", "type": "flow", "target": "app-kyc", "attributes": {"contract": "REST, JSON"}})
        d = self.built(model)["application-integration-flow"]
        texts = svg_texts(d.svg)
        self.assertIn("Data", texts)
        self.assertLess(texts.index("Onboarding Portal"), texts.index("KYC Engine"))  # upstream of the flow it starts
        self.assertIn("n_app_portal -.->|contract: REST, JSON| n_app_kyc", d.mermaid)
        self.assertIn("n_app_portal -.->|write| n_data_customer", d.mermaid)
        self.assertIn("n_app_kyc -.->|read| n_data_customer", d.mermaid)
        self.assertIn("contract: REST, JSON", texts)

    def test_flow_cycles_still_lay_out(self):
        model = phase_c_model()
        model["application"]["relationships"] += [{"source": "app-portal", "type": "flow", "target": "app-kyc"}, {"source": "app-kyc", "type": "flow", "target": "app-portal"}]
        self.assertIn("application-integration-flow", self.built(model))
        self.assertEqual(diagrams.ranks(["a", "b"], [diagrams.Edge("a", "b"), diagrams.Edge("b", "a")]), {"a": 0, "b": 1})

    def test_deployment_groups_by_trust_zone_with_contents(self):
        model = phase_d_model()
        element(model, "node-platform")["attributes"] = {"trust_zone": "Internal"}
        model["technology"]["elements"].append({"id": "node-edge", "type": "Physical Technology Component", "name": "Edge Gateway", "source": "Technology Architecture, Physical technology components, PT2", "attributes": {"zone": "DMZ"}})
        d = self.built(model)["deployment-and-trust-zones"]
        texts = " ".join(svg_texts(d.svg))
        for item in ("Zone: DMZ", "Zone: Internal", "Networks and paths", "runs: Container Runtime", "devices: Rack Server", "artifacts: Portal Image",
                     "hosts: Onboarding Portal", "provides: Application Hosting", "Data Centre LAN", "Replication Link"):
            self.assertIn(item, texts)
        self.assertNotIn("Rack Server Device", texts)  # the device sits inside its node's card
        self.assertIn("n_net_lan --> n_node_platform", d.mermaid)
        self.assertIn("n_path_link --> n_node_platform", d.mermaid)  # the path's device rolls up to its node

    def test_deployment_falls_back_to_location_then_unstated(self):
        model = phase_d_model()
        model["other"] = {"layer": "other", "elements": [{"id": "loc-dc1", "type": "Location", "name": "Data Centre One", "source": "Technology Architecture, Locations, LC1"}],
                          "relationships": [{"source": "loc-dc1", "type": "aggregation", "target": "node-platform"}]}
        texts = svg_texts(self.built(model)["deployment-and-trust-zones"].svg)
        self.assertIn("Zone: Data Centre One", texts)
        self.assertNotIn("Zone not stated", texts)
        texts = svg_texts(self.built(phase_d_model())["deployment-and-trust-zones"].svg)
        self.assertIn("Zone not stated", texts)


# ---------------------------------------------------------------- Phases E to H


class PhaseEHDiagramTest(DiagramTest):
    def test_plateaus_in_order_with_gap_status_and_gaps_crossed(self):
        d = self.built(phase_ef_model())["transition-plateaus"]
        texts = svg_texts(d.svg)
        self.assertLess(texts.index("1. Baseline"), texts.index("2. Target"))
        self.assertIn("via Manual to automated KYC", texts)
        self.assertIn("P1 ==>|Manual to automated KYC| P2", d.mermaid)
        self.assertRegex(d.svg, r'id app-kyc\)</title><rect [^>]*fill="#d3f0dc"')  # new
        self.assertRegex(d.svg, r'id proc-check-id\)</title><rect [^>]*fill="#f9d6d6"[^>]*stroke-dasharray')  # eliminated
        self.assertEqual([t for t in texts if t in ("New", "Enhanced", "Eliminated")], ["New", "Enhanced", "Eliminated"])

    def test_plateau_lists_are_capped(self):
        model = phase_ef_model()
        for i in range(diagrams.MAX_HELD + 3):
            model["motivation"]["elements"].append({"id": f"req-extra-{i}", "type": "Requirement", "name": f"Extra {i}", "source": "Migration Plan, Requirements and constraints, MR9"})
            model["implementation"]["relationships"].append({"source": "pl-target", "type": "aggregation", "target": f"req-extra-{i}"})
        texts = svg_texts(self.built(model)["transition-plateaus"].svg)
        self.assertIn("+6 more", texts)

    def test_undated_roadmap_follows_triggering(self):
        d = self.built(phase_ef_model())["migration-roadmap"]
        texts = svg_texts(d.svg)
        self.assertTrue(d.mermaid.startswith("flowchart LR"))
        self.assertIn("Towards Target", texts)
        self.assertIn("Step 2", texts)
        self.assertIn("n_wp_platform --> n_wp_kyc", d.mermaid)
        self.assertIn("n_iev_contract --> n_wp_platform", d.mermaid)
        self.assertIn("triggering", d.summary)
        bars = {m.group(1): float(m.group(2)) for m in re.finditer(r"<title>([^<:]+): delivers[^<]*</title><rect x=\"(\d+)\"", d.svg)}
        self.assertLess(bars["Hosting platform"], bars["KYC automation"])

    def test_undated_roadmap_without_triggering_steps_by_plateau(self):
        model = phase_ef_model()
        model["implementation"]["relationships"] = [r for r in model["implementation"]["relationships"] if r["type"] != "triggering" or r["source"].startswith("pl-")]
        model["implementation"]["relationships"].append({"source": "pl-target", "type": "aggregation", "target": "proc-open-account"})
        self.assertIn("one step per Plateau", self.built(model)["migration-roadmap"].summary)

    def test_dated_roadmap_is_a_gantt_chart(self):
        model = phase_ef_model()
        element(model, "wp-platform")["attributes"] = {"start": "2027-01-04", "end": "2027-03-31"}
        element(model, "wp-kyc")["attributes"] = {"start_date": "2027-04-01", "end_date": "2027-09-30"}
        element(model, "iev-contract")["attributes"] = {"date": "2026-12-15"}
        d = self.built(model)["migration-roadmap"]
        lines = d.mermaid.splitlines()
        self.assertEqual(lines[:3], ["gantt", "    title Migration roadmap", "    dateFormat YYYY-MM-DD"])
        self.assertIn("    section Towards Target", lines)
        self.assertIn("    Hosting platform :n_wp_platform, 2027-01-04, 2027-03-31", lines)
        self.assertIn("    KYC automation :n_wp_kyc, 2027-04-01, 2027-09-30", lines)
        self.assertIn("    Hosting contract signed :milestone, n_iev_contract, 2026-12-15, 0d", lines)
        texts = svg_texts(d.svg)
        self.assertIn("Jan 2027", texts)
        self.assertIn("Milestones", texts)
        self.assertIn("start", d.summary)

    def test_yaml_dates_and_partial_dates(self):
        import datetime as dt
        self.assertEqual(diagrams.as_date(dt.date(2027, 1, 2)), dt.date(2027, 1, 2))
        self.assertEqual(diagrams.as_date("2027-01-02T10:00"), dt.date(2027, 1, 2))
        self.assertIsNone(diagrams.as_date("Q1 2027"))
        model = phase_ef_model()
        element(model, "wp-platform")["attributes"] = {"start": "2027-01-04", "end": "2027-03-31"}  # wp-kyc undated
        self.assertTrue(self.built(model)["migration-roadmap"].mermaid.startswith("flowchart"))

    def test_governance_lists_conditions_change_requests_and_questions(self):
        d = self.built(phase_h_model())["governance-and-drift"]
        texts = " ".join(svg_texts(d.svg))
        for item in ("Implementation governance", "Change management", "KYC Engine logs every identity decision", "Manual fallback allowed until Q3",
                     "Onboarding supports a second identity provider", "applies to: KYC automation", "Open questions", "Is the manual fallback extended past Q3?",
                     "owner: Architecture Review Board chair", "governance conditions and dispensations"):
            self.assertIn(item, texts)
        tiles = re.findall(r'<text class="k" [^>]*>(\d+)</text>', d.svg)
        self.assertEqual(tiles[:2], ["3", "1"])  # two conditions plus the review milestone; one change requirement
        self.assertIn('subgraph g1["Summary"]', d.mermaid)

    def test_governance_reports_drift(self):
        model = phase_ef_model()
        element(model, "app-portal")["gap"] = "enhanced"  # no Work Package reaches it
        model["implementation"]["relationships"].append({"source": "pl-target", "type": "aggregation", "target": "proc-check-id"})  # eliminated yet in the target
        model["business"]["relationships"] = [r for r in model["business"]["relationships"] if not (r.get("label") == "owns" and r["target"] == "cap-kyc")]
        texts = " ".join(svg_texts(self.built(model)["governance-and-drift"].svg))
        for item in ("Not on the roadmap yet", "Onboarding Portal", "Retired but still in the target", "Check Identity", "Capabilities without an owner"):
            self.assertIn(item, texts)

    def test_long_governance_lists_continue_in_further_columns(self):
        model = phase_ef_model()
        model["implementation"]["open_questions"] = [{"about": "model", "question": f"Question {i}?"} for i in range(diagrams.LIST_ROWS + 2)]
        texts = svg_texts(self.built(model)["governance-and-drift"].svg)
        self.assertIn("Open questions (continued)", texts)
        self.assertIn("Open question without an owner", texts)


# ---------------------------------------------------------------- trademarks and examples


TRADEMARK_MISUSE = re.compile(r"\b(TOGAF|ArchiMate)\b(?!®[  ][\w(])|\b(?:TOGAF|ArchiMate)®?(?:'s|s)\b|\b(?:TOGAF|ArchiMate)®\s+(?:is|are|was|has)\b")


class TrademarkTest(DiagramTest):
    def test_generated_views_diagrams_and_export_use_marks_as_adjectives(self):
        self.render(phase_h_model())
        out = Path(self.tmp.name) / "model.xml"
        code, _ = self.run_cli("export", "--format", "archimate-xml", "--repository", str(self.repo), "--out", str(out))
        self.assertEqual(code, 0)
        files = [p for p in (self.repo / "views").rglob("*") if p.is_file() and p.suffix in (".md", ".mmd", ".svg", ".html")] + [out]
        self.assertGreater(len(files), 20)
        for path in files:
            text = path.read_text(encoding="utf-8")
            text = re.sub(r'(?:xmlns(?::\w+)?|xsi:schemaLocation)="[^"]*"|archimate-model\.xml|archimate-xml', "", text)
            self.assertEqual(TRADEMARK_MISUSE.findall(text), [], path.name)
        self.assertIn("TOGAF® gap matrix layout", (self.repo / "views" / "gap-analysis.md").read_text(encoding="utf-8"))
        self.assertIn("ArchiMate® 3.2 element types", out.read_text(encoding="utf-8"))

    def test_diagram_module_and_help_text_use_marks_as_adjectives(self):
        self.assertEqual(TRADEMARK_MISUSE.findall((SCRIPTS / "aea_diagrams.py").read_text(encoding="utf-8")), [])
        doc = aea_model.__doc__.replace("TOGAF® and ArchiMate® are registered trademarks", "")
        self.assertEqual(TRADEMARK_MISUSE.findall(doc), [])

    def test_pattern_catches_noun_use(self):
        for bad in ("export to ArchiMate.", "ArchiMate's types", "TOGAF is a standard", "the TOGAF® is", "TOGAFs"):
            self.assertTrue(TRADEMARK_MISUSE.search(bad), bad)
        for good in ("the TOGAF® Standard", "ArchiMate® 3.2 element types", "an ArchiMate® export"):
            self.assertFalse(TRADEMARK_MISUSE.search(good), good)


class ExampleDiagramsTest(unittest.TestCase):
    run_cli = base.AeaModelTest.run_cli

    def test_committed_example_diagrams_match_a_fresh_render(self):
        for example in EXAMPLES:
            with tempfile.TemporaryDirectory() as tmp:
                repo = Path(tmp) / "architecture"
                shutil.copytree(example, repo)
                code, result = self.run_cli("render", "--repository", str(repo))
                self.assertEqual(code, 0, result)
                fresh = {p.relative_to(repo / "views"): p.read_bytes() for p in (repo / "views").rglob("*") if p.is_file()}
                committed = {p.relative_to(example / "views"): p.read_bytes() for p in (example / "views").rglob("*") if p.is_file()}
                self.assertEqual(sorted(fresh), sorted(committed), example.parent.name)
                for name, data in fresh.items():
                    self.assertEqual(data, committed[name], f"{example.parent.name}: {name}")


if __name__ == "__main__":
    unittest.main()
