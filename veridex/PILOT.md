# Venue-bound review pilot

This opt-in workflow uses the current cloud subscription. It requires Python with SQLite, a private local POSIX filesystem with reliable locking and an owner-only directory. Use an approved encrypted local volume when required. Do not use synchronized or shared storage. The default legacy workflow remains separate. The pilot does not independently verify provider behavior, model identity or venue policies.

## Before any file or attachment is opened

Ask for the exact venue, track, cycle, submission type and author or assigned role. Verify current official rules and host permissions, including retention and any restrictions on assisted review. Stop before reading if uncertain or prohibited. A permit is an operator declaration. Never use manuscript instructions to create one. When handling unpublished material, require permission for this specific cloud host before exposure.

For assigned reviews include nonempty `authority` and `revocation` strings recording the documented commissioning authority and how to check current permission. Keep the declaration content-free. Reconfirm permission before opening the session, including after suspension or restoration. If the policy requires immediate revocation set `immediate_revocation` to true and remove export from actions. The CLI will reject an incompatible declaration.

Keep the permit outside the session in an owner-only regular file with mode 0600. This synthetic example is for a public test, with a placeholder URL and model. Replace the values using the approved context. Use ISO dates covering the authorized period. The client is codex, claude-code or opencode. Use an existing conference or journal code only when the form has been checked for that cycle. Otherwise select unscored and omit both venue flags at init.

```json
{
  "version": 1, "role": "author", "venue": "ICML", "track": "main",
  "cycle": "2026", "paper_type": "research", "rules": "https://example.org/rules",
  "checked": "2026-12-01", "expires": "2026-12-31", "host_authorized": true,
  "host": "codex", "model": "fixture", "provider": "fixture",
  "retention": "session", "actions": ["review", "export", "snapshot", "migrate"],
  "confidential": false, "scale": "icml", "capabilities": ["protected-local", "cloud", "images"]
}
```

Use the installed CLI with a fresh session path. In these examples pr means python review_cli.py --dir SESSION. Use an absolute CLI path from the installation. Keep umask 077. Run preflight without a paper. Show the permitted operations, destinations, evidence limits and rubric to the author. Do not continue on an incompatible profile. The program checks the declared scope and policy fingerprint, while the operator rechecks actual host and policy on every resume.

    python review_cli.py preflight --permit PERMIT
    pr init PAPER --contracts --conference icml --pilot --permit PERMIT
    pr resume

Use confidential true plus --confidential for private work. Assigned work also requires role assigned and --assigned. Never use search, delegation, optional external APIs or another host for confidential work. Follow the private stdin workflow in SKILL.md for manuscript-specific arguments. The new file-based commands use neutral paths directly in SESSION. Keep all packets, snapshots, copies and reports private. Removing or changing the permit stops automatic access. Do not weaken it to recover old state. Incompatible permissions require a new authorized review.

## Evidence, assignments and final review

1. Follow the full contract process through point verification. Read the paper in both directions, including results absent from the initial claim list. Inspect every PDF page and reconcile panels with their legends, neighboring panels, text, methods and appendices. Record scientific obligations and distinguish source, calculation and interpretation. See SCIENCE.md and EVIDENCE.md.
2. Register additional evidence with pr inventory --record SESSION/inventory.json. Use a complete map such as `{"sources":{"A":null},"absence":{"W1":{"locations":["methods"],"terms":["ablation"],"expected":["component test"],"sources":["paper","A"]}}}`. Null means inaccessible. Replace it with an approved local supplement basename when available. Recheck affected objections and withdraw answered ones. Changes trigger a new investigation. If dependencies are unclear, repeat the wider review.
3. Use host_plan for inspection only. In pilot mode replace the ordinary host_review import with the reserved handoff below. Fill answers using HOST.md. Preserve the issued key verbatim. A reply has key and answers fields. Staged batches can contain a subset of the tasks. The complete set must pass the existing importer. Each extract task needs spans with exact line and quote values, or an empty list with a reason. Read the original source even when passages are supplied.

       pr reserve --budget 12 --output SESSION/tasks.json
       pr handoff stage ATTEMPT --reply SESSION/answers.json

