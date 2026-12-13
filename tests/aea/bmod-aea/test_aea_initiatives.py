# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v1.2 Milestone 1: multi-initiative scoping (`--initiative` on check, render, publish and handoff, the
`initiatives` registry in manifest.yaml), cross-initiative collision detection and the Work Package plateau
sequencing warning.
Run: uv run --with pytest --with pyyaml --with python-docx pytest tests/aea"""

import copy
import json
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_diagrams import TRADEMARK_MISUSE, element  # noqa: E402
from test_aea_model_phase_ef import MP, phase_ef_model  # noqa: E402
from test_aea_publish import PublishTestCase, docx_text, governed_model, needs_docx  # noqa: E402

aea_model = base.aea_model

REGISTRY = {"initiatives": [
    {"id": "kyc-uplift", "name": "KYC uplift", "status": "active", "owner": "Head of Onboarding"},
    {"id": "cloud-move", "name": "Cloud move", "status": "active", "owner": "CIO"},
    {"id": "legacy-exit", "name": "Legacy exit", "status": "completed", "owner": "CIO"},
]}
CLOUD = ("wp-platform", "dlv-platform", "tsvc-hosting")  # cloud-move's own elements
KYC = ("wp-kyc", "dlv-kyc", "app-kyc", "gap-kyc")  # kyc-uplift's own elements


def tag(model: dict, initiative: str, ids) -> dict:
    for eid in ids:
        element(model, eid)["initiative"] = initiative
    return model


def tagged(model: dict | None = None) -> dict:
    """The Phase E/F model (or `model`) split between two initiatives; everything else stays shared."""
    model = model or phase_ef_model()
    return tag(tag(model, "cloud-move", CLOUD), "kyc-uplift", KYC)


def rel(model: dict, source: str, type_: str, target: str) -> dict:
    for layer in model.values():
        for r in layer.get("relationships", []):
            if (r["source"], r["type"], r["target"]) == (source, type_, target):
                return r
    raise KeyError((source, type_, target))


def competing(model: dict, status: str = "active") -> dict:
    """cloud-move also schedules work on cap-kyc, which kyc-uplift's Gap already concerns."""
    model["implementation"]["elements"] += [
        {"id": "wp-cap-rework", "type": "Work Package", "name": "Capability rework", "source": f"{MP}, Work packages, WP3", "initiative": "cloud-move"},
        {"id": "dlv-cap-rework", "type": "Deliverable", "name": "Reworked KYC capability", "source": f"{MP}, Work packages, DL3", "initiative": "cloud-move"},
    ]
    model["implementation"]["relationships"] += [
        {"source": "wp-cap-rework", "type": "realization", "target": "dlv-cap-rework"},
        {"source": "dlv-cap-rework", "type": "realization", "target": "cap-kyc"},
    ]
    model["business"]["relationships"].append({"source": "ou-ops", "type": "assignment", "target": "wp-cap-rework"})
    return model


def mid_plateau(model: dict) -> dict:
    """A transition Plateau between baseline and target that already holds the KYC Engine, so wp-kyc completes towards
    it while wp-platform (hosting, held only by the target) completes towards the target."""
    element(model, "pl-target")["order"] = 3
    model["implementation"]["elements"].append({"id": "pl-mid", "type": "Plateau", "name": "Transition", "order": 2, "source": f"{MP}, Plateaus, PL3"})
    model["implementation"]["relationships"] += [
        {"source": "pl-mid", "type": "aggregation", "target": "app-kyc"},
        {"source": "pl-baseline", "type": "triggering", "target": "pl-mid"},
        {"source": "pl-mid", "type": "triggering", "target": "pl-target"},
    ]
    return model


