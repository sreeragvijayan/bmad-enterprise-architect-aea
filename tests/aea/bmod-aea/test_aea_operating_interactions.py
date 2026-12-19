# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.4.2: the four-tier operational interaction model (aea_model.operating_interactions), read from existing
elements and relationships only: tier membership, directed cross-tier and intra-tier edges, two-step paths collapsed
through an element no tier draws, channel reach, roll-up and capping for large models, `--initiative` scope, and the
End-to-end interaction matrix of views/operating-model.md.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_aea_diagrams import element  # noqa: E402
from test_aea_operating_model_diagram import OperatingModelDiagramCase, expanded_fixture, mid, subgraphs  # noqa: E402
from test_aea_promote import operating_model_fixture  # noqa: E402

import test_aea_model as base  # noqa: E402

aea_model = base.aea_model


def add(model, layer, item, kind="elements"):
    model[layer].setdefault(kind, []).append(item)


def touchpoint_fixture() -> dict:
    """The expanded fixture plus an applicant Role that uses the account-opening process, an Organization Unit associated
    with a process (internal: never a touchpoint), and the mobile interface offering the intake service."""
    model = expanded_fixture()
    add(model, "business", {"id": "role-applicant", "type": "Role", "name": "Applicant"})
    add(model, "business", {"source": "role-applicant", "type": "association", "target": "proc-open-account"}, "relationships")
    add(model, "business", {"source": "ou-ops", "type": "association", "target": "proc-check-id"}, "relationships")
    add(model, "application", {"source": "aif-mobile", "type": "assignment", "target": "asvc-intake"}, "relationships")
    return model


class GraphCase(OperatingModelDiagramCase):
    def graph(self, model, cap=None, initiative=None):
        loaded, pack, _ = self.built(model, initiative=initiative)
        return aea_model.operating_interactions(loaded, pack, cap)

    @staticmethod
    def tier(graph, key):
        return next(t for t in graph["tiers"] if t["key"] == key)

    def ids(self, graph, key):
        return [n["id"] for n in self.tier(graph, key)["nodes"]]

    @staticmethod
    def edge(graph, source, target):
        return next((e for e in graph["edges"] if e["source"] == source and e["target"] == target), None)


class TierTest(GraphCase):
    def test_four_tiers_in_order(self):
        g = self.graph(expanded_fixture())
        self.assertEqual([t["key"] for t in g["tiers"]], ["channels", "processes", "capabilities", "enablers"])
        self.assertEqual([t["title"].split(" — ")[0] for t in g["tiers"]], ["Tier 1", "Tier 2", "Tier 3", "Tier 4"])

    def test_members_by_type(self):
        g = self.graph(expanded_fixture())
        self.assertEqual(self.ids(g, "channels"), ["aif-mobile", "art-portal-image"])
        self.assertEqual(set(self.ids(g, "processes")), {"vs-acquire-apply", "vs-acquire-verify", "proc-open-account", "proc-check-id"})
        self.assertEqual(set(self.ids(g, "capabilities")), {"cap-onboarding", "cap-kyc"})
        self.assertEqual(set(self.ids(g, "enablers")), {"app-kyc", "app-portal", "asvc-intake", "data-customer", "info-customer", "tsvc-hosting", "node-platform", "sys-runtime"})
        drawn = {n for t in g["tiers"] for n in self.ids(g, t["key"])}
        for absent in ("wp-kyc", "pl-target", "ou-retail", "goal-growth", "loc-dc", "dev-server", "tfn-scheduling"):
            self.assertNotIn(absent, drawn)

    def test_value_stream_drawn_as_its_stages_in_order(self):
        g = self.graph(operating_model_fixture())
        stages = [n for n in self.tier(g, "processes")["nodes"] if n["kind"] == "Value Stream"]
        self.assertEqual([n["id"] for n in stages], ["vs-acquire-apply", "vs-acquire-verify"])
        self.assertTrue(all(n["detail"] == "stage of Acquire Customer" for n in stages))
        self.assertNotIn("vs-acquire", self.ids(g, "processes"))

    def test_external_touchpoints_join_tier_one_but_organization_units_do_not(self):
        g = self.graph(touchpoint_fixture())
        self.assertIn("role-applicant", self.ids(g, "channels"))
        self.assertNotIn("ou-ops", {n for t in g["tiers"] for n in self.ids(g, t["key"])})
        self.assertEqual(self.edge(g, "role-applicant", "proc-open-account")["types"], ["association"])

    def test_change_is_read_from_gap(self):
        g = self.graph(operating_model_fixture())
        change = {n["id"]: n["change"] for t in g["tiers"] for n in t["nodes"]}
        self.assertEqual((change["app-kyc"], change["cap-kyc"], change["proc-check-id"], change["app-portal"], change["proc-open-account"]),
                         ("new", "enhanced", "eliminated", "unchanged", "not assessed"))

    def test_needs_no_new_schema_keys(self):
        self.write(touchpoint_fixture())
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        aea_model.check_elements(loaded, pack, None, findings)
        self.assertFalse([f for f in findings if f["rule"] == "schema" or f["severity"] == "error"])


