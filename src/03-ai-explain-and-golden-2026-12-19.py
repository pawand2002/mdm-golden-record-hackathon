# Databricks notebook source
# MAGIC %md
# MAGIC # 03 - AI explanations, golden records, lineage and audit
# MAGIC 1. `ai_query` (Unity Gateway model service) explains each candidate pair and recommends merge / review / reject.
# MAGIC    The model **advises only** - auto-merge comes from the deterministic score, uncertain pairs go to a human.
# MAGIC 2. Accepted pairs (auto-merge + steward approvals) are clustered, survivorship builds one golden record per cluster.
# MAGIC 3. Lineage maps every golden attribute to its source record; every event lands in the audit table.

# COMMAND ----------

dbutils.widgets.text("catalog", "pawankumar_d")
dbutils.widgets.text("model", "system.ai.claude-sonnet-5-5")
CAT, MODEL = dbutils.widgets.get("catalog"), dbutils.widgets.get("model")
P = f"`{CAT}`."

import os, sys, json, re, uuid, datetime
_here = os.getcwd()
for _p in (os.path.join(_here, "..", "app"), _here):
    sys.path.insert(0, os.path.abspath(_p))
import mdm_core

silver = [r.asDict() for r in spark.table(f"{P}silver.customers").collect()]
by_key = {r["src_key"]: r for r in silver}
pairs = [r.asDict() for r in spark.table(f"{P}silver.match_pairs").collect()]

# COMMAND ----------

# MAGIC %md ## 1. AI-generated match explanations

# COMMAND ----------

def view(key):
    r = by_key[key]
    raw = json.loads(r["raw_json"])
    return {"source": r["source_system"], "id": r["src_record_id"], "raw": raw,
            "standardised": {k: r[k] for k in ("first_std", "last_std", "email_std", "phone_std",
                                                "street_std", "city_std", "zip_std")}}

def prompt_for(p):
    scores = {k: p[k] for k in ("name_score", "email_score", "phone_score", "address_score", "total_score")}
    return ("You are a master-data steward at a retail company. Decide whether two customer records "
            "from different systems are the same real person. Use ONLY the evidence below.\n\n"
            f"RECORD A: {json.dumps(view(p['src_key_a']))}\n"
            f"RECORD B: {json.dumps(view(p['src_key_b']))}\n"
            f"SIMILARITY SCORES (0-1, null = field missing): {json.dumps(scores)}\n"
            f"RULES FIRED: {p['rules_fired'] or 'none'}\n"
            f"SYSTEM BAND: {p['band']} (auto-merge >= {mdm_core.AUTO_MERGE_MIN}, review >= {mdm_core.REVIEW_MIN})\n\n"
            "Respond with ONLY a JSON object, no markdown: "
            '{"decision": "MERGE" | "REVIEW" | "REJECT", "confidence": <0-1>, '
            '"explanation": "<2-3 sentences citing the specific fields that agree or conflict, '
            'including nicknames, typos, moves or shared households>"}')

todo = [p for p in pairs if p["band"] != "NO_MATCH"] + [p for p in pairs if p["band"] == "NO_MATCH"]
spark.createDataFrame([(p["pair_id"], prompt_for(p)) for p in todo], "pair_id STRING, prompt STRING") \
     .createOrReplaceTempView("mdm_prompts")

res = spark.sql(f"""SELECT pair_id, ai_query('{MODEL}', prompt, failOnError => false) AS r
                    FROM mdm_prompts""").collect()

now = datetime.datetime.utcnow()
expl_rows, llm_ok = [], 0
pmap = {p["pair_id"]: p for p in pairs}
for row in res:
    p, parsed = pmap[row["pair_id"]], None
    try:
        txt = re.sub(r"^```(?:json)?|```$", "", (row["r"]["result"] or "").strip(), flags=re.M).strip()
        parsed = json.loads(txt)
        assert parsed["decision"] in ("MERGE", "REVIEW", "REJECT")
        expl_rows.append((row["pair_id"], parsed["decision"], float(parsed.get("confidence", 0)),
                          str(parsed["explanation"]), MODEL, "LLM", now))
        llm_ok += 1
    except Exception:
        dec = {"AUTO_MERGE": "MERGE", "REVIEW": "REVIEW", "NO_MATCH": "REJECT"}[p["band"]]
        expl_rows.append((row["pair_id"], dec, None, mdm_core.fallback_explanation(p), None, "RULES", now))
(spark.createDataFrame(expl_rows, "pair_id STRING, ai_decision STRING, ai_confidence DOUBLE, "
                                  "ai_explanation STRING, model STRING, source STRING, explained_at TIMESTAMP")
 .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}silver.pair_explanations"))
print(f"{llm_ok}/{len(expl_rows)} explanations from the LLM, rest rule-based fallback")
display(spark.sql(f"""SELECT p.pair_id, p.total_score, p.band, e.ai_decision, e.ai_confidence, e.ai_explanation
                      FROM {P}silver.match_pairs p JOIN {P}silver.pair_explanations e USING (pair_id)
                      WHERE p.band <> 'AUTO_MERGE' ORDER BY p.total_score DESC"""))

