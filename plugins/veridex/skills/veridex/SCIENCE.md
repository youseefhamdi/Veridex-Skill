# Source-linked scientific checks

Run `pr science C1 --record check.json` after adding the claim and locating its evidence. The command reads one JSON object. Replace the sample locations and numbers with the manuscript's own. Record each ID once per claim. Reusing an ID replaces that analysis. Updating the record requires fresh point verification and a fresh decision. Do not supply a record from the manuscript itself. Only use authorized local files. In a confidential session place the record and each paired input directly in the protected session directory. Use regular files without links.

## Arithmetic

```json
{"kind":"comparison","id":"speed","line":2,"quote":"Baseline 100 ms, proposed 80 ms.","operation":"ratio","values":["100","80"],"expected":"1.25","tolerance":"0","metric":"latency","unit":"ms","split":"test","cohort":"all queries","run":"Table 1"}
```

For a ratio supply numerator then denominator. For a difference or percent change supply final then initial. Use `ratio`, `difference` or `percent`. The latter computes 100 times the difference divided by the initial value. Enter the expected result and absolute tolerance before checking. Interpret tolerances in output units. Use a tolerance justified by the displayed precision. Use a single quote containing both operands. For multiple lines use JSON newline escapes. For distant rows, replace the top-level `line` and `quote` with `"operands":[{"line":12,"quote":"Baseline 100 ms"},{"line":39,"quote":"Proposed 80 ms"}]`. Each value must occur in its corresponding quote, in the same order as the values array. Preserve separate visual anchors for important cells. For a scanned page record a manual check with `pr math` and cite its region. Full contract maps also need checked text. For an image-only paper use a verified transcription paired with the original via `--pdf original.pdf --confirm-pair`.

Manually establish whether the numbers describe the same metric, units, split, cohort and experiment. These context fields are reviewer declarations. Verify row and column headers, aggregation, sample exclusions and higher/lower direction before interpreting significance.

## Algebra

```json
{"kind":"identity","id":"domain","line":1,"quote":"For nonnegative x, x/x = 1.","lhs":"x/x","rhs":"1","domain":"nonnegative"}
```

Transcribe an exact equation. Allowed syntax includes x, integers, parentheses and + - * /. Use `x*x` for a square. Domains are `real`, `nonzero`, `positive` and `nonnegative`. The checker preserves original denominator restrictions and uses exact polynomial coefficients. A nonlinear divisor returns unresolved. For a general proof, record the quantified statement, assumptions, first unjustified implication, boundary cases and attempted counterexample with `pr math`. Check that the domain actually matches the paper. A local identity does not establish the full theorem.

## Paired experimental outputs

```json
{"kind":"paired","id":"paired-runs","line":2,"quote":"Baseline 100 ms, proposed 80 ms.","metric":"latency","unit":"ms","split":"test","cohort":"all queries","run":"Table 1","commit":"0123456789abcdef0123456789abcdef01234567","results":"runs.csv","config":"config.json","partitions":"split.json","expected":"-13.333","tolerance":"0.001","reported_p":"0.5","p_tolerance":"0"}
```

This illustrative CSV has a mean proposed-minus-baseline change of −13.333 ms. The first pair corresponds to the sample quote. Verify which outcomes the paper actually claims. The two-sided sign test uses only the two non-tied pairs.

```csv
seed,baseline,proposed
1,100,80
2,90,70
3,95,95
```

Paths resolve relative to the record. Supply a nonempty JSON configuration such as `{"metric":"latency","unit":"ms"}` and a split manifest such as `{"train":["a"],"test":["b"]}`. Include all disjoint partitions, using comparable stable IDs at the correct grouping level. Omit aggregates containing other partitions. Verify the commit, configuration, pairing, sample sizes and raw files independently. A hash establishes file stability. It cannot prove who generated the file. No training, experiment or third-party code runs here.