class InitiativeTestCase(PublishTestCase):
    """A temporary architecture repository with an optional manifest.yaml; publish and handoff never launch a browser,
    Word or LibreOffice (PublishTestCase patches them)."""

    def write(self, model, manifest=REGISTRY):
        base.AeaModelTest.write(self, model)
        path = self.repo / "manifest.yaml"
        if manifest is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")

    def check(self, *extra, model=None, manifest=REGISTRY):
        if model is not None:
            self.write(model, manifest)
        return self.run_cli("check", "--repository", str(self.repo), *extra)

    def found(self, result, rule, severity=None):
        return [f for f in result["findings"] if f["rule"] == rule and (severity is None or f["severity"] == severity)]

    def errors_of(self, *extra):
        """Exit code and stderr JSON of a run that should refuse with exit 2."""
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = aea_model.main(list(extra))
        return code, json.loads(err.getvalue())


# ---------------------------------------------------------------- metadata, registry and scope


class InitiativeMetadataTest(InitiativeTestCase):
    def test_tagged_model_checks_clean_with_no_new_findings(self):
        code, result = self.check("--phase", "ef", model=tagged())
        self.assertEqual(code, 0, result)
        for rule in ("initiative-collision", "initiative-unknown", "plateau-sequence", "schema"):
            self.assertEqual(self.found(result, rule), [], rule)

    def test_both_tag_forms_are_accepted_and_merged(self):
        model = tagged()
        element(model, "cap-kyc")["initiatives"] = ["kyc-uplift", "cloud-move"]
        element(model, "app-kyc")["initiatives"] = ["kyc-uplift", "legacy-exit"]  # with `initiative: kyc-uplift` as well
        self.write(model)
        _, loaded, findings = aea_model.load(str(self.repo), None)
        self.assertFalse([f for f in findings if f["severity"] == "error"], findings)
        self.assertEqual(aea_model.initiatives_of(loaded.elements["app-kyc"]), ["kyc-uplift", "legacy-exit"])
        self.assertEqual(aea_model.initiatives_of(loaded.elements["cap-kyc"]), ["kyc-uplift", "cloud-move"])
        self.assertEqual(aea_model.initiatives_of(loaded.elements["cap-onboarding"]), [])

    def test_malformed_tags_are_schema_errors(self):
        model = tagged()
        element(model, "cap-kyc")["initiative"] = "KYC Uplift"
        element(model, "app-portal")["initiatives"] = "kyc-uplift"
        rel(model, "wp-kyc", "realization", "dlv-kyc")["initiatives"] = [1]
        model["implementation"].setdefault("open_questions", []).append({"about": "model", "question": "Who funds it?", "owner": "CFO", "initiative": ["x"]})
        code, result = self.check(model=model)
        self.assertEqual(code, 1)
        messages = " ".join(f["message"] for f in self.found(result, "schema", "error"))
        self.assertIn("`initiative` must be one kebab-case initiative id", messages)
        self.assertIn("`initiatives` must be a list of kebab-case initiative ids", messages)
        self.assertIn("open question: `initiative` must be one kebab-case initiative id", messages)
        self.assertIn("relationship 'wp-kyc' -> 'dlv-kyc'", messages)

    def test_manifest_registry_problems_are_schema_errors(self):
        manifest = {"initiatives": [
            {"id": "kyc-uplift", "status": "running"},
            {"id": "Cloud Move"},
            {"id": "legacy-exit"}, {"id": "legacy-exit"},
            "not-a-mapping",
        ]}
        code, result = self.check(model=tagged(), manifest=manifest)
        self.assertEqual(code, 1)
        errors = [f for f in self.found(result, "schema", "error") if f.get("file") == "manifest.yaml"]
        self.assertEqual(len(errors), 4, errors)
        text = " ".join(f["message"] for f in errors)
        for expected in ("`status` is 'running'", "id 'Cloud Move' is missing or not kebab-case", "'legacy-exit' is listed twice", "initiatives[4] must be a mapping"):
            self.assertIn(expected, text)
        code, result = self.check(model=tagged(), manifest={"initiatives": {"kyc-uplift": {}}})
        self.assertEqual((code, self.found(result, "schema")[0]["message"]), (1, "`initiatives` must be a list"))

    def test_tag_outside_the_registry_is_a_warning_with_a_hint(self):
        model = tagged()
        element(model, "cap-kyc")["initiative"] = "mystery-programme"
        code, result = self.check(model=model)
        self.assertEqual(code, 0, result)
        [warning] = self.found(result, "initiative-unknown", "warning")
        self.assertEqual(warning["element"], "cap-kyc")
        self.assertIn("mystery-programme", warning["message"])
        self.assertIn("manifest.yaml", warning["hint"])
        code, result = self.check(model=model, manifest=None)  # no registry: any tag goes
        self.assertEqual(self.found(result, "initiative-unknown"), [])