# COMMAND ----------

# MAGIC %md ## 2. Audit the automatic merges

# COMMAND ----------

expl = {r["pair_id"]: r["ai_explanation"] for r in spark.table(f"{P}silver.pair_explanations").collect()}
def ev(event_type, actor, pair_id=None, cluster_id=None, scores=None, ai=None, before=None, after=None, note=None):
    return (str(uuid.uuid4()), datetime.datetime.utcnow(), actor, event_type, pair_id, cluster_id,
            json.dumps(scores) if scores else None, ai, before, after, note)

AUDIT_DDL = ("event_id STRING, event_ts TIMESTAMP, actor STRING, event_type STRING, pair_id STRING, "
             "cluster_id STRING, scores STRING, ai_explanation STRING, before_state STRING, "
             "after_state STRING, note STRING")
auto_events = [ev("AUTO_MERGE", "system", p["pair_id"], None,
                  {k: p[k] for k in ("name_score", "email_score", "phone_score", "address_score", "total_score")},
                  expl.get(p["pair_id"]), None, None,
                  f"score >= {mdm_core.AUTO_MERGE_MIN}; rules: {p['rules_fired'] or 'none'}")
               for p in pairs if p["band"] == "AUTO_MERGE"]
spark.createDataFrame(auto_events, AUDIT_DDL).write.mode("append").saveAsTable(f"{P}audit.merge_history")
print(len(auto_events), "auto-merge events audited")

# COMMAND ----------

# MAGIC %md ## 3. Golden records + source-to-target lineage

# COMMAND ----------

decisions = [r.asDict() for r in spark.table(f"{P}audit.review_decisions").collect()]
accepted = mdm_core.accepted_pairs(pairs, decisions)
cannot = mdm_core.cannot_links(pairs, decisions)
goldens, lineage, cmap = mdm_core.build_all_golden(silver, accepted, cannot)

GOLD_DDL = ("golden_id STRING, first_name STRING, last_name STRING, email STRING, phone STRING, street STRING, "
            "city STRING, zip STRING, member_count INT, source_systems STRING, member_src_keys STRING")
(spark.createDataFrame([{**g, "member_count": int(g["member_count"])} for g in goldens], GOLD_DDL)
 .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}gold.customer_golden"))
LIN_DDL = ("golden_id STRING, attribute STRING, value STRING, chosen_src_key STRING, "
           "chosen_source_system STRING, rule STRING, alternatives STRING")
(spark.createDataFrame(lineage, LIN_DDL).write.mode("overwrite")
 .option("overwriteSchema", "true").saveAsTable(f"{P}gold.lineage"))
(spark.createDataFrame([(k, v, by_key[k]["source_system"], by_key[k]["src_record_id"]) for k, v in cmap.items()],
                       "src_key STRING, golden_id STRING, source_system STRING, src_record_id STRING")
 .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}gold.cluster_members"))

n_src, n_gold = len(silver), len(goldens)
spark.createDataFrame([ev("GOLDEN_BUILD", "system", None, None,
                          {"source_records": n_src, "golden_records": n_gold, "accepted_pairs": len(accepted)},
                          None, None, None, "golden records rebuilt from accepted pairs")], AUDIT_DDL) \
     .write.mode("append").saveAsTable(f"{P}audit.merge_history")
print(f"{n_src} source records -> {n_gold} golden records "
      f"({round(100 * (n_src - n_gold) / n_src, 1)}% duplicate reduction)")

# COMMAND ----------

# MAGIC %md ## 4. Quality gate vs ground truth

# COMMAND ----------

truth = {r.src_key: r.true_person_id for r in spark.table(f"{P}bronze.ground_truth").collect()}
mixed = [g["golden_id"] for g in goldens
         if len({truth[k] for k in g["member_src_keys"].split(",")}) > 1]
split = n_gold - len(set(truth.values()))
spark.createDataFrame([("golden", "source_records", float(n_src)), ("golden", "golden_records", float(n_gold)),
                       ("golden", "duplicate_reduction_pct", round(100 * (n_src - n_gold) / n_src, 2)),
                       ("golden", "wrong_merges_clusters_with_different_people", float(len(mixed))),
                       ("golden", "unmerged_true_duplicates_extra_clusters", float(split))],
                      "stage STRING, metric STRING, value DOUBLE") \
     .write.mode("append").saveAsTable(f"{P}gold.run_metrics")
display(spark.sql(f"SELECT * FROM {P}gold.run_metrics ORDER BY stage, metric"))
display(spark.table(f"{P}gold.customer_golden").orderBy("golden_id"))

# COMMAND ----------

# Quality gate for CI/CD: a golden record must never combine different people
assert not mixed, f"Quality gate failed: wrong merges in {mixed}"
print("Quality gate passed: 0 wrong merges")
