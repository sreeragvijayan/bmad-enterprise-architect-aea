# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""Tests for v1.9.0 Slice 2: typed `flow` relationship attributes (message_key, contract_id, latency_budget and their
aliases) and hop-budget validation in `check` (flow-latency, flow-contract, flow-hop-budget; cyclic flow graphs).
Run: uv run --with pytest --with pyyaml pytest tests/aea"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_aea_model as base  # noqa: E402

aea_model = base.aea_model
FLOW_RULES = {"flow-latency", "flow-contract", "flow-hop-budget", "flow-attribute"}


def chain_model(parent_attrs=None, apply_verify=None, verify_apply=None):
    """valid_model() with the Acquire Customer value stream carrying `parent_attrs` and the Apply -> Verify flow
    carrying `apply_verify` attributes; `verify_apply` adds a Verify -> Apply flow back (a cycle)."""
    model = base.valid_model()
    strategy = model["strategy"]
    if parent_attrs is not None:
        next(e for e in strategy["elements"] if e["id"] == "vs-acquire")["attributes"] = parent_attrs
    flow = next(r for r in strategy["relationships"] if r["type"] == "flow")
    if apply_verify is not None:
        flow["attributes"] = apply_verify
    if verify_apply is not None:
        strategy["relationships"].append({"source": "vs-acquire-verify", "type": "flow", "target": "vs-acquire-apply", "attributes": verify_apply})
    return model


def three_step_model(parent_attrs, hops, first_attrs=None):
    """chain_model plus a third stage, Decide; flows Apply -> Verify -> Decide with `hops` latencies (ms)."""
    model = chain_model(parent_attrs)
    strategy = model["strategy"]
    strategy["elements"].append({"id": "vs-acquire-decide", "type": "Value Stream", "name": "Decide", "order": 3, "source": "vision 3"})
    strategy["relationships"].append({"source": "vs-acquire", "type": "composition", "target": "vs-acquire-decide"})
    strategy["relationships"].append({"source": "cap-kyc", "type": "serving", "target": "vs-acquire-decide"})
    flow = next(r for r in strategy["relationships"] if r["type"] == "flow")
    flow["attributes"] = {"latency_ms": hops[0], **(first_attrs or {})}
    strategy["relationships"].append({"source": "vs-acquire-verify", "type": "flow", "target": "vs-acquire-decide", "attributes": {"latency_ms": hops[1]}})
    return model


class FlowBudgetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, model):
        folder = self.repo / "model"
        folder.mkdir(exist_ok=True)
        for old in folder.glob("*.yaml"):
            old.unlink()
        for layer, data in model.items():
            (folder / f"{layer}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    def check(self, phase="b"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = aea_model.main(["check", "--repository", str(self.repo), "--phase", phase])
        return code, (json.loads(out.getvalue()) if out.getvalue() else None)

    def flow_findings(self, result, rule=None):
        return [f for f in result["findings"] if f["rule"] in FLOW_RULES and (rule is None or f["rule"] == rule)]

    def checked(self, model):
        self.write(model)
        code, result = self.check()
        self.assertIsNotNone(result)
        return code, result

    # --- typed attributes pass cleanly ------------------------------------------------------------

    def test_plain_flow_stays_valid(self):
        code, result = self.checked(base.valid_model())
        self.assertEqual(code, 0, result["findings"])
        self.assertEqual(self.flow_findings(result), [])

    def test_typed_attributes_within_budget_pass(self):
        for budget in (500, "500ms", "500 ms", "0.5s", 500.0):
            with self.subTest(budget=budget):
                model = chain_model(
                    parent_attrs={"latency_budget_ms": budget},
                    apply_verify={"message_key": "ApplicationSubmitted", "contract_id": "ar-apply-events", "latency_budget": budget, "latency_ms": 200})
                next(e for e in model["strategy"]["elements"] if e["id"] == "vs-acquire-verify")["attributes"] = {"ar_id": "ar-apply-events"}
                code, result = self.checked(model)
                self.assertEqual(code, 0, result["findings"])
                self.assertEqual(self.flow_findings(result), [], self.flow_findings(result))

    def test_aliases_resolve(self):
        rel = {"type": "flow", "attributes": {"topic": "kyc.done", "contract": "ar-kyc", "hop_latency": "1.5s"}}
        self.assertEqual(aea_model.flow_attributes(rel), {"message_key": "kyc.done", "contract_id": "ar-kyc", "latency_budget": 1500.0})
        rel = {"type": "flow", "attributes": {"message_key": "a", "message": "b", "contract_id": "ar-x", "contract": "ar-y", "latency_budget": 10, "hop_latency_ms": 99}}
        self.assertEqual(aea_model.flow_attributes(rel), {"message_key": "a", "contract_id": "ar-x", "latency_budget": 10.0})
        self.assertEqual(aea_model.flow_attributes({"type": "serving", "attributes": {"message_key": "a"}}), {})
        self.assertEqual(aea_model.flow_attributes({"type": "flow"}), {})

    def test_duration_parsing(self):
        cases = [(250, 250.0), (2.5, 2.5), ("250", 250.0), ("250ms", 250.0), ("250 MS", 250.0), ("1.5s", 1500.0), (" 2 s ", 2000.0),
                 ("fast", None), ("10min", None), (True, None), (None, None), ([1], None), ("-5ms", None)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(aea_model.duration_ms(value), expected)

    def test_contract_matching_element_id_passes(self):
        model = chain_model(apply_verify={"contract_id": "AR-Verify"})
        model["strategy"]["elements"].append({"id": "ar-verify", "type": "Value Stream", "name": "Verify contract", "source": "vision 3"})
        model["strategy"]["relationships"].append({"source": "vs-acquire", "type": "composition", "target": "ar-verify"})
        model["strategy"]["relationships"].append({"source": "cap-kyc", "type": "serving", "target": "ar-verify"})
        _, result = self.checked(model)
        self.assertEqual(self.flow_findings(result, "flow-contract"), [])

    def test_non_ar_contract_is_not_checked(self):
        _, result = self.checked(chain_model(apply_verify={"contract": "inventory-events-v1"}))
        self.assertEqual(self.flow_findings(result), [])

    # --- hop budgets -----------------------------------------------------------------------------

    def test_parent_budget_exceeded_warns(self):
        code, result = self.checked(three_step_model({"target_latency_ms": "500ms"}, [300, "250ms"]))
        self.assertEqual(code, 0, result["findings"])  # a warning, not an error
        hits = self.flow_findings(result, "flow-hop-budget")
        self.assertEqual(len(hits), 1, hits)
        hit = hits[0]
        self.assertEqual(hit["severity"], "warning")
        self.assertEqual(hit["element"], "vs-acquire")
        self.assertEqual(hit["hop_latency_ms"], 550.0)
        self.assertEqual(hit["budget_ms"], 500.0)
        self.assertIn("550 ms", hit["message"])
        self.assertIn("500 ms", hit["message"])
        self.assertIn("target_latency_ms", hit["message"])
        self.assertEqual(hit["path"], ["vs-acquire-apply -[flow]-> vs-acquire-verify", "vs-acquire-verify -[flow]-> vs-acquire-decide"])

    def test_parent_budget_met_is_silent(self):
        for budget_key in ("latency_budget_ms", "max_latency_ms", "target_latency_ms", "latency_budget"):
            with self.subTest(key=budget_key):
                _, result = self.checked(three_step_model({budget_key: 550}, [300, 250]))
                self.assertEqual(self.flow_findings(result), [])

    def test_no_budget_means_no_budget_finding(self):
        _, result = self.checked(three_step_model({}, [3000, 2500]))
        self.assertEqual(self.flow_findings(result), [])

    def test_flow_budget_exceeded_warns_on_relationship(self):
        model = three_step_model({}, [300, 250], first_attrs={"max_latency_ms": "0.5s"})
        _, result = self.checked(model)
        hits = self.flow_findings(result, "flow-hop-budget")
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]["relationship"], "vs-acquire-apply -[flow]-> vs-acquire-verify")
        self.assertEqual(hits[0]["hop_latency_ms"], 550.0)
        self.assertEqual(hits[0]["budget_ms"], 500.0)

    # --- malformed values ------------------------------------------------------------------------

    def test_malformed_latency_budget_warns(self):
        for bad in ("soon", 0, -10, "0ms", "5 minutes", True):
            with self.subTest(value=bad):
                _, result = self.checked(chain_model(apply_verify={"latency_budget": bad}))
                hits = self.flow_findings(result, "flow-latency")
                self.assertEqual(len(hits), 1, hits)
                self.assertEqual(hits[0]["severity"], "warning")
                self.assertIn("latency_budget", hits[0]["message"])

    def test_malformed_hop_latency_alias_warns(self):
        _, result = self.checked(chain_model(apply_verify={"hop_latency_ms": "slow"}))
        self.assertEqual([f["rule"] for f in self.flow_findings(result)], ["flow-latency"])

    def test_malformed_parent_budget_warns(self):
        _, result = self.checked(three_step_model({"latency_budget_ms": "n/a"}, [300, 250]))
        hits = self.flow_findings(result)
        self.assertEqual([(f["rule"], f.get("element")) for f in hits], [("flow-latency", "vs-acquire")])

    def test_unmatched_ar_contract_warns(self):
        code, result = self.checked(chain_model(apply_verify={"contract_id": "ar-missing-contract", "message_key": "X"}))
        self.assertEqual(code, 0)
        hits = self.flow_findings(result, "flow-contract")
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]["severity"], "warning")
        self.assertIn("ar-missing-contract", hits[0]["message"])
        self.assertEqual(hits[0]["relationship"], "vs-acquire-apply -[flow]-> vs-acquire-verify")

    def test_contract_alias_unmatched_warns(self):
        _, result = self.checked(chain_model(apply_verify={"contract": "ar-nowhere"}))
        self.assertEqual(len(self.flow_findings(result, "flow-contract")), 1)

    # --- cycles ----------------------------------------------------------------------------------

    def test_cyclic_flows_terminate_and_count_each_hop_once(self):
        model = chain_model(parent_attrs={"latency_budget_ms": 150}, apply_verify={"latency_ms": 200}, verify_apply={"latency_ms": 100})
        _, result = self.checked(model)
        hits = self.flow_findings(result, "flow-hop-budget")
        self.assertEqual(len(hits), 1, hits)
        self.assertEqual(hits[0]["hop_latency_ms"], 200.0)  # slowest simple path: one hop, not the loop

    def test_cyclic_flow_budget_does_not_loop_back_to_source(self):
        model = chain_model(apply_verify={"latency_ms": 200, "latency_budget_ms": 250}, verify_apply={"latency_ms": 100})
        _, result = self.checked(model)
        self.assertEqual(self.flow_findings(result, "flow-hop-budget"), [])

    def test_dense_cyclic_graph_does_not_recurse(self):
        model = chain_model()
        strategy = model["strategy"]
        ids = [f"vs-acquire-s{i}" for i in range(12)]
        for i, eid in enumerate(ids):
            strategy["elements"].append({"id": eid, "type": "Value Stream", "name": f"Stage {i}", "order": 10 + i, "source": "vision 3"})
            strategy["relationships"].append({"source": "vs-acquire", "type": "composition", "target": eid})
            strategy["relationships"].append({"source": "cap-kyc", "type": "serving", "target": eid})
        for a in ids:
            for b in ids:
                if a != b:
                    strategy["relationships"].append({"source": a, "type": "flow", "target": b, "attributes": {"latency_ms": 10}})
        next(e for e in strategy["elements"] if e["id"] == "vs-acquire")["attributes"] = {"latency_budget_ms": 50}
        _, result = self.checked(model)
        hits = self.flow_findings(result, "flow-hop-budget")
        self.assertEqual(len(hits), 1)
        self.assertGreater(hits[0]["hop_latency_ms"], 50)

    def test_longest_hop_chain_on_self_loop(self):
        loop = {"source": "a", "target": "a", "type": "flow", "attributes": {"latency_ms": 5}}
        total, path = aea_model.longest_hop_chain({"a": [loop]}, "a")
        self.assertEqual((total, path), (0.0, []))


if __name__ == "__main__":
    unittest.main()
