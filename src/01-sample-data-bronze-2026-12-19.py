# Databricks notebook source
# MAGIC %md
# MAGIC # 01 - Ingest sample customer data (bronze)
# MAGIC Four source systems, each with its own schema, with planted duplicates and inconsistent attributes.
# MAGIC Also (re)creates the empty audit and decision tables. **This notebook resets the demo.**

# COMMAND ----------

dbutils.widgets.text("catalog", "pawankumar_d")
CAT = dbutils.widgets.get("catalog")
P = f"`{CAT}`."

import os, sys
_here = os.getcwd()
for _p in (os.path.join(_here, "..", "app"), _here):
    sys.path.insert(0, os.path.abspath(_p))
import mdm_sample, mdm_core

# COMMAND ----------

for _s in ("bronze", "silver", "gold", "audit"):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {P}{_s}")

data, truth = mdm_sample.generate()
SCHEMAS = {
    "ERP": "cust_no STRING, cust_name STRING, addr STRING, city STRING, zip STRING, phone STRING, email STRING, last_modified STRING",
    "CRM": "contact_id STRING, first_name STRING, last_name STRING, street STRING, city STRING, postcode STRING, mobile STRING, email_addr STRING, updated STRING",
    "ECOM": "user_id STRING, full_name STRING, email STRING, shipping_address STRING, city STRING, postal_code STRING, phone STRING, created_at STRING",
    "PARTNER": "partner_cust_id STRING, name STRING, email STRING, phone STRING, address_line STRING, city STRING, zip STRING, as_of STRING",
}
from pyspark.sql import functions as F
for system, rows in data.items():
    df = (spark.createDataFrame(rows, SCHEMAS[system])
          .withColumn("_src_system", F.lit(system))
          .withColumn("_ingest_ts", F.current_timestamp()))
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}bronze.{system.lower()}")
    print(system, df.count(), "rows")

# ground truth is for EVALUATION ONLY - never used by matching
(spark.createDataFrame([(k, v) for k, v in truth.items()], "src_key STRING, true_person_id STRING")
 .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}bronze.ground_truth"))

# COMMAND ----------

# MAGIC %md ## Config, audit and decision tables (append-only)

# COMMAND ----------

cfg = [("auto_merge_min", str(mdm_core.AUTO_MERGE_MIN)), ("review_min", str(mdm_core.REVIEW_MIN)),
       ("keep_min", str(mdm_core.KEEP_MIN)), ("weights", str(mdm_core.WEIGHTS))]
(spark.createDataFrame(cfg, "key STRING, value STRING")
 .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{P}silver.config"))

spark.sql(f"""CREATE OR REPLACE TABLE {P}audit.merge_history (
  event_id STRING, event_ts TIMESTAMP, actor STRING, event_type STRING, pair_id STRING,
  cluster_id STRING, scores STRING, ai_explanation STRING, before_state STRING,
  after_state STRING, note STRING) COMMENT 'Append-only audit trail of every merge decision'""")
spark.sql(f"""CREATE OR REPLACE TABLE {P}audit.review_decisions (
  decision_id STRING, pair_id STRING, decision STRING, actor STRING, decided_at TIMESTAMP,
  reason STRING) COMMENT 'Steward decisions on uncertain pairs; latest per pair wins'""")

display(spark.sql(f"SELECT _src_system, COUNT(*) n FROM ("
                  + " UNION ALL ".join(f"SELECT _src_system FROM {P}bronze.{s.lower()}" for s in data)
                  + ") GROUP BY 1 ORDER BY 1"))