class InitiativeScopeTest(InitiativeTestCase):
    def scoped(self, initiative, model=None, manifest=REGISTRY):
        self.write(model or tagged(), manifest)
        pack, loaded, findings = aea_model.load(str(self.repo), None)
        return loaded, aea_model.scope_to_initiative(loaded, initiative)

    def test_scope_keeps_shared_elements_and_its_own_only(self):
        whole, scoped = self.scoped("kyc-uplift")
        for eid in KYC + ("cap-kyc", "cap-onboarding", "pl-baseline", "pl-target", "iev-contract", "req-mr-cutover"):
            self.assertIn(eid, scoped.elements)
        for eid in CLOUD:
            self.assertNotIn(eid, scoped.elements)
        self.assertEqual(set(scoped.elements), {e for e, el in whole.elements.items() if e not in CLOUD})
        self.assertIs(scoped.full, whole)
        self.assertEqual(scoped.initiative, REGISTRY["initiatives"][0])

    def test_relationships_need_both_ends_and_their_own_tag_in_scope(self):
        model = tagged()
        rel(model, "pl-target", "aggregation", "cap-kyc")["initiative"] = "cloud-move"
        _, scoped = self.scoped("kyc-uplift", model)
        pairs = {(r["source"], r["type"], r["target"]) for r in scoped.relationships}
        self.assertNotIn(("wp-platform", "triggering", "wp-kyc"), pairs)  # its source belongs to cloud-move
        self.assertNotIn(("pl-target", "aggregation", "cap-kyc"), pairs)  # tagged for cloud-move
        self.assertIn(("wp-kyc", "realization", "dlv-kyc"), pairs)
        self.assertIn(("pl-baseline", "triggering", "pl-target"), pairs)

    def test_open_questions_follow_their_tag_and_what_they_are_about(self):
        model = tagged()
        model["implementation"]["open_questions"] = [
            {"about": "wp-platform", "question": "Which region hosts it?", "owner": "CIO"},
            {"about": "model", "question": "Who chairs the board?", "owner": "CEO"},
            {"about": "model", "question": "Is the cloud budget approved?", "owner": "CFO", "initiative": "cloud-move"},
            {"about": "cap-kyc", "question": "Who owns KYC rules?", "owner": "COO", "initiatives": ["kyc-uplift"]},
        ]
        _, scoped = self.scoped("kyc-uplift", model)
        added = [q for q in scoped.open_questions if q["file"] == "model/implementation.yaml"]
        self.assertEqual([q["question"] for q in added], ["Who chairs the board?", "Who owns KYC rules?"])
        self.assertEqual(added[1]["initiatives"], ["kyc-uplift"])
        self.assertIn("Is KYC owned centrally?", [q["question"] for q in scoped.open_questions])  # the fixture's own, shared

    def test_check_scoped_reports_scope_and_counts(self):
        self.write(tagged())
        code, whole = self.check("--phase", "ef")
        code_scoped, scoped = self.check("--phase", "ef", "--initiative", "kyc-uplift", "--report", str(self.repo / "views" / "check-kyc.md"))
        self.assertEqual((code, code_scoped), (0, 0), scoped)
        self.assertEqual(scoped["initiative"], {"id": "kyc-uplift", "name": "KYC uplift", "status": "active", "owner": "Head of Onboarding"})
        self.assertEqual(scoped["counts"]["elements"], whole["counts"]["elements"] - len(CLOUD))
        self.assertNotIn("initiative", whole)
        report = (self.repo / "views" / "check-kyc.md").read_text(encoding="utf-8")
        self.assertIn("- Initiative scope: KYC uplift (`kyc-uplift`), active, owner Head of Onboarding; shared enterprise elements plus those tagged for it", report)

    def test_scoped_check_judges_completeness_within_the_scope(self):
        model = tagged()
        element(model, "tsvc-hosting").pop("initiative")  # a shared new service only cloud-move delivers
        code, result = self.check("--phase", "ef", "--initiative", "kyc-uplift", model=model)
        self.assertEqual(code, 1)
        self.assertIn("tsvc-hosting", {f.get("element") for f in result["findings"] if f["severity"] == "error"})

    def test_unknown_initiative_is_refused(self):
        self.write(tagged())
        code, error = self.errors_of("check", "--repository", str(self.repo), "--initiative", "nope")
        self.assertEqual(code, 2)
        self.assertIn("not in the `initiatives` registry of manifest.yaml; it lists cloud-move, kyc-uplift, legacy-exit", error["error"])
        code, error = self.errors_of("check", "--repository", str(self.repo), "--initiative", "Not Kebab")
        self.assertEqual((code, "is not a kebab-case initiative id" in error["error"]), (2, True))

    def test_without_registry_any_tag_in_the_model_scopes(self):
        self.write(tagged(), manifest=None)
        code, result = self.check("--initiative", "cloud-move")
        self.assertEqual((code, result["initiative"]), (0, {"id": "cloud-move"}))
        code, error = self.errors_of("check", "--repository", str(self.repo), "--initiative", "kyc-ops")
        self.assertEqual(code, 2)
        self.assertIn("no element, relationship or open question is tagged with it", error["error"])

    def test_scoped_run_still_reports_schema_errors_from_other_initiatives(self):
        model = tagged()
        element(model, "wp-platform")["gap"] = "sideways"
        code, result = self.check("--initiative", "kyc-uplift", model=model)
        self.assertEqual(code, 1)
        self.assertIn("wp-platform", {f.get("element") for f in self.found(result, "schema", "error")})


