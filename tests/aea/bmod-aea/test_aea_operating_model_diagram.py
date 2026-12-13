# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.3: the operating model transition diagram (`operating-model-transition.svg` and `.mmd`, built by
aea_diagrams from the same rows as views/operating-model.md), embedded in operating-model.md, diagrams.md and
diagrams.html, and in the Executive Pack's operating model section; whole-repository and initiative-scoped.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import SVG_NS, element, svg_texts  # noqa: E402
from test_aea_promote import PromoteTestCase, operating_model_fixture  # noqa: E402
from test_aea_publish import docx_text, needs_docx  # noqa: E402

aea_model = base.aea_model
diagrams = aea_model.load_diagrams_module()
SLUG = "operating-model-transition"
EMBED = f"![Operating model transition](diagrams/{SLUG}.svg)"


def subgraphs(mermaid: str) -> dict[str, list[str]]:
    """Innermost Mermaid subgraph label -> the node ids declared directly inside it."""
    found, stack = {}, []
    for line in mermaid.splitlines():
        line = line.strip()
        opened = re.match(r'subgraph \w+\["([^"]*)"\]', line)
        if opened:
            stack.append(opened.group(1))
            found.setdefault(opened.group(1), [])
        elif line == "end":
            stack.pop()
        elif stack:
            node = re.match(r'(n_\w+)\["', line)
            if node:
                found[stack[-1]].append(node.group(1))
    return found


def mid(eid: str) -> str:
    return "n_" + re.sub(r"[^A-Za-z0-9]", "_", eid)


class OperatingModelDiagramCase(PromoteTestCase):
    def built(self, model=None, initiative=None, manifest=True):
        if model is not None:
            self.write(model) if manifest else self.write(model, manifest=None)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        if initiative:
            loaded = aea_model.scope_to_initiative(loaded, initiative)
        return loaded, pack, {d.slug: d for d in aea_model.build_diagrams(loaded, pack)}

    def render(self, *extra):
        code, result = self.run_cli("render", "--repository", str(self.repo), *extra)
        self.assertEqual(code, 0, result)
        return result


# ---------------------------------------------------------------- unit: the diagram itself


TIERS = ["Tier 1 — Channels and touchpoints", "Tier 2 — Value streams and core processes", "Tier 3 — Business capabilities",
         "Tier 4 — Enablers: platforms, core applications and shared data"]


def tier_of(mermaid: str, eid: str) -> str:
    return next(label for label, ids in subgraphs(mermaid).items() if mid(eid) in ids)


def arrows(mermaid: str) -> set[tuple[str, str]]:
    """(source, target) Mermaid node ids of every edge."""
    return {(m.group(1), m.group(2)) for m in re.finditer(r"^\s+(n_\w+) -\.?->(?:\|[^|]*\|)? (n_\w+)$", mermaid, re.M)}


