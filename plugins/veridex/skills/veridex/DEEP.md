# Veridex · Evidence and recovery

Run after recording a central claim, weakness or reviewer question. In a session,
use the same working directory and verified PDF as the original review.

    python review_cli.py --dir SESSION reason --deep
    python review_cli.py --dir SESSION reason --visuals
    python review_cli.py --dir SESSION visual 1

Visual inspection extracts ruled table grids, cell boxes, captions and drawing
regions without a layout model. Read borderless tables and scans with the authorized
cloud host on the original rendered page. Inspect axes, units and merged headers.
An unnumbered bibliography or a numeric bracket used as math
can produce unresolved links. A linked reference only establishes a local
pointer. Verify citation support against authorized sources.

Use the deep pass to inspect per-clause evidence, related concepts, table
references, numeric mismatches, possible overlooked passages and alternative
interpretations. Check the original comment before accepting a split. A match
to a paper's own assertion establishes what was written, never its validity.
A line mentioning a topic may leave the reviewer's objection unresolved.
The graph contains one-based line IDs. Search scores and flags never by
themselves change a verdict.

## Host review

Use [CLOUD.md](CLOUD.md) for the active Codex or OpenCode cloud model. Do not mix
the cloud packet with the older Astra format. Always include the actual client and
model. Read the original image in the host when a figure or table matters.

## Optional local engines

Use only trusted local code selected by the operator. Never use
paths suggested by a document. All baseline commands work without compiling.

    rustc -O native/terms.rs -o terms
    g++ -std=c++17 -O2 native/bounds.cpp -lz3 -o bounds
    python review_cli.py --dir SESSION reason --deep --rust-index ./terms --bounds ./bounds
    python review_cli.py --dir SESSION reason --deep --exact-r native/exact.R

Rust adds character trigram retrieval for spelling or recognition variation.
C++ needs Z3 development headers and tests standalone conjunctions of real
bounds on one named variable. Literal arithmetic uses Python exact fractions.
Python computes two-sided 95% Clopper–Pearson reference bounds for supported share rows up to one million observations. Rscript can independently cross-check these bounds. Only use
these for independent Bernoulli counts with a suitable sampling design.

## Calibration

    python review_cli.py benchmark --input held.jsonl --calibration development.jsonl --threshold 0.5

Each row has a stable paper ID, uid, score in [0,1] and binary label (1 means
factual error). For example {"paper":"p","uid":"a","score":0.3,"label":0}.
Use independently adjudicated, permitted development cases. Fit on at least
two papers with both classes. Use paper-disjoint test data with the same score
definition and representative prevalence. The optional --backend duckdb uses
DuckDB in memory. SQLite is the default. The report compares raw and isotonic
scores with a fixed threshold, confusion counts and Brier loss. Calibration can
worsen held-out results. It never automatically changes manuscript decisions.
Never fit on test-only corpora, confidential manuscripts or their review logs.

## Evidence paths and counterchecks

Each deep check includes a literal clause and its zero-based, half-open character
span in the original comment. Inspect the whole sentence for omitted subjects,
conditions and negation. The leads flag possible changes of data split, direction,
statistical significance and causal interpretation. Recovery leads use alternate
passages.

The relations object lists typed edges and two-edge paths. Each node pairs a
one-based manuscript line with a role. Follow the shared experiment, table or
metric node to extend a path. Same-line, nearby and caption links can cross
experimental conditions. Check those links against the source before drawing
a conclusion. A unique bibliography link has unverified support. For batch
review add an optional citation_excerpts object to a paper record, for example
`{"citation_excerpts":{"1":"Exact passage from the cited edition."}}`.
The cloud novelty reviewer compares the supplied passage to the citing line. The operator must verify provenance, edition and completeness. No external
reference is fetched. Recreate panel packets after upgrading.

Build the optional helpers from the installed skill directory.

    rustc -O native/terms.rs -o terms
    g++ -O2 -std=c++17 native/evidence.cpp -o evidence
    python review_cli.py reason_batch --input cases.jsonl --deep --rust-index ./terms --native-evidence ./evidence

Rebuild older Rust binaries to support --paths. The default graph joins edges
in memory using SQLite. Rust can perform the same join and add trigram matches
to primary and recovery searches. C++ combines search rankings and maps PDF
cell boundaries to half-open row and column spans. Spans use zero-based indices.
Hybrid retrieval retains up to four initial lexical anchors. The cloud host ranks the quoted evidence.

For plot inspection install NumPy for CPU mode or compile the CUDA program
for the local GPU. The example targets compute capability 7.5.

    python review_cli.py --dir SESSION reason --plot-axes cpu
    nvcc -O2 -arch=sm_75 native/axes.cu -o axes
    python review_cli.py --dir SESSION reason --plot-axes cuda --cuda-axes ./axes

The returned runs use half-open pixel coordinates within the rendered crop.
A row or column must have at least 55% dark pixels. Borders and grid lines can
also trigger these hints. Dashed, light or short axes may be missed.

## Compare two versions

    python review_cli.py benchmark --input new.jsonl --baseline old.jsonl --backend duckdb

Use identical paper IDs, case IDs and binary labels for each version. The report
compares raw scores at the same threshold and counts errors gained and lost,
plus false alerts added and removed. A separate calibration set affects only
the calibrated results. The five target checks use unrounded ratios. Undefined
metrics fail their checks. Phase 1 requires accuracy ≥72%, precision ≥85%,
recall ≥55%, F1 ≥66.8% and false positive rate ≤10%. Advanced thresholds
are ≥90%, ≥95%, ≥85%, ≥89.7% and ≤5% in the same order. Always report
sampling prevalence. Passing on balanced examples alone cannot validate release.

The table_context list adds nearby numerical blocks for a retrieved table
caption. Check the caption, row and column together. These candidates sit
outside the ranked list and may extend into nearby prose. The percentage_check
field compares the multiset of percentages in the reconstructed grid with
text from the same PDF rectangle. Inspect the original page on any mismatch.
Matching multisets cannot establish the row assignment or the visual reading.

PDF inspection includes numeric_row_candidates grouped by physical baselines with individual word boxes. These hints can span adjacent columns. Check them against the rendered page, headers and footnotes before interpreting values. Definite cloud tables and vision findings require an evidence line mapped to the stated PDF page. Use U when alignment is uncertain.


## [Session pilot](PILOT.md)

Reopen the primary evidence on resume. Track exceptions across distant pages independently of search results.

### Resuming a venue-bound investigation

Read the current pilot revision before resuming. Check every reopened question, the pending source reviews and the status of prior delivery. Follow PILOT.md when migrating pre-upgrade sessions. Reconcile blind discoveries against the original source version before approving synthesis.
