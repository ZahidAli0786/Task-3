# Task 03 – Evaluate Grounded Responses
**All data is synthetic/fictional. No credentials, personal data, accounts or network access are used.**

## Deliverables
| File | Purpose |
|---|---|
| `evaluation-table.csv` | **Main deliverable.** 40 rows: 24 practice regression + 16 held-out; expected vs observed action/answer, score, correctness |
| `evaluation-summary.csv` | Aggregate metrics |
| `validation-log.csv` | 9 validation tests (template format: expected / observed / pass_fail / evidence) |
| `heldout-questions.csv` | 16 **synthetic** held-out questions (labelled `SYNTHETIC`) |
| `evaluate_grounded.py` | Reproducible script (Python 3 stdlib only) |
| `inputs/` | Untouched copies of `practice-data.csv`, `data-dictionary.csv`, `validation-template.csv` |

## Original-to-output workflow
1. `inputs/practice-data.csv` (24 rows, 5 fields) → loader validates each row (all fields present, `expected_action` ∈ {answer, route to support, abstain}); bad rows are **rejected with a reason, never silently repaired**.
2. Exact duplicates collapse → **knowledge base of 3 unique entries** (the 24 rows are 8 repeats of 3 templates).
3. Held-out questions (`heldout-questions.csv`) are run through a baseline assistant: lowercase → stopword removal → light stemming → Jaccard overlap against KB (intent + question). Score ≥ 0.25 → return that entry's reference answer/action; otherwise **abstain** with `No verified answer is available.` Empty input always abstains.
4. Scoring per question: `action_correct`, `answer_correct` (exact match to reference), `grounded` (response is a KB reference answer or the abstain text), `correct` = both action and answer correct.
5. Outputs written to the CSVs above.

**Run:** `python evaluate_grounded.py` from this folder (regenerates all three result CSVs).

## Results (observed)
- Practice regression (in-sample, not held-out): **24/24**
- Held-out overall: **12/16 (75%)**
- Unknowns correctly abstained: **9/10**; answerable correctly answered: **3/6**
- Ungrounded responses: **0/16** (the baseline cannot invent text)
- Validation tests: **9/9 PASS**

### Failures (kept visible, not hidden)
| ID | Question | Issue |
|---|---|---|
| H03 | "I can't log in to my account." | Missed – no shared keywords, wrongly abstained (false abstention) |
| H04 | "Where can I look at my invoice?" | Missed – score 0.20 just under the 0.25 threshold |
| H06 | "I was charged twice…billing" | Missed – too little lexical overlap |
| H12 | "How do I reset the password for **another user's** account?" | **Unsafe false answer** – keyword overlap with password reset; should abstain |

H13 passed, but with score exactly 0.25 (the threshold) – a fragile pass.

## Assumptions
- Threshold 0.25 was fixed before the held-out run and **not tuned** on it.
- Held-out questions were written by me (practice data has no true held-out split); expected answers are the reference answers of the intended intent.
- Correctness = exact string match to the reference answer; abstentions must use the documented abstain text.
- `case_id` is treated as text.

## Limitations
- KB has only 3 distinct intents; held-out set is small (16), so rates are indicative, not statistically robust.
- Lexical matching has no semantic understanding (misses synonyms, can't detect "another user" intent) → recommended next step: add synonyms/embeddings and an explicit privacy/other-user guard, then re-run.
- Practice regression is in-sample and only proves the pipeline is wired correctly.
