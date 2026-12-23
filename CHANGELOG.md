# Veridex 0.1.5 · main

The December 23 update combines the review repairs with the visual evidence work. [Install from main](INSTALL.md) or [verify the three archives](SHA256SUMS). Finish existing reviews with their original installation.

## Review safeguards

- Isolate PDF decoding on Linux with libseccomp. Reject oversized inputs and quarantine suspicious text before creating a session. Use a checked transcription on other systems and disclose missing visual coverage.
- Block assigned reviews before intake until independently verified permission covers the workflow. Keep author review available. Check private session permissions before reading state.
- Reopen affected references when sources or supplements change. Recheck draft proofs and protect reserved output paths during recovery.

## Evidence and calculations

- Compare reference fields and distinguish missing data from disagreement. Filter bibliography entries before ranking manuscript evidence.
- Check directions, negation, uncertainty, percentages and area units. Preserve ambiguity when the passage cannot support a definite conclusion.

## Figures and tables

- Keep repeated figure and table labels distinct on each page. Flag small, edge-touching and near-full-page crops for inspection.
- Declare required panel reads with `display --expect-panel`. Bind verification to a display and optional panel run with `verify --display-label` and `--display-panel`.
- Reopen affected checks when the display changes. Public graphs expose visual versions and links. Confidential graphs return counts and conflicting claim IDs only.

# Veridex 0.1.4

Released 20 December 2026. This packaging update adds an installable
Codex and Claude Code marketplace ZIP, a CLI version check, and targeted
npx upgrade instructions in five languages. The review engine is unchanged.
The six-field experimental checker remains separate.

[Installation and updates](INSTALL.md) · [Release downloads](https://github.com/youseefhamdi/Veridex-Skill/releases/tag/v0.1.4)

# Veridex 0.1.3

Released 20 December 2026. The project now uses patch releases in the 0.1.x series. Existing 3.0.0 installations may require an explicit reinstall because the new version sorts lower. Keep the same build throughout an active review.

- Verify quantities against their own premise and manuscript location. Preserve case-sensitive units and check derived values and percentage changes.
- Trace conflicting measurements through dependent conclusions. Distinguish hypotheses, requests and bounds from reported observations.
- Check each citation against its numbered excerpt. Disclose unreadable panels and require independent evidence for a firm claim.
- Retain relevant engineering, computer science and science checks across mixed-field reviews.
- Regenerate paired screening packets after upgrading. The prompt and response schema now form part of each batch identifier.

- Require final draft verification for contract reviews. Recheck changed supplements and keep source exclusions with the correct issue after withdrawal.
- Track exact span dispositions and quantitative panel observations. Require a same-scope contradiction for invalid claims in evidence maps.
- Separate deferred objections from corroborated suggestions. Report risk ties and independent review limitations.
- See the [offline replay](docs/precision-replay.md) for the loss of paired recall and the small improvement in biomedical screening.

## Version history

| Tag | Snapshot |
|---|---|
| [v0.1.4](https://github.com/youseefhamdi/Veridex-Skill/releases/tag/v0.1.4) | Current release |
| [v0.1.3](https://github.com/youseefhamdi/Veridex-Skill/releases/tag/v0.1.3) | Previous release |
| [v0.1.2](https://github.com/youseefhamdi/Veridex-Skill/tree/v0.1.2) | Previous main snapshot at `0f7eb00` |
| [v0.1.0](https://github.com/youseefhamdi/Veridex-Skill/tree/v0.1.0) | First marketplace plugin at `e418381` |

The two earlier tags were added retrospectively. Those snapshots retain their original embedded version numbers. The original [v3.0.0 release](https://github.com/youseefhamdi/Veridex-Skill/releases/tag/v3.0.0) remains available for existing links.

# Veridex 3.0.0 · Legacy release

Released 20 December 2026. This release adds an opt-in, venue-bound workflow for author review and authorized peer review.

## Review and evidence

- Reconcile manuscript claims with results, appendices, figures and contrary evidence. Verify supplement quotations against the exact source version.
- Record how limitations affect the recommendation. Withhold scoring if a material alternative could reverse it.
- Check the final draft against its evidence before export. Keep figure repairs and manuscript edits with authors.

## Recovery and compatibility

- Resume a local SQLite investigation, keep unrelated work after targeted rechecks and reconcile delivery before retrying. The pilot requires protected POSIX storage and an external permission declaration.
- The existing JSON workflow remains available. Use `migrate` for eligible legacy sessions and `upgrade --destination NEW` for authorized version 1 pilot databases. Keep the original under current retention rules. Never edit version fields by hand.
- The standard workflow uses the active cloud host for reasoning. The previous optional local-model adapter is removed. Local Python verification and optional native checks remain available. Update any automation that used local-model flags.
- Reinstall the skill or refresh the plugin before starting a new review. Use one installation throughout a session. Both ZIPs include the updated pilot instructions and attribution notices.

## Validation

Read the [benchmark methods and limits](docs/validation.md) and [pilot guide](veridex/PILOT.md). A passing test suite verifies software behavior. It cannot certify scientific judgment or external provider policies.