class EdgeTest(GraphCase):
    def test_cross_tier_edges_point_towards_the_work(self):
        g = self.graph(operating_model_fixture())
        self.assertIsNotNone(self.edge(g, "cap-onboarding", "proc-open-account"))  # Process realizes Capability: Capability -> Process
        self.assertIsNone(self.edge(g, "proc-open-account", "cap-onboarding"))
        self.assertIsNotNone(self.edge(g, "cap-kyc", "vs-acquire-verify"))  # Capability -> stage it serves
        self.assertIsNotNone(self.edge(g, "app-kyc", "cap-kyc"))  # Enabler -> Capability
        self.assertIsNotNone(self.edge(g, "asvc-intake", "proc-open-account"))  # Enabler -> Process
        self.assertTrue(all(e["cross"] for e in g["edges"] if e["source"].startswith("cap-")))

    def test_intra_tier_flows_keep_their_direction(self):
        g = self.graph(operating_model_fixture())
        flow = self.edge(g, "vs-acquire-apply", "vs-acquire-verify")
        self.assertEqual((flow["types"], flow["cross"], flow["derived"]), (["flow"], False, False))
        self.assertEqual(self.edge(g, "app-kyc", "data-customer")["types"], ["access"])  # lateral data flow between enablers
        self.assertEqual(self.edge(g, "tsvc-hosting", "app-kyc")["types"], ["serving"])

    def test_two_step_path_through_a_bridge_element_collapses(self):
        g = self.graph(operating_model_fixture())
        e = self.edge(g, "node-platform", "tsvc-hosting")  # Node -assignment-> Technology Function -realization-> Technology Service
        self.assertEqual((e["derived"], e["via"], e["types"]), (True, ["tfn-scheduling"], ["realization"]))

    def test_two_step_path_through_an_omitted_service_collapses(self):
        model = operating_model_fixture()
        for eid in ("tsvc-hosting", "node-platform"):
            element(model, eid)["gap"] = "unchanged"
        element(model, "app-portal")["gap"] = "enhanced"
        full = self.graph(model)
        self.assertIsNone(self.edge(full, "app-portal", "proc-open-account"))  # the service is drawn: no shortcut
        g = self.graph(model, cap=3)
        self.assertEqual(self.ids(g, "enablers"), ["app-kyc", "app-portal"])
        self.assertIn("asvc-intake", self.tier(g, "enablers")["omitted"])
        e = self.edge(g, "app-portal", "proc-open-account")  # Component -realization-> Service -serving-> Process
        self.assertEqual((e["derived"], e["via"], e["types"]), (True, ["asvc-intake"], ["serving"]))

    def test_channel_reaches_the_process_its_service_serves(self):
        g = self.graph(touchpoint_fixture())
        e = self.edge(g, "aif-mobile", "proc-open-account")
        self.assertEqual((e["derived"], e["via"]), (True, ["asvc-intake"]))
        self.assertIsNone(self.edge(g, "asvc-intake", "aif-mobile"))  # the assignment is shown by the reach edge instead
        self.assertIsNotNone(self.edge(g, "app-portal", "aif-mobile"))  # the interface's provider: Enabler -> Channel

    def test_edges_join_only_drawn_elements(self):
        g = self.graph(touchpoint_fixture(), cap=3)
        drawn = set(g["tier_of"])
        self.assertTrue(all(e["source"] in drawn and e["target"] in drawn for e in g["edges"]))


