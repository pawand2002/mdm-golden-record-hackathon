# AI-Powered Master Data Deduplication and Golden Records (Databricks)

Finds duplicate customer records across four source systems, standardises the data, scores matches
with fuzzy similarity, lets an AI explain each decision, routes uncertain matches to a human steward,
and builds golden records with attribute-level lineage and an append-only audit trail.

Everything is deployed as one Databricks Asset Bundle and runs in the workspace.

Source: https://github.com/pawand2002/mdm-golden-record-hackathon
Demo video (3 min 45 s, with narration): https://claude.ai/artifact/SRBVzvw3XZrxvnq5qBAWZu

```
git clone https://github.com/pawand2002/mdm-golden-record-hackathon.git
```

## What you get

| Requirement | Where it is |
|---|---|
| Ingest records from multiple source systems | Notebook 01: ERP, CRM, e-commerce and partner tables, each with its own schema, in `bronze` |
| Standardisation, cleansing, matching rules | Notebook 02 + `app/mdm_core.py` (names, nicknames, phones, emails, addresses; exact-email and exact-phone rules; name-conflict cap) |
| Fuzzy similarity scoring | Blocking, then Jaro-Winkler / token-set / Levenshtein per field, weighted total in `silver.match_pairs` |
| AI explanations and merge recommendation | Notebook 03: `ai_query` on `system.ai.claude-sonnet-5-5`, stored in `silver.pair_explanations` |
| Controlled approval for uncertain matches | Steward app, **Approval queue** tab (approve / reject with a reason) |
| Golden record with source-to-target lineage | `gold.customer_golden`, `gold.lineage`, `gold.cluster_members`; app **Golden records** tab |
| Auditable merge history | `audit.merge_history` (append-only) and `audit.review_decisions`; app **Audit trail** tab |
| Sample duplicates and inconsistent attributes | `src/mdm_sample.py` (114 records, 100 true duplicate pairs, planted hard cases) |

## Architecture

![Architecture diagram](docs/architecture-diagram-2026-12-19.png)

The same flow as a text sketch:

```
ERP / CRM / E-comm / Partner   (own schemas)
        |  01 ingest
        v
  bronze.{erp,crm,ecom,partner}      raw + _src_system + _ingest_ts
        |  02 standardise, block, score, band
        v
  silver.customers  silver.match_pairs  (AUTO_MERGE >= 0.92 | REVIEW >= 0.70 | NO_MATCH)
        |  03 ai_query explains each pair (advises only)
        v
  silver.pair_explanations
        |  accepted pairs = auto-merge + steward approvals
        v
  gold.customer_golden  gold.lineage  gold.cluster_members      audit.merge_history
        ^                                                              ^
        +---------- Steward app (Databricks App, Streamlit) -----------+
                    approve / reject / unmerge -> decisions + audit + rebuilt golden
```

Design choices worth knowing:
- **The AI explains; it never merges.** Auto-merge comes from the deterministic score, and uncertain
  pairs go to a human. If the model call fails, a rule-based explanation is stored with `source = RULES`.
- **Traceability starts at bronze.** Every record has `src_key` (`SYSTEM:id`); silver keeps the raw record
  as JSON, and lineage points every golden attribute back to a `src_key`, the rule used and the alternatives.
- **Survivorship per attribute:** names by source trust (CRM > ERP > ECOM > PARTNER), email by majority vote,
  phone by most recent, address block by most complete record.
- **Append-only audit:** decisions are never edited. An unmerge is a new `UNMERGE` event; the golden table is
  rebuilt from accepted pairs, so every state can be reproduced.
- **Steward identity:** the app runs queries as the signed-in user, so `actor` in the audit trail is a real person.

## Layout

```
databricks.yml                 bundle: variables and targets (dev, prod, ci)
resources/mdm_pipeline.job.yml 3-task serverless job
resources/mdm_steward.app.yml  Databricks App + SQL warehouse + user scope "sql"
src/01-..03-*.py               pipeline notebooks;  src/mdm_sample.py  sample data
app/app.py app.yaml            steward console;     app/mdm_core.py    shared matching + survivorship logic
tests/test_pipeline_local.py   matching regression gate (runs without a workspace)
.github/workflows/deploy-2026-12-19.yml   CI/CD
ai-hackathon-mdm-presentation.pptx    hackathon presentation (animated)
docs/                            architecture diagram; docs/screenshots/ steward app screenshots
```

## Run it

Prerequisites: Databricks CLI >= 1.0, a profile for your workspace, rights to create schemas in the target
catalog (default `pawankumar_d`), access to the `system.ai` model services, and a SQL warehouse.

