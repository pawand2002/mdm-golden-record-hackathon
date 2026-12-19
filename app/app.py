"""MDM Steward Console - review uncertain matches, inspect golden records, audit every merge.

Runs as a Databricks App. Queries run with the *signed-in steward's* identity
(x-forwarded-access-token) so the audit trail records who decided what.
"""
import datetime
import json
import os
import uuid

import pandas as pd
import streamlit as st
from databricks import sql
from databricks.sdk.core import Config

import mdm_core as core
import mdm_store as store

st.set_page_config(page_title="MDM Steward Console", page_icon="🧩", layout="wide")  # must be first

CAT = os.getenv("MDM_CATALOG", "pawankumar_d")
WH = os.getenv("DATABRICKS_WAREHOUSE_ID", "")


def T(name):
    return store.T(CAT, name)


# ------------------------------------------------------------ connection
def steward():
    h = st.context.headers
    return h.get("x-forwarded-email") or h.get("x-forwarded-preferred-username") or "local-user"


@st.cache_resource(ttl=900)
def _connect(token):
    cfg = Config()
    kw = dict(server_hostname=cfg.host, http_path=f"/sql/1.0/warehouses/{WH}")
    if token:  # on behalf of the signed-in user
        return sql.connect(access_token=token, **kw)
    return sql.connect(credentials_provider=lambda: cfg.authenticate, **kw)


def conn():
    return _connect(st.context.headers.get("x-forwarded-access-token"))


def q(stmt, params=None):
    with conn().cursor() as c:
        c.execute(stmt, params)
        if c.description is None:
            return None
        cols = [d[0] for d in c.description]
        return pd.DataFrame([list(r) for r in c.fetchall()], columns=cols)


# ------------------------------------------------------------------ data
@st.cache_data(ttl=20, show_spinner="Loading from Unity Catalog...")
def load(_user):
    d = {n: q(f"SELECT * FROM {T(n)}") for n in
         ("silver_customers", "silver_match_pairs", "silver_pair_explanations",
          "review_decisions", "run_metrics")}
    d["audit"] = q(f"SELECT * FROM {T('audit_merge_history')} ORDER BY event_ts DESC LIMIT 1000")
    return d


def refresh():
    st.cache_data.clear()
    st.rerun()


def derive(d):
    silver = d["silver_customers"].to_dict("records")
    for r in silver:  # NaN -> None so the core logic treats them as missing
        for k, v in r.items():
            if isinstance(v, float) and pd.isna(v):
                r[k] = None
    pairs = d["silver_match_pairs"].to_dict("records")
    decisions = d["review_decisions"].to_dict("records")
    accepted, goldens, lineage, cmap, latest = store.derive(silver, pairs, decisions)
    return silver, pairs, decisions, accepted, goldens, lineage, cmap, latest


# ---------------------------------------------------------------- writes
def decide(d, pair, decision, reason):
    silver, pairs, decisions, *_ = derive(d)
    expl = d["silver_pair_explanations"].set_index("pair_id")["ai_explanation"].to_dict()
    store.decide(q, CAT, steward(), silver, pairs, decisions, expl, pair, decision, reason)


# ------------------------------------------------------------------- UI
def compare(silver_df, ka, kb):
    a = silver_df[silver_df.src_key == ka].iloc[0]
    b = silver_df[silver_df.src_key == kb].iloc[0]
    f = ["source_system", "src_record_id", "first_std", "last_std", "email_std", "phone_std",
         "street_std", "city_std", "zip_std", "updated_at"]
    st.caption("Standardised values compared")
    st.dataframe(pd.DataFrame({"field": f, "record A": [a[x] for x in f], "record B": [b[x] for x in f]}),
                 hide_index=True, use_container_width=True)
    c1, c2 = st.columns(2)
    c1.caption(f"Raw source record A ({ka})")
    c1.json(json.loads(a.raw_json))
    c2.caption(f"Raw source record B ({kb})")
    c2.json(json.loads(b.raw_json))


