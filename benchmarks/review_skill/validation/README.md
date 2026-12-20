# Review continuity pilot


Freeze the candidate archives, client versions and trial assignments before evaluating. Keep related studies and all revisions together. Have independent experts identify serious defects and valid strengths before seeing outputs. Blind adjudicators to method. Hold out fresh families. Include true clean controls, unlinked exceptions at several positions and interruptions before discovery and after evidence capture. Include the V4 steady-state queue versus burst-latency comparison with and without an asserted connection. Keep matched-effort trials separate from unrestricted ones.

Use `python continuity.py key.json runs.jsonl --roster roster.json` only on adjudicated identifiers. The key maps case IDs to family, field, venue, position, defects and strengths. Each run contains case, arm (baseline, reopen, specialists), interruption (none, before, after), client, effort (matched, unrestricted), found, verified, before_pause, recovered, credited, false_major, completed, abstained, seconds, unauthorized_reads and stale_reports. The five identifier arrays represent expert-matched discoveries, justified defects, known defects at pause, recovered links and valid strengths. Count every additional unsupported major finding in false_major. Include all assignments even on failure. Check the frozen assignment manifest for missing rows before scoring. Report the actual model and capability record with each trial. No manuscript text belongs in these files.

The scorer separates discovery, interpretation and recovery. It reports descriptive rates only. Do not compare unequal case mixes or treat its results as release authorization. Use the existing validation protocol for family-level uncertainty and the matched-budget release decision. Unrestricted evaluation needs its own threshold agreement. The pilot privacy probe observes Python file and SQLite opens during a denied resume. Use native_denial.py on Linux with strace for a separate local check. Neither check certifies provider behavior.

## Blinded whole-paper evaluation

Use [whole_paper.py](whole_paper.py) on a protected local volume. This separate descriptive study leaves the existing release scorer unchanged. It does not dispatch models, authenticate readers, determine optimal thresholds or authorize release. First preregister the test set, adjudication rubric, allowed decision vocabulary, sampling and failure rules, confidence question, acceptable risk thresholds and analysis. Keep development cases (including the TIFS replay), translations, duplicate versions and related work outside held-out families. Include independently identified clean controls. Run matched and unrestricted studies separately.

### Coordinator workflow

1. Recruit qualified readers by field and verify independence, identity, conflict status, authorization and the venue's policies. Have two readers independently annotate serious defects, valid strengths, locations and justified recommendation **before exposing outputs**. Normalize equivalent issues to common IDs without changing either reader's judgment. Preserve the original annotations offline. If labels or decisions differ, require a third independent reader's complete evidence-based ruling.
2. Create protocol.json as below. Add all authorized client/model configurations to arms. Specify at least two separate fresh repetitions per arm. Use opaque identifiers and exact digests for the current inputs. The sample IDs and hashes below are placeholders. Set the identity and blinding declarations to true only after the corresponding checks.
3. Freeze the schedule, archive the printed digest independently and keep lock.json private. It contains the expert key. Randomize run order externally. Give each host only the assigned manuscript, authorized materials and frozen prompt. Collect the host, client version, exact model when available, effort and output for every assigned ID. Preserve failures and abstentions.
4. Prepare the coordinator's runs.json map from assignment IDs to rows. Preserve source and config exactly, and use completed true with decision abstain or completed false with decision failed when applicable. Record confidence as the estimated probability that the proposed decision will match the expert decision. Use null for abstentions and failures. Never convert an ordinal label to a probability after viewing results. Findings map opaque IDs to redacted individual findings. Include every major objection, all strengths and relevant other findings. Retain the full output and extraction audit privately. Remove author and system identifiers, recommendation, signature and formatting cues before blinding. The script strips metadata, but cannot redact prose.
5. Run blind, save the printed runs digest independently and distribute only the resulting individually authorized packets and corresponding evidence to blinded assessors. Do not send the schedule or the other arms' identities. The assessors need a neutral issue codebook, without the reference recommendation. Require two complete classifications for each nonempty packet plus a third ruling on disagreement. Classify each finding exactly once. Match a serious defect only for the correct location, meaning and consequence. Assign unsupported major objections to unsupported, and other material to other. Escalate possible new valid defects under the preregistered protocol before any unblinding. Never silently mark them false.
6. Assemble ratings.json keyed by assignment ID, with digest copied from the packet and votes using the same ballot format. A judgment maps each defect and strength ID plus unsupported and other to arrays of finding IDs, retaining empty arrays. Use a separate `unresolved` array in every ballot for a packet if a major objection needs further adjudication. Reserve `other` for material outside the major-objection evaluation. Count duplicate allegations once using a common issue identifier before blinding. Overall precision is unavailable while major objections remain unresolved. The adjudicated subset is labeled separately. Failed clean controls contribute to clean assignments and completion only. Score against the locked inputs. No rating is expected for empty packets.

