# Veridex 3.0.0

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
