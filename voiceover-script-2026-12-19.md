# Voiceover script: MDM golden record demo (3 min 17 s)

How to record: read each block when its scene starts, at a calm pace (about 2.5 words a second).
Each line is sized to finish before the next scene begins. Pause between blocks.

| # | Starts | Scene | Seconds |
|---|--------|-------|---------|
| 1 | 0:00 | One customer | 10 |
| 2 | 0:10 | Same person | 12.5 |
| 3 | 0:22 | The pipeline | 12.5 |
| 4 | 0:35 | Four sources | 10 |
| 5 | 0:45 | Standardise | 12.5 |
| 6 | 0:57 | Blocking | 10 |
| 7 | 1:07 | Scoring | 15 |
| 8 | 1:22 | AI explains | 17.5 |
| 9 | 1:40 | Approval queue | 12.5 |
| 10 | 1:52 | Approve | 12.5 |
| 11 | 2:05 | Reject | 10 |
| 12 | 2:15 | Golden record | 15 |
| 13 | 2:30 | Audit trail | 12.5 |
| 14 | 2:42 | Results | 15 |
| 15 | 2:57 | CI/CD | 12.5 |
| 16 | 3:10 | End card | 7.5 |

## 1. One customer (0:00)
Meet Joseph Lewis. Three systems hold three different records of him. Which one is true? This demo shows how Databricks and AI answer that.

## 2. Same person (0:10)
Same person, three spellings, three phone formats. Only the email matches exactly. Without matching, every report counts him three times.

## 3. The pipeline (0:22)
One Databricks Job runs everything. Bronze keeps raw data, silver cleans and scores it, gold holds golden records, and every change is audited.

## 4. Four sources (0:35)
Step one: ingest. Four systems use four different column names. All 67 records land in bronze, untouched.

## 5. Standardise (0:45)
Step two: standardise. Case, name order and phone formats are cleaned, so Michael Brown matches himself across systems. Nicknames map too, like Liz to Elizabeth.

## 6. Blocking (0:57)
Step three: blocking. Comparing everyone with everyone means 2,211 pairs. Blocking keys cut that to 84, twenty-six times fewer.

## 7. Scoring (1:07)
Step four: scoring. Name, email, phone and address each get a weight. Rules lift exact matches and cap name conflicts. High scores merge automatically, middle scores go to review, low scores are ignored.

## 8. AI explains (1:22)
Step five: explain. A model on Databricks writes a reason for every pair. It merges Liz Taylor, rejects the Hernandez pair because their first names differ, and sends James Wilson to a human.

## 9. Approval queue (1:40)
Step six: human in the loop. Three uncertain pairs wait for a data steward, each with its score and the model's view.

## 10. Approve (1:52)
Step seven: approve. The steward approves James Wilson. The golden records rebuild from 32 to 31, and the decision is logged.

## 11. Reject (2:05)
Step eight: reject. Carlos and Maria share an address but are different people, so they stay separate, recorded as a cannot-link.

## 12. Golden record (2:15)
Step nine: the golden record. Joseph Lewis merges three sources, and every value carries its survivorship rule, like majority vote for email and most recent for phone.

## 13. Audit trail (2:30)
Step ten: audit. Merges, approvals, rejections and rebuilds are all written to an append-only trail. These rows are illustrative.

## 14. Results (2:42)
On this demo set, 67 records became 32 golden records. Auto-merge precision is 100 percent with no wrong merges, and one true duplicate waits for a steward by design.

## 15. CI/CD (2:57)
A Databricks Asset Bundle validates, deploys and runs the pipeline and the app. Pull requests run a test gate first.

## 16. End card (3:10)
AI-powered master data deduplication and golden record management, by Diggibyte.