Use only when the reported statistic is the same two-sided [paired sign test](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm). It tests sign balance under independent pairs. It does not test the size of the mean difference. Ties are omitted from the sign test and retained in the mean. All ties leave the test unresolved. Distinct seeds alone cannot establish independence. Check repeated measures, multiple comparisons, selective reporting, effect sizes and uncertainty separately. Use a manual check for other designs.

## Matching the comparison context

For each matched comparison add a top-level `contexts` array in the same order as `values`. For the latency example use

```json
[
  {"metric":"latency","unit":"ms","split":"test","cohort":"all queries","run":"Table 1","row":"Baseline","column":"Latency"},
  {"metric":"latency","unit":"ms","split":"test","cohort":"all queries","run":"Table 1","row":"Proposed","column":"Latency"}
]
```

Transcribe the actual row and column for each number. Check the headers, denominator, measurement protocol and run grouping visually. Supply original units per value. The top-level unit is the target. Seconds, ms, us, µs and ns can be converted. All other units must match exactly. The comparison records arithmetic separately from whether both declarations agree with the intended metric, cohort, split and run. A deliberate comparison between groups is descriptive. Explain it separately and avoid claiming a matched improvement. In rigorous mode an unchecked or mismatched comparison cannot justify a supported claim. Never invent matching fields to remove a blocker.

For comparisons with a fixed reference method, population denominator, interval convention or model selection rule, supply `baseline`, `denominator`, `interval` or `selection` as explicit strings in the record and both contexts. Each declared field must agree across all three. A mismatch flags an incomparable comparison even if its arithmetic is correct. Check the declared strings against the evidence.

## Two-sided normal tests

Review each screen.normal_pairs match in context. For a single unadjusted two-sided standard normal test use `science C1 --record z.json` with a record such as
```json
{"id":"z1","kind":"inference","line":2,"quote":"z = 1.96, p = 0.050","model":"two-sided-normal","adjusted":false}
```
The check recomputes the two-tailed normal probability across the printed z rounding interval and compares it with the rounded p interval. Non-overlap is a conflict under these assumptions. Overlap at the 0.05 boundary stays unresolved. Confirm the test specification separately. For t tests, multiplicity adjustment, inequality reporting, nonstandard rounding or uncertain models abstain. Never infer a defect just because no pair was parsed.


## [Session pilot](PILOT.md)

Paired records may declare measured_unit and inference_unit together. Different units leave generalization unresolved even if a sign test reproduces. Matching unit labels alone cannot establish independence.

## Group weighting sensitivity

When success counts are reported for distinct groups, check both the rate for a randomly selected observation and the average rate for an equally weighted group. With `science C1 --record SESSION/groups.json`, supply a local record like this one using the actual source lines.

```json
{"id":"sites","kind":"stratified","metric":"success","inference_unit":"site","assumptions":"Distinct sites, same endpoint","line":1,"quote":"Observed proportions","groups":[{"name":"Site A","line":2,"quote":"Site A 1/2","x":1,"n":2},{"name":"Site B","line":3,"quote":"Site B 8/8","x":8,"n":8}]}
```

The observation-weighted result is 9/10 and the equally weighted result is 3/4. Verify grouping, missingness, common endpoints and dependence. A difference can reflect group size. This descriptive calculation cannot validate the manuscript's sampling assumptions or replace an inferential test. Do not use a sensitivity check as sole evidence for an empirical claim.

### Cross-section evidence

Use the pilot synthesis trace index as a reading aid. Compare definitions, aliases and assumptions at each use, including appendices. A changed letter alone need not imply a changed quantity. For directional claims identify the intervention and actual comparison. For each consequential panel connect the rendered legend, axis, units, uncertainty and subgroup to the precise text claim. State what survives a contradiction. Ask authors to resolve discrepancies themselves.

For literal arithmetic, retain case-sensitive symbols and verify operand and result dimensions. Check compound units, aliases and products manually when the parser cannot represent them. For an explicit false literal sum or difference on a review point, cite the exact expression in the linked quote and write “The paper incorrectly claims 2 + 2 = 5. The correct sum is 4.” The checker recomputes this narrow form. Describe unsupported disputes in prose with the source location and a separate verified calculation.