def score_cols():
    cc = st.column_config.ProgressColumn
    return {k: cc(k.replace("_score", ""), min_value=0, max_value=1, format="%.2f")
            for k in ("name_score", "email_score", "phone_score", "address_score", "total_score")}


try:
    user = steward()
    data = load(user)
except Exception as e:  # noqa: BLE001
    st.error(f"Could not load MDM tables from {CAT}. Has the pipeline job run?\n\n{e}")
    st.stop()

silver, pairs, decisions, accepted, goldens, lineage, cmap, latest = derive(data)
silver_df = data["silver_customers"]
expl = data["silver_pair_explanations"].set_index("pair_id")
pairs_df = pd.DataFrame(pairs).merge(expl.reset_index(), on="pair_id", how="left")
pending = [p for p in pairs if p["band"] == "REVIEW" and p["pair_id"] not in latest]

st.title("🧩 MDM Steward Console")
st.caption(f"Signed in as **{user}** · source of truth: `{CAT}.{{bronze,silver,gold,audit}}` · every action is written to the audit trail")

tab_over, tab_pairs, tab_queue, tab_gold, tab_audit = st.tabs(
    ["Overview", "Duplicates & scores", f"Approval queue ({len(pending)})", "Golden records", "Audit trail"])

# -------------------------------------------------------------- overview
with tab_over:
    n_src, n_gold = len(silver), len(goldens)
    c = st.columns(5)
    c[0].metric("Source records", n_src)
    c[1].metric("Golden records", n_gold)
    c[2].metric("Duplicates removed", f"{100 * (n_src - n_gold) / n_src:.1f}%")
    c[3].metric("Auto-merged pairs", sum(p["band"] == "AUTO_MERGE" and latest.get(p["pair_id"], {}).get("decision") != "REJECT" for p in pairs))
    c[4].metric("Awaiting review", len(pending))
    l, r = st.columns(2)
    l.subheader("Records by source system")
    l.bar_chart(silver_df.groupby("source_system").size())
    r.subheader("Candidate pairs by band")
    r.bar_chart(pairs_df.groupby("band").size())
    with st.expander("Quality vs planted ground truth (evaluation only)"):
        st.dataframe(data["run_metrics"], hide_index=True, use_container_width=True)
    st.info("Thresholds: auto-merge ≥ %.2f · human review ≥ %.2f · below that, no match. "
            "The AI explains and recommends; it never merges on its own." % (core.AUTO_MERGE_MIN, core.REVIEW_MIN))

# ------------------------------------------------- duplicates & scores
with tab_pairs:
    bands = st.multiselect("Band", ["AUTO_MERGE", "REVIEW", "NO_MATCH"], default=["AUTO_MERGE", "REVIEW", "NO_MATCH"])
    view = pairs_df[pairs_df.band.isin(bands)].sort_values("total_score", ascending=False)
    cols = ["pair_id", "band", "total_score", "name_score", "email_score", "phone_score", "address_score",
            "rules_fired", "ai_decision", "ai_confidence", "source", "ai_explanation"]
    st.dataframe(view[cols], hide_index=True, use_container_width=True, column_config=score_cols())
    st.subheader("Why are these duplicates?")
    pick = st.selectbox("Inspect a pair", view.pair_id.tolist())
    if pick:
        p = next(x for x in pairs if x["pair_id"] == pick)
        e = pairs_df[pairs_df.pair_id == pick].iloc[0]
        st.markdown(f"**{p['band']}** · similarity **{p['total_score']:.2f}** · "
                    f"AI recommends **{e.ai_decision}** ({e.source})")
        st.write(e.ai_explanation)
        compare(silver_df, p["src_key_a"], p["src_key_b"])

