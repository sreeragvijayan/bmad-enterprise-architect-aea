# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v3.1.0 slice 1: the baseline `includes:` contract ({id, source, ref?, scope?, mode?}) in aea_includes.py:
local baseline resolution, layer scope, DAG cycle detection, read-only id conflict blocking and `_origin` provenance,
with the v2.0 `{path, alias, readonly}` shape left exactly as it was.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_includes_v31.py"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
import test_aea_polyrepo_v2 as poly  # noqa: E402

aea_model = base.aea_model
aea_includes = aea_model.aea_includes
BASELINE = "../../enterprise-baseline/architecture"


class ContractTestCase(poly.PolyRepoTestCase):
    def contract(self, **extra) -> dict:
        return {"schema_version": "2.0", "includes": [{"id": "enterprise-core", "source": BASELINE, **extra}]}

    def load(self, repo: Path | None = None):
        _, model, findings = aea_model.load(str(repo or self.repo), None)
        return model, findings

    @staticmethod
    def all_findings(result) -> list:
        return result["findings"] + result.get("upstream_findings", [])


# ---------------------------------------------------------------- resolution and scope


class ResolutionTest(ContractTestCase):
    def test_local_baseline_resolves_and_is_summarized(self):
        self.manifest(self.contract(ref="v2.4.0"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        (inc,) = result["includes"]
        self.assertEqual(inc["alias"], "enterprise-core")
        self.assertEqual((inc["source"], inc["ref"], inc["mode"], inc["readonly"]), (BASELINE, "v2.4.0", "readonly", True))
        self.assertNotIn("scope", inc)
        self.assertEqual(inc["elements"], 8)
        self.assertEqual(result["counts"]["upstream_elements"], 8)
        self.assertIn("include-ref-recorded", {f["rule"] for f in result["findings"] if f["severity"] == "info"})

    def test_mode_defaults_to_readonly_and_no_ref_means_no_note(self):
        self.manifest(self.contract())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["includes"][0]["mode"], "readonly")
        self.assertNotIn("ref", result["includes"][0])
        self.assertNotIn("include-ref-recorded", {f["rule"] for f in self.all_findings(result)})

    def test_scope_reads_only_the_named_layers(self):
        self.manifest(self.contract(scope=["strategy"]))
        model, findings = self.load()
        self.assertEqual(model.includes[0]["scope"], ["strategy"])
        self.assertEqual(set(model.includes[0]["files"]), {"strategy"})
        upstream = {e for e, el in model.elements.items() if el.get("_included")}
        self.assertEqual(upstream, {"cap-onboarding", "cap-kyc", "vs-acquire", "vs-acquire-apply", "vs-acquire-verify"})
        self.assertNotIn("include-scope", {f["rule"] for f in findings})

    def test_scope_naming_an_unknown_layer_is_an_error(self):
        self.manifest(self.contract(scope=["strategy", "astrology"]))
        code, result = self.check()
        self.assertEqual(code, 1)
        errors = [f for f in result["findings"] if f["rule"] == "include-scope"]
        self.assertEqual(len(errors), 1)
        self.assertIn("astrology", errors[0]["message"])

    def test_scope_naming_a_layer_the_baseline_lacks_warns(self):
        self.manifest(self.contract(scope=["motivation", "strategy", "technology"]))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertIn("include-scope-empty", {f["rule"] for f in result["findings"] if f["severity"] == "warning"})

    def test_scope_narrows_nested_includes(self):
        upstream = poly.split_model()[0]
        group = self.root / "group" / "architecture"
        poly.write_model(group, {"motivation": upstream.pop("motivation")})
        poly.write_model(self.baseline, upstream)
        self.manifest({"includes": [{"id": "group", "source": "../../group/architecture"}]}, repo=self.baseline)
        self.manifest(self.contract(scope=["strategy"]))
        model, _ = self.load()
        by_alias = {inc["alias"]: inc for inc in model.includes}
        self.assertEqual(by_alias["group"]["files"], {})
        self.assertEqual(by_alias["group"]["via"], "enterprise-core")

    def test_diamond_is_read_once(self):
        shared = self.root / "shared" / "architecture"
        upstream = poly.split_model()[0]
        poly.write_model(shared, {"motivation": upstream.pop("motivation")})
        poly.write_model(self.baseline, upstream)
        other = self.root / "other" / "architecture"
        poly.write_model(other, {})
        self.manifest({"includes": [{"id": "shared", "source": "../../shared/architecture"}]}, repo=self.baseline)
        self.manifest({"includes": [{"id": "shared-again", "source": "../../shared/architecture"}]}, repo=other)
        self.manifest({"includes": [{"id": "enterprise-core", "source": BASELINE}, {"id": "other", "source": "../../other/architecture"}]})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual([i["alias"] for i in result["includes"]], ["enterprise-core", "shared", "other"])


# ---------------------------------------------------------------- entry validation


class EntryValidationTest(ContractTestCase):
    def assert_schema_error(self, entry: dict, phrase: str):
        self.manifest({"includes": [entry]})
        code, result = self.check()
        self.assertEqual(code, 1, entry)
        messages = " ".join(f["message"] for f in result["findings"] if f["rule"] == "schema")
        self.assertIn(phrase, messages, entry)

    def test_invalid_entries_are_schema_errors(self):
        cases = (
            ({"source": BASELINE}, "`id`"),
            ({"id": "Core", "source": BASELINE}, "`id`"),
            ({"id": "core"}, "`source` is required"),
            ({"id": "core", "source": BASELINE, "mode": "writable"}, "`mode`"),
            ({"id": "core", "source": BASELINE, "path": BASELINE}, "not both"),
            ({"id": "core", "source": BASELINE, "alias": "x"}, "not a baseline include key"),
            ({"id": "core", "source": BASELINE, "ref": 2.4}, "`ref`"),
            ({"id": "core", "source": BASELINE, "ref": "bad ref"}, "`ref`"),
            ({"id": "core", "source": BASELINE, "ref": "v1..v2"}, "`ref`"),
            ({"id": "core", "source": BASELINE, "scope": []}, "`scope`"),
            ({"id": "core", "source": BASELINE, "scope": "strategy"}, "`scope`"),
            ({"id": "core", "source": BASELINE, "scope": ["strategy", "strategy"]}, "more than once"),
        )
        for entry, phrase in cases:
            with self.subTest(entry=entry):
                self.assert_schema_error(entry, phrase)

    def test_git_sources_need_a_sync_and_other_remotes_are_refused(self):
        # slice 2 reads git sources from the `sync` cache (test_aea_includes_git.py); until synced they block offline
        for source in ("https://example.com/org/baseline.git", "git@example.com:org/baseline.git", "ssh://git@host/repo", "../baseline.git"):
            with self.subTest(source=source):
                self.manifest({"includes": [{"id": "core", "source": source, "ref": "v2.4.0"}]})
                code, result = self.check()
                self.assertEqual(code, 1)
                self.assertIn("include-not-synced", {f["rule"] for f in result["findings"] if f["severity"] == "error"})
        self.manifest({"includes": [{"id": "core", "source": "me@host:org/baseline", "ref": "v2.4.0"}]})
        self.assertIn("include-source-unsupported", {f["rule"] for f in self.check()[1]["findings"] if f["severity"] == "error"})

    def test_missing_local_source_is_include_missing(self):
        self.manifest({"includes": [{"id": "core", "source": "../nowhere"}]})
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertIn("include-missing", {f["rule"] for f in result["findings"]})


# ---------------------------------------------------------------- DAG cycles


class CycleTest(ContractTestCase):
    def test_contract_cycle_is_an_error_naming_the_loop(self):
        upstream = poly.split_model()[0]
        group = self.root / "group" / "architecture"
        poly.write_model(group, {"motivation": upstream.pop("motivation")})
        poly.write_model(self.baseline, upstream)
        self.manifest({"includes": [{"id": "group", "source": "../../group/architecture"}]}, repo=self.baseline)
        self.manifest({"includes": [{"id": "back", "source": "../../enterprise-baseline/architecture"}]}, repo=group)
        self.manifest(self.contract())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        cycles = [f for f in result["findings"] if f["rule"] == "include-cycle"]
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0]["severity"], "error")
        self.assertIn("enterprise-core -> group -> enterprise-core", cycles[0]["message"])
        self.assertEqual(cycles[0]["file"], "group:manifest.yaml")

    def test_contract_self_include_is_an_error(self):
        poly.write_model(self.repo, base.valid_model())
        self.manifest({"includes": [{"id": "me", "source": "."}]})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        self.assertIn("include-cycle", {f["rule"] for f in result["findings"] if f["severity"] == "error"})

    def test_v2_cycle_still_only_warns(self):
        poly.write_model(self.repo, base.valid_model())
        self.manifest({"includes": [{"path": "."}]})
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertIn("include-cycle", {f["rule"] for f in result["findings"] if f["severity"] == "warning"})


