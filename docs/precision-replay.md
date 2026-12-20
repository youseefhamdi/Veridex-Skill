# Veridex 0.1.3 · historical screening replay

We compared the candidate with the 3.0 code at `0f7eb00`. These are repeated measurements on known examples. No fresh model calls or expert ballots were collected. Whole-paper precision remains unknown.

| Task | Version | True alerts | False alerts | Precision | Recall |
|---|---|---:|---:|---:|---:|
| Biomedical sentences | 3.0 | 544 | 602 | 47.47% | 95.27% |
| Biomedical sentences | Candidate | 544 | 587 | 48.10% | 95.27% |
| Paired ReviewFact comments | 3.0 | 170 | 61 | 73.59% | 45.70% |
| Paired ReviewFact comments | Historical line overlap | 110 | 32 | 77.46% | 29.57% |

## Biomedical screening

The scanner ranks sentences for inspection. We compared six combinations of position weight and question or procedure penalty on 375 validation abstracts. The selected setting reduces the contribution of the first six position features by one quarter and subtracts one logit for questions or likely procedure-only statements. Its validation precision was 48.23% at 95.38% recall. Removing all six position features cut validation precision to 26.70% under the same recall constraint.

On the reused test split, the primary queue selected 1,131 of 2,933 sentences. The secondary queue added 1,179 distinct sentences, including 17 more labeled claim sentences. Together they covered 561 of 571 annotations at 24.29% precision. Many other sentences provide context. Count this as review workload. A flagged sentence does not imply that a factual error exists.

[Aggregate replay](abstract-replay.json) · [Earlier counts](biomedical.json) · [Pinned dataset](https://github.com/titipata/detecting-scientific-claim/tree/7a6547c907e20c6df734e956b7fd04f9dd0faac5/dataset)

To reproduce, use the pinned test_labels.json unchanged.

```sh
python3 benchmarks/review_skill/validation/abstract_screen.py /path/to/test_labels.json
```

## Paired comment screening

These historical results predate atomic premise and correction checks. The [new synthetic trials](../benchmarks/review_skill/synthetic-fields/README.md) cover short comments only. Fresh paired responses on real manuscripts are required to measure the current candidate. Engineering and CS outside NLP have no dedicated estimate.

The replay reused the same 744 reviewer comments, 372 labeled errors and 372 controls across 155 papers. Both the editable code and installed compact build processed the saved GPT-6.3 Astra Medium responses. The historical line-overlap screen required agreement on the target and overlapping source lines before suggesting a contradiction. A shared line can still support different readings. The reviewer must verify the correction.

The stricter screen deferred **60 previous true alerts and 29 previous false alerts**. The 96 items in `pending_adjudication` include all 89, plus seven earlier conflicts. Among all 96, 62 carry an error label and 34 are controls. Each pending item counted as no alert in this table. No adjudication result has been assumed. Keep this route experimental. It misses too many errors to use as a final decision rule.

| Field | Errors detected | False alerts on controls | Precision | Recall | Pending (errors / controls) |
|---|---:|---:|---:|---:|---:|
| NLP · 3.0 | 131/308 | 30/308 | 81.37% | 42.53% | — |
| NLP · historical line overlap | 92/308 | 17/308 | 84.40% | 29.87% | 40 / 17 |
| Natural sciences · 3.0 | 39/64 | 31/64 | 55.71% | 60.94% | — |
| Natural sciences · historical line overlap | 18/64 | 15/64 | 54.55% | 28.13% | 22 / 17 |

Natural-sciences precision and recall both declined. The pooled precision improvement conceals this regression.

The replay uses archived texts and responses that are excluded from the distribution. With authorized local copies and the historical line-overlap implementation, run the paired import in [CLOUD.md](../veridex/CLOUD.md) and compare each suggestion with its reference label. The frozen input SHA-256 values are `3bd86e63689a8c2b1f048a399edd49afc14ed03c899c8167f2446dd7e4633562` for docs.jsonl and `7f45233299a48f4749f8b46006972b0be64041fead0cc0097949d61b9de36a55` for replies.json.

## Before making a whole-review claim

Freeze previously unseen manuscript families, include original controls, compare the same host and effort with and without Veridex, and independently grade deduplicated objections using the [blinded protocol](../benchmarks/review_skill/validation/README.md). Keep unresolved objections and failed assignments visible. A lower alert count alone does not establish better scientific judgment.