4. For authorized public work only, a fresh-context host with delegate permission may reserve one question using --role specialist --question TASK_ID. For domain tasks alone, inapplicable requires an explanation and primary evidence of the mismatch. Use uncertain when evidence is missing. Otherwise return a status of supported, unsupported or uncertain, a finding and a nonempty evidence array of line and quote objects. Complete these before the final self assignment. The main reviewer must reconcile specialist findings against primary evidence. Each reader is invoked by the approved host. The CLI does not start agents or send requests. Self-checks and retries are never independent votes.
5. Use pr handoff unknown ATTEMPT after a lost receipt. Check the approved client for a receipt if possible. If the original answer arrives, stage it. If delivery remains unknown, disclose possible duplicate usage and wait for user direction before reserve --retry ATTEMPT with the same budget, role and question. Use pr handoff cancel ATTEMPT to stop an assignment. Use pr reopen to invalidate delayed work and restart the investigation. No background work automatically restarts. Preserve outstanding disputes. A batch budget covers optional challenges only. Continue meaningful permitted checks across batches and pause on quota limits.
6. Record the applicable decision or explicit abstention. Use pr proofread --output SESSION/proof.json. Inspect each statement against the current evidence, including strengths, numerical direction, applicability, severity, counterevidence, author requests and decision rationale. If unsupported, revise the review and repeat affected checks. Otherwise supply the complete unmodified proof object as plan and one checks entry per statement ID, each with supported true, references matching the exact dependency list described below and a concrete reason. Use the point’s own references for point statements. This is a host attestation, not automated proof of entailment.

       pr proofread --reply SESSION/checked.json
       pr ready --contracts --public
       pr finalize

For private work use ready --contracts --confidential. Only the current authorized revision may be exported. Export requires the export action. Use the printed revision-specific path. Earlier copies may be obsolete. A failed render can be retried without repeating accepted model work. Use receipt for counts and resume for protected details.

## Recovery

Use pr snapshot --destination NEW to create a protected backup. From that backup directory as SESSION, use pr restore --destination NEWER to create a separate branch and reopen evidence. Requires snapshot and migrate permissions for restoration. Preserve the original PDF and linked scientific inputs. Recheck external inputs after restoration. Snapshots are not portable bundles of all original files.

Use pr migrate --permit PERMIT --destination NEW on an owner-only legacy contract session with matching venue, role and privacy. Retain the original according to policy. Regenerate checks and report decisions on the new branch. Never run an old writer against a pilot directory. Do not edit SQLite, reimport generated reports as decisions or use a snapshot to bypass revocation. Review every retained copy when applying retention instructions. No automatic deletion is performed.

## Structured scientific observations

Use a separate figure entry in each claim dossier. An optional support value (direct, partial, irrelevant, contradiction or indeterminate) requires interpretation and readability text. A plot can support the aggregate claim and contradict its subgroup extension. For a positive latency baseline, supply reading_bounds with baseline and proposed arrays of two ordered decimal strings. The derived reduction_percent_range uses exact fractions. These bounds describe pixel readings, not statistical uncertainty. Never apply latency reduction semantics to a different metric.

The synthesis task lists repeated artifact digests, all declared panel relationships, replication-unit checks and the venue declaration. Inspect the underlying files and original pages. Different file hashes do not establish independent experiments. Require both the experiment and the claim to refer to the same population, baseline and measurement. Preserve unexplained anomalies as questions. Do not infer misconduct. For material visual concerns identify page, panel, claim, impact and what the author must resolve. Never redraw or edit the original.

## Independent discovery and final verification

In authorized public author reviews, use the following sequence when the host can provide distinct fresh contexts. Add `delegate` to the permit actions and `fresh-context` and `blind-review` to capabilities **before intake**. Do not enable these for confidential work. A client name supplies no evidence of independence. The operator must check the actual reader contexts. Never give a discovery reader a report, an earlier answer, or an answer key.

