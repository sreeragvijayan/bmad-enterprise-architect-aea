# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.4: application TIME disposition, the cross-trust-zone interface and data summary (both in
views/portfolio-time.md and the executive pack), and the Executive Decision Brief (`publish --pack brief`).
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea"""

import copy
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import TRADEMARK_MISUSE, element  # noqa: E402
from test_aea_initiatives import InitiativeTestCase, tagged  # noqa: E402
from test_aea_model_phase_c import phase_c_model  # noqa: E402
from test_aea_publish import PublishTestCase, docx, docx_text, governed_model, needs_docx, publisher  # noqa: E402

aea_model = base.aea_model
ROOT = Path(__file__).resolve().parents[3]
IS = "Information Systems Architecture, Inventory"
# Raw model ids of the shapes the brief must never show, and schema words that belong in the YAML, not in a leadership brief.
RAW_ID = re.compile(r"\b(?:cap|app|wp|asvc|data|dlv|pl|gap|req|con|ou|proc|tsvc|node|sys|dev|tfn|art|net|path|iev|drv|goal|out|stk|prn|vs)-[a-z0-9]+(?:-[a-z0-9]+)*\b")
JARGON = re.compile(r"`|\bgap: |time_disposition|trust_zone|baseline_maturity|target_maturity|model/\*\.yaml|aea_model\.py")


def portfolio_model():
    """The governed Phase H model plus applications for every TIME rule, and trust zones: the hosting platform is
    Internal, customer data sits in Restricted data, and an API gateway in the DMZ flows unencrypted to the KYC Engine."""
    model = governed_model()
    app = model["application"]
    app["elements"] += [
        {"id": "app-gateway", "type": "Logical Application Component", "name": "API Gateway", "source": f"{IS}, AP4", "attributes": {"trust_zone": "DMZ"}},
        {"id": "app-legacy-kyc", "type": "Logical Application Component", "name": "Legacy KYC Screens", "source": f"{IS}, AP5", "gap": "eliminated"},
        {"id": "app-fax", "type": "Physical Application Component", "name": "Fax Gateway", "source": f"{IS}, AP6", "lifecycle": "sunset"},
        {"id": "app-old-crm", "type": "Logical Application Component", "name": "Old CRM", "source": f"{IS}, AP7", "gap": "unchanged"},
        {"id": "app-new-crm", "type": "Logical Application Component", "name": "New CRM", "source": f"{IS}, AP8", "gap": "new"},
        {"id": "app-reporting", "type": "Logical Application Component", "name": "Reporting", "source": f"{IS}, AP9", "attributes": {"baseline_maturity": 2, "target_maturity": 4}},
    ]
    app["relationships"] += [
        {"source": "app-legacy-kyc", "type": "realization", "target": "cap-kyc"},
        {"source": "app-new-crm", "type": "association", "target": "app-old-crm", "label": "replaces"},
        {"source": "app-gateway", "type": "flow", "target": "app-kyc", "attributes": {"encrypted": False}},
    ]
    model["implementation"]["relationships"].append({"source": "dlv-kyc", "type": "realization", "target": "app-new-crm"})
    element(model, "node-platform")["attributes"] = {"trust_zone": "Internal"}
    element(model, "data-customer")["attributes"]["trust_zone"] = "Restricted data"
    return model


def find(rows, eid):
    return next(r for r in rows if r["id"] == eid)


class LoadedModelCase(PublishTestCase):
    def loaded(self, model):
        self.write(model)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        return pack, loaded

    def time(self, model):
        pack, loaded = self.loaded(model)
        return aea_model.time_disposition(loaded, pack)

    def zones(self, model):
        pack, loaded = self.loaded(model)
        return aea_model.trust_zone_crossings(loaded, pack)


# ---------------------------------------------------------------- TIME disposition


class TimeDispositionTest(LoadedModelCase):
    def test_fixture_checks_clean_at_phase_ef(self):
        self.write(portfolio_model())
        code, result = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        self.assertEqual(code, 0, [f for f in result["findings"] if f["severity"] == "error"])

    def test_each_rule_decides_its_disposition(self):
        rows = self.time(portfolio_model())
        expected = {
            "app-kyc": ("Invest", "TIME-5"),          # gap: new
            "app-new-crm": ("Invest", "TIME-5"),
            "app-reporting": ("Invest", "TIME-6"),    # maturity 2 -> 4, no gap
            "app-portal": ("Tolerate", "TIME-7"),     # gap: unchanged
            "app-gateway": ("Tolerate", "TIME-7"),    # not assessed
            "app-legacy-kyc": ("Migrate", "TIME-2"),  # eliminated; the new KYC Engine realizes the same capability
            "app-old-crm": ("Migrate", "TIME-4"),     # not retiring, but New CRM replaces it
            "app-fax": ("Eliminate", "TIME-3"),       # lifecycle sunset, no successor
        }
        self.assertEqual({r["id"]: (r["disposition"], r["rule"]) for r in rows}, expected)
        self.assertEqual(find(rows, "app-legacy-kyc")["successors"], ["app-kyc"])
        self.assertIn("succeeded by KYC Engine", find(rows, "app-legacy-kyc")["basis"])
        self.assertIn("replaced by New CRM", find(rows, "app-old-crm")["basis"])
        self.assertIn("lifecycle 'sunset'", find(rows, "app-fax")["basis"])
        self.assertEqual(find(rows, "app-reporting")["basis"], "maturity 2 to 4")
        self.assertEqual(aea_model.time_counts(rows), {"Tolerate": 2, "Invest": 3, "Migrate": 2, "Eliminate": 1})

    def test_rows_are_sorted_by_name_and_repeat_exactly(self):
        model = portfolio_model()
        first, second = self.time(model), self.time(copy.deepcopy(model))
        self.assertEqual(first, second)
        self.assertEqual([r["name"] for r in first], sorted(r["name"] for r in first))

    def test_eliminated_with_no_successor_is_eliminate(self):
        model = portfolio_model()
        element(model, "app-kyc")["gap"] = "unchanged"  # the KYC Engine is no longer new, so it succeeds nothing
        model["implementation"]["relationships"] = [r for r in model["implementation"]["relationships"] if r["target"] != "app-kyc"]
        model["implementation"]["relationships"] = [r for r in model["implementation"]["relationships"] if not (r["source"] == "pl-target" and r["target"] == "app-kyc")]
        self.assertEqual(find(self.time(model), "app-legacy-kyc")["disposition"], "Eliminate")

    def test_successor_by_label_either_direction_and_retiring_apps_never_succeed(self):
        model = portfolio_model()
        app = model["application"]
        app["relationships"].append({"source": "app-fax", "type": "association", "target": "app-gateway", "label": "migrates to"})
        rows = self.time(model)
        self.assertEqual((find(rows, "app-fax")["disposition"], find(rows, "app-fax")["rule"]), ("Migrate", "TIME-2"))
        self.assertIn("succeeded by API Gateway", find(rows, "app-fax")["basis"])
        element(model, "app-gateway")["lifecycle"] = "decommissioned"  # a retiring application is no successor
        rows = self.time(model)
        self.assertEqual(find(rows, "app-fax")["disposition"], "Eliminate")
        self.assertEqual(find(rows, "app-gateway")["disposition"], "Eliminate")

    def test_lifecycle_and_status_under_attributes_count(self):
        model = portfolio_model()
        element(model, "app-reporting")["attributes"]["status"] = "End of Life"
        self.assertEqual(find(self.time(model), "app-reporting")["disposition"], "Eliminate")

    def test_explicit_override_wins_in_any_form(self):
        model = portfolio_model()
        element(model, "app-portal")["time_disposition"] = "E"
        element(model, "app-kyc")["attributes"] = {"time_disposition": "Tolerate"}
        element(model, "app-fax")["time_disposition"] = "invest"
        rows = self.time(model)
        self.assertEqual((find(rows, "app-portal")["disposition"], find(rows, "app-portal")["rule"]), ("Eliminate", "TIME-1"))
        self.assertEqual(find(rows, "app-kyc")["disposition"], "Tolerate")
        self.assertEqual((find(rows, "app-fax")["disposition"], find(rows, "app-fax")["rule"]), ("Invest", "TIME-1"))

    def test_unrecognized_override_is_ignored_and_reported(self):
        model = portfolio_model()
        element(model, "app-kyc")["time_disposition"] = "keep forever"
        row = find(self.time(model), "app-kyc")
        self.assertEqual((row["disposition"], row["rule"]), ("Invest", "TIME-5"))
        self.assertIn("not tolerate, invest, migrate or eliminate", row["note"])

    def test_no_new_field_is_required_and_check_findings_do_not_change(self):
        """Zero mandatory schema additions: the model without any v1.4 key checks exactly as before."""
        self.write(governed_model())
        _, before = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        model = governed_model()
        element(model, "app-kyc")["time_disposition"] = "invest"
        element(model, "node-platform")["attributes"] = {"trust_zone": "Internal"}
        self.write(model)
        _, after = self.run_cli("check", "--repository", str(self.repo), "--phase", "ef")
        strip = lambda result: sorted((f["severity"], f["rule"], f.get("element") or "") for f in result["findings"])
        self.assertEqual(strip(before), strip(after))

    def test_owner_and_capabilities_come_from_the_model(self):
        row = find(self.time(portfolio_model()), "app-kyc")
        self.assertEqual(row["capabilities"], ["cap-kyc"])
        self.assertIn("Group Operations", row["owners"])


# ---------------------------------------------------------------- cross-trust-zone summary


class TrustZoneTest(LoadedModelCase):
    def test_zones_are_carried_from_what_hosts_each_element(self):
        placed = self.zones(portfolio_model())["placed"]
        self.assertEqual(placed["node-platform"], ("Internal", "stated"))
        self.assertEqual(placed["dev-server"], ("Internal", "via Onboarding Platform"))
        self.assertEqual(placed["app-portal"], ("Internal", "via Portal Image"))  # hosting wins over a serving service
        self.assertEqual(placed["app-kyc"], ("Internal", "via Application Hosting"))  # only a serving service reaches it
        self.assertEqual(placed["asvc-intake"], ("Internal", "via Onboarding Portal"))
        self.assertEqual(placed["app-gateway"], ("DMZ", "stated"))
        self.assertNotIn("app-fax", placed)

    def test_crossings_are_found_and_rated(self):
        result = self.zones(portfolio_model())
        found = {(c["source"], c["type"], c["target"]): c for c in result["crossings"]}
        self.assertEqual(set(found), {("app-gateway", "flow", "app-kyc"), ("app-kyc", "access", "data-customer"), ("app-portal", "access", "data-customer")})
        gateway = found[("app-gateway", "flow", "app-kyc")]
        self.assertEqual((gateway["source_zone"], gateway["target_zone"], gateway["kind"], gateway["encryption"], gateway["risk"]), ("DMZ", "Internal", "data flow", "no", "high"))
        self.assertIn("unencrypted", gateway["flags"])
        self.assertIn("gap-affected", gateway["flags"])  # the KYC Engine is new
        kyc = found[("app-kyc", "access", "data-customer")]
        self.assertEqual((kyc["kind"], kyc["encryption"], kyc["review"], kyc["sensitive"], kyc["risk"]), ("data access", "unknown", "unknown", "confidential", "high"))
        self.assertEqual(result["zones"], ["DMZ", "Internal", "Restricted data"])
        self.assertEqual(result["boundaries"], [("DMZ", "Internal"), ("Internal", "Restricted data")])
        self.assertEqual(result["counts"], {"high": 3, "medium": 0, "low": 0})

    def test_encrypted_and_reviewed_is_low_and_partial_is_medium(self):
        model = portfolio_model()
        for r in model["application"]["relationships"]:
            if (r["source"], r["target"]) == ("app-portal", "data-customer"):
                r["attributes"] = {"encrypted": True, "security_review": "approved"}
            if (r["source"], r["target"]) == ("app-kyc", "data-customer"):
                r["attributes"] = {"tls": "1.3"}
        element(model, "data-customer")["attributes"].pop("classification")
        element(model, "data-customer")["attributes"].pop("pci")
        found = {(c["source"], c["target"]): c for c in self.zones(model)["crossings"]}
        self.assertEqual(found[("app-portal", "data-customer")]["risk"], "low")
        self.assertEqual(found[("app-portal", "data-customer")]["flags"], [])
        self.assertEqual(found[("app-kyc", "data-customer")]["risk"], "medium")
        self.assertEqual(found[("app-kyc", "data-customer")]["flags"], ["not reviewed", "gap-affected"])

    def test_interfaces_are_named_as_such(self):
        model = portfolio_model()
        model["application"]["elements"].append({"id": "aif-partner-api", "type": "Application Interface", "name": "Partner API", "source": f"{IS}, IF1",
                                                 "attributes": {"trust_zone": "Internet"}})
        model["application"]["relationships"].append({"source": "aif-partner-api", "type": "serving", "target": "app-gateway"})
        found = {(c["source"], c["target"]): c for c in self.zones(model)["crossings"]}
        self.assertEqual(found[("aif-partner-api", "app-gateway")]["kind"], "interface")

    def test_links_within_one_zone_are_not_crossings(self):
        model = portfolio_model()
        element(model, "data-customer")["attributes"]["trust_zone"] = "Internal"
        crossings = self.zones(model)["crossings"]
        self.assertEqual([(c["source"], c["target"]) for c in crossings], [("app-gateway", "app-kyc")])

    def test_one_zoned_end_is_unresolved_not_a_crossing(self):
        model = portfolio_model()
        element(model, "data-customer")["attributes"].pop("trust_zone")
        result = self.zones(model)
        self.assertEqual(sorted((u["source"], u["target"]) for u in result["unresolved"]), [("app-kyc", "data-customer"), ("app-portal", "data-customer")])
        self.assertNotIn("data-customer", {c["target"] for c in result["crossings"]})

    def test_a_linked_location_gives_a_zone(self):
        model = portfolio_model()
        element(model, "node-platform")["attributes"] = {}
        model.setdefault("other", {"layer": "other", "elements": [], "relationships": []})
        model["other"]["elements"].append({"id": "loc-dc", "type": "Location", "name": "Primary data centre", "source": "Business Architecture, Locations, L1"})
        model["other"]["relationships"].append({"source": "loc-dc", "type": "aggregation", "target": "node-platform"})
        placed = self.zones(model)["placed"]
        self.assertEqual(placed["node-platform"][0], "Primary data centre")
        self.assertEqual(placed["app-portal"][0], "Primary data centre")

    def test_no_zones_means_nothing_to_report(self):
        result = self.zones(governed_model())
        self.assertEqual((result["zones"], result["crossings"], result["unresolved"]), ([], [], []))


# ---------------------------------------------------------------- render


class PortfolioViewTest(InitiativeTestCase):
    def render(self, *extra, model=None, manifest=None):
        if model is not None:
            self.write(model, manifest)
        code, result = self.run_cli("render", "--repository", str(self.repo), "--no-diagrams", *extra)
        self.assertEqual(code, 0, result)
        return result

    def test_render_writes_portfolio_time_with_rules_and_crossings(self):
        self.render(model=portfolio_model())
        text = (self.repo / "views" / "portfolio-time.md").read_text(encoding="utf-8")
        for expected in ("# Application portfolio: TIME disposition and trust-zone crossings", "## Summary", "| Migrate | 2 | Legacy KYC Screens, Old CRM |",
                         "| Legacy KYC Screens `app-legacy-kyc` | Logical Application Component | eliminated | **Migrate** | TIME-2 |",
                         "## Classification rules", "| TIME-7 | Tolerate |", "## Cross-trust-zone interfaces and data",
                         "Boundary crossings: 3 (high 3, medium 0, low 0) across 2 zone boundaries.",
                         "| **high** | API Gateway `app-gateway` | DMZ | KYC Engine `app-kyc` | Internal | data flow | no | unknown |",
                         "### Where each element sits", "| Internal | Onboarding Portal `app-portal` | via Portal Image |"):
            self.assertIn(expected, text)
        self.assertEqual(TRADEMARK_MISUSE.findall(text), [])

    def test_no_zone_yet_says_how_to_record_one(self):
        self.render(model=governed_model())
        text = (self.repo / "views" / "portfolio-time.md").read_text(encoding="utf-8")
        self.assertIn("No trust zone is recorded yet", text)

    def test_not_written_without_applications_or_zones(self):
        self.render(model=base.valid_model())
        self.assertFalse((self.repo / "views" / "portfolio-time.md").exists())

    def test_initiative_scoped_view_holds_only_its_applications(self):
        model = tagged(portfolio_model())
        element(model, "app-new-crm")["initiative"] = "cloud-move"
        for r in model["application"]["relationships"]:
            if r["source"] == "app-new-crm":
                r["initiative"] = "cloud-move"
        self.write(model)
        self.render("--initiative", "kyc-uplift")
        text = (self.repo / "views" / "initiatives" / "kyc-uplift" / "portfolio-time.md").read_text(encoding="utf-8")
        self.assertIn("Initiative scope: KYC uplift", text)
        self.assertIn("KYC Engine `app-kyc`", text)
        self.assertNotIn("New CRM", text)
        self.assertIn("Old CRM `app-old-crm` | Logical Application Component | unchanged | **Tolerate** | TIME-7", text)  # its replacement is out of scope

    def test_shipped_example_has_the_view(self):
        text = (ROOT / "examples" / "messy-memo" / "architecture" / "views" / "portfolio-time.md").read_text(encoding="utf-8")
        self.assertIn("| Eliminate | 1 | Wealth Onboarding Tool |", text)


# ---------------------------------------------------------------- publish: executive pack sections and the brief


@needs_docx
class ExecutivePackPortfolioTest(PublishTestCase):
    def test_executive_pack_carries_time_and_crossings_under_the_phase_sections(self):
        result = self.publish("--pack", "executive", model=portfolio_model())
        self.assertNotIn("Application portfolio disposition (TIME)", result["packs"]["executive"]["sections"])  # second-level, inside Phase C
        text = docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx")
        for expected in ("Application portfolio disposition (TIME)", "Move its users and data to a successor", "TIME-4", "replaced by New CRM",
                         "Cross-trust-zone interfaces and data", "API Gateway app-gateway (DMZ)", "unencrypted, not reviewed, gap-affected"):
            self.assertIn(expected, text)

    def test_executive_pack_without_zones_says_so(self):
        self.publish("--pack", "executive", model=governed_model())
        self.assertIn("No trust zone is recorded yet", docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx"))


BRIEF_SECTIONS = ["Architecture vision and strategic outcomes", "Target operating model", "Application TIME and trust-zone risk scorecard",
                  "Decisions needed", "Transition plateaus and investment timeline"]


@needs_docx
class BriefPackTest(PublishTestCase):
    def brief(self, *extra, model=None):
        result = self.publish("--pack", "brief", *extra, model=model or portfolio_model())
        return result, self.repo / "publish" / "Executive-Decision-Brief.docx"

    def test_brief_alone_writes_only_the_brief(self):
        result, path = self.brief()
        self.assertEqual([Path(p).name for p in result["written"]], ["Executive-Decision-Brief.docx"])
        self.assertEqual(list(result["packs"]), ["brief"])
        self.assertEqual(result["packs"]["brief"]["sections"], BRIEF_SECTIONS)
        self.assertTrue(path.is_file())

    def test_all_writes_the_brief_alongside_the_other_packs(self):
        result = self.publish(model=portfolio_model())
        self.assertEqual(list(result["packs"]), ["executive", "governance", "brief"])

    def test_brief_has_no_cover_page_and_one_portrait_section_with_the_operating_model(self):
        _, path = self.brief()
        document = docx.Document(str(path))
        self.assertEqual(document.paragraphs[0].text, "Executive Decision Brief")
        self.assertEqual(len(document.sections), 1)  # no landscape pages
        self.assertEqual(len(document.inline_shapes), 1)
        height_in = document.inline_shapes[0].height / 914400
        self.assertLessEqual(height_in, 4.01)
        text = docx_text(path)
        self.assertIn("Figure 1: Operating model transition: four-tier interaction model (baseline to target)", text)
        self.assertIn("registered trademarks of The Open Group", text)

    def test_brief_content_reads_for_leadership(self):
        _, path = self.brief()
        text = docx_text(path)
        for expected in ("Why we must change", "What we aim for", "Review board readiness:",
                         "8 applications in scope: 2 tolerate, 3 invest, 2 migrate, 1 eliminate.", "Move its users and data to a successor", "Legacy KYC Screens, Old CRM",
                         "Trust-zone boundaries:", "DMZ to Internal", "API Gateway to KYC Engine (data flow)", "stated unencrypted", "changes in this roadmap",
                         "Decide:", "1. Baseline", "2. Target", "KYC automation", "Hosting platform"):
            self.assertIn(expected, text)

    def test_brief_shows_no_raw_ids_or_schema_jargon(self):
        model = portfolio_model()
        model["application"].setdefault("open_questions", []).append(
            {"about": "app-old-crm", "question": "When does `app-old-crm` hand over to app-new-crm, and who signs off `cap-kyc`?", "owner": "CIO"})
        _, path = self.brief(model=model)
        text = docx_text(path)
        self.assertEqual(RAW_ID.findall(text), [])
        self.assertEqual(JARGON.findall(text), [])
        self.assertIn("When does Old CRM hand over to New CRM, and who signs off Identity Verification?", text)

    def test_decisions_are_grouped_by_owner_with_unassigned_last(self):
        model = portfolio_model()
        model["application"].setdefault("open_questions", []).append({"about": "app-fax", "question": "Who switches the fax gateway off?"})
        _, path = self.brief(model=model)
        document = docx.Document(str(path))
        headings = [p.text for p in document.paragraphs if p.style.name == "Heading 2"]
        self.assertTrue(headings, "decisions grouped under owner headings")
        self.assertEqual(headings[-1], "Owner to be assigned (1 decision)")
        self.assertIn("Decide: Who switches the fax gateway off? (concerns Fax Gateway)", docx_text(path))

    def test_long_decision_lists_are_capped_with_a_pointer_to_the_full_pack(self):
        model = portfolio_model()
        model["application"]["open_questions"] = [{"about": "app-kyc", "question": f"Question {i}?", "owner": f"Owner {i % 6}"} for i in range(30)]
        _, path = self.brief(model=model)
        text = docx_text(path)
        self.assertLessEqual(text.count("Decide:"), publisher.BRIEF_DECISIONS)
        self.assertRegex(text, r"\d+ more decisions are listed in the Architecture Definition and Roadmap pack")

    def test_business_case_feeds_intent_and_investment(self):
        model = portfolio_model()
        element(model, "wp-kyc")["cost_estimate"] = "GBP 1.2m"
        element(model, "wp-platform")["cost_estimate"] = 800000
        element(model, "wp-kyc")["readiness"] = "at risk"
        element(model, "wp-kyc")["attributes"] = {"start": "2027-01-01", "end": "2027-06-30"}
        self.write(model)
        (self.repo / "manifest.yaml").write_text("business_case:\n  strategic_intent: Verify every customer once.\n  sponsor: Chief Operating Officer\n"
                                                 "  currency: GBP\n  outcomes: [Onboarding in one day]\n  risks: [Vendor capacity]\n", encoding="utf-8")
        rc, result = self.run_cli("publish", "--repository", str(self.repo), "--pack", "brief")
        self.assertEqual(rc, 0, result)
        text = docx_text(self.repo / "publish" / "Executive-Decision-Brief.docx")
        for expected in ("Strategic intent: Verify every customer once. Sponsor: Chief Operating Officer.", "Onboarding in one day", "GBP 2,000,000",
                         "1 at risk", "2027-01-01 to 2027-06-30", "Risks to the plan: Vendor capacity."):
            self.assertIn(expected, text)

    def test_brief_without_migration_or_applications_still_reads(self):
        model = base.valid_model()
        result = self.publish("--pack", "brief", model=model)
        self.assertEqual(result["packs"]["brief"]["sections"], BRIEF_SECTIONS)
        text = docx_text(self.repo / "publish" / "Executive-Decision-Brief.docx")
        self.assertIn("No application is modelled yet", text)
        self.assertIn("No transition plateau or work package is planned yet.", text)
        self.assertEqual(RAW_ID.findall(text), [])

    def test_trademarks_are_used_as_adjectives(self):
        _, path = self.brief()
        self.assertEqual(TRADEMARK_MISUSE.findall(docx_text(path).replace(publisher.TRADEMARK_NOTICE, "")), [])


@needs_docx
class BriefInitiativeScopeTest(InitiativeTestCase):
    def test_brief_follows_the_initiative_scope(self):
        self.write(tagged(portfolio_model()))
        result = self.publish("--initiative", "kyc-uplift", "--pack", "brief")
        path = self.repo / "publish" / "initiatives" / "kyc-uplift" / "Executive-Decision-Brief.docx"
        self.assertEqual([Path(p) for p in result["written"]], [path])
        text = docx_text(path)
        self.assertIn("Scope: the KYC uplift initiative, with the shared enterprise elements it builds on.", text)
        self.assertIn("Scope: KYC uplift", text)
        self.assertNotIn("Hosting platform", text)  # cloud-move's work package
        self.assertIn("KYC automation", text)
        self.assertEqual(RAW_ID.findall(text), [])
        self.assertNotIn("kyc-uplift", text)


class PlainTextTest(LoadedModelCase):
    def test_plain_turns_ids_into_names_and_leaves_words(self):
        pack, loaded = self.loaded(portfolio_model())
        r = publisher.Reader(loaded, pack, aea_model.diagram_core(), aea_model.load_diagrams_module())
        self.assertEqual(publisher.plain(r, "Move `app-kyc` before app-portal"), "Move KYC Engine before Onboarding Portal")
        self.assertEqual(publisher.plain(r, "Retire `app-unknown-thing` at end-of-life"), "Retire Unknown thing at end-of-life")
        self.assertEqual(publisher.plain(r, "Run `gate-check` today"), "Run gate-check today")

    def test_plain_names_elements_of_other_initiatives_in_a_scoped_model(self):
        pack, loaded = self.loaded(tagged(portfolio_model()))
        scoped = aea_model.scope_to_initiative(loaded, "kyc-uplift")
        r = publisher.Reader(scoped, pack, aea_model.diagram_core(), aea_model.load_diagrams_module())
        self.assertNotIn("wp-platform", scoped.elements)
        self.assertEqual(publisher.plain(r, "after wp-platform"), "after Hosting platform")


class CliAndDocsTest(unittest.TestCase):
    def test_cli_help_offers_the_brief_pack(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            aea_model.main(["publish", "--help"])
        self.assertIn("brief", out.getvalue())
        self.assertIn("Executive-Decision-Brief.docx", out.getvalue())

    def test_docs_describe_the_new_views_and_pack(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8") + (ROOT / "docs" / "cli-reference.md").read_text(encoding="utf-8")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        for text, where in ((readme, "README"), (changelog, "CHANGELOG"), (aea_model.__doc__, "aea_model docstring")):
            for expected in ("portfolio-time.md", "--pack brief", "TIME"):
                self.assertIn(expected, text, where)
        self.assertIn("## 1.4.0 - 2026-12-13", changelog)
        skill = (ROOT / "skills" / "aea" / "aea-agent-chief-architect" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--pack brief", skill)
        self.assertEqual(TRADEMARK_MISUSE.findall(aea_model.__doc__.replace("TOGAF® and ArchiMate® are registered trademarks", "")), [])


if __name__ == "__main__":
    unittest.main()