# --------------------------------------------------------- approval queue
with tab_queue:
    if not pending:
        st.success("No pairs are waiting for review.")
    for p in sorted(pending, key=lambda x: -x["total_score"]):
        e = pairs_df[pairs_df.pair_id == p["pair_id"]].iloc[0]
        with st.expander(f"{p['src_key_a']}  ↔  {p['src_key_b']}   ·   score {p['total_score']:.2f}", expanded=True):
            st.markdown(f"**AI recommendation: {e.ai_decision}**"
                        + (f" (confidence {e.ai_confidence:.2f})" if pd.notna(e.ai_confidence) else "")
                        + f"  ·  explanation source: `{e.source}`")
            st.write(e.ai_explanation)
            compare(silver_df, p["src_key_a"], p["src_key_b"])
            why = st.text_input("Reason (recorded in the audit trail)", key=f"why_{p['pair_id']}")
            b1, b2, _ = st.columns([1, 1, 4])
            if b1.button("✅ Approve merge", key=f"ap_{p['pair_id']}", type="primary"):
                decide(data, p, "APPROVE", why)
                refresh()
            if b2.button("❌ Reject", key=f"rj_{p['pair_id']}"):
                decide(data, p, "REJECT", why)
                refresh()
    st.divider()
    st.subheader("Override an automatic merge")
    st.caption("Reject an auto-merged pair to split the golden record again (recorded as UNMERGE).")
    autos = [p["pair_id"] for p in pairs if p["band"] == "AUTO_MERGE" and latest.get(p["pair_id"], {}).get("decision") != "REJECT"]
    ov = st.selectbox("Auto-merged pair", autos, index=None, placeholder="choose a pair")
    ov_why = st.text_input("Reason for unmerge", key="ov_why")
    if st.button("Unmerge") and ov:
        decide(data, next(p for p in pairs if p["pair_id"] == ov), "REJECT", ov_why)
        refresh()
    if latest:
        st.subheader("Decision history")
        st.dataframe(pd.DataFrame(latest.values())[["pair_id", "decision", "actor", "decided_at", "reason"]],
                     hide_index=True, use_container_width=True)

# --------------------------------------------------------- golden records
with tab_gold:
    gdf = pd.DataFrame(goldens)
    multi = gdf[gdf.member_count > 1].sort_values("member_count", ascending=False)
    st.caption(f"{len(gdf)} golden records · {len(multi)} consolidate two or more source records")
    labels = {r.golden_id: f"{r.first_name} {r.last_name} · {r.golden_id} · {r.member_count} sources"
              for r in gdf.itertuples()}
    order = list(multi.golden_id) + [g for g in gdf.golden_id if g not in set(multi.golden_id)]
    gid = st.selectbox("Golden record", order, format_func=lambda g: labels[g])
    g = gdf[gdf.golden_id == gid].iloc[0]
    st.subheader(f"{g.first_name} {g.last_name}")
    c = st.columns(4)
    c[0].metric("Email", g.email or "—")
    c[1].metric("Phone", g.phone or "—")
    c[2].metric("Address", f"{g.street or '—'}")
    c[3].metric("City / ZIP", f"{g.city or '—'} {g.zip or ''}")
    st.markdown("**Source references:** " + "  ".join(f"`{k}`" for k in g.member_src_keys.split(",")))
    st.subheader("Attribute lineage (source → target)")
    ldf = pd.DataFrame([x for x in lineage if x["golden_id"] == gid])
    st.dataframe(ldf[["attribute", "value", "chosen_src_key", "rule", "alternatives"]],
                 hide_index=True, use_container_width=True)
    st.subheader("Contributing source records")
    st.dataframe(silver_df[silver_df.src_key.isin(g.member_src_keys.split(","))]
                 [["src_key", "source_system", "first_std", "last_std", "email_std", "phone_std",
                   "street_std", "zip_std", "updated_at", "quality_flags"]],
                 hide_index=True, use_container_width=True)

# ------------------------------------------------------------- audit trail
with tab_audit:
    adf = data["audit"]
    types = st.multiselect("Event type", sorted(adf.event_type.unique()), default=sorted(adf.event_type.unique()))
    show = adf[adf.event_type.isin(types)]
    st.dataframe(show, hide_index=True, use_container_width=True)
    st.download_button("Download audit trail (CSV)", show.to_csv(index=False), "mdm-audit-trail.csv", "text/csv")
    st.caption("Append-only: decisions are never edited or deleted, an unmerge is a new event.")
