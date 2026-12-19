# Veridex 2.0 retrieval replay

We used the original 744 comments from 155 ReviewFact papers and the line
numbers cited by the earlier Astra pass. Of those comments, 741 had at least
one cited line. The four public input files matched the archived checksums.
Historical citations are a proxy for what the previous reviewer consulted.
They can be incomplete or wrong. They are never used as a training target.

| Search | Comments with any cited line | All cited lines | Cited lines retrieved | Total lines returned |
|---|---:|---:|---:|---:|
| Previous, up to 10 | 591/741 | 352/741 | 1108/1809 | 6875 |
| Previous, up to 25 | 648/741 | 445/741 | 1333/1809 | 15858 |
| First 10 and recovery, up to 25 | 645/741 | 466/741 | 1365/1809 | 17465 |

The latest path recovered every historical citation for 21 additional
comments in aggregate. It missed all citations for three more comments and
returned 1,607 more passages across the sample at the same maximum budget.
The fraction of returned passages matching a historical citation went from
8.41% to 7.82%. Use the first ten for triage and request recovery when the
evidence is incomplete. The policy was adjusted after examining this sample.
An unseen set is required for a prospective comparison.

This replay uses the entire comment as the query, without optional models.
The first ten are preserved. The next ten extend the existing search, with
up to five additional candidates from the paper graph and expanded queries.
Run the comparison on the original ordered batch and archived predictions.

    python examples/replay_retrieval.py batch.jsonl after.json

The script compares candidates with line numbers only. It does not run a
new host review or estimate accuracy, precision, recall or F1 for factual
error detection. The earlier [review measurements](reviewfact.json) remain
separate. The [ReviewFact dataset](https://huggingface.co/datasets/songdj/ReviewFact/tree/ec4cc132f4b46e058a0c90a1f6f2e55c6a266f0c)
is subject to its original evaluation terms. No source comments or manuscripts
are distributed here.