# ---------------------------------------------------------------- read-only id conflicts


class IdConflictTest(ContractTestCase):
    def test_local_redefinition_of_a_baseline_id_is_blocked(self):
        local = poly.split_model()[1]
        local["business"]["elements"].append({"id": "cap-kyc", "type": "Business Capability", "name": "KYC again", "source": "assumption"})
        poly.write_model(self.repo, local)
        self.manifest(self.contract())
        code, result = self.check()
        self.assertEqual(code, 1)
        conflicts = [f for f in result["findings"] if f["rule"] == "include-id-conflict"]
        self.assertEqual([(f["element"], f["severity"], f["file"]) for f in conflicts], [("cap-kyc", "error", "model/business.yaml")])
        self.assertIn("enterprise-core", conflicts[0]["message"])

    def test_two_overlapping_baselines_are_blocked(self):
        twin = self.root / "twin" / "architecture"
        poly.write_model(twin, {"strategy": poly.split_model()[0]["strategy"]})
        self.manifest({"includes": [{"id": "enterprise-core", "source": BASELINE}, {"id": "twin", "source": "../../twin/architecture"}]})
        code, result = self.check()
        self.assertEqual(code, 1)
        conflicts = {f["element"] for f in result["findings"] if f["rule"] == "include-id-conflict"}
        self.assertIn("cap-kyc", conflicts)

    def test_v2_redefinition_keeps_its_schema_wording(self):
        local = poly.split_model()[1]
        local["business"]["elements"].append({"id": "cap-kyc", "type": "Business Capability", "name": "KYC again", "source": "assumption"})
        poly.write_model(self.repo, local)
        self.manifest(self.include(alias="enterprise"))
        code, result = self.check()
        self.assertEqual(code, 1)
        self.assertNotIn("include-id-conflict", {f["rule"] for f in result["findings"]})
        self.assertTrue(any(f["rule"] == "schema" and "already defined upstream" in f["message"] for f in result["findings"]))


