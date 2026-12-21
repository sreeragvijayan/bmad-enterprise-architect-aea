# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v1.9.0: `aea_model.py audit` (unmodeled services, contract and IaC drift, trust-zone boundary violations,
stale work packages; --format json | text | md, --out, schema refusal and input errors), and v2.5.0 slice 1: the
`aea_audit.py` extraction (facade parity, one-way imports, packaging).
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import contextlib
import io
import json
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
aea_audit = aea_model.aea_audit
AUDIT_SCRIPT = Path(aea_model.__file__).resolve().parent / "aea_audit.py"
BMOD_TOML = base.ROOT / "skills" / "aea" / "bmod-aea" / "bmod.toml"
# every name v2.5.0 slice 1 moved from aea_model.py to aea_audit.py, each still re-exported by aea_model
AUDIT_PUBLIC = (
    "AUDIT_FORMATS", "AUDIT_CATEGORIES", "AUDIT_SKIP_DIRS", "AUDIT_MAX_BYTES", "SERVICE_MANIFESTS", "COMPOSE_FILE", "SERVICE_ROOTS",
    "CONTRACT_DIRS", "IAC_DIRS", "IAC_SUFFIXES", "DATA_SUFFIXES", "SERVICE_TYPES", "SERVICE_SUFFIXES", "ELEMENT_PREFIX",
    "AUDIT_ALIAS_KEYS", "AR_REF", "ELEMENT_REF", "ZONE_DECL", "CONTRACT_SNIFF", "PCI_WORDS", "UNENCRYPTED", "RESTRICTED_ZONE_WORDS",
    "audit_key", "service_keys", "element_keys", "attribute_strings", "read_small", "manifest_service_name", "compose_services",
    "scan_artifact", "scan_workspace", "restricted_zone", "audit_finding", "audit", "audit_markdown", "audit_text", "run_audit",
)


def audit_model(wp_status="in_progress"):
    """Three applications and a gateway in two trust zones, one encrypted, reviewed crossing, and a Work Package
    delivering a new Ledger."""
    return {
        "application": {
            "layer": "application",
            "elements": [
                {"id": "app-payments", "type": "Logical Application Component", "name": "Payments Service",
                 "attributes": {"trust_zone": "cde", "ar_id": "ar-payments-api"}},
                {"id": "app-portal", "type": "Logical Application Component", "name": "Customer Portal", "attributes": {"trust_zone": "dmz"}},
                {"id": "app-ledger", "type": "Logical Application Component", "name": "Ledger", "gap": "new", "attributes": {"trust_zone": "cde"}},
                {"id": "app-reports", "type": "Logical Application Component", "name": "Reports", "attributes": {"trust_zone": "dmz"}},
            ],
            "relationships": [
                {"source": "app-portal", "type": "flow", "target": "app-payments", "attributes": {"encrypted": True, "security_review": "passed"}},
            ],
        },
        "technology": {
            "layer": "technology",
            "elements": [{"id": "node-gateway", "type": "Physical Technology Component", "name": "API Gateway", "attributes": {"trust_zone": "dmz"}}],
        },
        "implementation": {
            "layer": "implementation",
            "elements": [
                {"id": "wp-ledger", "type": "Work Package", "name": "Build Ledger", "attributes": {"status": wp_status}},
                {"id": "dlv-ledger", "type": "Deliverable", "name": "Ledger live"},
            ],
            "relationships": [
                {"source": "wp-ledger", "type": "realization", "target": "dlv-ledger"},
                {"source": "dlv-ledger", "type": "realization", "target": "app-ledger"},
            ],
        },
    }


class AuditTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name) / "workspace"
        self.repo = self.workspace / "architecture"
        (self.repo / "model").mkdir(parents=True)
        self.write_model(audit_model())

    def tearDown(self):
        self.tmp.cleanup()

    def write_model(self, model):
        for old in (self.repo / "model").glob("*.yaml"):
            old.unlink()
        for layer, data in model.items():
            (self.repo / "model" / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def put(self, rel, text):
        path = self.workspace / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def raw(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aea_model.main(["audit", "--repository", str(self.repo), "--workspace", str(self.workspace), *extra])
        return code, out.getvalue(), err.getvalue()

    def audit(self, *extra, code=None):
        rc, out, err = self.raw(*extra)
        result = json.loads(out)
        if code is not None:
            self.assertEqual(rc, code, out + err)
        return result

    def of(self, result, category):
        return [f for f in result["findings"] if f["category"] == category]

    def clean_workspace(self):
        """Services, a contract and IaC that all line up with audit_model()."""
        self.put("services/payments/package.json", json.dumps({"name": "@acme/payments-service", "version": "1.0.0"}))
        self.put("services/portal/pyproject.toml", '[project]\nname = "customer-portal"\nversion = "0.1.0"\n')
        self.put("services/gateway/Dockerfile", "FROM nginx:1.27\n")
        self.put("contracts/payments.openapi.yaml", "openapi: 3.0.3\ninfo:\n  title: Payments\n  x-aea-element: app-payments\n  x-ref: ar-payments-api\npaths: {}\n")
        self.put("infra/payments.tf", 'resource "aws_ecs_service" "payments" {\n  tags = {\n    trust_zone = "cde"\n    ref = "ar-payments-api"\n  }\n}\n')


class AuditCleanTest(AuditTestCase):
    def test_empty_workspace_is_clean(self):
        result = self.audit(code=0)
        self.assertTrue(result["ok"])
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["counts"]["findings"], 0)
        self.assertEqual({s["category"] for s in result["summary"]}, set(aea_model.AUDIT_CATEGORIES))
        for key in ("ok", "repository", "workspace", "counts", "summary", "findings"):
            self.assertIn(key, result)

    def test_matching_workspace_is_clean(self):
        self.clean_workspace()
        result = self.audit(code=0)
        self.assertEqual(result["findings"], [], result["findings"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["counts"]["services"], 3)
        self.assertEqual(result["counts"]["contracts"], 1)
        self.assertEqual(result["counts"]["iac_files"], 1)

    def test_skipped_folders_are_not_scanned(self):
        for folder in (".git", ".venv", "venv", "node_modules", "__pycache__", "history", "views"):
            self.put(f"{folder}/rogue/package.json", json.dumps({"name": "rogue"}))
            self.put(f"{folder}/infra/main.tf", 'trust_zone = "nowhere"\n')
        result = self.audit(code=0)
        self.assertEqual(result["findings"], [])

    def test_repository_is_not_scanned_and_workspace_defaults_to_its_parent(self):
        (self.repo / "views").mkdir()
        self.put("architecture/exports/openapi.yaml", "openapi: 3.0.3\nx-ref: ar-unknown-thing\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(["audit", "--repository", str(self.repo)])
        result = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(Path(result["workspace"]).resolve(), self.workspace.resolve())
        self.assertEqual(result["findings"], [])


class AuditDriftTest(AuditTestCase):
    def test_unmodeled_service_manifest(self):
        self.clean_workspace()
        self.put("services/fraud/go.mod", "module github.com/acme/fraud-engine\n\ngo 1.22\n")
        self.put("apps/loyalty/README.md", "loyalty app\n")
        result = self.audit(code=0)
        found = self.of(result, "unmodeled-service")
        self.assertEqual(sorted(f["service"] for f in found), ["fraud", "loyalty"])
        self.assertTrue(all(f["severity"] == "warning" for f in found))
        self.assertEqual(result["counts"]["unmodeled-service"], 2)

    def test_compose_services_are_matched(self):
        self.put("docker-compose.yml", "services:\n  payments:\n    image: payments\n  api-gateway:\n    image: nginx\n  search:\n    image: opensearch\n")
        found = self.of(self.audit(), "unmodeled-service")
        self.assertEqual([f["service"] for f in found], ["search"])

    def test_unknown_contract_reference(self):
        self.put("contracts/orders.asyncapi.yaml", "asyncapi: 2.6.0\ninfo:\n  title: Orders\n  x-ref: ar-orders-events\n")
        self.put("openapi/refunds.json", json.dumps({"openapi": "3.1.0", "x-aea-element": "app-refunds"}))
        result = self.audit(code=0)
        found = self.of(result, "contract-drift")
        self.assertEqual(sorted(f["ref"] for f in found), ["app-refunds", "ar-orders-events"])

    def test_iac_drift(self):
        self.put("terraform/main.tf", 'resource "x" "y" {\n  tags = { trust_zone = "partner-net", ref = "ar-billing-db" }\n}\n')
        self.put("k8s/deploy.yaml", "metadata:\n  labels:\n    aea.io/trust-zone: dmz\n")
        result = self.audit(code=0)
        found = self.of(result, "iac-drift")
        self.assertEqual(sorted(f.get("ref") or f.get("zone") for f in found), ["ar-billing-db", "partner-net"])
        self.assertEqual(self.of(result, "contract-drift"), [])


class AuditTrustZoneTest(AuditTestCase):
    def test_cardholder_data_outside_cde(self):
        self.put("infra/reports.yaml", "service: reports\ntrust_zone: dmz\nfields:\n  - cardholder_name\n  - pan\n")
        result = self.audit(code=1)
        found = self.of(result, "trust-zone-violation")
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0]["severity"], "error")
        self.assertFalse(result["ok"])

    def test_cardholder_data_without_a_zone_warns(self):
        self.put("contracts/cards.openapi.yaml", "openapi: 3.0.3\ncomponents:\n  schemas:\n    Card:\n      properties:\n        card_number: {type: string}\n")
        found = self.of(self.audit(code=0), "trust-zone-violation")
        self.assertEqual([f["severity"] for f in found], ["warning"])

    def test_cardholder_data_in_cde_is_fine_unless_unencrypted(self):
        self.put("infra/payments.tf", 'tags = { trust_zone = "cde", data = "pan" }\n')
        self.assertEqual(self.of(self.audit(code=0), "trust-zone-violation"), [])
        self.put("infra/payments.tf", 'tags = { trust_zone = "cde", data = "pan" }\nencrypted = false\n')
        found = self.of(self.audit(code=1), "trust-zone-violation")
        self.assertEqual([f["severity"] for f in found], ["error"])

    def test_declared_zone_contradicts_the_model(self):
        self.put("deploy/payments.yaml", "aea_element: app-payments\ntrust_zone: dmz\n")
        found = self.of(self.audit(code=1), "trust-zone-violation")
        self.assertEqual(len(found), 1, found)
        self.assertEqual((found[0]["element"], found[0]["zone"], found[0]["severity"]), ("app-payments", "cde", "error"))

    def test_cross_zone_reference_without_a_modeled_crossing(self):
        # Reports (dmz) and Ledger (cde) have no relationship; Portal (dmz) to Payments (cde) is modeled and encrypted
        self.put("contracts/ledger-feed.yaml", "x-aea-element: app-reports\nconsumer:\n  x-aea-element: app-ledger\n")
        self.put("contracts/checkout.yaml", "x-aea-element: app-portal\nprovider:\n  x-aea-element: app-payments\n")
        found = self.of(self.audit(code=0), "trust-zone-violation")
        self.assertEqual([(f["path"], f["severity"]) for f in found], [("contracts/ledger-feed.yaml", "warning")])


class AuditWorkPackageTest(AuditTestCase):
    def test_planned_work_package_with_implementation_is_stale(self):
        self.write_model(audit_model("planned"))
        self.put("services/ledger/Cargo.toml", '[package]\nname = "ledger"\nversion = "0.1.0"\n')
        found = self.of(self.audit(code=0), "stale-work-package")
        self.assertEqual([(f["element"], f["severity"]) for f in found], [("wp-ledger", "warning")])
        self.assertIn("Ledger", found[0]["message"])

    def test_planned_work_package_without_implementation_is_fine(self):
        self.write_model(audit_model("planned"))
        self.assertEqual(self.of(self.audit(code=0), "stale-work-package"), [])

    def test_in_progress_work_package_with_implementation_is_fine(self):
        self.put("services/ledger/Cargo.toml", '[package]\nname = "ledger"\n')
        self.assertEqual(self.of(self.audit(code=0), "stale-work-package"), [])

    def test_completed_work_package_whose_eliminated_element_remains(self):
        model = audit_model("completed")
        model["application"]["elements"].append({"id": "app-old-ledger", "type": "Logical Application Component", "name": "Old Ledger", "gap": "eliminated"})
        model["implementation"]["relationships"].append({"source": "dlv-ledger", "type": "realization", "target": "app-old-ledger"})
        self.write_model(model)
        self.put("services/old-ledger/pom.xml", "<project><artifactId>old-ledger</artifactId></project>")
        found = self.of(self.audit(code=0), "stale-work-package")
        self.assertEqual(len(found), 1, found)
        self.assertIn("Old Ledger", found[0]["message"])


class AuditOutputTest(AuditTestCase):
    def drifted(self):
        self.put("services/fraud/package.json", json.dumps({"name": "fraud"}))
        self.put("infra/reports.yaml", "trust_zone: dmz\nfields: [pan]\n")

    def test_markdown_and_text(self):
        self.drifted()
        code, md, _ = self.raw("--format", "md")
        self.assertEqual(code, 1)
        self.assertTrue(md.startswith("# Architecture drift audit"))
        self.assertIn("## Summary", md)
        self.assertIn("## Unmodeled services (1)", md)
        self.assertIn("## Trust-zone boundary violations (1)", md)
        code, text, _ = self.raw("--format", "text")
        self.assertIn("Unmodeled services (1):", text)
        self.assertIn("[error]", text)
        self.assertNotIn("|", text)

    def test_clean_markdown_and_text(self):
        for fmt in ("md", "text"):
            code, out, _ = self.raw("--format", fmt)
            self.assertEqual(code, 0)
            self.assertIn("No drift found", out)

    def test_out_writes_the_report_and_prints_a_summary(self):
        self.drifted()
        for fmt in ("json", "md", "text"):
            target = Path(self.tmp.name) / "reports" / f"audit.{fmt}"
            summary = self.audit("--format", fmt, "--out", str(target), code=1)
            self.assertEqual(summary["out"], str(target))
            self.assertEqual(summary["counts"]["findings"], 2)
            body = target.read_text(encoding="utf-8")
            if fmt == "json":
                self.assertEqual(json.loads(body)["counts"]["findings"], 2)
            else:
                self.assertIn("Unmodeled services", body)

    def test_unwritable_out_is_an_input_error(self):
        blocker = self.put("blocker", "a file, not a folder")
        code, _, err = self.raw("--out", str(blocker / "audit.json"))
        self.assertEqual(code, 2)
        self.assertIn("cannot write", json.loads(err)["error"])


class AuditRefusalTest(AuditTestCase):
    def test_missing_repository_is_an_input_error(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aea_model.main(["audit", "--repository", str(Path(self.tmp.name) / "nope")])
        self.assertEqual(code, 2)
        self.assertIn("no repository folder", json.loads(err.getvalue())["error"])

    def test_schema_errors_refuse_with_exit_1(self):
        model = audit_model()
        model["application"]["elements"].append({"id": "Bad Id", "type": "Logical Application Component"})
        self.write_model(model)
        result = self.audit(code=1)
        self.assertFalse(result["ok"])
        self.assertIn("schema errors", result["reason"])


# ---------------------------------------------------------------- v2.5.0 slice 1: facade parity and packaging


class AuditFacadeTest(unittest.TestCase):
    def test_moved_names_are_re_exported_by_identity(self):
        self.assertEqual(len(AUDIT_PUBLIC), 37)
        for public in AUDIT_PUBLIC:
            self.assertIs(getattr(aea_model, public), getattr(aea_audit, public), public)
        self.assertIs(aea_model.aea_audit, sys.modules["aea_audit"])
        self.assertEqual(Path(aea_audit.__file__).resolve(), AUDIT_SCRIPT)
        self.assertIs(aea_model.main.__globals__["run_audit"], aea_audit.run_audit)
        self.assertIs(aea_model.main.__globals__["AUDIT_FORMATS"], aea_audit.AUDIT_FORMATS)

    def test_module_never_imports_aea_model_and_is_bound(self):
        source = AUDIT_SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s+aea_model\b", source, re.MULTILINE))
        self.assertIsNotNone(aea_audit.core)
        self.assertIs(aea_audit.core.scoped_load, aea_model.scoped_load)

    def test_module_size_and_line_endings(self):
        raw = AUDIT_SCRIPT.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(300 <= raw.count(b"\n") < 800, raw.count(b"\n"))  # v3.1.x SARIF ingestion: budget under 800
        for path in (Path(aea_model.__file__), BMOD_TOML, Path(__file__)):
            self.assertNotIn(b"\r", path.read_bytes(), path)

    def test_bmod_toml_ships_the_script_at_2_4_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_audit.py", bmod["scripts"])
        self.assertEqual(bmod["version"], "3.1.4")

    def test_trademark_wording(self):
        text = AUDIT_SCRIPT.read_text(encoding="utf-8")
        for mark in ("TOGAF", "ArchiMate"):
            start = 0
            while (i := text.find(mark, start)) != -1:
                self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in aea_audit.py")
                start = i + 1


if __name__ == "__main__":
    unittest.main()
