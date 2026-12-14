# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v2.0.0 slice 2: dual-projection viewpoints from three declarative layout engines and pluggable organization
templates. The `heatmap` (2D attribute grid with tier rules), `trace_matrix` (multi-hop relationship chain) and `swimlane`
(stage by lane, node-density cap) engines, both as presets (a capability risk heat map, a capability to enabler, L4 process
and team matrix, operating cycles) and as organization taxonomies written purely in YAML (a 3x3 application risk heat map,
a value stream to application to data entity trace, a plateau-grouped swimlane); an organization's reference .docx and
`table` viewpoints under <repository>/templates/; and work-package handoffs that stay L2-scoped and lean.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_viewpoints_templates_v2.py"""

import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import element  # noqa: E402
from test_aea_publish import PublishTestCase, docx, docx_text, governed_model, needs_docx, publisher  # noqa: E402

aea_model = base.aea_model
diagrams = aea_model.load_diagrams_module()
BOARD_SLUGS = set(diagrams.VIEWPOINT_SLUGS)


def rated_model() -> dict:
    """The governed Phase H model with the optional decision attributes: criticality and CMMI maturity on both
    capabilities, business `code`s on capabilities, processes and one application, an enabler serving each process,
    `applicability` tags on the value stream stages; plus organization attributes for custom taxonomies: application
    `business_impact` and `technical_health`, `delivery_phase` on plateau members, and applications serving the stages."""
    model = governed_model()
    element(model, "cap-onboarding").update({"code": "CAP-01", "attributes": {"criticality": "critical", "cmmi_maturity": 2}})
    element(model, "cap-kyc").update({"code": "CAP-02", "attributes": {"criticality": "High", "maturity": "defined", "delivery_phase": "run"}})
    element(model, "proc-open-account")["code"] = "PRC-4.2.1"
    element(model, "proc-check-id").update({"code": "PRC-4.2.2", "attributes": {"delivery_phase": "run"}})
    element(model, "vs-acquire-apply")["attributes"] = {"applicability": ["retail", "SME"]}
    element(model, "vs-acquire-verify")["attributes"] = {"applicability": "retail"}
    element(model, "app-portal").update({"code": "APP-07", "attributes": {"hosting": "cloud", "business_impact": "high", "technical_health": "bad"}})
    element(model, "app-kyc")["attributes"] = {"hosting": "on-premises", "business_impact": "medium", "technical_health": "good", "delivery_phase": "build"}
    element(model, "tsvc-hosting")["attributes"] = {"delivery_phase": "build", "trust_zone": "dmz"}
    model["business"]["relationships"] += [{"source": "proc-check-id", "type": "realization", "target": "cap-kyc"}]
    model["application"]["relationships"] += [{"source": "app-portal", "type": "serving", "target": "proc-open-account"},
                                              {"source": "app-kyc", "type": "serving", "target": "proc-check-id"},
                                              {"source": "app-portal", "type": "serving", "target": "vs-acquire-apply"},
                                              {"source": "app-kyc", "type": "serving", "target": "vs-acquire-verify"}]
    model["implementation"]["relationships"] += [{"source": "pl-target", "type": "aggregation", "target": "tsvc-hosting"}]
    return model


def crowded_cycle() -> dict:
    """One value stream of three stages served by 24 capabilities, each with an application: far more than one picture holds."""
    caps, apps, rels = [], [], []
    stages = [{"id": f"vs-close-s{i}", "type": "Value Stream", "name": name, "order": i, "source": "cycle",
               **({"attributes": {"applicability": "group"}} if i == 1 else {})} for i, name in enumerate(("Collect", "Reconcile", "Report"), 1)]
    for i in range(24):
        stage = stages[i % 3]["id"]
        caps.append({"id": f"cap-c{i:02d}", "type": "Business Capability", "name": f"Capability {i:02d}", "code": f"CAP-{i:02d}", "source": "cycle"})
        apps.append({"id": f"app-c{i:02d}", "type": "Logical Application Component", "name": f"System {i:02d}", "source": "cycle"})
        rels += [{"source": f"cap-c{i:02d}", "type": "serving", "target": stage}]
        rels += [{"source": f"app-c{i:02d}", "type": "realization", "target": f"cap-c{i:02d}"}]
    return {
        "strategy": {"layer": "strategy", "elements": [{"id": "vs-close", "type": "Value Stream", "name": "Record to report", "source": "cycle"}] + stages + caps,
                     "relationships": [{"source": "vs-close", "type": "composition", "target": s["id"]} for s in stages]
                     + [r for r in rels if r["type"] == "serving"]},
        "application": {"layer": "application", "elements": apps, "relationships": [r for r in rels if r["type"] == "realization"]},
    }


# Organization taxonomies, written purely in YAML: no Python knows these attributes, types or chains.
APP_RISK = """\
id: app-risk-3x3
layout: heatmap
title: Application risk heat map
type: Application Component
row_attr: business_impact
row_title: Business impact
rows: [high, medium, low]
col_attr: technical_health
col_title: Technical health
cols: [poor, fair, good]
aliases: {bad: poor, ok: fair}
tier_rules:
  - {label: Replace, style: red, when: {row: [high, medium], col: [poor]}}
  - {label: Watch, style: amber, when: {col: [fair]}}
  - {label: Healthy, style: "#d3f0dc", when: {col: [good]}}
