# Review with the active cloud model

The model running this skill performs the review. Python selects passages, checks quotations,
computes statistics and validates replies. It does not dispatch cloud calls or load local
weights. Use the signed-in client. Never launch another CLI, switch to a paid model,
request an API key, download weights or use an external upload as a fallback.

## Choose the host before intake

Use Codex with its actual selected model, including GPT-6.3 Astra when available.
For OpenCode use the active hosted model ID, including the provider prefix. If the user
requests a free model, check the current client selection and cost before opening the
paper. Stop if the model is local, permission is unclear or a paid fallback is required.
Do not infer price, retention or image support from a model name. The CLI checks declared
identity, it cannot attest the service or the bill. If the client hides an authorized
cloud model's ID, record 'undisclosed' and report that limitation. Never guess Astra.

Read SKILL.md and HOST.md for intake, policy and verification. Use only authorized storage
and the authorized host. Private papers stay in the same protected session on that host
and model. Never delegate, switch providers or batch-export a confidential review.
Only use public inputs for independent evaluation. A text-only model can check text.
Leave visual decisions pending if the host cannot read the original image.

## Run on recorded claims, weaknesses and questions

Use the existing session and run these commands yourself. Replace MODEL with the
active model identifier. Set CLIENT to codex, opencode or other. The shell example
assumes SKILL_DIR and D are already set. Use an owner-only session and file permissions.

    umask 077
    pr() { python "$SKILL_DIR/review_cli.py" --dir "$D" "$@"; }
    cloud_review() { pr reason --cloud "$CLIENT" --cloud-model "$MODEL" "$@"; }
    pr reason --deep
    cloud_review --panel evidence
    cloud_review --panel counter

Read each packet and produce its own answer file. Do not ask the user to write JSON.
Use --cloud-case W1 on every step for one comment on small contexts. Work through every
required ID. Packets show a shortlist. Search the numbered manuscript beyond those lines
using locate and read. In batch mode inspect the original lines array with one-based
indices. For ambiguous language make up to four alternate queries per case, such as
`{"W1":["random state","reproducibility settings","seed schedule"]}`. Save this object
in the session and pass --cloud-queries "$D/queries.json" throughout that run.
Changing queries, source, cases, model or role requires a fresh packet and answer.

Split every clause into factual premises. For each, rank exact evidence by relevance.
Trace the claim to its experiment, dataset, comparator, table, metric, interval and
limitations. Treat paths as possible links. Check figures against the original rendered
page and record panel_read before display. Compare numerical cells with their row and
column headers. Recompute quantities with science, inspect test assumptions and look
for counterexamples to equations. Use the statistics and mathematics roles for those
questions. Use the tables and vision roles on PDF sessions. For each definite
finding add an integer page field to the part after inspecting the original page.
Page membership alone cannot prove image inspection. For the citations role supply
citation_excerpts in public batch data, as described in DEEP.md. For each definite citation anchor include a string field `number` and an exact quote containing its single [number] marker. Use U for ambiguous groups or missing excerpts. For novelty use only verified editions and passages. A citation link alone
leaves support unknown. Use the evidence role for neglected material and methodology
for mistaken interpretations. Test every objection against the strongest opposing reading.
Distinguish absence from poor quality, and correlation from causality.

Copy plan, host, model, role and confidential exactly. Supply one answer per task.
The following synthetic answer assumes a comment saying the authors omitted seeds.

```json
{"plan":"COPY_DIGEST","host":"opencode","model":"COPY_MODEL_ID","role":"evidence","confidential":false,
 "answers":{"W1":{"parts":[{"target":"The authors omitted seeds.","label":"F","category":"neglect",
 "evidence":[{"line":2,"quote":"The seed was 42."}],
 "reason":"The appendix specifies the seed used for training.",
 "alternative":"The main methods section omits the seed.","error_score":0.9}]}}}
```

Use T with supported, F with neglect, misunderstanding or contradiction, and U with
uncertain. Use ordered non-overlapping literal targets, covering every listed clause.
Rank distinct lines strongest first. Never invent a quote. For U, evidence may be empty.
Use error_score for estimated probability of a false premise. It remains uncalibrated.
Give a concise finding and competing interpretation. Never supply private reasoning.

    cloud_review --panel evidence --cloud-answers "$D/evidence.json"
    cloud_review --panel counter --cloud-answers "$D/counter.json"
    cloud_review --panel recovery --reviews "$D/evidence.json" "$D/counter.json"
    cloud_review --panel meta --reviews "$D/evidence.json" "$D/counter.json" "$D/recovery.json"
    cloud_review --panel meta --reviews "$D/evidence.json" "$D/counter.json" "$D/recovery.json" --cloud-answers "$D/meta.json"

