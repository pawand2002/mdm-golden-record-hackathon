# Voiceover script v2: MDM golden record demo (3 min 45 s)

This version adds the business requirement and the customer data after the opening.
Read each block when its scene starts, at a calm pace (about 2.5 words a second), and pause between blocks.

| # | Starts | Scene | Seconds |
|---|--------|-------|---------|
| 1 | 0:00 | One customer | 10 |
| 2 | 0:10 | Business requirement | 12.5 |
| 3 | 0:22 | Customer data | 15 |
| 4 | 0:37 | Same person | 12.5 |
| 5 | 0:50 | The pipeline | 12.5 |
| 6 | 1:02 | Four sources | 10 |
| 7 | 1:12 | Standardise | 12.5 |
| 8 | 1:25 | Blocking | 10 |
| 9 | 1:35 | Scoring | 15 |
| 10 | 1:50 | AI explains | 17.5 |
| 11 | 2:07 | Approval queue | 12.5 |
| 12 | 2:20 | Approve | 12.5 |
| 13 | 2:32 | Reject | 10 |
| 14 | 2:42 | Golden record | 15 |
| 15 | 2:57 | Audit trail | 12.5 |
| 16 | 3:10 | Results | 15 |
| 17 | 3:25 | CI/CD | 12.5 |
| 18 | 3:37 | End card | 7.5 |

## 1. One customer (0:00)
Meet Joseph Lewis. Three systems hold three different records of him. Which one is true? This demo shows how Databricks and AI answer that.

## 2. Business requirement (0:10)  NEW
The business requirement: one trusted customer record from many systems. Ingest, standardise and match records, explain duplicates with AI, send uncertain ones to a human, and keep full lineage.

## 3. Customer data (0:22)  NEW
Customer data comes from four systems: ERP, CRM, e-commerce and a partner feed, 114 sample records. CRM is trusted most. Hard cases are planted on purpose, like two different John Smiths.

## 4. Same person (0:37)
Same person, three spellings, three phone formats. Only the email matches exactly. Without matching, every report counts him three times.

## 5. The pipeline (0:50)
One Databricks Job runs everything. Bronze keeps raw data, silver cleans and scores it, gold holds golden records, and every change is audited.

## 6. Four sources (1:02)
Step one: ingest. Four systems use four different column names. All 114 records land in bronze, untouched.

## 7. Standardise (1:12)
Step two: standardise. Case, name order and phone formats are cleaned, so Michael Brown matches himself across systems. Nicknames map too, like Liz to Elizabeth.

## 8. Blocking (1:25)
Step three: blocking. Comparing everyone with everyone means 6,441 pairs. Blocking keys cut that to 143, forty-five times fewer.

## 9. Scoring (1:35)
Step four: scoring. Name, email, phone and address each get a weight. Rules lift exact matches and cap name conflicts. High scores merge automatically, middle scores go to review, low scores are ignored.

## 10. AI explains (1:50)
Step five: explain. A model on Databricks writes a reason for every pair. It merges Liz Taylor, rejects the Hernandez pair because their first names differ, and sends James Wilson to a human.

## 11. Approval queue (2:07)
Step six: human in the loop. Three uncertain pairs wait for a data steward, each with its score and the model's view.

## 12. Approve (2:20)
Step seven: approve. The steward approves James Wilson. The golden records rebuild from 50 to 49, and the decision is logged.

## 13. Reject (2:32)
Step eight: reject. Carlos and Maria share an address but are different people, so they stay separate, recorded as a cannot-link.

## 14. Golden record (2:42)
Step nine: the golden record. Joseph Lewis merges three sources, and every value carries its survivorship rule, like majority vote for email and most recent for phone.

## 15. Audit trail (2:57)
Step ten: audit. Merges, approvals, rejections and rebuilds are all written to an append-only trail. These rows are illustrative.

## 16. Results (3:10)
On this demo set, 114 records became 50 golden records. Auto-merge precision is 100 percent with no wrong merges, and one true duplicate waits for a steward by design.

## 17. CI/CD (3:25)
A Databricks Asset Bundle validates, deploys and runs the pipeline and the app. Pull requests run a test gate first.

## 18. End card (3:37)
AI-powered master data deduplication and golden record management, by Diggibyte.