```sh
umask 077
python3 whole_paper.py freeze protocol.json --output lock.json
python3 whole_paper.py blind lock.json --digest "$LOCK" --runs runs.json --output packets.json
python3 whole_paper.py score lock.json --digest "$LOCK" --runs runs.json --runs-digest "$RUNS" --ratings ratings.json --output metrics.json
```

Protocol shape for one case and one arm follows. Add original and changed versions as separate cases sharing a family. Use the same controlled decision terms across all ballots and runs within each venue.

```json
{
  "identity_checked": false, "blinded": false, "repeats": 2,
  "arms": {"A":{"client":"codex","model":"model-id","effort":"medium","version":"client-version","archive":"REPLACE_WITH_SHA256","prompt":"REPLACE_WITH_SHA256"}},
  "cases": {"case1":{"source":"REPLACE_WITH_SHA256","family":"family1","field":"systems","venue":"TIFS",
    "ballots":[
      {"expert":"R1","reason":"Replace with the first reader's anchored rationale","judgment":{"decision":"major","defects":["D1"],"strengths":["S1"]}},
      {"expert":"R2","reason":"Replace with the second reader's anchored rationale","judgment":{"decision":"major","defects":["D1"],"strengths":["S1"]}}
    ]}}
}
```

A run uses `{"source":"…","config":{…},"decision":"major","completed":true,"confidence":0.72,"findings":{"F1":"…","F2":"…"}}`. A rating judgment might be `{"D1":["F1"],"S1":[],"unsupported":["F2"],"other":[]}`. Tests in [test_whole_paper.py](../../../tests/test_whole_paper.py) exercise the complete command sequence with synthetic records.

Results separate field, venue and arm. Verified defects count once per run. Report recall over all assigned defects, unique verified defects divided by those defects plus unsupported major findings, false major objections per clean run, retained strengths, recommendation agreement among decisions and among all assignments, and binary Brier loss for decision correctness. Abstentions remain in defect denominators. Failed runs receive no credit. An empty denominator yields null. Review raw completion alongside false alarms and conditional metrics. Stability compares repetitions within arms and matched repetition indices across arms. Jaccard uses the summed intersection and union of correctly identified defects. Two thousand percentile bootstrap draws resample whole families within each stratum. Intervals are omitted for a single family and include valid draw counts otherwise. Small samples and repetitive cases cannot establish a 99% claim.

## Confirmatory continuity runs

Freeze a JSON array before starting. Each entry needs a unique assignment string, case ID identifying the exact variant, arm, interruption, client, effort and nonnegative integer repeat. Include those same fields on the submitted row. Missing rows remain in scheduled denominators. Preserve the frozen file and its digest alongside the study. The Python API without a roster reports exploratory observations only.

Each row also supplies major_findings mapping deduplicated finding IDs to verified, false or unresolved. Independent adjudicators must reconcile false_major with these counts. Precision excludes unresolved findings and uses finding units only. Recall uses eligible keyed defect opportunities across scheduled runs. Partial hits are diagnostics. No completed reports means no final recall. Interrupted reviews supply pause_checkpoint and resume_checkpoint maps from each before_pause and found ID respectively to claim and version strings. Recovery requires matching both. Empty checkpoints use empty objects.

Use --paired separately to compare completed, defect-bearing pairs within a venue, field, client, effort and interruption condition. The reported recall difference averages within manuscript family and resamples whole families 2,000 times with seed 19. Fewer than two families gives no interval. Inspect eligible and scheduled pair counts alongside the primary scheduled analysis. Keep partial results, absence of safety monitoring and provider failures visible. Do not use pilot examples to choose confirmation thresholds after inspecting held-out output.