Recovery inspects unflagged cases. If empty, omit its file. Include all relevant
specialists in both recovery and meta. Generate primary and counter answers without
reading each other's outputs where isolation is authorized and available. Label
same-context work as a self-check. Do not claim independence. The meta pass can retain
an alert only when a prior reviewer challenged the same target. Confirm the source
before changing a finding. Complete the normal host_plan, host_review, decision and
ready gates. No cloud packet replaces the manuscript review contract.

## Measure on separate public examples

Use reason_batch --input cases.jsonl with the same cloud switches. Keep labels out of
inference. After import save the resulting report JSON and provide one label per case
in a separate JSONL file, for example `{"paper":"p","uid":"W1","label":1}`.

    python review_cli.py benchmark --input labels.jsonl --cloud-report report.json --threshold 0.5

This scores the maximum part error score per comment. Ties count as positive risk. Inspect `threshold_ties`, `abstentions`, `withheld_above_threshold` and the separate `suggestions` counts. The selected part includes start and end offsets. Its `alert_score` is null when withheld. It measures thresholded risk,
not the number of confirmed meta alerts. Compare a matched --baseline and optionally
fit --calibration on separate papers using the same score definition. See DEEP.md.

## Compact text screening

Use this optional single pass with the authorized Codex GPT-6.3 Astra Medium host for short batches of public comments. Each JSONL document has paper, lines and comments keyed by unique ID. Keep paper IDs unique within a batch. Keep labels and prior predictions separate. The CLI makes no network calls.

    python review_cli.py reason_batch --input batch.jsonl --screen --cloud codex --cloud-model gpt-6.3-astra
    python review_cli.py reason_batch --input batch.jsonl --screen --cloud codex --cloud-model gpt-6.3-astra --cloud-answers reply.json

Give the active host the instruction and packet, using the supplied schema for its response. A screen selects one clause per comment. Use the full panel for multi-part adjudication or PDF checks. Scores estimate the probability of a false premise. F requires more than 50%, T less than 50%, and U exactly 50% as an abstention marker. These are uncalibrated. Check the gated suggestion separately. Reject incomplete JSON, repeated IDs and inconsistent scores. Regenerate a failed batch only. Stop on quota errors and resume with the same provider after replenishment.

## Paired Astra review

For public text approved for full-paper disclosure, use the following commands.

    python review_cli.py reason_batch --input docs.jsonl --cloud codex --cloud-model gpt-6.3-astra --paired-screen
    python review_cli.py reason_batch --input docs.jsonl --cloud codex --cloud-model gpt-6.3-astra --paired-screen --cloud-answers replies.json

Keep both readers isolated. Give each session only its instruction, response schema and one packet. Recovery includes the full numbered text and requires a defense of the reviewer. Counter uses ranked passages plus opening and nearby context. Neither reader sees the other's judgment. Store answers as a JSON object with recovery and counter arrays of complete batch replies. Each reply must match the source digest of its own view. Split oversized individual papers manually only when the numbering and document identity can be maintained across both views.

The paired result exposes both readings, lines, disagreement status and an experimental probability. Withhold challenges below 0.65, conflicts, single-reader challenges and challenges without the same clause, target and overlapping evidence lines. Inspect both original readings for each ID in `pending_adjudication`. Each F row must include matching verbatim strings premise and correction drawn from the clause and a common sequence of consecutive cited lines respectively. Join adjacent lines with a single space. Use empty strings otherwise. Generate new packets after prompt or schema changes. Stale batches are rejected. F pairs missing spans in a matching batch stay pending. Exclude unscored_requests from factual metrics, retaining raw benchmark counts. Verify that both readers actually propose the same correction before using an alert. An abstention is neutral. A definite reading paired with an abstention is shrunk toward 0.5. Independent clauses can contain different mistakes. The bundled calibration was estimated on 80 fictional examples with 20 sources. Treat it as experimental and verify its transfer before operational use. No local neural inference is involved.

If the provider explicitly refuses a packet, keep its refusal in the run record. Never submit that packet again. The import format accepts {"batch":"<original batch digest>","unavailable":"provider refusal"} in place of that reply. Do not use this for a timeout or quota error. The remaining reading is marked as single-source, and a pair with no valid reading fails closed. Report coverage for both readers separately.


## [Session pilot](PILOT.md)

Reconcile lost receipts on the authorized client. Never resend automatically. Use claude-code for Claude Code.

### Interrupted pilot delivery

Use the PILOT.md receipt protocol. Only consume packets released by a successful reservation. Resolve uncertain delivery with the operator before retrying. A usage receipt cannot authorize late findings. A local denial test measures local activity only. Provider retention, client uploads and remote execution require separate verification.