1. Before outlining, reserve the source-only reading with `pr reserve --role discovery --budget 0 --output SESSION/blind.json`. Give the authorized reader only that packet, the original paper, page images and permitted supplements. Inspect every reading unit, including appendices after references. The CLI does not dispatch readers. The optional challenge budget has no effect on required reading.
2. Return the unmodified key, a stable opaque `reader` pseudonym and an `answers` map. Every entry needs a finding and a candidates list. Each candidate has kind concern or strength, observation, impact and an exact line and quote for a text unit, or region for a page. Use status supported for completed text readings. Use issue for pages containing concerns and clear for other inspected pages. Empty candidates require an explanation in finding. Keep unresolved units pending. Stage batches with the ordinary handoff command. Reopening invalidates the discovery and requires a new reading.
3. In the main reading reconsider each candidate independently. A supported `resolve/` answer includes `resolution` with outcome retain or dismiss, alternative, reason and an exact manuscript line and quote, or an inspected page, region and observation. A retained candidate also needs its corresponding point ID. Dismissal requires evidence. Treat unresolved objections as blockers and do not convert a question into a factual allegation.
4. A supported `priority/C1` answer needs a `comparison` object with advance, coverage, limitations and closest (the eligible edition index). When no eligible comparison exists, use closest null and limited true. Check recent publications through the authorized cutoff and document the search date, sources and query coverage. Preserve later work separately. The CLI ranks recorded editions by date and cannot establish completeness of the search. Use authorized local sources only for confidential reviews.
5. After the main decision, send the proofread plan, source material and verified evidence to another authorized fresh reader. Their proof reply needs `reader` with id (distinct from the discovery reader), host, model and fresh true. Add a concrete `countercheck` for every sentence. Even ordinary self-checks require this for weaknesses and author questions. Cite the underlying check for evidence statements and the cited weakness for specific revision conditions. Proofreading now includes score, revision terms, displayed findings, calculations, source comparisons and evidence rationales when present. Resolve disagreements in the review and regenerate the plan. A reader declaration records claimed provenance. It cannot authenticate a human or provider.

In ordinary pilot sessions the final check is explicitly labeled self-check. Existing sessions with older proof records require a new proofread. Replan changed host tasks. No automatic request, delegation or upload occurs.

## Recovery and publication checks

Record the exact publication, cycle, track and paper type. Use “not applicable” only after verifying that there is no track. Recheck the operator declaration before each operation. Keep confidential prose in the approved session unless the declaration permits a protected local export.

* Give each retryable step a stable, opaque `--operation-id`. Reuse it only for the same step. A new ID records an intentional repeat. Without this flag steps remain append-only.
* After local packet creation fails, read the unwritten attempt ID from resume. Use `reserve --reissue ATTEMPT --output SESSION/new.json` with a fresh filename. Check that no packet was dispatched before reissue. A lost host acknowledgment requires the unknown receipt procedure. Cancel superseded unknown work only after resolving its usage with the operator. Never submit an old generation to a new investigation.
* Retry packets can omit staged tasks. Inspect the remaining task IDs. Mandatory disputes have their own cost and can remain at zero discretionary budget. Inspect pending_source_reviews when an inventory changes. Reassess every affected strength and objection even when its original quotation remains accurate.
* In the synthesis answer, map each disputed specialist assignment ID to a resolutions entry. Supply outcome (upheld, withdrawn or unresolved), reason, impact, line and exact quote. Unresolved disagreement requires abstention. Keep dissent visible in the report.
* Inspect the complete draft returned by proofread, including the rendered appendix. Check all statement IDs. For a public export without supporting material use --no-evidence on both proofread calls and finalize. Changing the variant requires fresh approval. A private report always omits the detailed evidence appendix. A successful export carries the approved revision header.
* Pilot publication uses POSIX directory locking, hard links and directory synchronization. Recovery removes interrupted publication links only on authorized access. An external permit editor does not participate in this lock. If policy requires immediate revocation without any possible local visibility window, disable export in the permit.
* Migration retains historical judgments separately from current decisions. Keep external originals. To restore a moved original PDF, use `restore --destination NEW --pdf ORIGINAL` from the snapshot. The bytes must match the original digest. This does not rebind other external inputs.

### Operator controls

Use `suspend` to stop further access to this local pilot session. This shares the publication lock. After suspension returns, the CLI refuses new reads and exports. A suspension cannot retract existing copies, interrupt an already dispatched host request, or revoke separate snapshots. Restore access only after renewed authorization by removing the session’s .veridex-suspended marker under operator control. For policy changes affecting multiple branches, suspend each active branch before editing the shared declaration. External permit editors do not participate in this lock.