class BackwardCompatibilityTest(InitiativeTestCase):
    def test_untagged_model_without_flag_prints_exactly_as_before(self):
        model = phase_ef_model()
        model["implementation"]["open_questions"] = [{"about": "wp-kyc", "question": "Which vendor?", "owner": "CIO"}]
        code, result = self.check("--phase", "ef", "--report", str(self.repo / "r.md"), model=model, manifest=None)
        self.assertEqual(code, 0, result)
        self.assertNotIn("initiative", result)
        self.assertEqual(result["open_questions"][-1], {"about": "wp-kyc", "question": "Which vendor?", "owner": "CIO", "file": "model/implementation.yaml"})
        self.assertTrue(all(set(q) == {"about", "question", "owner", "file"} for q in result["open_questions"]))
        self.assertNotIn("Initiative scope", (self.repo / "r.md").read_text(encoding="utf-8"))

    def test_tagged_model_without_flag_is_the_whole_repository(self):
        self.write(tagged())
        _, untagged = self.check("--phase", "ef", model=phase_ef_model(), manifest=None)
        _, whole = self.check("--phase", "ef", model=tagged())
        self.assertEqual(whole["counts"], untagged["counts"])
        self.assertEqual([(f["rule"], f.get("element"), f["message"]) for f in whole["findings"]],
                         [(f["rule"], f.get("element"), f["message"]) for f in untagged["findings"]])

    def test_render_without_flag_writes_views_unstamped_in_place(self):
        self.write(tagged())
        code, result = self.run_cli("render", "--repository", str(self.repo))
        self.assertEqual(code, 0, result)
        self.assertNotIn("initiative", result)
        self.assertFalse((self.repo / "views" / "initiatives").exists())
        for path in (self.repo / "views").glob("*.md"):
            self.assertNotIn("Initiative scope", path.read_text(encoding="utf-8"), path.name)
        self.assertNotIn("Initiative scope", (self.repo / "views" / "diagrams.html").read_text(encoding="utf-8"))

    def test_scoping_leaves_the_whole_model_unchanged(self):
        self.write(tagged())
        _, whole, _ = aea_model.load(str(self.repo), None)
        before = (dict(whole.elements), list(whole.relationships), list(whole.open_questions))
        aea_model.scope_to_initiative(whole, "kyc-uplift")
        self.assertEqual((dict(whole.elements), list(whole.relationships), list(whole.open_questions)), before)