# ---------------------------------------------------------------- origin provenance


class OriginTest(ContractTestCase):
    def test_baseline_items_carry_their_origin(self):
        self.manifest(self.contract(ref="v2.4.0"))
        model, _ = self.load()
        origin = aea_includes.origin_of(model.elements["cap-kyc"])
        self.assertEqual(origin, {"include": "enterprise-core", "source": BASELINE, "ref": "v2.4.0", "file": "model/strategy.yaml"})
        upstream_rels = [r for r in model.relationships if r.get("_included")]
        self.assertTrue(upstream_rels)
        self.assertTrue(all(r["_origin"]["include"] == "enterprise-core" for r in upstream_rels))
        self.assertIsNone(aea_includes.origin_of(model.elements["proc-check-id"]))

    def test_origin_of_returns_a_copy(self):
        self.manifest(self.contract())
        model, _ = self.load()
        copy = aea_includes.origin_of(model.elements["cap-kyc"])
        copy["include"] = "changed"
        self.assertEqual(model.elements["cap-kyc"]["_origin"]["include"], "enterprise-core")

    def test_nested_origin_names_the_include_that_brought_it(self):
        upstream = poly.split_model()[0]
        group = self.root / "group" / "architecture"
        poly.write_model(group, {"motivation": upstream.pop("motivation")})
        poly.write_model(self.baseline, upstream)
        self.manifest({"includes": [{"id": "group", "source": "../../group/architecture"}]}, repo=self.baseline)
        self.manifest(self.contract())
        model, _ = self.load()
        self.assertEqual(model.elements["goal-growth"]["_origin"]["via"], "enterprise-core")
        self.assertEqual(model.elements["goal-growth"]["_origin"]["include"], "group")

    def test_v2_includes_and_local_models_get_no_origin(self):
        self.manifest(self.include(alias="enterprise"))
        model, _ = self.load()
        self.assertFalse(any("_origin" in el for el in model.elements.values()))
        poly.write_model(self.repo, base.valid_model())
        self.manifest(None)
        model, _ = self.load()
        self.assertEqual(model.includes, [])
        self.assertFalse(any("_origin" in el for el in model.elements.values()))