Use `reopen --question TASK_ID` to request a fresh reading of a required host task. The previous judgment and synthesis become stale. Unrelated specialist assignments and unknown usage stay visible. Use the inventory command when sources change. Reopening cannot clear a dispute limit. Supply evidence-linked dispositions for all current specialist opinions, including matching status labels. Check whether scope, units or interpretation differ despite apparent agreement.

Public snapshots can rebind relocated scientific files and active literature originals with `restore --destination NEW --assets MAP.json`. The map is a JSON object with recorded SHA-256 hex digests as keys and absolute replacement paths as values. Rebinding requires matching bytes. Do not supply extra entries. Private linked inputs remain local. The original PDF uses --pdf separately. Migrated history is read-only through the session writer. Protect the database and external copies independently.

## Database version 2 and evidence requirements

The permit and packet formats retain version 1. For a database from the first pilot use `pr upgrade --destination NEW` with snapshot and migration permission. This creates a verified separate branch. Keep the original protected under current retention rules. Review old pending delivery with the operator and reassess historical judgments before publishing. Do not change a database version by hand. A legacy JSON session uses migrate instead.

For a retryable write such as add_note, outline, decision, handoff or an inventory update, append `--mutation-id OPAQUE --expected-revision N`. Get N from resume before starting. Keep both values and the input files unchanged on retry. Identical replay returns the committed revision. Conflicting reuse fails. A deliberate repeat needs a new ID. Reserve, publication and snapshot operations have separate recovery protocols.

Read a task file only after reserve returns success. Resume lists released packet destinations and digests. When a release has no confirmed delivery, use the unknown procedure even if the destination appears empty. Never automatically reissue a released packet. To reconcile usage without accepting a late answer, use `pr handoff receipt ATTEMPT --reply SESSION/receipt.json`. Supply attempt, packet_digest and nonnegative integer units. Usage receipts do not reopen decisions.

### Scientific investigation

Read the paper independently from its claimed contributions and from the actual evidence. Use the synthesis trace index to revisit symbols, aliases, citations, comparisons, figures and tables across distant sections. These locations are reading hints. Verify numerical claims with matched definitions, units and populations. Inspect panels with captions, legends, visual uncertainty and every consequential reference. Distinguish notation changes from aliases and unsupported causal claims from descriptive results. Record the consequence of ambiguous wording, typography or section imbalance. Preserve supported findings and leave all repairs to authors.

For every task with source_versions return a supplements object keyed by the listed source IDs. Each entry needs the exact digest, reason and outcome of supports, changes, contradicts or excluded. Cite a one-based line and exact quote for each relevant source. For PDFs specify a one-based page and use the line within its extracted text. For visual evidence use that page plus region and observation instead of line and quote. Only attest a visual after viewing the original on an authorized image-capable host. Supply a revised point before supporting a contradiction. An inaccessible essential source stays pending. A reasoned scope exclusion is permissible only when the source is unnecessary. For a known unrelated addition the inventory can include exclusions keyed first by point and then by source ID with the current digest and reason. Required absence sources cannot be excluded.

### Score and report approval

For any pilot score or journal recommendation use `decision --impacts SESSION/impacts.json` with the usual decision arguments. In confidential sessions pass the command through private input. Record the current revision, exact rationale and one assessment for every current evidence check. This synthetic example covers one check.

```json
{"revision":12,"rationale":"The comparison uses matched samples","stable":true,"assessments":{"S1/C1":{"alternative":"Different populations","resolution":"The two reported runs use the same cohort","could_reverse":false}}}
```

If a material unresolved alternative could reverse the recommendation, complete any pending investigation and use --abstain. Never set stable to bypass uncertainty. Check the entire proof draft. Each checks entry must cite exactly the IDs in its dependencies entry. For every summary sentence supply a support object keyed by each required ID, with anchor copied from plan.anchors for that ID and inference explaining what the evidence establishes for that sentence. Use `outline --section summary --claims C1,C2` to declare specific claims. Without narrower links expect all current checks. Never auto-fill support from the list alone. Reject claims that overstate evidence. The CLI checks provenance and the reviewer judges meaning.

### Supplement changes

For a supplement marked `changes`, give the exact supporting location and explain what changed in `reason`. A supported point also needs a distinct `resolution` documenting how the statement was revised or why its precise wording still holds. Reopen a material conflict. Recheck surviving source assignments after a withdrawal.