# ---------------------------------------------------------------- collisions


class CollisionTest(InitiativeTestCase):
    def test_two_active_initiatives_scheduling_work_on_one_capability_warn(self):
        code, result = self.check(model=competing(tagged()))
        self.assertEqual(code, 0, result)
        [collision] = self.found(result, "initiative-collision")
        self.assertEqual((collision["severity"], collision["element"], collision["initiatives"]), ("warning", "cap-kyc", ["cloud-move", "kyc-uplift"]))
        self.assertEqual(collision["message"], "2 initiatives change this Business Capability: `cloud-move` (active) schedules Work Package `wp-cap-rework`; "
                                               "`kyc-uplift` (active) schedules Work Package `wp-kyc`")
        self.assertIn("triggering", collision["hint"])

    def test_completed_or_proposed_initiative_makes_it_info(self):
        for status in ("completed", "proposed"):
            registry = copy.deepcopy(REGISTRY)
            registry["initiatives"][1]["status"] = status
            code, result = self.check(model=competing(tagged()), manifest=registry)
            [collision] = self.found(result, "initiative-collision")
            self.assertEqual(collision["severity"], "info", status)
            self.assertIn(f"`cloud-move` ({status})", collision["message"])

    def test_one_element_modified_by_two_initiatives(self):
        model = tagged()
        element(model, "cap-kyc")["initiatives"] = ["kyc-uplift", "legacy-exit"]  # enhanced in the fixture
        element(model, "proc-check-id")["initiatives"] = ["kyc-uplift", "cloud-move"]  # eliminated
        code, result = self.check(model=model)
        found = {f["element"]: f for f in self.found(result, "initiative-collision")}
        self.assertEqual(found["proc-check-id"]["severity"], "warning")
        self.assertIn("`cloud-move` (active) retires it", found["proc-check-id"]["message"])
        self.assertEqual(found["cap-kyc"]["severity"], "info")  # legacy-exit is completed
        self.assertIn("`legacy-exit` (completed) modifies it", found["cap-kyc"]["message"])

    def test_replacing_relationship_counts_as_a_change(self):
        model = tagged()
        model["application"]["elements"].append({"id": "app-new-portal", "type": "Physical Application Component", "name": "New Portal",
                                                 "source": "assumption", "gap": "new", "initiative": "cloud-move"})
        model["application"]["relationships"].append({"source": "app-new-portal", "type": "association", "target": "app-portal", "label": "replaces"})
        element(model, "app-portal")["initiative"] = "kyc-uplift"
        element(model, "app-portal")["gap"] = "enhanced"
        code, result = self.check(model=model)
        [collision] = self.found(result, "initiative-collision")
        self.assertEqual(collision["element"], "app-portal")
        self.assertIn("`cloud-move` (active) replaces it through `app-new-portal`", collision["message"])

    def test_one_initiative_or_shared_work_never_collides(self):
        model = competing(tagged())
        for eid in ("wp-cap-rework", "dlv-cap-rework"):
            element(model, eid).pop("initiative")
        code, result = self.check(model=model)
        self.assertEqual(self.found(result, "initiative-collision"), [])
        code, result = self.check(model=competing(phase_ef_model()), manifest=None)
        self.assertEqual(self.found(result, "initiative-collision"), [])

    def test_new_element_of_a_minor_type_is_not_a_collision(self):
        model = tagged()
        element(model, "proc-check-id")["gap"] = "new"  # a new process both touch is not a baseline element nor a key type
        element(model, "proc-check-id")["initiatives"] = ["kyc-uplift", "cloud-move"]
        code, result = self.check(model=model)
        self.assertEqual(self.found(result, "initiative-collision"), [])

    def test_scoped_check_reports_only_collisions_it_is_part_of(self):
        model = competing(tagged())
        self.write(model)
        for initiative, expected in (("kyc-uplift", 1), ("cloud-move", 1), ("legacy-exit", 0)):
            code, result = self.check("--initiative", initiative)
            self.assertEqual(len(self.found(result, "initiative-collision")), expected, initiative)
        _, result = self.check("--initiative", "kyc-uplift")
        self.assertNotIn("wp-cap-rework", {f.get("element") for f in result["findings"]} - {None})  # judged on the whole model, reported here

    def test_collisions_are_deterministic_and_reported_with_hint(self):
        model = competing(tagged())
        element(model, "proc-check-id")["initiatives"] = ["kyc-uplift", "cloud-move"]
        self.write(model)
        runs = [self.check("--report", str(self.repo / "views" / f"r{i}.md"))[1] for i in range(2)]
        self.assertEqual(self.found(runs[0], "initiative-collision"), self.found(runs[1], "initiative-collision"))
        self.assertEqual([f["element"] for f in self.found(runs[0], "initiative-collision")], ["cap-kyc", "proc-check-id"])
        report = (self.repo / "views" / "r0.md").read_text(encoding="utf-8")
        self.assertIn("| initiative-collision | `cap-kyc` |", report)
        self.assertIn("Fix: Agree which initiative owns the change", report)


