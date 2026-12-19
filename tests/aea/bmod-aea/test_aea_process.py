# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v2.2.0 slice 1: the lightweight business process architecture (aea_process.py, re-exported by
aea_model.py): the optional `processes:` list in any layer file, its schema, hierarchy and reference findings, the
process tree, the baseline / target summary, the Markdown view, the `process` subcommand and `check` integration.
Run: .venv/Scripts/python.exe -m unittest discover -s tests/aea/bmod-aea -p test_aea_process.py"""

import contextlib
import copy
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
PROCESS_SCRIPT = base.SCRIPT.with_name("aea_process.py")
SCHEMA = base.SCRIPT.with_name("model-schema.yaml")
BMOD_TOML = base.SCRIPT.parent.parent / "bmod.toml"
RE_EXPORTS = ("get_processes", "validate_processes", "build_process_tree", "summarize_process_states", "format_process_markdown")
PROCESS_RULES = ("process-schema", "process-hierarchy", "process-broken-ref")
ELEMENTS = [
    {"id": "cap-onboarding", "type": "Business Capability", "name": "Customer Onboarding"},
    {"id": "cap-kyc", "type": "Business Capability", "name": "Identity Verification"},
    {"id": "app-kyc", "type": "Application Component", "name": "KYC service"},
    {"id": "app-crm", "type": "Application Component", "name": "CRM"},
    {"id": "do-customer", "type": "Data Object", "name": "Customer"},
]


def process_module():
    return sys.modules["aea_process"]


def model_of(processes=None, elements=None):
    """A minimal in-memory model: what the process functions read."""
    elements = ELEMENTS if elements is None else elements
    return SimpleNamespace(elements={e["id"]: {"_file": "model/business.yaml", **e} for e in elements},
                           relationships=[], processes=list(processes or []), full=None)


def proc(pid, level="L1", parent=None, **fields):
    record = {"id": pid, "name": f"Process {pid}", "level": level, **fields}
    if parent is not None:
        record["parent"] = parent
    return record


def valid_hierarchy():
    """L1-L5 across baseline and target, linking capabilities, applications and data objects."""
    return [
        proc("PR1", "L1", owner="Retail Banking", capabilities=["cap-onboarding"]),
        proc("PR2", "L2", "PR1", applications=["app-crm"]),
        proc("PR3", "L3", "PR2", state="target", capabilities=["cap-kyc"], applications=["app-kyc"], data_objects=["do-customer"]),
        proc("PR4", "L4", "PR3", state="target"),
        proc("PR5", "L5", "PR4", state="target", description="Scan passport"),
        proc("PR10", "L2", "PR1", state="baseline", data_objects=["do-customer"]),
    ]


def check(*processes, elements=None):
    return aea_model.validate_processes(model_of(list(processes), elements))


def rules(findings, severity=None):
    return [(f["severity"], f["rule"]) for f in findings if severity is None or f["severity"] == severity]


def messages(findings, rule):
    return " | ".join(f["message"] for f in findings if f["rule"] == rule)


# ---------------------------------------------------------------- facade parity and packaging


class FacadeTest(unittest.TestCase):
    def test_aea_model_re_exports_the_same_functions(self):
        for name in RE_EXPORTS:
            self.assertIs(getattr(aea_model, name), getattr(process_module(), name), name)
        self.assertEqual(Path(process_module().__file__), PROCESS_SCRIPT)

    def test_module_never_imports_aea_model(self):
        text = PROCESS_SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("import aea_model", text)
        self.assertNotIn("from aea_model", text)
        self.assertIsNotNone(process_module().core)

    def test_module_size_and_line_endings(self):
        raw = PROCESS_SCRIPT.read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertTrue(300 <= raw.count(b"\n") <= 600, raw.count(b"\n"))

    def test_bmod_toml_ships_the_script_at_2_1_0(self):
        bmod = tomllib.loads(BMOD_TOML.read_text(encoding="utf-8"))["bmod"]
        self.assertIn("scripts/aea_process.py", bmod["scripts"])
        self.assertEqual(bmod["version"], "3.0.0")

    def test_trademark_wording(self):
        schema = SCHEMA.read_text(encoding="utf-8")
        section = schema[schema.index("# --- business process architecture"):schema.index("# --- implementation.yaml")]
        for path, text in ((PROCESS_SCRIPT, PROCESS_SCRIPT.read_text(encoding="utf-8")), (SCHEMA, section)):
            for mark in ("TOGAF", "ArchiMate"):
                start = 0
                while (i := text.find(mark, start)) != -1:
                    self.assertEqual(text[i + len(mark)], "®", f"{mark} without ® in {path.name}")
                    start = i + 1

    def test_schema_documents_processes_and_rules(self):
        text = SCHEMA.read_text(encoding="utf-8")
        self.assertIn("processes:", text)
        for word in ("level:", "parent:", "state:", "owner:", "capabilities:", "applications:", "data_objects:", *PROCESS_RULES):
            self.assertIn(word, text)
        self.assertNotIn("APQC", text)


# ---------------------------------------------------------------- read and validate


class GetProcessesTest(unittest.TestCase):
    def test_none_or_empty(self):
        self.assertEqual(aea_model.get_processes(model_of()), [])
        self.assertEqual(aea_model.get_processes(SimpleNamespace(elements={}, full=None)), [])
        self.assertEqual(aea_model.get_processes({"elements": []}), [])

    def test_normalised_and_naturally_sorted(self):
        result = aea_model.get_processes(model_of([proc("PR10", "L2", "PR1"), proc("PR2", "L2", "PR1"), proc("PR1")]))
        self.assertEqual([p["id"] for p in result], ["PR1", "PR2", "PR10"])
        self.assertEqual(result[0]["state"], "baseline")
        self.assertEqual(result[0]["capabilities"], [])
        self.assertIsNone(result[0]["parent"])

    def test_skips_malformed_and_keeps_first_duplicate(self):
        result = aea_model.get_processes(model_of(["junk", {"name": "no id"}, proc("PR1", name="A"), proc("PR1", name="B")]))
        self.assertEqual([(p["id"], p["name"]) for p in result], [("PR1", "A")])

    def test_mapping_and_scoped_models(self):
        mapping = {"processes": [proc("PR1")], "elements": ELEMENTS}
        self.assertEqual(len(aea_model.get_processes(mapping)), 1)
        scoped = SimpleNamespace(processes=[], elements={}, full=model_of([proc("PR1")]))
        self.assertEqual(len(aea_model.get_processes(scoped)), 1)


class ValidTest(unittest.TestCase):
    def test_valid_l1_to_l5_hierarchy_has_no_findings(self):
        self.assertEqual(check(*valid_hierarchy()), [])

    def test_no_processes_no_findings(self):
        self.assertEqual(check(), [])


class SchemaTest(unittest.TestCase):
    def test_non_mapping_entry(self):
        self.assertEqual(rules(check("PR1", 7)), [("error", "process-schema")] * 2)

    def test_missing_or_empty_required_fields(self):
        cases = [{"name": "x", "level": "L1"}, {"id": "", "name": "x", "level": "L1"}, {"id": "PR1", "level": "L1"},
                 {"id": "PR1", "name": "  ", "level": "L1"}, {"id": "PR1", "name": "x"}, {"id": "PR1", "name": "x", "level": ""}]
        for case in cases:
            with self.subTest(case=case):
                self.assertIn(("error", "process-schema"), rules(check(case)))

    def test_duplicate_id(self):
        findings = check(proc("PR1"), proc("PR1"))
        self.assertIn("duplicate process id", messages(findings, "process-schema"))

    def test_invalid_level_and_state(self):
        for bad in ({"level": "L6"}, {"level": "l1"}, {"level": 1}, {"state": "future"}, {"state": ""}):
            with self.subTest(bad=bad):
                self.assertIn(("error", "process-schema"), rules(check({**proc("PR1"), **bad})))

    def test_malformed_lists_and_text(self):
        for key in ("capabilities", "applications", "data_objects"):
            for bad in ("cap-kyc", {"a": 1}, [1, 2], 5):
                with self.subTest(key=key, bad=bad):
                    self.assertIn(f"`{key}` must be a list", messages(check(proc("PR1", **{key: bad})), "process-schema"))
        self.assertIn("`owner` must be text", messages(check(proc("PR1", owner=3)), "process-schema"))
        self.assertIn("`parent` must be", messages(check(proc("PR2", "L2", parent=5)), "process-schema"))

    def test_findings_carry_process_and_file(self):
        record = {**proc("PR1", level="L9"), "_file": "model/business.yaml"}
        finding = check(record)[0]
        self.assertEqual((finding["process"], finding["file"]), ("PR1", "model/business.yaml"))


class HierarchyTest(unittest.TestCase):
    def test_l1_with_parent(self):
        findings = check(proc("PR1"), proc("PR2", "L1", "PR1"))
        self.assertIn("takes no `parent`", messages(findings, "process-hierarchy"))
        self.assertIn(("error", "process-hierarchy"), rules(findings))

    def test_unknown_parent(self):
        findings = check(proc("PR2", "L2", "PR99"))
        self.assertEqual(rules(findings), [("error", "process-hierarchy")])
        self.assertIn("'PR99'", findings[0]["message"])

    def test_two_node_cycle(self):
        findings = check(proc("PR1", "L2", "PR2"), proc("PR2", "L3", "PR1"))
        loops = [f for f in findings if "loops back" in f["message"]]
        self.assertEqual([f["process"] for f in loops], ["PR1", "PR2"])
        self.assertTrue(all(f["severity"] == "error" for f in loops))

    def test_three_node_cycle_and_a_tail(self):
        findings = check(proc("PR1", "L2", "PR3"), proc("PR2", "L3", "PR1"), proc("PR3", "L4", "PR2"), proc("PR4", "L5", "PR3"))
        loops = [f["process"] for f in findings if "loops back" in f["message"]]
        self.assertEqual(loops, ["PR1", "PR2", "PR3"])  # PR4 hangs off the loop but is not on it

    def test_self_parent_is_a_cycle(self):
        findings = check(proc("PR1", "L2", "PR1"))
        self.assertIn("loops back", messages(findings, "process-hierarchy"))

    def test_inverted_and_same_level_parent(self):
        for parent_level in ("L2", "L3"):
            with self.subTest(parent_level=parent_level):
                findings = check(proc("PR1"), proc("PR2", parent_level, "PR1"), proc("PR3", "L2", "PR2"))
                hits = [f for f in findings if f["process"] == "PR3" and "higher level" in f["message"]]
                self.assertEqual([f["severity"] for f in hits], ["error"])

    def test_orphan_warning_l2_to_l5(self):
        for level in ("L2", "L3", "L4", "L5"):
            with self.subTest(level=level):
                self.assertEqual(rules(check(proc("PR1", level))), [("warning", "process-hierarchy")])

    def test_skipped_level_warning(self):
        findings = check(proc("PR1"), proc("PR2", "L3", "PR1"), proc("PR3", "L5", "PR2"))
        self.assertEqual(rules(findings), [("warning", "process-hierarchy")] * 2)
        self.assertIn("skipping 1 level", findings[0]["message"])


class BrokenRefTest(unittest.TestCase):
    def test_unknown_ids_in_every_link_field(self):
        findings = check(proc("PR1", capabilities=["cap-nope", "cap-kyc"], applications=["app-nope"], data_objects=["do-nope"]))
        self.assertEqual(rules(findings), [("error", "process-broken-ref")] * 3)
        text = messages(findings, "process-broken-ref")
        for key, eid in (("capabilities", "cap-nope"), ("applications", "app-nope"), ("data_objects", "do-nope")):
            self.assertIn(f"`{key}` names {eid!r}", text)


# ---------------------------------------------------------------- tree, summary, Markdown


class TreeTest(unittest.TestCase):
    def test_full_tree(self):
        tree = aea_model.build_process_tree(model_of(valid_hierarchy()))
        self.assertEqual((tree["state"], tree["count"]), ("all", 6))
        root = tree["roots"][0]
        self.assertEqual(root["id"], "PR1")
        self.assertEqual([c["id"] for c in root["children"]], ["PR2", "PR10"])
        depth, node = 0, root
        while node["children"]:
            node, depth = node["children"][0], depth + 1
        self.assertEqual((node["id"], depth), ("PR5", 4))

    def test_filtered_by_state(self):
        baseline = aea_model.build_process_tree(model_of(valid_hierarchy()), "baseline")
        self.assertEqual(baseline["count"], 3)
        self.assertEqual([c["id"] for c in baseline["roots"][0]["children"]], ["PR2", "PR10"])
        target = aea_model.build_process_tree(model_of(valid_hierarchy()), "target")
        self.assertEqual([r["id"] for r in target["roots"]], ["PR3"])  # its baseline parent is outside the view
        self.assertTrue(target["roots"][0]["orphan"])
        self.assertEqual(aea_model.build_process_tree(model_of(valid_hierarchy()), "all")["count"], 6)

    def test_invalid_state_is_refused(self):
        with self.assertRaises(ValueError):
            aea_model.build_process_tree(model_of(), "future")

    def test_orphans_unknown_parents_and_cycles_go_to_the_root(self):
        tree = aea_model.build_process_tree(model_of([proc("PR1", "L2", "PR2"), proc("PR2", "L3", "PR1"), proc("PR3", "L4", "PR2"),
                                                      proc("PR4", "L3", "PR99"), proc("PR5", "L2")]))
        self.assertEqual([r["id"] for r in tree["roots"]], ["PR1", "PR2", "PR4", "PR5"])
        self.assertEqual([c["id"] for c in tree["roots"][1]["children"]], ["PR3"])
        self.assertTrue(all(r["orphan"] for r in tree["roots"]))

    def test_empty(self):
        self.assertEqual(aea_model.build_process_tree(model_of()), {"state": "all", "count": 0, "roots": []})


class SummaryTest(unittest.TestCase):
    def test_baseline_and_target(self):
        summary = aea_model.summarize_process_states(model_of(valid_hierarchy()))
        self.assertEqual(summary["total"], 6)
        self.assertEqual(summary["by_state"], {"baseline": 3, "target": 3})
        self.assertEqual(summary["baseline"], ["PR1", "PR2", "PR10"])
        self.assertEqual(summary["target"], ["PR3", "PR4", "PR5"])
        self.assertEqual(summary["by_level"]["baseline"], {"L1": 1, "L2": 2, "L3": 0, "L4": 0, "L5": 0})
        self.assertEqual(summary["by_level"]["target"], {"L1": 0, "L2": 0, "L3": 1, "L4": 1, "L5": 1})
        self.assertEqual(summary["links"]["baseline"], {"capabilities": 1, "applications": 1, "data_objects": 1})
        self.assertEqual(summary["links"]["target"], {"capabilities": 1, "applications": 1, "data_objects": 1})

    def test_empty(self):
        summary = aea_model.summarize_process_states(model_of())
        self.assertEqual((summary["total"], summary["baseline"], summary["target"]), (0, [], []))


class MarkdownTest(unittest.TestCase):
    def test_render(self):
        model = model_of(valid_hierarchy())
        text = aea_model.format_process_markdown(aea_model.build_process_tree(model), aea_model.summarize_process_states(model))
        self.assertIn("| baseline | 3 | 1 | 2 | 0 | 0 | 0 | 1 | 1 | 1 |", text)
        self.assertIn("- **PR1** Process PR1 (L1; baseline; owner: Retail Banking; 1 capabilities)", text)
        self.assertIn("        - **PR5** Process PR5 (L5; target)", text)
        self.assertLess(text.index("**PR2**"), text.index("**PR10**"))
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(text, aea_model.format_process_markdown(aea_model.build_process_tree(model), aea_model.summarize_process_states(model)))

    def test_empty(self):
        text = aea_model.format_process_markdown(aea_model.build_process_tree(model_of()), aea_model.summarize_process_states(model_of()))
        self.assertIn("_No processes in this view._", text)


# ---------------------------------------------------------------- determinism and purity


class DeterminismTest(unittest.TestCase):
    def test_natural_sort_and_order_independence(self):
        records = [proc("PR10", "L7"), proc("PR2", "L7"), proc("PR1", "L7")]
        forward, backward = check(*records), check(*reversed(records))
        self.assertEqual(forward, backward)
        self.assertEqual([f["process"] for f in forward], ["PR1", "PR2", "PR10"])

    def test_no_input_mutation(self):
        records = valid_hierarchy() + [proc("PR20", "L3", "PR99", capabilities=["cap-b", "cap-a", "cap-a"]), "junk"]
        model = model_of(records)
        before = copy.deepcopy(model.processes)
        elements_before = copy.deepcopy(model.elements)
        aea_model.validate_processes(model)
        tree = aea_model.build_process_tree(model)
        aea_model.summarize_process_states(model)
        aea_model.format_process_markdown(tree, aea_model.summarize_process_states(model))
        normalised = aea_model.get_processes(model)
        normalised[0]["capabilities"].append("x")
        self.assertEqual(model.processes, before)
        self.assertEqual(model.elements, elements_before)
        self.assertEqual(aea_model.get_processes(model)[-1]["capabilities"], ["cap-a", "cap-b"])


# ---------------------------------------------------------------- repository, check and CLI


def repo_model(processes=None):
    model = base.valid_model()
    model["application"] = {"layer": "application", "elements": [
        {"id": "app-kyc", "type": "Application Component", "name": "KYC service", "source": "vision 4"},
        {"id": "do-customer", "type": "Data Object", "name": "Customer", "source": "vision 4"},
    ], "relationships": [{"source": "app-kyc", "type": "access", "target": "do-customer"}]}
    if processes is not None:
        model["business"]["processes"] = processes
    return model


REPO_PROCESSES = [
    {"id": "PR1", "name": "Acquire customer", "level": "L1", "capabilities": ["cap-onboarding"]},
    {"id": "PR2", "name": "Open account", "level": "L2", "parent": "PR1", "applications": ["app-kyc"]},
    {"id": "PR10", "name": "Verify identity", "level": "L2", "parent": "PR1", "state": "target", "data_objects": ["do-customer"]},
]


class RepositoryCase(unittest.TestCase):
    write = base.AeaModelTest.write

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(list(argv))
        return code, out.getvalue()

    def checked(self, model):
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            self.write(model)
            code, text = self.cli("check", "--repository", str(self.repo))
            return code, json.loads(text)

    def test_backward_compatible_without_processes(self):
        code, result = self.checked(repo_model())
        self.assertEqual([f for f in result["findings"] if f["rule"] in PROCESS_RULES], [])
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            self.write(repo_model())
            pack, model, findings = aea_model.load(str(self.repo), None)
            aea_model.run_checks(model, pack, None, findings)
            self.assertEqual(model.processes, [])
            self.assertEqual([f for f in findings if f["rule"] in PROCESS_RULES], [])

    def test_valid_processes_add_no_findings(self):
        _, without = self.checked(repo_model())
        code, result = self.checked(repo_model(REPO_PROCESSES))
        self.assertEqual(result["findings"], without["findings"])
        self.assertEqual(result["ok"], without["ok"])

    def test_check_reports_process_findings_with_file(self):
        bad = REPO_PROCESSES + [{"id": "PR3", "name": "Lost", "level": "L3", "parent": "PR99", "applications": ["app-nope"]}]
        code, result = self.checked(repo_model(bad))
        self.assertEqual(code, 1)
        hits = [f for f in result["findings"] if f["rule"] in PROCESS_RULES]
        self.assertEqual(sorted(f["rule"] for f in hits), ["process-broken-ref", "process-hierarchy"])
        self.assertTrue(all(f["file"] == "model/business.yaml" and f["process"] == "PR3" for f in hits))

    def test_processes_not_a_list(self):
        model = repo_model()
        model["business"]["processes"] = {"id": "PR1"}
        code, result = self.checked(model)
        self.assertIn("process-schema", [f["rule"] for f in result["findings"]])

    def test_process_subcommand_json_and_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            self.write(repo_model(REPO_PROCESSES))
            code, text = self.cli("process", "--repository", str(self.repo))
            self.assertEqual(code, 0)
            result = json.loads(text)
            self.assertEqual((result["ok"], result["state"], result["findings"]), (True, "all", []))
            self.assertEqual([c["id"] for c in result["tree"][0]["children"]], ["PR2", "PR10"])
            self.assertEqual(result["summary"]["target"], ["PR10"])
            for state, roots in (("baseline", ["PR1"]), ("target", ["PR10"]), ("all", ["PR1"])):
                code, text = self.cli("process", "--repository", str(self.repo), "--state", state)
                self.assertEqual([r["id"] for r in json.loads(text)["tree"]], roots, state)

    def test_process_subcommand_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            self.write(repo_model(REPO_PROCESSES))
            code, text = self.cli("process", "--repository", str(self.repo), "--format", "md", "--state", "baseline")
            self.assertEqual(code, 0)
            self.assertIn("## Hierarchy (baseline)", text)
            self.assertIn("  - **PR2** Open account (L2; baseline; 1 applications)", text)
            self.assertNotIn("PR10", text.split("## Hierarchy")[1])

    def test_process_subcommand_reports_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.repo = Path(tmp)
            self.write(repo_model(REPO_PROCESSES + [{"id": "PR4", "name": "Bad", "level": "L9"}]))
            code, text = self.cli("process", "--repository", str(self.repo))
            self.assertEqual(code, 1)
            self.assertFalse(json.loads(text)["ok"])
            code, text = self.cli("process", "--repository", str(self.repo), "--format", "md")
            self.assertEqual(code, 1)
            self.assertIn("## Findings", text)

    def test_process_subcommand_missing_repository_is_graceful(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _ = self.cli("process", "--repository", str(Path(tmp) / "missing"))
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