```powershell
# 1. Gate: validate the bundle
databricks bundle validate --strict -t dev --profile ai_hackathon
# 2. Deploy job + app
databricks bundle deploy -t dev --profile ai_hackathon
# 3. Run the pipeline (resets the demo: recreates tables and clears decisions and audit)
databricks bundle run mdm_pipeline -t dev --profile ai_hackathon
# 4. Start / restart the steward app
databricks bundle run mdm_steward -t dev --profile ai_hackathon
```

Run the matching checks locally (needs `pip install rapidfuzz`): `python -I tests/test_pipeline_local.py`

## Demo script (about 5 minutes)

1. **Overview tab:** 114 source records become 50 golden records; blocking cut 6,441 possible pairs to 143.
2. **Duplicates & scores:** pick `CRM:C2056~ERP:E1055` (two different John Smiths): same name, low score, no match.
   Pick an auto-merged pair: "Bob" vs "Robert" with different phone formats, and read the AI explanation.
3. **Approval queue:** three uncertain pairs. Approve `ERP:E1061~PARTNER:P4062` (James Wilson / "J. Wilson",
   a true duplicate); reject the other two (different people). Add a reason each time.
4. **Golden records:** open a multi-source record; show the source references and the lineage table
   (which source won each attribute, by which rule, and the alternatives).
5. **Audit trail:** see APPROVE / REJECT with before and after cluster IDs, scores and the AI explanation,
   plus the automatic GOLDEN_BUILD events. Back in the queue, use **Unmerge** on an auto-merged pair and watch the
   golden record split and an `UNMERGE` event appear.

## Steward app

The review console runs as a Databricks App (Streamlit) and queries as the signed-in user. Screenshots from the demo run (114 records):

**Overview** - 114 source records become 50 golden records; 99 auto-merged pairs, 3 awaiting review.

![Overview](docs/screenshots/steward-overview-2026-12-19.png)

**Duplicates and scores** - per-field scores, rules fired and the AI decision for every pair.

![Duplicates and scores](docs/screenshots/steward-scores-2026-12-19.png)

**Approval queue** - uncertain pairs wait for a steward to approve or reject.

![Approval queue](docs/screenshots/steward-queue-2026-12-19.png)

**Golden record and lineage** - each attribute shows its chosen source, rule and alternatives.

![Golden record](docs/screenshots/steward-golden-2026-12-19.png)

**Audit trail** - append-only events with scores and AI explanations.

![Audit trail](docs/screenshots/steward-audit-2026-12-19.png)

## CI/CD

`.github/workflows/deploy-2026-12-19.yml`
- **Pull request:** local matching regression gate, then `bundle validate --strict -t ci`.
- **Merge to main:** `bundle deploy -t ci`, `bundle run mdm_pipeline` (its last notebook asserts zero wrong merges, so a
  bad change fails the job), then restart the app. Add required reviewers to the GitHub environment `ci` to gate deploys.
- **Secrets:** `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET` (service principal). Grant it
  CAN_USE on the warehouse and USE CATALOG + CREATE SCHEMA on the catalog. Not yet exercised against a real repository.

## Measured results (sample data, last run)

| Metric | Value |
|---|---|
| Source records / golden records | 114 / 50 (56.1% duplicate reduction) |
| Auto-merge precision | 100% (99 of 99 pairs correct) |
| Recall (auto-merge + review) | 100% (100 of 100 true pairs found) |
| Pair reduction from blocking | 45x (6,441 possible pairs to 143) |
| Uncertain pairs for a human | 3 (1 true duplicate, 2 different people) |
| AI explanations from the LLM | 103 of 103 |

Evaluation uses planted ground truth (`bronze.ground_truth`), which the matching never reads.
These numbers come from a small, reproducible sample designed to include hard cases; they are not a claim about
real data quality.

## Limitations and next steps

- **Scale is designed for, not yet benchmarked.** Blocking and banding are built to keep cost off most pairs, and
  the LLM only sees non-trivial pairs. Matching currently runs in Python on the driver. For millions of records,
  move scoring to a pandas UDF or Splink and run a measured synthetic benchmark (100K to 1M records).
- Single-level approval. Two-level approval for low-confidence matches is not implemented.
- Customers only; products would need different match features (SKU, brand, size).
- The app's approve / reject flow depends on the signed-in user having access to the tables and warehouse.
- Re-running the job resets all decisions and the audit trail (it is a demo reset). Do not point it at real data as is.