"""

VS_APP_DATA = """\
id: stream-to-data
layout: trace_matrix
title: Value stream to application to data
root: {type: Value Stream, label: Stages, filter: {applicability: "*"}, columns: [name]}
hops:
  - {label: Applications, types: [Application Component], relationships: [serving], columns: [code, name]}
  - {label: Data entities, types: [Data Object], columns: [name, classification]}
"""

PLATEAU_LANES = """\
id: plateau-delivery
layout: swimlane
title: Plateau delivery
group_by: Plateau
stage_attr: delivery_phase
stages: [build, run]
lanes:
  - {label: Business, layer: [strategy, business]}
  - {label: Application, layer: application}
  - {label: Technology, layer: technology}
tag_attrs: [trust_zone]
max_nodes: 3
"""


class ViewpointTestCase(PublishTestCase):
    def loaded(self, model):
        self.write(model)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        return loaded, pack

    def context(self, model):
        loaded, pack = self.loaded(model)
        return diagrams.Context(loaded, pack, aea_model.diagram_core())

    def viewpoints(self, model, include=None, node_cap=None):
        loaded, pack = self.loaded(model)
        return {d.slug: d for d in diagrams.build_viewpoints(loaded, pack, aea_model.diagram_core(), include, node_cap)}

    def spec(self, text: str) -> dict:
        spec, error = diagrams.viewpoint_spec(yaml.safe_load(text), "test")
        self.assertIsNone(error)
        return spec

    def render(self, model, spec):
        return diagrams.render_viewpoint(self.context(model), spec)

    def templates(self, files: dict):
        folder = self.repo / "templates"
        for name, text in files.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return folder


HEATMAP = diagrams.preset_spec("capability-heatmap")


def by_name(grid, name):
    return next(i for i in grid["items"] if i["name"] == name)


# ---------------------------------------------------------------- layout: heatmap


class HeatmapPresetTest(ViewpointTestCase):
    def test_preset_tiers_follow_criticality_and_cmmi_maturity(self):
        tier = lambda row, col: diagrams.tier_of(HEATMAP, row, col)[0]
        self.assertEqual([tier("critical", n) for n in (1, 2, 3, 4, 5)], ["High risk", "High risk", "At risk", "Fit for purpose", "Fit for purpose"])
        self.assertEqual([tier("high", n) for n in (2, 3, 4)], ["High risk", "At risk", "Fit for purpose"])
        self.assertEqual([tier("medium", n) for n in (1, 2, 3, 5)], ["At risk", "At risk", "Fit for purpose", "Fit for purpose"])
        self.assertEqual([tier("low", n) for n in (1, 5)], ["Maintain", "Maintain"])
        self.assertEqual([tier(None, 3), tier("high", None)], ["Not rated", "Not rated"])
        self.assertEqual(diagrams.tier_of(HEATMAP, "critical", 1)[1], diagrams.STYLES["red"])

    def test_values_land_on_the_axis_by_text_alias_or_number(self):
        model = rated_model()
        element(model, "cap-onboarding")["attributes"] = {"business_criticality": "Mission critical", "cmmi_maturity": "Quantitatively managed"}
        element(model, "cap-kyc")["attributes"] = {"criticality": 3, "maturity": "level 2.7"}
        grid = diagrams.heatmap_grid(self.context(model), HEATMAP)
        self.assertEqual((by_name(grid, "CAP-01 Customer Onboarding")["row"], by_name(grid, "CAP-01 Customer Onboarding")["col"]), ("critical", 4))
        self.assertEqual((by_name(grid, "CAP-02 Identity Verification")["row"], by_name(grid, "CAP-02 Identity Verification")["col"]), ("medium", 2))
        self.assertEqual(diagrams.axis_key(9, grid["cols"], {}), 5)  # clamped to the axis

    def test_grid_places_capabilities_with_tier_counts(self):
        grid = diagrams.heatmap_grid(self.context(rated_model()), HEATMAP)
        self.assertEqual([r["value"] for r in grid["rows"]], ["critical", "high", "medium", "low"])  # no unrated row: every capability is rated
        self.assertEqual([c["label"] for c in grid["cols"]][:2], ["1. Initial", "2. Managed"])
        self.assertEqual([i["name"] for i in grid["cells"][("critical", 2)]], ["CAP-01 Customer Onboarding"])
        self.assertEqual([i["name"] for i in grid["cells"][("high", 3)]], ["CAP-02 Identity Verification"])
        self.assertEqual(grid["tiers"], {"High risk": 1, "At risk": 1, "Fit for purpose": 0, "Maintain": 0, "Not rated": 0})

    def test_heatmap_renders_deterministically(self):
        first = self.viewpoints(rated_model())["capability-risk-heatmap"]
        again = self.viewpoints(rated_model())["capability-risk-heatmap"]
        self.assertEqual((first.svg, first.mermaid), (again.svg, again.mermaid))
        for text in ("Critical", "2. Managed", "3. Defined", "CAP-01", "High risk", "At risk"):
            self.assertIn(text, first.svg)
        self.assertIn(diagrams.STYLES["red"][0], first.svg)
        self.assertIn("subgraph row_critical", first.mermaid)
        self.assertIn("2. Managed · High risk", first.mermaid)

    def test_empty_state_when_nothing_is_rated(self):
        view = self.render(governed_model(), HEATMAP)
        self.assertIn("every one sits in the Not rated cells", view.diagrams[0].summary)
        grid = view.data
        self.assertEqual((grid["rows"][-1]["value"], grid["cols"][-1]["value"]), (None, None))
        self.assertEqual(grid["tiers"]["Not rated"], len(grid["items"]))


class HeatmapCustomTaxonomyTest(ViewpointTestCase):
    def test_three_by_three_application_risk_heatmap_from_yaml(self):
        spec = self.spec(APP_RISK)
        view = self.render(rated_model(), spec)
        grid = view.data
        self.assertEqual([r["label"] for r in grid["rows"]], ["High", "Medium", "Low"])
        self.assertEqual([c["value"] for c in grid["cols"]], ["poor", "fair", "good"])
        self.assertEqual([i["name"] for i in grid["cells"][("high", "poor")]], ["APP-07 Onboarding Portal"])  # "bad" is an alias of poor
        self.assertEqual([i["name"] for i in grid["cells"][("medium", "good")]], ["KYC Engine"])
        self.assertEqual(grid["tiers"], {"Replace": 1, "Watch": 0, "Healthy": 1, "Not rated": 0})
        self.assertEqual(grid["styles"]["Healthy"], ("#d3f0dc", "#d3f0dc"))
        self.assertEqual([d.slug for d in view.diagrams], ["app-risk-3x3"])
        for text in ("Business impact", "Poor", "Replace", "Healthy"):
            self.assertIn(text, view.diagrams[0].svg + view.diagrams[0].mermaid)

    def test_axes_default_to_the_values_found_and_cells_to_a_neutral_style(self):
        spec = self.spec("title: Hosting by impact\nlayout: heatmap\ntype: Application Component\nrow_attr: business_impact\ncol_attr: hosting\n")
        grid = self.render(rated_model(), spec).data
        self.assertEqual([r["value"] for r in grid["rows"]], ["high", "medium"])
        self.assertEqual([c["value"] for c in grid["cols"]], ["cloud", "on-premises"])
        self.assertEqual({i["style"] for i in grid["items"]}, {diagrams.FILLED})


# ---------------------------------------------------------------- layout: trace_matrix


class TraceMatrixPresetTest(ViewpointTestCase):
    def test_preset_traces_capabilities_to_coded_processes_enablers_and_teams(self):
        view = self.render(rated_model(), diagrams.preset_spec("capability-enabler-matrix"))
        self.assertEqual(view.data["labels"], ["L4 processes", "Technical enablers", "Owning teams"])
        rows = {r["root"]: r["hops"] for r in view.data["rows"]}
        self.assertEqual(list(rows), ["cap-onboarding", "cap-kyc"])  # by code: CAP-01, CAP-02
        self.assertEqual(rows["cap-onboarding"][:2], [["proc-open-account"], ["app-portal"]])  # the enabler through its process
        self.assertEqual(rows["cap-kyc"][:2], [["proc-check-id"], ["app-kyc"]])
        self.assertIn("ou-retail", rows["cap-onboarding"][2])
        self.assertIn("ou-ops", rows["cap-kyc"][2])
        matrix = view.diagrams[0]
        for text in ("Capabilities", "L4 processes", "Technical enablers", "Owning teams"):
            self.assertIn(text, matrix.svg)
        for text in ("PRC-4.2.1 Open Account", "CAP-02 Identity Verification", "APP-07 Onboarding Portal", "Group Operations"):
            self.assertIn(text, matrix.mermaid)

    def test_picture_is_bounded_and_the_rest_summarized(self):
        matrix = self.viewpoints(crowded_cycle())["capability-enabler-matrix"]
        self.assertIn(f"+{24 - diagrams.TRACE_CAP} more", matrix.svg)
        self.assertIn(f"the first {diagrams.TRACE_CAP} are drawn", matrix.summary)
        view = self.render(crowded_cycle(), diagrams.preset_spec("capability-enabler-matrix", max_nodes=5))
        self.assertEqual(len(view.data["rows"]), 24)  # the table keeps them all
        self.assertIn("+19 more", view.diagrams[0].svg)


class TraceMatrixCustomTaxonomyTest(ViewpointTestCase):
    def test_value_stream_to_application_to_data_entity_from_yaml(self):
        view = self.render(rated_model(), self.spec(VS_APP_DATA))
        self.assertEqual([r["root"] for r in view.data["rows"]], ["vs-acquire-apply", "vs-acquire-verify"])  # filtered to tagged stages
        self.assertEqual([r["hops"] for r in view.data["rows"]], [[["app-portal"], ["data-customer"]], [["app-kyc"], ["data-customer"]]])
        ctx = self.context(rated_model())
        self.assertEqual(diagrams.display(ctx, "data-customer", view.data["hop_columns"][1]), "Customer confidential")
        mermaid = view.diagrams[0].mermaid
        for text in ("Stages", "Applications", "Data entities", "APP-07 Onboarding Portal", "Customer confidential"):
            self.assertIn(text, mermaid)
        self.assertNotIn("Open Account", mermaid)  # only `serving` from a stage, then any relationship to a Data Object

    def test_via_hops_and_from_choose_each_hops_sources(self):
        spec = self.spec("title: t\nlayout: trace_matrix\nroot: {type: Capability}\nhops:\n  - {label: P, types: [Business Process]}\n"
                         "  - {label: A, types: [Application Component]}\n  - {label: B, types: [Application Component], from: [root]}\n")
        rows = {r["root"]: r["hops"] for r in self.render(rated_model(), spec).data["rows"]}
        self.assertEqual(rows["cap-onboarding"], [["proc-open-account"], ["app-portal"], []])  # A from P only; B from the capability only
        self.assertEqual(rows["cap-kyc"][2], ["app-kyc"])  # realizes the capability directly


# ---------------------------------------------------------------- layout: swimlane


def element_cards(mermaid: str) -> list[str]:
    return [line.split("[", 1)[0].strip() for line in mermaid.splitlines() if line.strip().startswith("n_") and '["' in line and "__more" not in line]


class SwimlanePresetTest(ViewpointTestCase):
    def test_stages_run_left_to_right_with_business_and_system_lanes_and_tags(self):
        lanes = self.viewpoints(rated_model())["operating-cycle-swimlanes"]
        self.assertLess(lanes.svg.index("1. Apply"), lanes.svg.index("2. Verify"))
        for text in ("Capabilities and processes", "Systems and enablers", "applies to: retail, SME", "CAP-01", "KYC Engine"):
            self.assertIn(text, lanes.svg)
        self.assertIn("CAP-01 Customer Onboarding", lanes.mermaid)
        groups = diagrams.swimlane_groups(self.context(rated_model()), diagrams.preset_spec("operating-cycle"))
        verify = groups[0]["stages"][1]
        self.assertEqual(verify["cells"], [["cap-kyc"], ["app-kyc"]])

    def test_node_density_cap_summarizes_overflow_as_more(self):
        lanes = self.viewpoints(crowded_cycle())["operating-cycle-swimlanes"]
        self.assertEqual(len(element_cards(lanes.mermaid)), diagrams.SWIMLANE_CAP)
        self.assertIn(f"{diagrams.SWIMLANE_CAP} of 48 elements drawn", lanes.summary)
        self.assertIn("+N more", lanes.summary)
        self.assertIn("applies to: group", lanes.svg)
        capped = self.viewpoints(crowded_cycle(), node_cap=12)["operating-cycle-swimlanes"]
        self.assertEqual(len(element_cards(capped.mermaid)), 12)

    def test_budget_fills_every_cell_before_any_cell_gets_more(self):
        self.assertEqual(diagrams.budget([["a1", "a2", "a3"], ["b1"], [], ["d1", "d2"]], 4), [["a1", "a2"], ["b1"], [], ["d1"]])
        self.assertEqual(diagrams.budget([["a"], ["b"]], 10), [["a"], ["b"]])

    def test_each_container_gets_its_own_bounded_diagram(self):
        model = rated_model()
        model["strategy"]["elements"] += [{"id": "vs-serve", "type": "Value Stream", "name": "Serve Customer", "source": "vision 3"},
                                          {"id": "vs-serve-help", "type": "Value Stream", "name": "Help", "order": 1, "source": "vision 3"}]
        model["strategy"]["relationships"] += [{"source": "vs-serve", "type": "composition", "target": "vs-serve-help"},
                                               {"source": "cap-kyc", "type": "serving", "target": "vs-serve-help"}]
        slugs = sorted(s for s in self.viewpoints(model) if s.startswith("operating-cycle"))
        self.assertEqual(slugs, ["operating-cycle-swimlanes-vs-acquire", "operating-cycle-swimlanes-vs-serve"])


class SwimlaneCustomTaxonomyTest(ViewpointTestCase):
    def test_plateau_grouped_swimlane_staged_by_attribute_from_yaml(self):
        view = self.render(rated_model(), self.spec(PLATEAU_LANES))
        groups = {g["container"]: g["stages"] for g in view.data["groups"]}
        self.assertEqual(sorted(groups), ["pl-baseline", "pl-target"])
        self.assertEqual([(s["label"], s["cells"]) for s in groups["pl-target"]],
                         [("1. build", [[], ["app-kyc"], ["tsvc-hosting"]]), ("2. run", [["cap-kyc"], [], []])])
        self.assertEqual([(s["label"], s["cells"]) for s in groups["pl-baseline"]], [("1. run", [["proc-check-id"], [], []])])
        slugs = sorted(d.slug for d in view.diagrams)
        self.assertEqual(slugs, ["plateau-delivery-pl-baseline", "plateau-delivery-pl-target"])
        target = next(d for d in view.diagrams if d.slug.endswith("pl-target"))
        self.assertEqual(target.title, "Plateau delivery: Target")
        for text in ("Business", "Application", "Technology", "trust zone: dmz", "3 of 3 elements drawn"):
            self.assertIn(text, target.svg)

    def test_swimlane_cap_applies_per_diagram(self):
        spec = self.spec(PLATEAU_LANES.replace("max_nodes: 3", "max_nodes: 2"))
        target = next(d for d in self.render(rated_model(), spec).diagrams if d.slug.endswith("pl-target"))
        self.assertEqual(len(element_cards(target.mermaid)), 2)
        self.assertIn("2 of 3 elements drawn", target.summary)


# ---------------------------------------------------------------- specs, presets and backward compatibility


class ViewpointSpecTest(ViewpointTestCase):
    def test_presets_are_thin_configs_of_the_engines_and_can_be_overridden(self):
        self.assertEqual({diagrams.PRESETS[p]["layout"] for p in diagrams.PRESETS}, {"heatmap", "trace_matrix", "swimlane"})
        spec = self.spec("preset: capability-heatmap\nid: crit-only\nrows: [critical, high]\n")
        self.assertEqual((spec["id"], spec["layout"], spec["rows"], spec["title"]), ("crit-only", "heatmap", ["critical", "high"], "Capability risk heat map"))
        self.assertEqual(self.spec("preset: capability-risk-heatmap\n")["id"], "capability-risk-heatmap")  # by id as well

    def test_invalid_specs_are_skipped_with_a_reason(self):
        for text, reason in (("title: x\nlayout: pie\n", "unknown layout"), ("preset: radar\n", "unknown preset"),
                             ("title: x\nlayout: heatmap\nrow_attr: a\n", "needs `col_attr`"), ("title: x\nlayout: trace_matrix\nroot: {type: Capability}\n", "needs `hops`"),
                             ("title: x\nlayout: swimlane\nlanes: [{types: [Capability]}]\n", "stage_type or stage_attr"),
                             ("id: capability-heat-map\ntitle: x\nlayout: heatmap\nrow_attr: a\ncol_attr: b\n", "phase diagram"),
                             ("layout: heatmap\n", "needs a `title`"), ("title: x\nlayout: swimlane\nstage_attr: s\nlanes: [{layer: business}]\nmax_nodes: lots\n", "whole number")):
            spec, error = diagrams.viewpoint_spec(yaml.safe_load(text), "t.yaml")
            self.assertIsNone(spec, text)
            self.assertIn(reason, error)

    def test_models_without_the_new_attributes_opt_into_no_preset(self):
        self.assertEqual(self.viewpoints(governed_model()), {})
        self.assertEqual(sorted(self.viewpoints(governed_model(), include="all")), sorted(BOARD_SLUGS))
        loaded, pack = self.loaded(rated_model())
        built = [d.slug for d in diagrams.build_diagrams(loaded, pack, aea_model.diagram_core())]
        self.assertEqual(built, list(diagrams.SLUGS))  # render's diagrams are unchanged
        self.assertFalse(BOARD_SLUGS & set(built))

    def test_no_templates_folder_means_no_templates(self):
        found = publisher.organization_templates(self.repo, aea_model.diagram_core(), diagrams)
        self.assertEqual((found.folder, found.docx, found.viewpoints, found.builtin, found.notices), (None, None, [], None, []))
        self.assertEqual(publisher.organization_templates(None, aea_model.diagram_core(), diagrams).viewpoints, [])

    @needs_docx
    def test_publish_without_templates_or_attributes_is_unchanged(self):
        result = self.publish(model=governed_model())
        for key in ("viewpoints", "template", "custom_viewpoints"):
            self.assertNotIn(key, result)
        sections = result["packs"]["executive"]["sections"]
        self.assertNotIn("Decision viewpoints", sections)
        self.assertNotIn("Organization viewpoints", sections)
        self.assertEqual(docx.Document(result["packs"]["executive"]["file"]).styles["Normal"].font.name, "Calibri")


# ---------------------------------------------------------------- organization templates


VIEWPOINTS_YAML = """\
# The organization's own board views
builtin: all
node_cap: 12
viewpoints:
  - id: hosting-by-application
    title: Application hosting
    description: Where each application runs.
    filter:
      type: Application Component
      attributes:
        hosting: "*"
    columns: [name, code, "attr:hosting", owner]
    group_by: "attr:hosting"
  - title: Critical capabilities
    filter:
      layer: strategy
      attributes:
        criticality: [critical, high]
    columns: [code, name, {key: cmmi_maturity, header: CMMI}, criticality]
    sort_by: code
    packs: [executive, brief]
  - description: no title, so skipped
