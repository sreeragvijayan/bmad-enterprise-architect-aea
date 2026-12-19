# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7", "python-docx>=1.1,<2"]
# ///
"""Tests for v3.1.0 slice 3: time-bound local `dispensations:` in manifest.yaml (aea_dispensations.py), and the
provenance and dispensation records `check`, `pr-check` (JSON and SARIF 2.1.0) and `publish` surface, with repositories
that use neither `includes:` nor `dispensations:` left exactly as they were.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_dispensations_v31.py"""

import copy
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
import test_aea_polyrepo_v2 as poly  # noqa: E402
import test_aea_includes_v31 as v31  # noqa: E402

aea_model = base.aea_model
aea_dispensations = aea_model.aea_dispensations
TODAY = dt.date.today()
FAR = "2099-12-31"


def disp(**extra) -> dict:
    entry = {"id": "DISP-001", "rule": "include-ref-eliminated", "target": "cap-kyc", "owner": "CTO", "expires": FAR,
             "rationale": "Migration scheduled in Q2 work package."}
    entry.update(extra)
    return {k: v for k, v in entry.items() if v is not None}


class DispensationTestCase(v31.ContractTestCase):
    def setUp(self):
        super().setUp()
        upstream = poly.split_model()[0]
        upstream["strategy"]["elements"][1]["status"] = "eliminated"  # cap-kyc, which the initiative still references
        poly.write_model(self.baseline, upstream)

    def with_dispensations(self, *entries, ref: str | None = "v2.4.0"):
        manifest = self.contract(**({"ref": ref} if ref else {}))
        manifest["dispensations"] = list(entries)
        self.manifest(manifest)

    def pr_check(self, *extra):
        return self.run_cli("pr-check", "--repository", str(self.repo), *extra)

    @staticmethod
    def of(result, rule):
        return [f for f in result["findings"] if f["rule"] == rule]


# ---------------------------------------------------------------- applying a dispensation


