# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v1.9.0 Slice 3: first-class dispensations (DSn: principle, granted_by, conditions, expires, status) and their
`check` warnings, and `change_ref` audit tags that `diff --phase h` uses to split CR-attributed items from drift.
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402
from test_aea_model_phase_gh import IG, PACK, phase_g_model, phase_h_model  # noqa: E402

aea_model = base.aea_model
FUTURE, PAST = "2099-12-31", "2020-01-31"


def dispensation(eid, ref, **attributes):
    return {"id": eid, "type": "Constraint", "name": f"Dispensation {ref}", "source": f"{IG}, Dispensations, {ref}", "attributes": attributes}


def element(model, eid):
    return next(el for layer in model.values() for el in layer.get("elements", []) if el["id"] == eid)


class DispensationTestCase(unittest.TestCase):
    write, run_cli = base.AeaModelTest.write, base.AeaModelTest.run_cli

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.pack = str(PACK)

    def tearDown(self):
        self.tmp.cleanup()

    def check_with(self, *records):
        model = phase_h_model()
        model["motivation"]["elements"] += list(records)
        self.write(model)
        return self.run_cli("check", "--repository", str(self.repo), "--rule-pack", self.pack)

    def hits(self, result, eid):
        return sorted(f["rule"] for f in result["findings"] if f.get("element") == eid and f["rule"].startswith("dispensation-"))

    def test_active_dispensation_passes_without_warning(self):
        code, result = self.check_with(dispensation("con-ig-ds2", "DS2", principle="pr-cloud-first", granted_by="Architecture Review Board",
                                                    conditions="Manual fallback reviewed monthly", expires=FUTURE, status="active"))
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(self.hits(result, "con-ig-ds2"), [])
        self.assertFalse([f for f in result["findings"] if f["rule"].startswith("dispensation-")])

    def test_active_dispensation_with_no_expiry_passes(self):
        _, result = self.check_with(dispensation("con-ig-ds2", "DS2", principle="pr-cloud-first", granted_by="ARB", status="active"))
        self.assertEqual(self.hits(result, "con-ig-ds2"), [])

    def test_expired_dispensation_warns(self):
        code, result = self.check_with(
            dispensation("con-ig-ds2", "DS2", principle="pr-cloud-first", granted_by="ARB", expires=PAST, status="active"),
            dispensation("con-ig-ds3", "DS3", principle="pr-cloud-first", granted_by="ARB", expires=FUTURE, status="expired"))
        self.assertEqual(code, 0)  # a warning, not an error
        self.assertEqual(self.hits(result, "con-ig-ds2"), ["dispensation-expired"])
        self.assertEqual(self.hits(result, "con-ig-ds3"), ["dispensation-expired"])
        warn = next(f for f in result["findings"] if f.get("element") == "con-ig-ds2")
        self.assertEqual(warn["severity"], "warning")
        self.assertIn(PAST, warn["message"])

    def test_unratified_dispensation_warns(self):
        _, result = self.check_with(
            dispensation("con-ig-ds2", "DS2", principle="pr-cloud-first", granted_by="ARB", expires=FUTURE, status="unratified"),
            dispensation("con-ig-ds3", "DS3", principle="pr-cloud-first", granted_by="ARB", status="pending_ratification"),
            dispensation("con-ig-ds4", "DS4", principle="pr-cloud-first", conditions="Logged", expires=FUTURE, status="active"))
        for eid in ("con-ig-ds2", "con-ig-ds3", "con-ig-ds4"):
            self.assertEqual(self.hits(result, eid), ["dispensation-unratified"], eid)
        self.assertTrue(all(f["severity"] == "warning" for f in result["findings"] if f["rule"] == "dispensation-unratified"))

    def test_revoked_and_legacy_records_raise_nothing(self):
        _, result = self.check_with(dispensation("con-ig-ds2", "DS2", principle="pr-cloud-first", expires=PAST, status="revoked"))
        self.assertEqual(self.hits(result, "con-ig-ds2"), [])
        self.assertEqual(self.hits(result, "con-ig-ds1"), [])  # the fixture's bare DS1 carries no dispensation fields

    def test_top_level_fields_and_decided_by_count(self):
        record = {"id": "con-ig-ds2", "type": "Constraint", "name": "DS2", "source": f"{IG}, Dispensations, DS2",
                  "attributes": {"status": "approved", "expires": FUTURE, "decided_by": "ARB"}}
        _, result = self.check_with(record)
        self.assertEqual(self.hits(result, "con-ig-ds2"), [])