class CapTest(GraphCase):
    def test_no_cap_draws_everything(self):
        g = self.graph(expanded_fixture())
        self.assertFalse(any(t["omitted"] or t["rolled_up"] for t in g["tiers"]))

    def test_value_stream_stages_roll_up_when_a_tier_is_over_the_cap(self):
        g = self.graph(operating_model_fixture(), cap=3)
        processes = self.tier(g, "processes")
        self.assertTrue(processes["rolled_up"])
        node = next(n for n in processes["nodes"] if n["id"] == "vs-acquire")
        self.assertEqual(node["members"], ["vs-acquire-apply", "vs-acquire-verify"])
        self.assertEqual(node["detail"], "rolls up 2")
        e = self.edge(g, "cap-kyc", "vs-acquire")
        self.assertEqual(e["via"], ["vs-acquire-verify"])

    def test_sub_capabilities_roll_up_to_the_top_level(self):
        model = operating_model_fixture()
        add(model, "strategy", {"id": "cap-docs", "type": "Business Capability", "name": "Document Capture", "gap": "new"})
        add(model, "strategy", {"source": "cap-onboarding", "type": "composition", "target": "cap-docs"}, "relationships")
        g = self.graph(model, cap=2)
        caps = self.tier(g, "capabilities")
        self.assertEqual([n["id"] for n in caps["nodes"]], ["cap-onboarding"])
        self.assertEqual(caps["nodes"][0]["detail"], "rolls up 2: 1 new, 1 enhanced")
        self.assertEqual(caps["elements"], 3)
        self.assertEqual(self.edge(g, "app-kyc", "cap-onboarding")["via"], ["cap-kyc"])

    def test_roadmap_deltas_and_cross_tier_links_are_kept_first(self):
        g = self.graph(operating_model_fixture(), cap=2)
        self.assertEqual(self.ids(g, "processes"), ["proc-check-id"])  # retiring beats not assessed
        self.assertEqual(self.ids(g, "enablers"), ["app-kyc"])  # new, with a cross-tier link
        self.assertEqual(len(self.tier(g, "enablers")["omitted"]), 7)

    def test_initiative_scope_is_never_capped_by_the_diagram(self):
        self.write(operating_model_fixture())
        with mock.patch.object(aea_model.load_diagrams_module(), "TIER_CAP", 2):
            loaded, pack, built = self.built(initiative="kyc-uplift")
        drawn = {n for ids in subgraphs(built["operating-model-transition"].mermaid).values() for n in ids}
        self.assertIn(mid("app-kyc"), drawn)
        self.assertIn(mid("asvc-intake"), drawn)
        self.assertFalse(any(n.endswith("__more") for n in drawn))

    def test_initiative_scope_cuts_the_graph(self):
        self.write(operating_model_fixture())
        cloud = self.graph(None, initiative="cloud-move")
        self.assertNotIn("app-kyc", self.ids(cloud, "enablers"))
        self.assertIsNone(self.edge(cloud, "tsvc-hosting", "app-kyc"))
        kyc = self.graph(None, initiative="kyc-uplift")
        self.assertIsNotNone(self.edge(kyc, "app-kyc", "cap-kyc"))