# ---------------------------------------------------------------- scope-pruned relationships


class ScopePruningTest(ContractTestCase):
    def setUp(self):
        super().setUp()
        upstream = poly.split_model()[0]
        upstream["strategy"]["relationships"].append({"source": "cap-kyc", "type": "serving", "target": "node-core"})
        upstream["technology"] = {"layer": "technology", "elements": [{"id": "node-core", "type": "Node", "name": "Core platform",
                                                                       "source": "assumption"}], "relationships": []}
        poly.write_model(self.baseline, upstream)

    def test_upstream_relationships_into_excluded_layers_are_not_read(self):
        self.manifest(self.contract(scope=["motivation", "strategy"]))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("dangling", {f["rule"] for f in self.all_findings(result)})
        skipped = [f for f in result["findings"] if f["rule"] == "include-scope-skipped"]
        self.assertEqual([(f["severity"], f["file"]) for f in skipped], [("info", "manifest.yaml")])
        self.assertIn("1 relationship(s)", skipped[0]["message"])
        model, _ = self.load()
        self.assertNotIn("node-core", model.elements)
        self.assertFalse(any(r.get("target") == "node-core" for r in model.relationships))

    def test_resolution_prunes_and_drops_internal_keys(self):
        self.manifest(self.contract(scope=["motivation", "strategy"]))
        raw = list(self.load()[0].manifest["includes"])
        findings = []
        (inc,) = aea_includes.resolve_includes(self.repo, raw, findings)
        self.assertNotIn("excluded_ids", inc)
        self.assertEqual(len(inc["files"]["strategy"]["relationships"]), 7)

    def test_local_relationship_into_an_excluded_layer_still_dangles(self):
        local = poly.split_model()[1]
        local["business"]["relationships"].append({"source": "proc-check-id", "type": "serving", "target": "node-core"})
        poly.write_model(self.repo, local)
        self.manifest(self.contract(scope=["motivation", "strategy"]))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        dangling = [f for f in result["findings"] if f["rule"] == "dangling"]
        self.assertEqual([f["file"] for f in dangling], ["model/business.yaml"])

    def test_unscoped_baseline_reads_every_relationship(self):
        self.manifest(self.contract())
        model, findings = self.load()
        self.assertIn("node-core", model.elements)
        self.assertTrue(any(r.get("target") == "node-core" for r in model.relationships))
        self.assertNotIn("include-scope-skipped", {f["rule"] for f in findings})


# ---------------------------------------------------------------- upstream lifecycle references


