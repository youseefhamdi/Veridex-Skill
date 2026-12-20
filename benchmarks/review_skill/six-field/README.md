# Six-field study of synthetic statements

[Watch the 24-second film](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields) · [Scores](results.json) · [Source manifest](papers.lock.json) · [Field checks](primary.json)

This is a reporting snapshot of an experimental local checker developed separately from the distributed skill. The snapshot includes aggregate results and source identifiers. It does not include the research runner or inference model. The authors of the probes supplied the labels. The papers provided evidence for invented statements, and the planted errors belong to the test.

## Transcript

| Time | On screen |
|---|---|
| 0–6 s | Two arXiv papers in each of six disciplines. Each paper contributes four synthetic statements. |
| 6–12 s | Precision 23/24, accuracy 45/48 and recall 23/24. There was one false alert, one missed error and one abstention. |
| 12–18 s | Engineering, AI and Mathematics each had seven correct judgments. Security, Computer Science and Physics each had eight. |
| 18–24 s | All 24 direct statements and negations were correct. The checker got 21 of 24 reworded statements right. Whole-paper accuracy remains unknown. |

## How the study worked

A first set of 12 papers informed development. The separate replication used 12 different papers. The team froze the checker before writing the new probes and hashed inputs and answer keys before prediction. The earlier checker retrieved two passages. The newer one also matched measurements to named dimensions and could search four more passages when evidence was insufficient. One additional error about a website sample's language count was caught.

Each paper contributed an original statement, its automatic negation, a paraphrase and an altered paraphrase. A correct result required support for a control or an alert for an error. Abstentions counted against strict accuracy. Both statements were correct in 21 of 24 pairs. The artificial 50% error prevalence affects precision.

| Field | Correct | Correct alerts / alerts | Caught / planted | arXiv papers |
|---|---:|---:|---:|---|
| Engineering | 7/8 | 4/4 | 4/4 | [2301.05168](https://arxiv.org/abs/2301.05168v1) · [2302.13674](https://arxiv.org/abs/2302.13674v3) |
| AI | 7/8 | 4/5 | 4/4 | [1409.1556](https://arxiv.org/abs/1409.1556v6) · [2010.11929](https://arxiv.org/abs/2010.11929v2) |
| Security | 8/8 | 4/4 | 4/4 | [1808.05096](https://arxiv.org/abs/1808.05096v4) · [1212.1984](https://arxiv.org/abs/1212.1984v3) |
| Computer Science | 8/8 | 4/4 | 4/4 | [2205.14135](https://arxiv.org/abs/2205.14135v2) · [2104.01305](https://arxiv.org/abs/2104.01305v2) |
| Physics | 8/8 | 4/4 | 4/4 | [2405.18485](https://arxiv.org/abs/2405.18485v2) · [1906.11238](https://arxiv.org/abs/1906.11238) |
| Mathematics | 7/8 | 3/3 | 3/4 | [2111.09924](https://arxiv.org/abs/2111.09924v2) · [0906.0510](https://arxiv.org/abs/0906.0510v10) |

## What went wrong

The AI false alert concerned a thousands separator. Engineering had an unresolved choice between scanning and elevation angles. In Mathematics, the checker confused a surface's mean curvature with its boundary's mean curvature. Changes to grouped numbers and named angles corrected two cases in a [development replay](post-study.json) on the same inputs. The mathematics error remains.

## Why the result is provisional

The 48 cases share 12 papers. The [primary analysis](primary.json) selected one case per paper and used one-sided exact lower bounds with 0.05 divided across 12 field and metric combinations. All six fields were inconclusive. Even a perfect record needs at least 107 independent observations per endpoint per field under this rule. Precision needs that many alerts. Paper identifiers and document hashes alone cannot rule out related work or pretraining exposure.

The key still needs independent adjudication. For instance, a sufficient number of moments in a theorem need not be the minimum possible. Performance on real objections, clean manuscripts and confidential reviews remains unmeasured.
