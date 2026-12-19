# Databricks notebook source
# MAGIC %md
# MAGIC # 02 - Standardise, cleanse and match (silver)
# MAGIC Bronze -> unified silver schema -> standardised attributes -> blocking -> fuzzy similarity -> bands.
# MAGIC Every silver row keeps `src_key` (= system:id) and the raw record as JSON for traceability.

# COMMAND ----------

# MAGIC %pip install -q rapidfuzz
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

dbutils.widgets.text("catalog", "pawankumar_d")
CAT = dbutils.widgets.get("catalog")
P = f"`{CAT}`."

import os, sys, json
from itertools import combinations
_here = os.getcwd()
for _p in (os.path.join(_here, "..", "app"), _here):
    sys.path.insert(0, os.path.abspath(_p))
import mdm_sample, mdm_core

# COMMAND ----------

# MAGIC %md ## 1. Unify the four schemas and standardise

# COMMAND ----------

std_rows, raw_rows = [], []
for system in mdm_sample.SYSTEMS:
    for r in spark.table(f"{P}bronze.{system.lower()}").drop("_src_system", "_ingest_ts").collect():
        row = r.asDict()
        u = mdm_sample.to_unified(system, row)
        u["source_system"] = system
        u["src_key"] = f"{system}:{u['src_record_id']}"
        s = mdm_core.standardise(u)
        s["quality_flags"] = mdm_core.quality_flags(s)
        s["raw_json"] = json.dumps(row)
        std_rows.append(s)

SILVER_DDL = ("src_key STRING, source_system STRING, src_record_id STRING, updated_at STRING, "
              "first_std STRING, last_std STRING, email_std STRING, phone_std STRING, "
              "street_std STRING, city_std STRING, zip_std STRING, quality_flags STRING, raw_json STRING")
(spark.createDataFrame(std_rows, SILVER_DDL).write.mode("overwrite")
 .option("overwriteSchema", "true").saveAsTable(f"{P}silver.customers"))
print(len(std_rows), "standardised records")
display(spark.table(f"{P}silver.customers").select(
    "src_key", "first_std", "last_std", "email_std", "phone_std", "street_std", "zip_std", "quality_flags").limit(12))

# COMMAND ----------

# MAGIC %md ## 2. Block, score and band candidate pairs

# COMMAND ----------

pairs, stats = mdm_core.match_records(std_rows)
PAIR_DDL = ("pair_id STRING, src_key_a STRING, src_key_b STRING, name_score DOUBLE, email_score DOUBLE, "
            "phone_score DOUBLE, address_score DOUBLE, total_score DOUBLE, band STRING, rules_fired STRING")
(spark.createDataFrame(pairs, PAIR_DDL).write.mode("overwrite")
 .option("overwriteSchema", "true").saveAsTable(f"{P}silver.match_pairs"))
print(stats)

# COMMAND ----------

# MAGIC %md ## 3. Evaluate against planted ground truth (evaluation only)

# COMMAND ----------

truth = {r.src_key: r.true_person_id for r in spark.table(f"{P}bronze.ground_truth").collect()}
true_pairs = {mdm_core.pair_id(a, b) for a, b in combinations(truth, 2) if truth[a] == truth[b]}
auto = {p["pair_id"] for p in pairs if p["band"] == "AUTO_MERGE"}
found = auto | {p["pair_id"] for p in pairs if p["band"] == "REVIEW"}
metrics = {
    "records": stats["records"], "all_possible_pairs": stats["all_pairs"],
    "candidate_pairs_after_blocking": stats["candidate_pairs"],
    "pair_reduction_x": stats["pair_reduction_x"],
    "auto_merge_pairs": len(auto), "review_pairs": sum(p["band"] == "REVIEW" for p in pairs),
    "true_duplicate_pairs": len(true_pairs),
    "auto_merge_precision": round(len(auto & true_pairs) / max(len(auto), 1), 4),
    "recall_auto_plus_review": round(len(found & true_pairs) / max(len(true_pairs), 1), 4),
}
(spark.createDataFrame([("match", k, float(v)) for k, v in metrics.items()],
                       "stage STRING, metric STRING, value DOUBLE")
 .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}gold.run_metrics"))
display(spark.table(f"{P}gold.run_metrics"))
display(spark.table(f"{P}silver.match_pairs").orderBy("total_score", ascending=False))