class LifecycleReferenceTest(ContractTestCase):
    def mark(self, status: str, under_attributes: bool = False):
        upstream = poly.split_model()[0]
        kyc = upstream["strategy"]["elements"][1]
        self.assertEqual(kyc["id"], "cap-kyc")
        if under_attributes:
            kyc.setdefault("attributes", {})["status"] = status
        else:
            kyc["status"] = status
        poly.write_model(self.baseline, upstream)

    def test_local_reference_to_an_eliminated_baseline_element_is_an_error(self):
        self.mark("eliminated")
        self.manifest(self.contract())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        hits = [f for f in result["findings"] if f["rule"] == "include-ref-eliminated"]
        self.assertEqual({f["severity"] for f in hits}, {"error"})
        self.assertEqual({f["element"] for f in hits}, {"cap-kyc"})
        self.assertIn("ou-ops -[association]-> cap-kyc", {f.get("relationship") for f in hits})
        self.assertEqual(len(hits), 2)  # the relationship and the open question about cap-kyc
        self.assertTrue(all(f["file"] == "model/business.yaml" for f in hits))

    def test_local_reference_to_a_deprecated_baseline_element_warns(self):
        self.mark("deprecated", under_attributes=True)
        self.manifest(self.contract())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        hits = [f for f in result["findings"] if f["rule"] == "include-ref-deprecated"]
        self.assertEqual({f["severity"] for f in hits}, {"warning"})
        self.assertIn("ou-ops -[association]-> cap-kyc", {f.get("relationship") for f in hits})
        self.assertNotIn("include-ref-eliminated", {f["rule"] for f in self.all_findings(result)})

    def test_upstream_internal_references_and_v2_includes_are_not_flagged(self):
        self.mark("eliminated")
        self.manifest(self.include(alias="enterprise"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        rules = {f["rule"] for f in self.all_findings(result)}
        self.assertFalse(rules & {"include-ref-eliminated", "include-ref-deprecated"})

    def test_adr_governing_an_eliminated_baseline_element_is_an_error(self):
        self.mark("eliminated")
        local = poly.split_model()[1]
        local["business"]["adrs"] = [{"id": "ADR1", "title": "Central KYC", "status": "proposed", "governs": ["cap-kyc"]}]
        poly.write_model(self.repo, local)
        self.manifest(self.contract())
        _, result = self.check("--phase", "b")
        self.assertIn("ADR1", {f.get("adr") for f in result["findings"] if f["rule"] == "include-ref-eliminated"})


# ---------------------------------------------------------------- pure helpers and module hygiene


class HelperTest(unittest.TestCase):
    def test_natural_key_orders_numbers_by_value(self):
        self.assertEqual(sorted(["layer-10", "layer-2", "layer-1"], key=aea_includes.natural_key), ["layer-1", "layer-2", "layer-10"])

    def test_narrow_scope(self):
        self.assertIsNone(aea_includes.narrow_scope(None, None))
        self.assertEqual(aea_includes.narrow_scope(None, ["strategy", "motivation"]), ("motivation", "strategy"))
        self.assertEqual(aea_includes.narrow_scope(("motivation", "strategy"), None), ("motivation", "strategy"))
        self.assertEqual(aea_includes.narrow_scope(("motivation", "strategy"), ["strategy", "technology"]), ("strategy",))

    def test_remote_source_detection(self):
        for source in ("https://h/x", "git@h:x", "me@host:path", "x.git", "x.git/"):
            self.assertTrue(aea_includes.is_remote_source(source), source)
        for source in ("../baseline", "C:/work/baseline", "/srv/baseline", "./git-notes"):
            self.assertFalse(aea_includes.is_remote_source(source), source)

    def test_resolution_does_not_mutate_its_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = [{"id": "core", "source": "missing", "scope": ["strategy"]}, "also-missing"]
            snapshot = [dict(raw[0], scope=list(raw[0]["scope"])), raw[1]]
            aea_includes.resolve_includes(Path(tmp), raw, [])
            self.assertEqual(raw, snapshot)

    def test_module_never_imports_aea_model_and_uses_lf(self):
        path = Path(aea_model.__file__).resolve().parent / "aea_includes.py"
        data = path.read_bytes()
        self.assertNotIn(b"\r\n", data)
        self.assertNotIn(b"import aea_model", data)
        self.assertNotIn(b"from aea_model", data)
        self.assertLessEqual(len(data.decode("utf-8").splitlines()), 800)

    def test_reexports(self):
        self.assertIs(aea_model.resolve_includes, aea_includes.resolve_includes)
        self.assertIs(aea_model.include_alias, aea_includes.include_alias)
        self.assertEqual(base.MODULE_VERSION, "3.1.4")


if __name__ == "__main__":
    unittest.main()