# ---------------------------------------------------------------- plateau sequencing


class PlateauSequenceTest(InitiativeTestCase):
    def test_trigger_into_an_earlier_plateau_warns(self):
        code, result = self.check(model=mid_plateau(tagged()))
        self.assertEqual(code, 0, result)
        [warning] = self.found(result, "plateau-sequence")
        self.assertEqual((warning["severity"], warning["element"], warning["relationship"]), ("warning", "wp-platform", "wp-platform -> wp-kyc"))
        self.assertEqual(warning["message"], "`wp-platform` triggers `wp-kyc`, but `wp-platform` completes towards Plateau `pl-target` (#3), "
                                             "after `wp-kyc`'s Plateau `pl-mid` (#2)")
        self.assertIn("Move `wp-platform`'s Deliverables to Plateau `pl-mid` or earlier", warning["hint"])

    def test_dependency_in_plateau_order_is_fine(self):
        model = mid_plateau(phase_ef_model())
        rel(model, "wp-platform", "triggering", "wp-kyc").update({"source": "wp-kyc", "target": "wp-platform"})
        code, result = self.check(model=model, manifest=None)
        self.assertEqual(self.found(result, "plateau-sequence"), [])
        code, result = self.check(model=phase_ef_model(), manifest=None)  # both on the target: same plateau is fine
        self.assertEqual(self.found(result, "plateau-sequence"), [])

    def test_feeding_a_deliverable_into_an_earlier_work_package_warns(self):
        model = mid_plateau(phase_ef_model())
        model["implementation"]["relationships"].remove(rel(model, "wp-platform", "triggering", "wp-kyc"))
        model["implementation"]["relationships"].append({"source": "dlv-platform", "type": "association", "target": "wp-kyc", "label": "input"})
        code, result = self.check(model=model, manifest=None)
        [warning] = self.found(result, "plateau-sequence")
        self.assertTrue(warning["message"].startswith("`wp-platform` feeds Deliverable `dlv-platform` to `wp-kyc`"), warning["message"])

    def test_flow_between_work_packages_counts_when_the_pack_allows_it(self):
        model = mid_plateau(phase_ef_model())
        rel(model, "wp-platform", "triggering", "wp-kyc")["type"] = "flow"
        self.write(model, None)
        pack, loaded, _ = aea_model.load(str(self.repo), None)
        self.assertIn(("wp-platform", "wp-kyc", "flows to"), aea_model.work_package_dependencies(loaded, pack))
        code, result = self.check()
        [warning] = self.found(result, "plateau-sequence")
        self.assertIn("`wp-platform` flows to `wp-kyc`", warning["message"])

    def test_unplaced_work_packages_are_not_judged(self):
        model = mid_plateau(phase_ef_model())
        model["implementation"]["relationships"].remove(rel(model, "dlv-platform", "realization", "tsvc-hosting"))
        code, result = self.check(model=model, manifest=None)
        self.assertEqual(self.found(result, "plateau-sequence"), [])

    def test_scoped_check_still_sees_cross_initiative_sequencing(self):
        self.write(mid_plateau(tagged()))
        _, kyc = self.check("--initiative", "kyc-uplift")
        _, legacy = self.check("--initiative", "legacy-exit")
        self.assertEqual(len(self.found(kyc, "plateau-sequence")), 1)  # wp-platform is out of scope, wp-kyc is in it
        self.assertEqual(self.found(legacy, "plateau-sequence"), [])  # neither end is legacy-exit's