class ViewTest(GraphCase):
    def render(self, *extra):
        code, result = self.run_cli("render", "--repository", str(self.repo), *extra)
        self.assertEqual(code, 0, result)
        return result

    def view(self, folder=None):
        return ((folder or self.repo / "views") / "operating-model.md").read_text(encoding="utf-8")

    def test_matrix_sits_between_the_summary_and_the_dimensions(self):
        self.write(operating_model_fixture())
        self.render()
        text = self.view()
        self.assertLess(text.index("## Summary"), text.index("## End-to-end interaction matrix"))
        self.assertLess(text.index("## End-to-end interaction matrix"), text.index("## 1. Capabilities and maturity uplift"))

    def test_tier_counts_and_matrix_rows(self):
        self.write(touchpoint_fixture())
        self.render()
        text = self.view()
        self.assertIn("| Tier 4 — Enablers: platforms, core applications and shared data | 8 | 2 | 1 | 0 |", text)
        self.assertIn("| Tier 2 — Value streams and core processes | 4 | 0 | 0 | 1 |", text)
        self.assertIn("| Applicant; Mobile App (new) | Open Account `proc-open-account` | Customer Onboarding | Application Intake |", text)
        self.assertIn("| — | Verify `vs-acquire-verify` | Identity Verification (enhanced) | KYC Engine (new) |", text)
        self.assertIn("| — | Check Identity (retiring) `proc-check-id` | — | — |", text)

    def test_interactions_table_names_collapsed_paths(self):
        self.write(touchpoint_fixture())
        self.render()
        text = self.view()
        self.assertIn("### Interactions", text)
        self.assertIn("| Onboarding Platform (enhanced) (Tier 4) | Application Hosting (new) (Tier 4) | realization (collapsed path) | Workload Scheduling |", text)
        self.assertIn("| Mobile App (new) (Tier 1) | Open Account (Tier 2) | serving (collapsed path) | Application Intake |", text)
        self.assertIn("| Customer Onboarding (Tier 3) | Open Account (Tier 2) | realization | — |", text)

    def test_unconnected_elements_are_named(self):
        model = operating_model_fixture()
        add(model, "application", {"id": "app-orphan", "type": "Logical Application Component", "name": "Orphan Tool", "gap": "eliminated"})
        self.write(model)
        self.render()
        line = next(l for l in self.view().splitlines() if l.startswith("Not connected to any value stream or process yet:"))
        self.assertIn("Orphan Tool (retiring)", line)
        self.assertNotIn("Application Hosting", line)  # it serves applications that reach a process

    def test_view_is_whole_when_the_diagram_is_capped(self):
        self.write(operating_model_fixture())
        with mock.patch.object(aea_model.load_diagrams_module(), "TIER_CAP", 3):
            self.render()
        text = self.view()
        self.assertIn("| Tier 4 — Enablers: platforms, core applications and shared data | 8 |", text)
        self.assertIn("Container Runtime", text.split("## 1.")[0])
        svg = (self.repo / "views" / "diagrams" / "operating-model-transition.svg").read_text(encoding="utf-8")
        self.assertNotIn("Container Runtime", svg)

    def test_initiative_scoped_matrix(self):
        self.write(operating_model_fixture())
        self.render("--initiative", "cloud-move")
        cloud = self.view(self.repo / "views" / "initiatives" / "cloud-move").split("## 1.")[0]
        self.assertIn("## End-to-end interaction matrix", cloud)
        self.assertNotIn("KYC Engine", cloud)
        self.assertIn("Application Hosting (new)", cloud)
        self.render("--initiative", "kyc-uplift")
        kyc = self.view(self.repo / "views" / "initiatives" / "kyc-uplift").split("## 1.")[0]
        self.assertIn("| KYC Engine (new) (Tier 4) | Identity Verification (enhanced) (Tier 3) | realization | — |", kyc)

    def test_no_matrix_without_assessed_gaps(self):
        self.write(base.valid_model(), manifest=None)
        self.render()
        self.assertFalse((self.repo / "views" / "operating-model.md").exists())


class DocsTest(GraphCase):
    def test_docs_describe_the_four_tier_model(self):
        root = Path(__file__).resolve().parents[3]
        readme = (root / "README.md").read_text(encoding="utf-8") + (root / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("## 1.4.2 - 2026-12-13", changelog)
        self.assertIn(f'version = "{base.MODULE_VERSION}"', (root / "skills" / "aea" / "bmod-aea" / "bmod.toml").read_text(encoding="utf-8"))
        for text, where in ((readme, "README"), (changelog, "CHANGELOG"), (aea_model.__doc__, "aea_model docstring")):
            self.assertIn("four-tier", text, where)
            self.assertIn("interaction matrix", text, where)


if __name__ == "__main__":
    import unittest
    unittest.main()
