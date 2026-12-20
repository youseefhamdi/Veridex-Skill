# Synthetic comment screening

Run `python3 benchmarks/review_skill/synthetic-fields/replay.py` from the repository root. The script uses the saved replies locally. It makes no model calls. It validates the input and label hashes and sends the saved replies through the current paired CLI. Changed batch bindings should fail. Preserve the original replies.

## Design

Each trial contained 24 synthetic reviewer comments with short source passages. Each field contributed three deliberately wrong statements, three accurate controls and two pure requests. The developer generated the key and froze the cases before sending shuffled, label-free inputs to two separate GPT-6.3 Astra Medium sessions. Both readers used the same model. The cases were deliberately balanced among factual comments. Count pending errors as missed. Keep requests outside the factual denominator.

| Trial | Detected errors | False alerts | Unscored requests | Pending |
|---|---:|---:|---:|---:|
| Initial exploratory build | 7/9 | 0/9 | 6/6 | 2 |
| Second exploratory build | 8/9 | 0/9 | 6/6 | 1 |
| Compact package | 9/9 | 0/9 | 6/6 | 0 |

Only the compact trial is bundled here. It used a distinct third set, with the same design. Both the rebuilt compact archive and the editable CLI reproduced the counts on those replies. The live compact package SHA-256 was `66dd3cc75a8da2bfe1831c61277c4da40a1c8dd77f1a6c1140b51317ec609c0d`.

| Compact trial | True alerts | False alerts | Misses | Correct non-alerts | Excluded requests |
|---|---:|---:|---:|---:|---:|
| Engineering | 3 | 0 | 0 | 3 | 2 |
| Computer science | 3 | 0 | 0 | 3 | 2 |
| Science | 3 | 0 | 0 | 3 | 2 |

The compact trial yielded 9/9 precision, 9/9 recall and 18/18 factual accuracy. Different prompts and cases prevent a causal comparison across trials. These are small diagnostic checks. Nine alerts cannot establish 95% precision in deployment. The trials did not grade whole manuscripts, figures, novelty judgments or editorial recommendations. Real-world measurement requires unseen manuscript families, representative error prevalence, control papers and independent expert grading.