class ApplyTest(DispensationTestCase):
    def test_active_dispensation_downgrades_matching_findings_to_info(self):
        self.with_dispensations(disp())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        hits = self.of(result, "include-ref-eliminated")
        self.assertEqual(len(hits), 2)
        for f in hits:
            self.assertEqual((f["severity"], f["dispensed_from"]), ("info", "error"))
            self.assertEqual(f["dispensation"], {"id": "DISP-001", "owner": "CTO", "expires": FAR, "rationale": "Migration scheduled in Q2 work package."})
        self.assertEqual(result["counts"]["dispensed"], 2)
        (row,) = result["dispensations"]
        self.assertEqual((row["id"], row["state"], row["dispensed"], row["target"]), ("DISP-001", "active", 2, "cap-kyc"))
        self.assertFalse({"local-dispensation-unused", "local-dispensation-expired", "local-dispensation-expiring"} & self.rules(result))

    def test_dispensed_findings_carry_their_baseline_origin(self):
        self.with_dispensations(disp())
        _, result = self.check("--phase", "b")
        for f in self.of(result, "include-ref-eliminated"):
            self.assertEqual(f["origin"]["include"], "enterprise-core")
            self.assertEqual((f["origin"]["source"], f["origin"]["ref"], f["origin"]["file"]), (v31.BASELINE, "v2.4.0", "model/strategy.yaml"))

    def test_expired_dispensation_enforces_the_finding_again(self):
        self.with_dispensations(disp(expires=(TODAY - dt.timedelta(days=1)).isoformat()))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        self.assertEqual({f["severity"] for f in self.of(result, "include-ref-eliminated")}, {"error"})
        self.assertTrue(all("dispensation" not in f for f in self.of(result, "include-ref-eliminated")))
        (expired,) = self.of(result, "local-dispensation-expired")
        self.assertEqual((expired["severity"], expired["dispensation_id"], expired["file"]), ("warning", "DISP-001", "manifest.yaml"))
        self.assertIn("2 finding(s) it covered are enforced again", expired["message"])
        self.assertEqual(result["dispensations"][0]["state"], "expired")

    def test_expires_is_inclusive(self):
        self.with_dispensations(disp(expires=TODAY.isoformat()))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["dispensations"][0]["state"], "expiring")

    def test_dispensation_expiring_soon_warns(self):
        self.with_dispensations(disp(expires=(TODAY + dt.timedelta(days=10)).isoformat()))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        (soon,) = self.of(result, "local-dispensation-expiring")
        self.assertEqual(soon["severity"], "warning")
        self.assertIn("2 finding(s) will be enforced again", soon["message"])

    def test_unused_dispensation_warns_and_names_an_unknown_target(self):
        self.with_dispensations(disp(), disp(id="DISP-002", target="cap-nowhere"), disp(id="DISP-003", rule="include-ref-deprecated"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        unused = {f["dispensation_id"]: f for f in self.of(result, "local-dispensation-unused")}
        self.assertEqual(sorted(unused), ["DISP-002", "DISP-003"])
        self.assertIn("no element or ADR `cap-nowhere` is in the model", unused["DISP-002"]["message"])
        self.assertNotIn("is in the model", unused["DISP-003"]["message"])

    def test_dispensation_on_an_adr_subject(self):
        local = poly.split_model()[1]
        local["business"]["adrs"] = [{"id": "ADR1", "title": "Central KYC", "status": "proposed", "governs": ["cap-kyc"]}]
        poly.write_model(self.repo, local)
        self.with_dispensations(disp(id="DISP-002", target="ADR1"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)  # the relationship and the open question are not covered
        by_adr = {bool(f.get("adr")): f for f in self.of(result, "include-ref-eliminated")}
        self.assertEqual((by_adr[True]["severity"], by_adr[True]["dispensation"]["id"]), ("info", "DISP-002"))
        self.assertEqual(by_adr[False]["severity"], "error")
        self.assertNotIn("local-dispensation-unused", self.rules(result))

    def test_other_rules_and_subjects_are_not_touched(self):
        self.with_dispensations(disp(target="cap-onboarding"))
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        self.assertEqual({f["severity"] for f in self.of(result, "include-ref-eliminated")}, {"error"})

    def test_apply_is_idempotent(self):
        self.with_dispensations(disp(), disp(id="DISP-002", target="cap-nowhere"))
        pack, model, findings = aea_model.load(str(self.repo), None)
        aea_model.run_checks(model, pack, "b", findings)
        once = copy.deepcopy(findings)
        self.assertEqual(aea_dispensations.apply_dispensations(model, findings), [])
        self.assertEqual(findings, once)

    def test_initiative_scope_keeps_the_dispensations(self):
        self.with_dispensations(disp())
        _, model, _ = aea_model.load(str(self.repo), None)
        model.initiatives = {"kyc": {"id": "kyc"}}
        scoped = aea_model.scope_to_initiative(model, "kyc")
        self.assertEqual(scoped.dispensations, model.dispensations)

    def test_check_report_lists_the_dispensations(self):
        self.with_dispensations(disp())
        report = self.root / "report.md"
        code, _ = self.check("--phase", "b", "--report", str(report))
        self.assertEqual(code, 0)
        text = report.read_text(encoding="utf-8")
        self.assertIn("## Local dispensations", text)
        self.assertIn("| DISP-001 | include-ref-eliminated | `cap-kyc` | CTO | 2099-12-31 | active | 2 |", text)


# ---------------------------------------------------------------- the manifest list


class SchemaTest(DispensationTestCase):
    def schema_messages(self, *entries) -> list[str]:
        self.with_dispensations(*entries)
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        return [f["message"] for f in result["findings"] if f["rule"] == "schema" and f.get("file") == "manifest.yaml"]

    def test_every_field_is_required(self):
        (message,) = self.schema_messages({"id": "DISP-001"})
        for key in ("`rule`", "`target`", "`owner`", "`rationale`", "`expires`"):
            self.assertIn(key, message)

    def test_expires_must_be_a_real_iso_date(self):
        for bad in ("2027-02-30", "30/06/2027", "2027-6-30", 20270630):
            (message,) = self.schema_messages(disp(expires=bad))
            self.assertIn("`expires`", message)

    def test_unquoted_yaml_date_is_accepted(self):
        self.manifest(None)
        manifest_text = ("schema_version: \"2.0\"\nincludes:\n  - id: enterprise-core\n    source: " + v31.BASELINE + "\n"
                         "dispensations:\n  - id: DISP-001\n    rule: include-ref-eliminated\n    target: cap-kyc\n    owner: CTO\n"
                         "    expires: 2099-12-31\n    rationale: Planned.\n")
        (self.repo / "manifest.yaml").write_text(manifest_text, encoding="utf-8", newline="\n")
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(result["dispensations"][0]["expires"], "2099-12-31")

    def test_duplicate_ids_unknown_keys_and_structural_rules_are_refused(self):
        messages = self.schema_messages(disp(), disp(), disp(id="DISP-002", scope="all"), disp(id="DISP-003", rule="schema"),
                                        disp(id="DISP-004", rule="include-cycle"), disp(id="DISP-005", rule="local-dispensation-unused"))
        text = "\n".join(messages)
        self.assertIn("'DISP-001' is listed twice", text)
        self.assertIn("`scope` is not a dispensation key", text)
        self.assertEqual(text.count("cannot be dispensed"), 3)

    def test_not_a_list(self):
        manifest = self.contract()
        manifest["dispensations"] = {"id": "DISP-001"}
        self.manifest(manifest)
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 1)
        self.assertIn("`dispensations` must be a list", "\n".join(f["message"] for f in result["findings"]))

    def test_resolution_sorts_by_id_and_does_not_mutate_input(self):
        raw = [disp(id="DISP-010"), disp(id="DISP-002", expires=" 2099-01-01 ")]
        snapshot = copy.deepcopy(raw)
        out = aea_dispensations.resolve_dispensations(raw, [])
        self.assertEqual([d["id"] for d in out], ["DISP-002", "DISP-010"])
        self.assertEqual(out[0]["expires"], "2099-01-01")
        self.assertEqual(raw, snapshot)


# ---------------------------------------------------------------- pr-check and SARIF


class SarifTest(DispensationTestCase):
    def test_pr_check_json_passes_with_the_dispensation(self):
        self.with_dispensations(disp())
        code, result = self.pr_check()
        self.assertEqual(code, 0, result["findings"])
        self.assertTrue(all(f["severity"] == "info" for f in self.of(result, "include-ref-eliminated")))

    def test_sarif_reports_dispensed_findings_as_accepted_suppressions(self):
        self.with_dispensations(disp())
        code, log = self.pr_check("--format", "sarif")
        self.assertEqual(code, 0)
        self.assertEqual(log["version"], "2.1.0")
        (run,) = log["runs"]
        hits = [r for r in run["results"] if r["ruleId"] == "include-ref-eliminated"]
        self.assertEqual(len(hits), 2)
        for r in hits:
            self.assertEqual(r["level"], "error")
            self.assertEqual(r["suppressions"], [{"kind": "external", "status": "accepted",
                                                  "justification": "DISP-001 (owner CTO, expires 2099-12-31): Migration scheduled in Q2 work package."}])
            self.assertEqual(r["properties"]["origin"]["include"], "enterprise-core")
            self.assertEqual(r["properties"]["dispensed_from"], "error")
        rule = next(x for x in run["tool"]["driver"]["rules"] if x["id"] == "include-ref-eliminated")
        self.assertEqual(rule["defaultConfiguration"]["level"], "error")
        props = run["properties"]
        self.assertEqual(props["baselines"], [{"id": "enterprise-core", "source": v31.BASELINE, "ref": "v2.4.0", "mode": "readonly"}])
        self.assertEqual([(d["id"], d["state"], d["dispensed"]) for d in props["dispensations"]], [("DISP-001", "active", 2)])

    def test_sarif_without_dispensations_has_no_suppressions_but_keeps_baseline_provenance(self):
        self.manifest(self.contract(ref="v2.4.0"))
        poly.write_model(self.baseline, poly.split_model()[0])  # nothing eliminated
        code, log = self.pr_check("--format", "sarif")
        self.assertEqual(code, 0)
        (run,) = log["runs"]
        self.assertTrue(all("suppressions" not in r for r in run["results"]))
        self.assertEqual(list(run["properties"]), ["baselines"])

    def test_sarif_helper_ignores_a_finding_without_a_dispensation_record(self):
        log = aea_model.findings_to_sarif([{"severity": "info", "rule": "x", "message": "m", "dispensed_from": "error"}])
        (result,) = log["runs"][0]["results"]
        self.assertEqual(result["level"], "note")
        self.assertNotIn("suppressions", result)


# ---------------------------------------------------------------- publish


class PublishTest(DispensationTestCase):
    def test_governance_tables_list_baselines_and_dispensations(self):
        self.with_dispensations(disp())
        pack, model, findings = aea_model.load(str(self.repo), None)
        aea_model.run_checks(model, pack, "b", findings)
        tables = aea_dispensations.governance_tables(model, findings)
        self.assertEqual([t[0] for t in tables], ["Upstream baselines", "Local finding dispensations"])
        self.assertEqual(tables[0][3], [["`enterprise-core`", v31.BASELINE, "v2.4.0", "", "all layers", ""]])
        self.assertEqual(tables[1][3], [["DISP-001", "include-ref-eliminated", "`cap-kyc`", "CTO", FAR, "active", "2",
                                         "Migration scheduled in Q2 work package."]])

    @unittest.skipUnless(aea_model.load_publish_module().docx_available(), "python-docx is not installed")
    def test_publish_surfaces_baselines_and_dispensations(self):
        self.with_dispensations(disp())
        out = self.root / "publish"
        code, result = self.run_cli("publish", "--repository", str(self.repo), "--pack", "governance", "--out", str(out), "--pdf", "never",
                                    "--rasterizer", "none")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["baselines"][0]["id"], "enterprise-core")
        self.assertEqual([(d["id"], d["dispensed"]) for d in result["dispensations"]], [("DISP-001", 2)])
        self.assertEqual(result["check"]["dispensed"], 2)
        sections = result["packs"]["governance"]["sections"]
        self.assertIn("Dispensations and waivers", sections)
        import docx
        text = "\n".join(cell.text for table in docx.Document(result["packs"]["governance"]["file"]).tables for row in table.rows for cell in row.cells)
        self.assertIn("DISP-001", text)
        self.assertIn("enterprise-core", text)


# ---------------------------------------------------------------- zero regression


class ZeroRegressionTest(poly.PolyRepoTestCase):
    def test_repository_without_includes_or_dispensations_has_no_new_keys(self):
        poly.write_model(self.repo, base.valid_model())
        code, result = self.check("--phase", "b")
        self.assertEqual(code, 0, result["findings"])
        self.assertNotIn("dispensations", result)
        self.assertNotIn("dispensed", result["counts"])
        for f in result["findings"]:
            self.assertFalse({"origin", "dispensation", "dispensed_from", "dispensation_id"} & set(f), f)
        code, log = self.run_cli("pr-check", "--repository", str(self.repo), "--format", "sarif")
        self.assertEqual(code, 0)
        self.assertNotIn("properties", log["runs"][0])
        self.assertTrue(all("suppressions" not in r for r in log["runs"][0]["results"]))

    def test_v2_include_findings_carry_no_origin(self):
        self.manifest(self.include(alias="enterprise"))
        _, result = self.check("--phase", "b")
        self.assertTrue(all("origin" not in f for f in result["findings"] + result.get("upstream_findings", [])))

    def test_apply_without_dispensations_or_contracts_changes_nothing(self):
        poly.write_model(self.repo, base.valid_model())
        pack, model, findings = aea_model.load(str(self.repo), None)
        aea_model.run_checks(model, pack, "b", findings)
        before = copy.deepcopy(findings)
        self.assertEqual(aea_dispensations.apply_dispensations(model, findings), [])
        self.assertEqual(findings, before)


# ---------------------------------------------------------------- pure helpers and module hygiene


class HelperTest(unittest.TestCase):
    def test_state_boundaries(self):
        d = {"expires": "2027-06-30"}
        self.assertEqual(aea_dispensations.state_of(d, dt.date(2027, 5, 1)), "active")
        self.assertEqual(aea_dispensations.state_of(d, dt.date(2027, 5, 31)), "expiring")
        self.assertEqual(aea_dispensations.state_of(d, dt.date(2027, 6, 30)), "expiring")
        self.assertEqual(aea_dispensations.state_of(d, dt.date(2027, 7, 1)), "expired")

    def test_dispensable(self):
        self.assertTrue(aea_dispensations.dispensable("include-ref-eliminated"))
        self.assertTrue(aea_dispensations.dispensable("adr-review-required"))
        for rule in ("schema", "include-cycle", "include-id-conflict", "dispensation-expired", "local-dispensation-unused", None):
            self.assertFalse(aea_dispensations.dispensable(rule), rule)

    def test_resolve_today(self):
        self.assertEqual(aea_dispensations.resolve_today("2027-01-02"), dt.date(2027, 1, 2))
        self.assertEqual(aea_dispensations.resolve_today(dt.datetime(2027, 1, 2, 9)), dt.date(2027, 1, 2))
        with self.assertRaises(ValueError):
            aea_dispensations.resolve_today("tomorrow")

    def test_module_never_imports_aea_model_and_uses_lf(self):
        folder = Path(aea_model.__file__).resolve().parent
        data = (folder / "aea_dispensations.py").read_bytes()
        self.assertNotIn(b"\r\n", data)
        self.assertNotIn(b"import aea_model", data)
        self.assertNotIn(b"from aea_model", data)
        self.assertLessEqual(len((folder / "aea_includes.py").read_text(encoding="utf-8").splitlines()), 800)

    def test_reexports_and_registration(self):
        self.assertIs(aea_model.apply_dispensations, aea_dispensations.apply_dispensations)
        toml = (Path(aea_model.__file__).resolve().parent.parent / "bmod.toml").read_text(encoding="utf-8")
        self.assertIn('"scripts/aea_dispensations.py"', toml)
        self.assertEqual(aea_model.aea_ci.SARIF_VERSION, "2.1.0")


if __name__ == "__main__":
    unittest.main()