# ---------------------------------------------------------------- render, publish and handoff


class RenderScopeTest(InitiativeTestCase):
    def test_render_writes_a_stamped_scoped_copy_beside_the_whole_views(self):
        self.write(tagged())
        code, result = self.run_cli("render", "--repository", str(self.repo), "--initiative", "kyc-uplift")
        self.assertEqual(code, 0, result)
        folder = self.repo / "views" / "initiatives" / "kyc-uplift"
        self.assertEqual(result["initiative"]["id"], "kyc-uplift")
        self.assertTrue(all(Path(p).is_relative_to(folder) for p in result["written"]), result["written"])
        self.assertFalse((self.repo / "views" / "capability-map.md").exists())  # the whole repository's views are not touched
        stamp = "_Initiative scope: KYC uplift (`kyc-uplift`), active, owner Head of Onboarding."
        for path in folder.glob("*.md"):
            text = path.read_text(encoding="utf-8")
            self.assertIn(stamp, text, path.name)
            self.assertNotIn(b"\r\n", path.read_bytes(), path.name)
        roadmap = (folder / "roadmap.md").read_text(encoding="utf-8")
        self.assertIn("`wp-kyc`", roadmap)
        self.assertNotIn("wp-platform", roadmap)
        self.assertIn("Initiative scope: KYC uplift (kyc-uplift)", (folder / "diagrams.html").read_text(encoding="utf-8"))

    def test_scoped_views_keep_trademark_hygiene(self):
        self.write(tagged())
        self.run_cli("render", "--repository", str(self.repo), "--initiative", "cloud-move")
        for path in (self.repo / "views" / "initiatives" / "cloud-move").rglob("*"):
            if path.suffix in (".md", ".html", ".svg", ".mmd"):
                self.assertIsNone(TRADEMARK_MISUSE.search(path.read_text(encoding="utf-8")), path.name)

    def test_render_refuses_unknown_initiative(self):
        self.write(tagged())
        code, error = self.errors_of("render", "--repository", str(self.repo), "--initiative", "nope")
        self.assertEqual(code, 2)
        self.assertIn("nope", error["error"])


