# Veridex evaluation and limits

![Release checks and earlier trial results](veridex-evaluation.svg)

## What counts as an accurate review?

A reviewer can identify a true discrepancy, miss a second one and raise a false alarm in the same report. For whole papers we therefore track serious defects discovered, major objections verified, false objections on clean papers, strengths preserved, completion and abstention separately. A target above 97% requires a preregistered population, a specific denominator and an independent held-out evaluation. We have no whole-paper accuracy or precision estimate for 3.0.

## Earlier ReviewFact screening

The [published counts](reviewfact.json) cover 744 labeled comments from 155 papers, with equal numbers of erroneous and valid comments matched by field. The updated Astra workflow treated a contradicted suggestion as an alert. Every other result, including 177 abstentions, counted as no alert.

| Ground truth | Alert | No alert |
|---|---:|---:|
| Erroneous comment | 92 | 280 |
| Valid comment | 26 | 346 |

- Precision was 92 / 118, or **78.0%**.
- Recall was 92 / 372, or **24.7%**.
- Accuracy was (92 + 346) / 744, or **58.9%**.

These are comment-level results from an earlier workflow. The balanced sample changes the expected precision relative to deployments with different error prevalence. [Retrieval](retrieval-v2.md) measures a separate task.

## Exploratory manuscript trial

A local adaptation of the [Skepthical benchmark](https://github.com/inigozubeldia/skepthical-benchmark) introduced four known changes in each modified paper. These changes were deliberately inserted into test copies. They are not allegations about the original papers.

GPT-6.3 Astra at medium effort reviewed numbered TeX and reduced bibliography information with the skill instructions. The test omitted rendered figures, the SQLite pilot, web search and multi-stage handoff. Two modified reviews completed before subscription capacity ran out. None of the scheduled clean controls completed.

| Modified source | Changes identified | Changes missed against the key |
|---|---|---|
| [HIVE-3D](https://arxiv.org/abs/2607.13468) | Attribution, inconsistent F-score, coordinate dimension | Notation change in the appendix |
| [Deformable state estimation](https://arxiv.org/abs/2607.13475) | Inconsistent percentage, unbound loss index | Missing qualifier, unsupported generalization about regularization |

The coordinator matched 5 of 8 injections manually after seeing the key. Two comments on the same defect counted once. A less specific qualifier may still be true. The 35 candidate comments also contain issues outside the key, so unmatched comments cannot simply be classified as false. This trial had no independent expert adjudication.

## Release checks and next study

The development workspace passed 605 software tests across the research and skill code, including package tests and mocked adapters. The standalone 3.0.0 release passed 188 tests in a clean checkout. Its separate Linux monitor observed 19 command-line denials with zero protected opens or network connections. These checks do not establish remote provider behavior. Run it using [CONTRIBUTING.md](../CONTRIBUTING.md).

The [evaluation tools](../benchmarks/review_skill/validation/README.md) support frozen assignments, independent judgments, interruption checkpoints and paired analysis by manuscript family. Keep incomplete assignments visible. Before claiming performance gains, set thresholds in advance, separate related versions from held-out families and complete the clean controls. Local denial tests cannot establish what a remote provider retains.
