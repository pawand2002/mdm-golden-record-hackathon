"""Data-access and decision logic for the steward app.

Pure Python: every function takes a query callable `q(statement, params=None)`, so the same code runs
inside the Streamlit app (SQL connector) and in tests (SDK statement execution).
"""
import datetime
import json
import uuid

import mdm_core as core

_MAP = {
    "silver_customers": ("silver", "customers"), "silver_match_pairs": ("silver", "match_pairs"),
    "silver_pair_explanations": ("silver", "pair_explanations"), "run_metrics": ("gold", "run_metrics"),
    "gold_customer_golden": ("gold", "customer_golden"), "gold_lineage": ("gold", "lineage"),
    "gold_cluster_members": ("gold", "cluster_members"),
    "audit_merge_history": ("audit", "merge_history"), "review_decisions": ("audit", "review_decisions"),
}


def T(cat, name):
    layer, tbl = _MAP[name]
    return f"`{cat}`.`{layer}`.`{tbl}`"


def lit(v):
    """SQL literal for bulk INSERT ... VALUES."""
    if v is None or (isinstance(v, float) and v != v):
        return "NULL"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def derive(silver, pairs, decisions):
    accepted = core.accepted_pairs(pairs, decisions)
    cannot = core.cannot_links(pairs, decisions)
    goldens, lineage, cmap = core.build_all_golden(silver, accepted, cannot)
    return accepted, goldens, lineage, cmap, core.latest_decisions(decisions)


def audit(q, cat, actor, event_type, pair_id=None, cluster_id=None, scores=None, ai=None,
          before=None, after=None, note=None):
    q(f"INSERT INTO {T(cat, 'audit_merge_history')} VALUES "
      "(:id, current_timestamp(), :actor, :et, :pid, :cid, :sc, :ai, :bf, :af, :note)",
      {"id": str(uuid.uuid4()), "actor": actor, "et": event_type, "pid": pair_id, "cid": cluster_id,
       "sc": json.dumps(scores) if scores else None, "ai": ai,
       "bf": json.dumps(before) if before else None, "af": json.dumps(after) if after else None,
       "note": note})


def persist_gold(q, cat, silver, accepted, cannot=()):
    goldens, lineage, cmap = core.build_all_golden(silver, accepted, cannot)
    gcols = ["golden_id", "first_name", "last_name", "email", "phone", "street", "city", "zip",
             "member_count", "source_systems", "member_src_keys"]
    lcols = ["golden_id", "attribute", "value", "chosen_src_key", "chosen_source_system", "rule", "alternatives"]
    by = {r["src_key"]: r for r in silver}

    def ins(table, cols, rows):
        vals = ",".join("(" + ",".join(lit(r[c]) for c in cols) + ")" for r in rows)
        q(f"INSERT OVERWRITE TABLE {T(cat, table)} VALUES {vals}")

    ins("gold_customer_golden", gcols, goldens)
    ins("gold_lineage", lcols, lineage)
    ins("gold_cluster_members", ["src_key", "golden_id", "source_system", "src_record_id"],
        [{"src_key": k, "golden_id": v, "source_system": by[k]["source_system"],
          "src_record_id": by[k]["src_record_id"]} for k, v in cmap.items()])
    return goldens


def decide(q, cat, actor, silver, pairs, decisions, explanations, pair, decision, reason):
    """Record a steward decision, audit it, and rebuild the golden tables.
    explanations: {pair_id: ai_explanation}. Returns (event_type, n_golden_after)."""
    _, _, _, cmap_before, _ = derive(silver, pairs, decisions)
    now = datetime.datetime.now(datetime.timezone.utc)
    decisions_after = decisions + [{"pair_id": pair["pair_id"], "decision": decision, "decided_at": now}]
    acc_after = core.accepted_pairs(pairs, decisions_after)
    cannot_after = core.cannot_links(pairs, decisions_after)
    cmap_after = core.cluster([r["src_key"] for r in silver], acc_after, cannot_after)
    q(f"INSERT INTO {T(cat, 'review_decisions')} VALUES (:id, :pid, :dec, :actor, current_timestamp(), :why)",
      {"id": str(uuid.uuid4()), "pid": pair["pair_id"], "dec": decision, "actor": actor,
       "why": reason or None})
    ka, kb = pair["src_key_a"], pair["src_key_b"]
    ev = "UNMERGE" if (decision == "REJECT" and pair["band"] == "AUTO_MERGE") else decision
    audit(q, cat, actor, ev, pair["pair_id"], cmap_after[ka],
          {k: pair[k] for k in ("name_score", "email_score", "phone_score", "address_score", "total_score")},
          explanations.get(pair["pair_id"]),
          {ka: cmap_before[ka], kb: cmap_before[kb]}, {ka: cmap_after[ka], kb: cmap_after[kb]}, reason)
    goldens = persist_gold(q, cat, silver, acc_after, cannot_after)
    audit(q, cat, actor, "GOLDEN_BUILD",
          note=f"rebuilt after {ev}: {len(silver)} source -> {len(goldens)} golden")
    return ev, len(goldens)
