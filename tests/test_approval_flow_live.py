"""Live test of the steward approval flow against the real workspace tables.

Runs app/mdm_store.decide() (the same code the app calls) with the same parameterised SQL, via the SDK.
WRITES decisions, audit events and rebuilt golden tables, so re-run the pipeline job afterwards to reset.

    python -I tests/test_approval_flow_live.py <profile> <warehouse_id> [catalog]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
import mdm_core as core  # noqa: E402
import mdm_store as store  # noqa: E402
from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.service.sql import StatementParameterListItem as Param  # noqa: E402

profile, wh = sys.argv[1], sys.argv[2]
cat = sys.argv[3] if len(sys.argv) > 3 else "pawankumar_d"
w = WorkspaceClient(profile=profile)
ACTOR = "approval-flow-test@example.com"


def q(stmt, params=None):
    r = w.statement_execution.execute_statement(
        statement=stmt, warehouse_id=wh, wait_timeout="50s",
        parameters=[Param(name=k, value=None if v is None else str(v)) for k, v in (params or {}).items()] or None)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(f"{r.status.state}: {r.status.error.message if r.status.error else ''}")
    if not r.manifest or not r.result:
        return None
    cols = [c.name for c in r.manifest.schema.columns]
    return [dict(zip(cols, row)) for row in (r.result.data_array or [])]


def load(name):
    return q(f"SELECT * FROM {store.T(cat, name)}")


def state():
    silver, pairs = load("silver_customers"), load("silver_match_pairs")
    for p in pairs:
        p["total_score"] = float(p["total_score"])
    decisions = load("review_decisions")
    expl = {r["pair_id"]: r["ai_explanation"] for r in load("silver_pair_explanations")}
    return silver, pairs, decisions, expl


def count(name):
    return int(q(f"SELECT COUNT(*) n FROM {store.T(cat, name)}")[0]["n"])


def step(title, pair_id, decision, reason, expect_event, expect_golden_delta):
    silver, pairs, decisions, expl = state()
    pair = next(p for p in pairs if p["pair_id"] == pair_id)
    g0 = count("gold_customer_golden")
    a0 = count("audit_merge_history")
    ev, n_gold = store.decide(q, cat, ACTOR, silver, pairs, decisions, expl, pair, decision, reason)
    g1, a1 = count("gold_customer_golden"), count("audit_merge_history")
    last = q(f"SELECT event_type, actor, pair_id, before_state, after_state, note "
             f"FROM {store.T(cat, 'audit_merge_history')} WHERE pair_id = :p ORDER BY event_ts DESC LIMIT 1", {"p": pair_id})[0]
    dec = q(f"SELECT decision, actor, reason FROM {store.T(cat, 'review_decisions')} "
            f"WHERE pair_id = :p ORDER BY decided_at DESC LIMIT 1", {"p": pair_id})[0]
    print(f"\n[{title}] {pair_id} ({pair['band']}, {pair['total_score']:.2f})")
    print(f"  decision row : {dec}")
    print(f"  audit event  : {last['event_type']} by {last['actor']}")
    print(f"    before     : {last['before_state']}")
    print(f"    after      : {last['after_state']}")
    print(f"  golden count : {g0} -> {g1}   audit rows: {a0} -> {a1}")
    assert ev == expect_event and last["event_type"] == expect_event, f"expected {expect_event}, got {ev}/{last['event_type']}"
    assert dec["decision"] == decision and dec["actor"] == ACTOR and dec["reason"] == reason
    assert g1 - g0 == expect_golden_delta, f"golden delta {g1 - g0}, expected {expect_golden_delta}"
    assert n_gold == g1
    assert a1 - a0 == 2, "expected the decision event plus a GOLDEN_BUILD event"


silver, pairs, decisions, _ = state()
review = sorted((p for p in pairs if p["band"] == "REVIEW"), key=lambda p: -p["total_score"])
auto = [p for p in pairs if p["band"] == "AUTO_MERGE"]
assert len(review) == 3 and not decisions, "run the pipeline job first (expects 3 review pairs, no decisions)"
true_dup = next(p for p in review if p["pair_id"] == "ERP:E1061~PARTNER:P4062")
others = [p for p in review if p is not true_dup]

print("start: golden", count("gold_customer_golden"), "| audit rows", count("audit_merge_history"))
step("1 approve a true duplicate", true_dup["pair_id"], "APPROVE", "same address, initial vs full name", "APPROVE", -1)
step("2 reject a different person", others[0]["pair_id"], "REJECT", "different people, shared household", "REJECT", 0)
step("3 reject the other review pair", others[1]["pair_id"], "REJECT", "different people", "REJECT", 0)
step("4 unmerge an auto-merged pair", auto[0]["pair_id"], "REJECT", "test: split an automatic merge", "UNMERGE", +1)

# queue is empty and golden tables agree with a fresh in-memory rebuild
silver, pairs, decisions, _ = state()
latest = {d["pair_id"] for d in decisions}
assert not [p for p in pairs if p["band"] == "REVIEW" and p["pair_id"] not in latest], "review queue should be empty"
accepted, goldens, _, _, _ = store.derive(silver, pairs, decisions)
assert len(goldens) == count("gold_customer_golden"), "persisted golden table must equal rebuild"
rows = q(f"SELECT COUNT(*) n FROM {store.T(cat, 'gold_lineage')}")[0]["n"]
assert int(rows) == 7 * len(goldens), "7 lineage rows (attributes) per golden record"
print(f"\nALL CHECKS PASSED: {len(silver)} source -> {len(goldens)} golden, queue empty, lineage complete")
