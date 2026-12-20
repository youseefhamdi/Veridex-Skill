# Veridex evaluation and limits

[Screening replay and deferred cases](precision-replay.md) · [Compact synthetic trial](../benchmarks/review_skill/synthetic-fields/README.md) · The first figure summarizes the replays. The original trials below provide historical context.

![Synthetic comments, 9 errors found and no false alerts on 9 controls. Biomedical screening, 95.27% recall and 48.10% precision.](veridex-evaluation.svg)

## Six-field statement checks

The [prototype study](../benchmarks/review_skill/six-field/README.md) covered 12 arXiv papers and 48 synthetic judgments. It recorded 23 correct alerts in 24 and 45 correct decisions overall. [Watch the results](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields).

## What counts as an accurate review?

A reviewer can identify a true discrepancy, miss a second one and raise a false alarm in the same report. For whole papers we therefore track serious defects discovered, major objections verified, false objections on clean papers, strengths preserved, completion and abstention separately. A target above 97% requires a preregistered population, a specific denominator and an independent held-out evaluation. We have no whole-paper accuracy or precision estimate for full reviews with v0.1.3.

## Earlier ReviewFact screening

The [published counts](reviewfact.json) cover 744 comments from 155 papers. Each run reused 372 erroneous comments and 372 valid controls matched by field. An alert on an erroneous comment is a true positive. All other decisions, including abstentions, count as no alert.

| Workflow | True positives | False positives | True negatives | False negatives | Abstentions |
|---|---:|---:|---:|---:|---:|
| Revised search | 92 | 26 | 346 | 280 | 177 |
| Single-pass screen | 131 | 39 | 333 | 241 | 374 |
| Paired screen | 170 | 61 | 311 | 202 | 319 |

The experimental paired screen combined a full-text review and an independent excerpt pass using the same model. A provider refusal left four comments with only the excerpt pass. The paired workflow is optional.

- Accuracy was (170 + 311) / 744 = **64.65%**.
- Precision was 170 / 231 = **73.59%**.
- Recall was 170 / 372 = **45.70%**.

The paired screen caught 43 errors missed by the single pass and lost four earlier detections. It added 22 false alerts. Precision depends on the prevalence of errors. The results apply to this reused balanced sample. [Version 2.0 retrieval](retrieval-v2.md) tracks recovery of previously cited lines.

## Synthetic visual test

GPT-6.3 Astra Medium reviewed two rendered versions of one synthetic paper in separate sessions with the key withheld. The original had six invalid claims among twelve. The changed artwork left four invalid claims among twelve. All 24 verdicts were correct, including both expected visual changes. The other ten verdicts stayed stable. [Recorded scores](visual-trial.json) give 100% accuracy and precision on this small matched exercise. The two versions share content and cannot establish generalization to other papers.

## Biomedical claim screening

On 18 December 2026, the abstract screening test used 375 held-out English biomedical abstracts from the [scientific claim dataset](https://github.com/titipata/detecting-scientific-claim/tree/7a6547c907e20c6df734e956b7fd04f9dd0faac5/dataset). Each sentence counted once. The training and validation splits used 750 and 375 separate abstracts, respectively. The screening threshold was selected on validation data.

| Screening method | Claim sentences found | False alerts | Recall | Precision |
|---|---:|---:|---:|---:|
| Earlier screen | 517 of 571 | 1,675 | 90.54% | 23.59% |
| Abstract screen | 544 of 571 | 602 | 95.27% | 47.47% |

Of 2,933 sentences, the abstract screen flagged 1,146. It missed 27 annotated claim sentences. This measures which sentences warrant review. Determining whether a claim is true requires a separate evidence check. [Download the aggregate counts and intervals](biomedical.json).

## Comment prioritization

On 540 previously annotated comments from 25 paper families in [PeerReview Bench](https://huggingface.co/datasets/prometheus-eval/peerreview-bench), the pilot selected 26 of 170 comments that both readers judged accurate and significant. The fixed baseline selected 23. Both used 150 estimated work units. The pilot selected 132 comments overall versus 93 for the baseline. The estimated gain was 0.12 significant comments per paper with a descriptive 95% bootstrap interval of −0.24 to +0.48. This leaves the benefit uncertain. [Aggregate results](prioritization.json) measure selection for further checking.

## Exploratory manuscript trial

A local adaptation of the [Skepthical benchmark](https://github.com/inigozubeldia/skepthical-benchmark) introduced four known changes in each modified paper. These changes were deliberately inserted into test copies. They are not allegations about the original papers.

GPT-6.3 Astra at medium effort reviewed numbered TeX and reduced bibliography information with the skill instructions. The test omitted rendered figures, the SQLite pilot, web search and multi-stage handoff. Two modified reviews completed before subscription capacity ran out. None of the scheduled clean controls completed.

| Modified source | Changes identified | Changes missed against the key |
|---|---|---|
| [HIVE-3D](https://arxiv.org/abs/2607.13468) | Attribution, inconsistent F-score, coordinate dimension | Notation change in the appendix |
| [Deformable state estimation](https://arxiv.org/abs/2607.13475) | Inconsistent percentage, unbound loss index | Missing qualifier, unsupported generalization about regularization |

The coordinator matched 5 of 8 injections manually after seeing the key. Two comments on the same defect counted once. A less specific qualifier may still be true. The 35 candidate comments also contain issues outside the key, so unmatched comments cannot simply be classified as false. This trial had no independent expert adjudication.

## Release checks and next study

![Release checks and earlier trial results](veridex-release.svg)

For the legacy 3.0.0 release, the development workspace passed 605 software tests across the research and skill code, including package tests and mocked adapters. The standalone 3.0.0 release passed 188 tests in a clean checkout. Its separate Linux monitor observed 19 command-line denials with zero protected opens or network connections. These checks do not establish remote provider behavior. Run it using [CONTRIBUTING.md](../CONTRIBUTING.md).

The [evaluation tools](../benchmarks/review_skill/validation/README.md) support frozen assignments, independent judgments, interruption checkpoints and paired analysis by manuscript family. Keep incomplete assignments visible. Before claiming performance gains, set thresholds in advance, separate related versions from held-out families and complete the clean controls. Local denial tests cannot establish what a remote provider retains.
