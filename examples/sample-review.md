# Review excerpt · Student confidence after four weeks of study reminders

[Manuscript](response-study.md) · [Local check results](checks.json) · [Objection checks](objections.json)

*Illustrative reviewer notes for a fictional study. The JSON files contain the outputs of the local checks. The interpretation and proposed wording below are editorial examples.*

## 1. Clarify the primary estimate

> The response rate was 41%.

The [abstract](response-study.md#abstract) leaves the denominator implicit. The [methods](response-study.md#methods) define the primary population as everyone enrolled, with missing assessments counted as nonresponses. [Table 1](response-study.md#results) uses 32 responders for both estimates.

| Population | Calculation | Interpretation |
| --- | ---: | --- |
| All enrolled | 32 ÷ 100 = 32% | Primary estimate |
| Completed assessment | 32 ÷ 78 ≈ 41% | Secondary estimate |

**Suggested revision**

> At week four, 32 of 100 enrolled students responded (32%). Among the 78 who completed the assessment, the response rate was 41%.

**Challenge to the review.** A reviewer proposes that the 32% result must be wrong. The table supports that value. Withdraw the objection and keep the request to identify the population in the abstract.

## 2. Verify the reported test

> The test gave t(50) = 0.83, p = .002.

The [results](response-study.md#results) specify a two-sided test. For 50 degrees of freedom, the reported statistic gives a two-sided probability of about .41. Allowing for rounding of the statistic gives a range of .4077 to .4133. The reported .002 falls outside that interval.

**Question for the authors**

> Could you provide the original test output and check that the statistic, degrees of freedom and two-sided p-value all refer to the same comparison?

**Still open.** The [discussion](response-study.md#discussion) says the group summaries and original output are unavailable. The mismatch is clear. The excerpt alone cannot establish which value should change.

## Reproduce the checks

Run from the repository root after installing the Python dependencies.

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

The first command sees a [short excerpt](response-check.jsonl) without Table 1. Its two alerts are leads for investigation. The second uses the complete sample and three fixed proposals. The last proposal supplies valid arithmetic but draws the wrong conclusion. Its advisory suggestion and verifier verdict differ.