class ChangeRefDiffTestCase(DispensationTestCase):
    def snapshot(self, model):
        snap = Path(self.tmp.name) / "snap.json"
        self.write(model)
        self.run_cli("snapshot", "--repository", str(self.repo), "--rule-pack", self.pack, "--out", str(snap))
        return snap

    def diff(self, snap, *extra):
        return self.run_cli("diff", "--repository", str(self.repo), "--rule-pack", self.pack, "--since", str(snap), *extra)

    def diff_raw(self, snap, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(["diff", "--repository", str(self.repo), "--rule-pack", self.pack, "--since", str(snap), *extra])
        return code, out.getvalue()

    def drifted_model(self):
        """Phase H edits two earlier Work Packages, one under CR-7 (in attributes) and one untagged; adds an
        application-layer link tagged CR-7 at the top level; and removes an application-layer link untagged."""
        model = phase_h_model()
        kyc = element(model, "wp-kyc")
        kyc["name"] = "KYC automation, rescoped"
        kyc["attributes"] = {"change_ref": "CR-7"}
        element(model, "wp-platform")["name"] = "Hosting platform, moved"
        app = model["application"]["relationships"]
        app.remove({"source": "asvc-intake", "type": "serving", "target": "proc-open-account"})
        app.append({"source": "app-kyc", "type": "serving", "target": "proc-open-account", "change_ref": "CR-7"})
        return model

    def test_snapshot_keeps_change_ref_only_when_present(self):
        self.write(self.drifted_model())
        state = aea_model.state_of(aea_model.load(str(self.repo), self.pack)[1])
        self.assertEqual(state["elements"]["wp-kyc"]["change_ref"], "CR-7")
        self.assertNotIn("change_ref", state["elements"]["wp-platform"])
        self.assertEqual([r["change_ref"] for r in state["relationships"] if r.get("change_ref")], ["CR-7"])

    def test_diff_phase_h_splits_cr_attributed_from_drift(self):
        snap = self.snapshot(phase_g_model())
        self.write(self.drifted_model())
        code, result = self.diff(snap, "--phase", "h")
        self.assertEqual(code, 0)
        changed = {e["id"]: e for e in result["changed_outside_phase"]}
        self.assertEqual(changed["wp-kyc"]["change_ref"], "CR-7")
        self.assertNotIn("change_ref", changed["wp-platform"])
        att = result["change_attribution"]
        attributed = {(i["kind"], i.get("id") or i.get("relationship"), i["change"]) for i in att["cr_attributed"]}
        drift = {(i["kind"], i.get("id") or i.get("relationship"), i["change"]) for i in att["unattributed"]}
        self.assertIn(("element", "wp-kyc", "changed"), attributed)
        self.assertIn(("relationship", "app-kyc -[serving]-> proc-open-account", "added"), attributed)
        self.assertIn(("element", "wp-platform", "changed"), drift)
        self.assertIn(("relationship", "asvc-intake -[serving]-> proc-open-account", "removed"), drift)
        self.assertTrue(all(i["change_ref"] == "CR-7" for i in att["cr_attributed"]))
        self.assertEqual(att["counts"], {"cr_attributed": len(att["cr_attributed"]), "unattributed": len(att["unattributed"]),
                                         "by_change_ref": {"CR-7": len(att["cr_attributed"])}})

    def test_diff_text_and_markdown_show_attribution(self):
        snap = self.snapshot(phase_g_model())
        self.write(self.drifted_model())
        code, text = self.diff_raw(snap, "--phase", "h", "--format", "text")
        self.assertEqual(code, 0)
        self.assertIn("Phase H change attribution:", text)
        self.assertIn("CR-attributed:", text)
        self.assertIn("wp-kyc (changed) -> CR-7", text)
        self.assertIn("Unattributed drift:", text)
        self.assertIn("element wp-platform (changed)", text)
        code, md = self.diff_raw(snap, "--phase", "h", "--format", "md")
        self.assertEqual(code, 0)
        self.assertIn("## Phase H change attribution", md)
        self.assertIn("### CR-attributed", md)
        self.assertIn("| element | `wp-kyc` | changed | CR-7 |", md)
        self.assertIn("### Unattributed drift", md)
        self.assertIn("| element | `wp-platform` | changed |", md)

    def test_diff_out_writes_file_and_summarises(self):
        snap = self.snapshot(phase_g_model())
        self.write(self.drifted_model())
        out = Path(self.tmp.name) / "out" / "diff.md"
        code, summary = self.diff(snap, "--phase", "h", "--format", "md", "--out", str(out))
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        self.assertEqual(summary["change_attribution"]["by_change_ref"], {"CR-7": 2})
        self.assertEqual(summary["change_attribution"]["unattributed"], 2)

    def test_diff_without_change_ref_is_unchanged(self):
        snap = self.snapshot(phase_g_model())
        self.write(phase_h_model())
        _, result = self.diff(snap)
        self.assertNotIn("change_attribution", result)
        self.assertFalse(any("change_ref" in e for e in result["added"]))
        _, result = self.diff(snap, "--phase", "h")
        self.assertEqual(result["change_attribution"]["counts"], {"cr_attributed": 0, "unattributed": 0, "by_change_ref": {}})
        _, result = self.diff(snap, "--phase", "g")
        self.assertNotIn("change_attribution", result)


if __name__ == "__main__":
    unittest.main()