"""

MARKDOWN_VIEW = """\
---
id: retail-stages
title: Retail stages
filter:
  type: Value Stream
  attributes:
    applicability: retail
columns: [name, applicability]
---
Value stream stages that apply to the retail segment.
"""


def layout_views() -> dict:
    return {"views/app-risk.yaml": APP_RISK, "views/stream-to-data.yaml": VS_APP_DATA, "views/plateau.yaml": PLATEAU_LANES + "packs: [executive, governance]\n"}


class OrganizationTemplatesTest(ViewpointTestCase):
    def test_definitions_load_from_yaml_and_markdown_with_layouts(self):
        self.templates({"viewpoints.yaml": VIEWPOINTS_YAML, "views/retail.md": MARKDOWN_VIEW, "views/broken.yaml": "viewpoints: [unclosed", **layout_views()})
        found = publisher.organization_templates(self.repo, aea_model.diagram_core(), diagrams)
        self.assertEqual([(v["id"], v["layout"]) for v in found.viewpoints],
                         [("hosting-by-application", "table"), ("critical-capabilities", "table"), ("app-risk-3x3", "heatmap"),
                          ("plateau-delivery", "swimlane"), ("retail-stages", "table"), ("stream-to-data", "trace_matrix")])
        self.assertEqual((found.builtin, found.node_cap), ("all", 12))
        retail = next(v for v in found.viewpoints if v["id"] == "retail-stages")
        self.assertEqual((retail["file"], retail["description"]), ("templates/views/retail.md", "Value stream stages that apply to the retail segment."))
        self.assertEqual(found.viewpoints[1]["columns"][2], ("cmmi_maturity", "CMMI"))
        self.assertEqual(next(v for v in found.viewpoints if v["id"] == "plateau-delivery")["packs"], ["executive", "governance"])
        self.assertTrue(any("needs a `title`" in n for n in found.notices), found.notices)
        self.assertTrue(any("views/broken.yaml: invalid YAML" in n for n in found.notices), found.notices)

    def test_table_viewpoints_are_filled_deterministically_from_the_model(self):
        self.templates({"viewpoints.yaml": VIEWPOINTS_YAML, "views/retail.md": MARKDOWN_VIEW})
        r = self.reader(rated_model())
        hosting, critical, retail = publisher.organization_templates(self.repo, r.core, diagrams).viewpoints
        rows = publisher.custom_viewpoint_rows(r, hosting)
        self.assertEqual(rows, [("cloud", ["Onboarding Portal", "APP-07", "cloud", ""]), ("on-premises", ["KYC Engine", "", "on-premises", ""])])
        self.assertEqual(rows, publisher.custom_viewpoint_rows(r, hosting))
        self.assertEqual([row for _, row in publisher.custom_viewpoint_rows(r, critical)],
                         [["CAP-01", "Customer Onboarding", "2", "critical"], ["CAP-02", "Identity Verification", "", "High"]])
        self.assertEqual([row[0] for _, row in publisher.custom_viewpoint_rows(r, retail)], ["Apply", "Verify"])
        doc = publisher.Doc("t", "", [], "t")
        held = publisher.viewpoints_section(doc, r, [(d, None) for d in (hosting, critical, retail)], "Organization viewpoints", "")
        self.assertEqual([(h["id"], h["rows"]) for h in held], [("hosting-by-application", 2), ("critical-capabilities", 2), ("retail-stages", 2)])
        self.assertEqual(doc.headings(1), ["Organization viewpoints"])
        self.assertIn("cloud", doc.headings(3))

    def test_layout_sections_render_tables_and_diagrams(self):
        r = self.reader(rated_model())
        items = []
        for text in (APP_RISK, VS_APP_DATA, PLATEAU_LANES):
            d, _ = publisher.viewpoint_definition(yaml.safe_load(text), "t", diagrams)
            items.append((d, diagrams.render_viewpoint(r.ctx, d["spec"])))
        doc = publisher.Doc("t", "", [], "t")
        held = publisher.viewpoints_section(doc, r, items, "Organization viewpoints", "")
        self.assertEqual([(h["layout"], h["rows"], len(h["diagrams"])) for h in held], [("heatmap", 2, 1), ("trace_matrix", 2, 1), ("swimlane", 4, 2)])
        tables = [b for b in doc.blocks if b.kind == "table"]
        self.assertEqual(tables[0].headers, ["Business impact", "Poor", "Fair", "Good"])
        self.assertEqual(tables[1].rows[0], ["APP-07 Onboarding Portal", "High", "Poor", "Replace", "no owner"])
        self.assertEqual(tables[2].headers, ["Stages", "Applications", "Data entities"])
        self.assertEqual(tables[3].headers, ["Group", "Stage", "Tags", "Business", "Application", "Technology"])
        self.assertEqual(sum(1 for b in doc.blocks if b.kind == "diagram"), 4)

    def test_docx_template_is_found_by_name_then_first_docx(self):
        folder = self.repo / "templates"
        folder.mkdir()
        self.assertIsNone(publisher.find_docx_template(folder))
        (folder / "~$lock.docx").write_bytes(b"lock")
        (folder / "b-house.docx").write_bytes(b"x")
        (folder / "a-house.docx").write_bytes(b"x")
        self.assertEqual(publisher.find_docx_template(folder).name, "a-house.docx")
        (folder / "reference.docx").write_bytes(b"x")
        self.assertEqual(publisher.find_docx_template(folder).name, "reference.docx")

    @needs_docx
    def test_open_document_falls_back_cleanly_on_an_unreadable_template(self):
        bad = self.repo / "bad.docx"
        bad.write_bytes(b"not a word file")
        document, used, notice = publisher.open_document(bad)
        self.assertFalse(used)
        self.assertIn("could not be read", notice)
        self.assertIn("Normal", [s.name for s in document.styles])
        self.assertEqual(publisher.open_document(None)[1:], (False, None))


@needs_docx
class PublishWithTemplatesTest(ViewpointTestCase):
    def reference_docx(self, path: Path):
        """An organization template: Georgia body text, a header, sample body text to drop, and no List Bullet style."""
        document = docx.Document()
        document.styles["Normal"].font.name = "Georgia"
        document.sections[0].header.paragraphs[0].text = "ACME Confidential"
        document.add_paragraph("TEMPLATE SAMPLE TEXT")
        bullet = document.styles["List Bullet"].element
        bullet.getparent().remove(bullet)
        path.parent.mkdir(parents=True, exist_ok=True)
        document.save(str(path))

    def test_publish_uses_the_reference_template_presets_and_organization_layouts(self):
        self.reference_docx(self.repo / "templates" / "reference.docx")
        self.templates({"viewpoints.yaml": VIEWPOINTS_YAML, "views/retail.md": MARKDOWN_VIEW, **layout_views()})
        result = self.publish(model=rated_model())
        self.assertEqual(result["template"], "templates/reference.docx")
        self.assertEqual(result["diagrams"], list(diagrams.SLUGS))  # the phase diagrams are unchanged
        self.assertEqual(result["viewpoints"][:3], ["capability-risk-heatmap", "capability-enabler-matrix", "operating-cycle-swimlanes"])
        self.assertEqual(sorted(result["viewpoints"][3:]), ["app-risk-3x3", "plateau-delivery-pl-baseline", "plateau-delivery-pl-target", "stream-to-data"])
        self.assertEqual(result["embedded"], len(result["diagrams"]) + len(result["viewpoints"]))
        sections = result["packs"]["executive"]["sections"]
        self.assertLess(sections.index("Decision viewpoints"), sections.index("Organization viewpoints"))
        self.assertLess(sections.index("Organization viewpoints"), sections.index("Appendix: assumptions"))
        self.assertIn("Organization viewpoints", result["packs"]["brief"]["sections"])
        self.assertIn("Organization viewpoints", result["packs"]["governance"]["sections"])
        packs = sorted((c["pack"], c["id"], c["layout"]) for c in result["custom_viewpoints"])
        self.assertIn(("governance", "plateau-delivery", "swimlane"), packs)
        self.assertIn(("brief", "critical-capabilities", "table"), packs)
        self.assertIn(("executive", "stream-to-data", "trace_matrix"), packs)
        path = Path(result["packs"]["executive"]["file"])
        executive = docx.Document(str(path))
        self.assertEqual(executive.styles["Normal"].font.name, "Georgia")
        self.assertIn("ACME Confidential", executive.sections[0].header.paragraphs[0].text)
        self.assertIn("List Bullet", [s.name for s in executive.styles])
        self.assertEqual(len(executive.inline_shapes), result["embedded"])
        text = docx_text(path)
        self.assertNotIn("TEMPLATE SAMPLE TEXT", text)
        for phrase in ("Capability risk heat map", "CAP-01 Customer Onboarding", "PRC-4.2.1 Open Account", "Application hosting", "Retail stages",
                       "Application risk heat map", "Replace", "Value stream to application to data", "Plateau delivery"):
            self.assertIn(phrase, text)
        governance = docx.Document(result["packs"]["governance"]["file"])
        self.assertEqual(len(governance.inline_shapes), 3)  # governance and drift, and the two plateau swimlanes
        self.assertTrue(any("needs a `title`" in n for n in result["notices"]))

    def test_an_organization_definition_replaces_the_preset_of_the_same_id(self):
        self.templates({"viewpoints.yaml": "viewpoints:\n  - {preset: capability-heatmap, rows: [critical, high, medium], packs: [brief]}\n"})
        result = self.publish(model=rated_model())
        self.assertEqual(result["viewpoints"].count("capability-risk-heatmap"), 1)  # drawn once, for the brief, not as a preset too
        self.assertEqual([(c["pack"], c["id"]) for c in result["custom_viewpoints"]], [("brief", "capability-risk-heatmap")])

    def test_unreadable_template_falls_back_with_a_notice(self):
        self.templates({"reference.docx": "not a word file"})
        result = self.publish(model=governed_model())
        self.assertNotIn("template", result)
        self.assertTrue(any("could not be read" in n for n in result["notices"]), result.get("notices"))
        self.assertEqual(docx.Document(result["packs"]["executive"]["file"]).styles["Normal"].font.name, "Calibri")

    def test_builtin_none_turns_the_presets_off(self):
        self.templates({"viewpoints.yaml": "builtin: none\n"})
        result = self.publish(model=rated_model())
        self.assertNotIn("viewpoints", result)
        self.assertNotIn("Decision viewpoints", result["packs"]["executive"]["sections"])


# ---------------------------------------------------------------- zero agent bloat in handoffs


class LeanHandoffTest(ViewpointTestCase):
    def test_handoff_stays_l2_scoped_without_board_viewpoints_or_templates(self):
        self.templates({"viewpoints.yaml": VIEWPOINTS_YAML, "views/retail.md": MARKDOWN_VIEW, **layout_views()})
        result = self.handoff("--work-package", "wp-kyc", "--markdown-only", model=rated_model())
        handoff = result["handoffs"]["wp-kyc"]
        self.assertEqual([s for s in handoff["diagrams"] if publisher.board_only(s, diagrams)], [])
        for key in ("viewpoints", "custom_viewpoints", "template"):
            self.assertNotIn(key, result)
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        for absent in ("Decision viewpoints", "Organization viewpoints", "Capability risk heat map", "Risk tier", "Operating cycle",
                       "Application hosting", "Retail stages", "L4 processes", "Application risk heat map", "Plateau delivery", "Value stream to application"):
            self.assertNotIn(absent, text)
        for present in ("## Gaps it closes", "## Governance: dispensations, contracts and change requests", "## Return receipt", "## Scope manifest"):
            self.assertIn(present, text)
        self.assertEqual(sorted(p.name for p in (self.repo / "handoff" / "wp-kyc").iterdir()), ["Handoff-wp-kyc.md", "diagrams"])
        self.assertFalse([p for p in (self.repo / "handoff" / "wp-kyc" / "diagrams").iterdir() if publisher.board_only(p.stem, diagrams)])

    def test_board_only_is_anything_but_a_phase_diagram(self):
        for slug in ("operating-cycle-swimlanes-vs-acquire", "capability-risk-heatmap", "app-risk-3x3", "plateau-delivery-pl-target"):
            self.assertTrue(publisher.board_only(slug, diagrams), slug)
        self.assertFalse(publisher.board_only("capability-heat-map", diagrams))


if __name__ == "__main__":
    unittest.main()