class BuildTest(OperatingModelDiagramCase):
    def test_built_when_gaps_are_assessed_in_phase_order(self):
        _, _, built = self.built(operating_model_fixture())
        self.assertIn(SLUG, built)
        order = list(diagrams.SLUGS)
        self.assertEqual(order.index(SLUG), order.index("deployment-and-trust-zones") + 1)
        self.assertEqual(order.index(SLUG) + 1, order.index("transition-plateaus"))
        self.assertEqual(built[SLUG].title, "Operating model transition: four-tier interaction model")

    def test_not_built_when_nothing_is_assessed(self):
        _, _, built = self.built(base.valid_model(), manifest=False)
        self.assertNotIn(SLUG, built)

    def test_four_tiers_top_to_bottom(self):
        _, _, built = self.built(expanded_fixture())
        d = built[SLUG]
        self.assertEqual(d.mermaid.splitlines()[0], "flowchart TB")
        self.assertEqual(list(subgraphs(d.mermaid)), TIERS)
        texts = svg_texts(d.svg)
        positions = [texts.index(t) for t in TIERS]
        self.assertEqual(positions, sorted(positions))

    def test_elements_sit_in_their_tier(self):
        _, _, built = self.built(expanded_fixture())
        m = built[SLUG].mermaid
        self.assertEqual(tier_of(m, "aif-mobile"), TIERS[0])
        self.assertEqual(tier_of(m, "art-portal-image"), TIERS[0])  # tagged with a channel, of no tier's type
        self.assertEqual(tier_of(m, "proc-open-account"), TIERS[1])
        self.assertEqual(tier_of(m, "cap-kyc"), TIERS[2])
        self.assertEqual(tier_of(m, "app-kyc"), TIERS[3])
        self.assertEqual(tier_of(m, "tsvc-hosting"), TIERS[3])
        for absent in ("wp-kyc", "ou-retail", "con-tc-residency", "goal-growth", "loc-dc"):  # no tier: implementation, people, motivation, locations
            self.assertNotIn(mid(absent), m)

    def test_drawn_elements_are_the_capped_interaction_graph(self):
        loaded, pack, built = self.built(expanded_fixture())
        graph = aea_model.operating_interactions(loaded, pack, diagrams.TIER_CAP)
        drawn = {n for ids in subgraphs(built[SLUG].mermaid).values() for n in ids if not n.endswith("__more")}
        self.assertEqual(drawn, {mid(n["id"]) for t in graph["tiers"] for n in t["nodes"]})
        drawn_edges = arrows(built[SLUG].mermaid)
        self.assertEqual(drawn_edges, {(mid(e["source"]), mid(e["target"])) for e in graph["edges"]})

    def test_cross_tier_and_intra_tier_arrows(self):
        _, _, built = self.built(operating_model_fixture())
        edges = arrows(built[SLUG].mermaid)
        self.assertIn((mid("cap-onboarding"), mid("proc-open-account")), edges)  # Process realizes Capability: drawn Capability -> Process
        self.assertIn((mid("app-kyc"), mid("cap-kyc")), edges)  # Enabler -> Capability
        self.assertIn((mid("tsvc-hosting"), mid("app-kyc")), edges)  # lateral, within the enablers
        self.assertRegex(built[SLUG].mermaid, r"n_node_platform -\.->\|via Workload Scheduling\| n_tsvc_hosting")  # two-step path, collapsed

    def test_transition_badges_and_styles(self):
        _, _, built = self.built(operating_model_fixture())
        d = built[SLUG]
        self.assertIn("KYC Engine (NEW)", d.mermaid)
        self.assertIn("Identity Verification (ENHANCED)", d.mermaid)
        self.assertIn("Check Identity (RETIRING)", d.mermaid)
        self.assertRegex(d.mermaid, r"class [^\n]*n_app_kyc[^\n]* tierNew")
        self.assertRegex(d.mermaid, r"class [^\n]*n_proc_check_id[^\n]* tierRetiring")
        self.assertRegex(d.mermaid, r"classDef tierRetiring [^\n]*stroke-dasharray")
        root = ET.fromstring(d.svg)
        card = lambda name: next(g for g in root.iter(f"{SVG_NS}g") if (g.findtext(f"{SVG_NS}title") or "").startswith(f"{name} ("))
        self.assertTrue(card("Check Identity").find(f"{SVG_NS}rect").get("stroke-dasharray"))  # retiring: dashed
        self.assertIsNone(card("KYC Engine").find(f"{SVG_NS}rect").get("stroke-dasharray"))
        self.assertEqual(card("KYC Engine").find(f"{SVG_NS}rect").get("stroke-width"), "2.6")  # new and enhanced stand out
        self.assertEqual(card("Customer Onboarding").find(f"{SVG_NS}rect").get("stroke-width"), "1.2")  # carried over: neutral
        texts = svg_texts(d.svg)
        for badge in ("NEW", "ENHANCED", "RETIRING"):
            self.assertIn(badge, texts)
        for label in ("NEW: in the target only", "ENHANCED: changed for the target", "Carried over: unchanged or not assessed", "RETIRING: in the baseline only"):
            self.assertIn(label, texts)

    def test_empty_tier_is_named_not_modelled(self):
        _, _, built = self.built(operating_model_fixture())  # no interface, touchpoint or channel tag
        d = built[SLUG]
        self.assertIn("Not modelled yet: no channel interface, touchpoint or `channel` tag in the model.", svg_texts(d.svg))
        self.assertIn('tier1_empty["Not modelled yet"]', d.mermaid)

    def test_long_tiers_are_capped(self):
        with mock.patch.object(aea_model.load_diagrams_module(), "TIER_CAP", 3):  # the live module: other tests reload it
            loaded, pack, built = self.built(operating_model_fixture())
        texts = svg_texts(built[SLUG].svg)
        self.assertIn("+6 more", texts)  # eight enablers: two shown, the rest behind one card
        self.assertIn("2 of 8 shown, those with a roadmap delta or cross-tier links first", texts)
        self.assertIn("rolled up to the top level", texts)  # the value stream's stages roll up into it
        self.assertIn(mid("vs-acquire"), built[SLUG].mermaid)
        self.assertNotIn(mid("vs-acquire-apply"), built[SLUG].mermaid)

    def test_svg_is_well_formed_and_mermaid_balanced(self):
        _, _, built = self.built(expanded_fixture())
        d = built[SLUG]
        root = ET.fromstring(d.svg)
        self.assertEqual(root.get("role"), "img")
        self.assertNotRegex(d.svg, r"<(?:script|image|foreignObject)\b|href=")
        lines = [line.strip() for line in d.mermaid.splitlines()]
        self.assertEqual(sum(line.startswith("subgraph ") for line in lines), lines.count("end"))

    def test_stays_legible_at_four_inches_tall(self):
        _, _, built = self.built(expanded_fixture())
        width, height = (float(v) for v in re.search(r'width="(\d+)" height="(\d+)"', built[SLUG].svg).groups())
        cards = diagrams.TIER_CAP * (diagrams.CARD_W + diagrams.CARD_GAP) + 2 * diagrams.TIER_PAD + 2 * diagrams.MARGIN
        self.assertLessEqual(width, cards)  # never wider than TIER_CAP cards a tier
        self.assertGreater(width / height, 1.2)  # wider than tall: 4 inches tall leaves it most of the 6.9 inch text width
        rows = subgraphs(built[SLUG].mermaid)
        self.assertTrue(all(len(ids) <= diagrams.TIER_CAP for ids in rows.values()))


