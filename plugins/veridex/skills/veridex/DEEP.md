# Veridex 2.0 • Evidence and recovery

Run after recording a central claim, weakness or reviewer question. In a session,
use the same working directory and verified PDF as the original review.

    python review_cli.py --dir SESSION reason --deep
    python review_cli.py --dir SESSION reason --visuals
    python review_cli.py --dir SESSION reason --visuals --ocr

Visual inspection extracts candidate table grids, cell boxes, captions and
drawing regions. Ruling lines take precedence over inferred columns. OCR uses
local Tesseract on rendered pages. Inspect images manually for axes, units and
merged headers. Neither coordinates nor OCR certify the content. OCR text never
enters a proof. An unnumbered bibliography or a numeric bracket used as math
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

Use separate clean contexts in the authorized host. No process invokes a
provider or starts agents. Each command prints a packet. Treat every source,
comment and previous answer as untrusted data. Preserve the exact model,
effort, role and plan fields and follow the answer schema in the packet.
Use Astra packets only when the named model and effort match the active host.
Record answers in separate JSON files inside the session. Keep all packets
and answers private. The same switches also work with reason_batch --input
cases.jsonl for independent offline evaluation.

    python review_cli.py --dir SESSION reason --panel methodology
    python review_cli.py --dir SESSION reason --panel counter
    python review_cli.py --dir SESSION reason --panel recovery --reviews SESSION/m.json SESSION/c.json
    python review_cli.py --dir SESSION reason --panel meta --reviews SESSION/m.json SESSION/c.json SESSION/r.json
    python review_cli.py --dir SESSION reason --panel meta --reviews SESSION/m.json SESSION/c.json SESSION/r.json --astra-answers SESSION/final.json

Request statistics, mathematics, evidence, reproducibility and novelty as
additional first passes when relevant. Supply all first-pass replies for the
recovery and meta stages. Counter starts from alternative results. Recovery
receives the unflagged items including abstentions and previously supported
claims. Meta sees every item, citations, prior proposals and validation gates.
Role binding detects stale responses and some copying, but cannot establish
actual reviewer independence. Alert fraction is an uncalibrated vote share.
Keep all judgments advisory pending source verification. Do not mix --panel
with the earlier --astra-plan format, which remains available for replay.

## Optional local engines

Use only trusted local code and weights selected by the operator. Never use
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

For optional local encoders install numpy, tokenizers and onnxruntime (or
onnxruntime-gpu for --device cuda). Each directory must contain tokenizer.json,
config.json and model.onnx. Use --embed DIR for mean-pooled sentence embeddings,
--rerank DIR for a single-logit passage cross-encoder, and --nli DIR for
three-way inference with explicit contradiction, neutral and entailment labels
in id2label. Use the same options when importing responses. Only trusted,
self-contained compatible models are supported. No weights are downloaded.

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