@needs_docx
class PublishScopeTest(InitiativeTestCase):
    def test_publish_stamps_cover_and_summaries_and_writes_under_initiatives(self):
        self.write(tagged(governed_model()))
        result = self.publish("--initiative", "kyc-uplift")
        folder = self.repo / "publish" / "initiatives" / "kyc-uplift"
        self.assertEqual(result["initiative"]["id"], "kyc-uplift")
        self.assertEqual(sorted(Path(p).name for p in result["written"]), ["Architecture-Definition-and-Roadmap.docx", "Executive-Decision-Brief.docx", "Governance-and-Change-Log.docx"])
        self.assertTrue(all(Path(p).parent == folder for p in result["written"]))
        for name in ("Architecture-Definition-and-Roadmap.docx", "Governance-and-Change-Log.docx"):
            text = docx_text(folder / name)
            self.assertIn("Initiative scope", text, name)
            self.assertIn("KYC uplift (kyc-uplift), active, owner Head of Onboarding", text, name)
            self.assertNotIn("Hosting platform", text, name)  # wp-platform's name: cloud-move's work is left out

    def test_publish_without_flag_has_no_stamp(self):
        self.write(tagged(governed_model()))
        result = self.publish("--pack", "executive")
        self.assertNotIn("initiative", result)
        self.assertNotIn("Initiative scope", docx_text(self.repo / "publish" / "Architecture-Definition-and-Roadmap.docx"))

    def test_scoped_drift_does_not_read_other_initiatives_as_removed(self):
        self.write(tagged(governed_model()))
        state = aea_model.model_state(str(self.repo), None)
        _, whole, _ = aea_model.load(str(self.repo), None)
        scoped = aea_model.scope_to_initiative(whole, "kyc-uplift")
        naive = aea_model.state_changes(state, aea_model.state_of(scoped))
        drift = aea_model.state_changes(aea_model.scoped_state(state, scoped), aea_model.state_of(scoped))
        self.assertTrue(naive["removed"])  # what comparing against the whole snapshot would wrongly report
        self.assertEqual((drift["removed"], drift["added"], drift["changed"], drift["relationships_removed"]), ([], [], [], []))


class HandoffScopeTest(InitiativeTestCase):
    def test_list_shows_only_the_initiatives_work_packages(self):
        self.write(tagged())
        result = self.handoff("--list", "--initiative", "kyc-uplift")
        self.assertEqual(([w["id"] for w in result["work_packages"]], result["initiative"]["id"]), (["wp-kyc"], "kyc-uplift"))
        result = self.handoff("--list")
        self.assertEqual([w["id"] for w in result["work_packages"]], ["wp-platform", "wp-kyc"])
        self.assertNotIn("initiative", result)

    def test_markdown_handoff_is_stamped_and_scoped(self):
        self.write(tagged())
        result = self.handoff("--all", "--markdown-only", "--initiative", "kyc-uplift")
        folder = self.repo / "handoff" / "initiatives" / "kyc-uplift" / "wp-kyc"
        self.assertEqual(list(result["handoffs"]), ["wp-kyc"])
        text = (folder / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertIn("| **Initiative scope** | KYC uplift (`kyc-uplift`), active, owner Head of Onboarding |", text)
        self.assertIn("**Initiative scope:** KYC uplift", text)
        self.assertIn("initiative: kyc-uplift\nwork_package: wp-kyc", text)
        self.assertNotIn("wp-platform", text)  # its predecessor belongs to cloud-move

    def test_work_package_of_another_initiative_is_refused(self):
        self.write(tagged())
        code, error = self.errors_of("handoff", "--repository", str(self.repo), "--work-package", "wp-platform", "--initiative", "kyc-uplift", "--markdown-only")
        self.assertEqual(code, 2)
        self.assertIn("'wp-platform' is not a Work Package in initiative 'kyc-uplift'; it holds wp-kyc", error["error"])

    def test_initiative_with_no_work_package_is_refused(self):
        self.write(tagged())
        code, error = self.errors_of("handoff", "--repository", str(self.repo), "--all", "--initiative", "legacy-exit", "--markdown-only")
        self.assertEqual(code, 2)
        self.assertIn("initiative 'legacy-exit' holds no Work Package", error["error"])

    def test_handoff_without_flag_is_unchanged(self):
        self.write(tagged())
        self.handoff("--work-package", "wp-kyc", "--markdown-only")
        text = (self.repo / "handoff" / "wp-kyc" / "Handoff-wp-kyc.md").read_text(encoding="utf-8")
        self.assertNotIn("Initiative scope", text)
        self.assertIn("\nwork_package: wp-kyc", text)
        self.assertNotIn("initiative:", text)


if __name__ == "__main__":
    unittest.main()