def expanded_fixture() -> dict:
    """The operating model fixture plus a channel interface, channel tags (an untyped-dimension element, a tagged
    Business Service, a malformed tag) and a Location the platform sits at: every dimension holds something."""
    model = operating_model_fixture()
    model["application"]["elements"].append({"id": "aif-mobile", "type": "Application Interface", "name": "Mobile App", "gap": "new", "channels": ["mobile", "web"]})
    model["application"]["relationships"].append({"source": "app-portal", "type": "composition", "target": "aif-mobile"})
    element(model, "art-portal-image")["attributes"] = {"channel": "app store"}  # an Artifact: no dimension covers it, so it joins Channels
    element(model, "app-portal")["channel"] = 42  # malformed: ignored, not an error
    element(model, "data-customer")["attributes"] = {"channels": ["branch"]}
    model["other"] = {"layer": "other", "elements": [{"id": "loc-dc", "type": "Location", "name": "Primary Data Centre", "attributes": {"trust_zone": "restricted"}}],
                      "relationships": [{"source": "loc-dc", "type": "association", "target": "node-platform"}]}
    return model


class DimensionTest(OperatingModelDiagramCase):
    def dims(self, model):
        loaded, pack, built = self.built(model)
        return {d["key"]: d for d in aea_model.operating_model(loaded, pack)}, built

    def row(self, dims, key, eid):
        return next(r for r in dims[key]["rows"] if r["id"] == eid)

    def test_nine_dimensions_in_two_groups(self):
        dims, _ = self.dims(operating_model_fixture())
        self.assertEqual(list(dims), ["capabilities", "value-streams-and-services", "processes", "channels", "locations",
                                      "enabler-organization", "enabler-technology", "enabler-data", "enabler-governance"])
        self.assertEqual([d["group"] for d in dims.values()], ["operating model"] * 5 + ["enablers"] * 4)

    def test_each_element_sits_in_one_dimension(self):
        dims, _ = self.dims(expanded_fixture())
        ids = [r["id"] for d in dims.values() for r in d["rows"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_processes_name_their_capabilities_and_performers(self):
        dims, _ = self.dims(operating_model_fixture())
        self.assertEqual(self.row(dims, "processes", "proc-open-account")["detail"], "capabilities: Customer Onboarding; performed by: Retail Banking")
        self.assertEqual(self.row(dims, "processes", "proc-check-id")["change"], "eliminated")

    def test_channels_hold_interfaces_and_tagged_elements_of_no_other_dimension(self):
        dims, _ = self.dims(expanded_fixture())
        channels = dims["channels"]
        self.assertEqual([r["id"] for r in channels["rows"]], ["aif-mobile", "art-portal-image"])
        self.assertEqual(self.row(dims, "channels", "aif-mobile")["detail"], "interface of: Onboarding Portal; channels: mobile, web")
        self.assertEqual(self.row(dims, "channels", "art-portal-image")["detail"], "channels: app store")
        self.assertIn("channels: branch", self.row(dims, "enabler-data", "data-customer")["detail"])  # tagged, but stays in its own dimension
        self.assertNotIn("channels", self.row(dims, "enabler-technology", "app-portal")["detail"])  # malformed tag ignored
        self.assertEqual(channels["channels"], {"baseline": ["app store", "branch"], "target": ["app store", "branch", "mobile", "web"]})

    def test_locations_name_what_sits_there_and_trust_zones(self):
        dims, _ = self.dims(expanded_fixture())
        loc = self.row(dims, "locations", "loc-dc")
        self.assertEqual(loc["detail"], "located here: Onboarding Platform; trust zone: restricted")
        self.assertEqual(dims["locations"]["trust_zones"], {"baseline": ["internal", "restricted"], "target": ["internal", "restricted"]})
        self.assertIn("trust zone: internal", self.row(dims, "enabler-technology", "node-platform")["detail"])

    def test_enablers_cover_people_technology_data_and_governance(self):
        dims, _ = self.dims(operating_model_fixture())
        self.assertEqual({r["id"] for r in dims["enabler-organization"]["rows"]}, {"ou-ops", "ou-retail"})
        self.assertTrue({"app-kyc", "app-portal", "asvc-intake", "node-platform", "dev-server", "sys-runtime", "tsvc-hosting", "net-lan", "path-link"}
                        <= {r["id"] for r in dims["enabler-technology"]["rows"]})
        self.assertEqual({r["id"] for r in dims["enabler-data"]["rows"]}, {"data-customer", "info-customer"})
        self.assertEqual({r["id"] for r in dims["enabler-governance"]["rows"]}, {"con-tc-residency"})

    def test_channel_tags_need_no_schema_change(self):
        self.write(expanded_fixture())
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"])
        aea_model.check_elements(loaded, pack, None, findings)
        self.assertFalse([f for f in findings if f["rule"] == "schema"])

    def test_expanded_model_draws_its_channels(self):
        _, built = self.dims(expanded_fixture())
        d = built[SLUG]
        texts = svg_texts(d.svg)
        self.assertNotIn("Not modelled yet", " ".join(texts))
        self.assertIn("Mobile App", texts)
        self.assertEqual(tier_of(d.mermaid, "aif-mobile"), TIERS[0])
        self.assertIn("channels: app store", d.mermaid)  # a tagged channel says which channel it is
        self.assertNotIn("tier1_empty", d.mermaid)

    def test_view_lists_every_dimension_even_when_empty(self):
        model = {"strategy": {"layer": "strategy", "elements": [{"id": "cap-only", "type": "Business Capability", "name": "Only", "gap": "new"}]}}
        self.write(model, manifest=None)
        self.render()
        text = (self.repo / "views" / "operating-model.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("| Operating model |") + text.count("| Enablers |"), 9)
        self.assertEqual(text.count("modelled yet"), 9)  # eight empty dimensions, plus the "Not modelled yet" summary line
        self.assertIn("No Business Interface or Application Interface modelled yet, and no other element is tagged with a `channel` or `channels`.", text)
        self.assertIn(EMBED, text)
        svg = (self.repo / "views" / "diagrams" / f"{SLUG}.svg").read_text(encoding="utf-8")
        self.assertIn("Not modelled yet", svg)

    def test_view_shows_channels_and_locations(self):
        self.write(expanded_fixture())
        self.render()
        text = (self.repo / "views" / "operating-model.md").read_text(encoding="utf-8")
        self.assertIn("| Mobile App `aif-mobile` | Application Interface | — | present | new | interface of: Onboarding Portal; channels: mobile, web |", text)
        self.assertIn("Channels named: baseline app store, branch; target app store, branch, mobile, web.", text)
        self.assertIn("| Primary Data Centre `loc-dc` | Location |", text)
        self.assertIn("Trust zones: baseline internal, restricted; target internal, restricted.", text)
        self.assertNotIn("Not modelled yet", text)


class InitiativeScopeTest(OperatingModelDiagramCase):
    def test_scoped_diagram_draws_only_the_initiative_and_shared_elements(self):
        self.write(operating_model_fixture())
        _, _, cloud = self.built(initiative="cloud-move")
        self.assertNotIn(mid("app-kyc"), cloud[SLUG].mermaid)  # kyc-uplift's application is out of cloud-move's scope
        self.assertIn(mid("cap-kyc"), cloud[SLUG].mermaid)  # shared
        _, _, kyc = self.built(initiative="kyc-uplift")
        self.assertIn(mid("app-kyc"), kyc[SLUG].mermaid)

    def test_scoped_diagram_is_drawn_in_full_from_the_scoped_graph(self):
        self.write(operating_model_fixture())
        for initiative in ("cloud-move", "kyc-uplift"):
            loaded, pack, built = self.built(initiative=initiative)
            graph = aea_model.operating_interactions(loaded, pack)  # no cap: an initiative's scope is drawn whole
            drawn = {n for ids in subgraphs(built[SLUG].mermaid).values() for n in ids}
            self.assertEqual(drawn, {mid(n["id"]) for t in graph["tiers"] for n in t["nodes"]}, initiative)
            self.assertFalse(any(n.endswith("__more") for n in drawn), initiative)
            rows = {mid(r["id"]) for d in aea_model.operating_model(loaded, pack) for r in d["rows"]}
            self.assertLessEqual(drawn, rows, initiative)  # every tier element is an operating-model row of the same scope

    def test_capped_without_initiative_but_whole_with_one(self):
        self.write(operating_model_fixture())
        with mock.patch.object(aea_model.load_diagrams_module(), "TIER_CAP", 3):
            _, _, whole = self.built()
            _, _, scoped = self.built(initiative="kyc-uplift")
        self.assertIn("__more", whole[SLUG].mermaid)
        self.assertNotIn("__more", scoped[SLUG].mermaid)
        self.assertIn(mid("vs-acquire-apply"), scoped[SLUG].mermaid)  # stages stay: nothing rolls up in a scope


# ---------------------------------------------------------------- integration: render and publish


class RenderTest(OperatingModelDiagramCase):
    def test_render_writes_the_diagram_and_embeds_it_before_the_summary(self):
        self.write(operating_model_fixture())
        result = self.render()
        views = self.repo / "views"
        self.assertIn(SLUG, result["diagrams"])
        for ext in (".svg", ".mmd"):
            self.assertIn(str(views / "diagrams" / f"{SLUG}{ext}"), result["written"])
        text = (views / "operating-model.md").read_text(encoding="utf-8")
        self.assertIn(EMBED, text)
        self.assertLess(text.index(EMBED), text.index("## Summary"))
        self.assertLess(text.index(aea_model.GENERATED_NOTE.format(command="render")), text.index(EMBED))
        self.assertIn(f"(diagrams/{SLUG}.mmd)", text)
        for picture in re.findall(r"\]\((diagrams/[^)]+)\)", text):
            self.assertTrue((views / picture).is_file(), picture)

    def test_diagrams_md_and_html_list_it(self):
        self.write(operating_model_fixture())
        self.render()
        markdown = (self.repo / "views" / "diagrams.md").read_text(encoding="utf-8")
        self.assertIn("## Operating model transition", markdown)
        self.assertIn(f"(diagrams/{SLUG}.svg)", markdown)
        self.assertIn(f"[Mermaid](diagrams/{SLUG}.mmd)", markdown)
        page = (self.repo / "views" / "diagrams.html").read_text(encoding="utf-8")
        self.assertIn(f'<section id="{SLUG}">', page)
        self.assertIn(f'href="#{SLUG}"', page)

    def test_no_diagrams_leaves_no_embed(self):
        self.write(operating_model_fixture())
        self.render("--no-diagrams")
        text = (self.repo / "views" / "operating-model.md").read_text(encoding="utf-8")
        self.assertNotIn("diagrams/", text)
        self.assertTrue(text.split("\n\n")[3].startswith("## Summary"))

    def test_missing_diagram_module_leaves_no_embed(self):
        self.write(operating_model_fixture())
        saved = aea_model.DIAGRAMS_SCRIPT
        aea_model.load_diagrams_module.cache_clear()
        try:
            aea_model.DIAGRAMS_SCRIPT = Path(self.tmp.name) / "absent.py"
            result = self.render()
            self.assertIn("notice", result)
            self.assertNotIn(EMBED, (self.repo / "views" / "operating-model.md").read_text(encoding="utf-8"))
        finally:
            aea_model.DIAGRAMS_SCRIPT = saved
            aea_model.load_diagrams_module.cache_clear()

    def test_stale_diagram_is_removed_when_nothing_is_assessed(self):
        self.write(operating_model_fixture())
        self.render()
        self.assertTrue((self.repo / "views" / "diagrams" / f"{SLUG}.svg").is_file())
        self.write(base.valid_model(), manifest=None)
        result = self.render()
        self.assertNotIn(SLUG, result["diagrams"])
        self.assertFalse((self.repo / "views" / "diagrams" / f"{SLUG}.svg").exists())
        self.assertFalse((self.repo / "views" / "diagrams" / f"{SLUG}.mmd").exists())

    def test_initiative_render_embeds_the_scoped_picture(self):
        self.write(operating_model_fixture())
        self.render("--initiative", "cloud-move")
        folder = self.repo / "views" / "initiatives" / "cloud-move"
        text = (folder / "operating-model.md").read_text(encoding="utf-8")
        self.assertIn(EMBED, text)
        svg = (folder / "diagrams" / f"{SLUG}.svg").read_text(encoding="utf-8")
        self.assertNotIn("KYC Engine", svg)
        self.assertIn("Identity Verification", svg)
        self.assertIn("Initiative scope", (folder / "diagrams.md").read_text(encoding="utf-8"))
        self.assertFalse((self.repo / "views" / "diagrams" / f"{SLUG}.svg").exists())

    def test_rendering_is_repeatable(self):
        self.write(operating_model_fixture())
        self.render()
        folder = self.repo / "views"
        first = {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        self.render()
        self.assertEqual(first, {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()})


@needs_docx
class ExecutivePackTest(OperatingModelDiagramCase):
    def section(self, text: str) -> str:
        return text.split("Baseline and target operating model", 1)[1].split("Motivation and principles", 1)[0]

    def test_executive_pack_embeds_the_diagram_in_the_operating_model_section(self):
        self.write(operating_model_fixture())
        result = self.publish("--pack", "executive")
        self.assertIn(SLUG, result["diagrams"])
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        section = self.section(text)
        self.assertRegex(section, r"Figure 1: Operating model transition: four-tier interaction model \(Phases B to D\)")
        self.assertLess(section.index("Operating model transition"), section.index("1. Capabilities and maturity uplift"))
        self.assertTrue((self.repo / "publish" / "diagrams" / f"{SLUG}.svg").is_file())
        self.assertIn("Not modelled yet: Channels, Locations and trust zones.", section)
        self.assertIn("Enabler: technology, applications and platforms", section)

    def test_scoped_executive_pack_embeds_the_scoped_diagram(self):
        self.write(operating_model_fixture())
        self.publish("--pack", "executive", "--initiative", "cloud-move")
        out = self.repo / "publish" / "initiatives" / "cloud-move"
        self.assertIn("Operating model transition", self.section(docx_text(out / "Architecture-Definition-and-Roadmap.docx")))
        self.assertNotIn("KYC Engine", (out / "diagrams" / f"{SLUG}.svg").read_text(encoding="utf-8"))

    def test_no_diagram_without_assessed_gaps(self):
        self.write(base.valid_model(), manifest=None)
        self.publish("--pack", "executive")
        self.assertNotIn("Operating model transition", docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx"))


if __name__ == "__main__":
    import unittest
    unittest.main()
