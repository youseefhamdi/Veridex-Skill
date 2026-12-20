![Veridex](docs/veridex-cinema.png)

**English** · [العربية](README.ar.md) · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Veridex · Scientific peer review for AI agents

**[v0.1.3](https://github.com/youseefhamdi/Veridex-Skill/releases/tag/v0.1.3)** · [Release history](CHANGELOG.md) · [Download the compact ZIP](veridex-compact.zip)

**Trace a claim from the abstract to the evidence behind it.** Veridex helps authors and authorized reviewers check PDF, LaTeX and Markdown manuscripts with Codex, Claude Code, OpenCode and other compatible agents. The agent reads the paper and judges the argument. Local Python tools verify quotations, repeat calculations and track what still needs review.

**[Watch the 30-second overview](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)** · [Install](#install) · [Try a sample](#try-it-on-the-public-sample) · [Venue-bound pilot](veridex/PILOT.md) · [Benchmark results](#benchmark-results) · [Download the ZIP](veridex.zip)

**[Screening results and limitations](docs/precision-replay.md)** · Biomedical precision rose from 47.47% to 48.10% at 95.27% recall. The earlier line-overlap screen reached 77.46% precision while recall fell from 45.70% to 29.57%. The current screen also requires matching premise and correction spans. [Synthetic checks](benchmarks/review_skill/synthetic-fields/README.md) cover short comments. Real-world precision remains unmeasured.

Full contract reviews now require `proofread --output` and `proofread --reply` after the decision and before export. See [the host instructions](veridex/HOST.md#full-review-checkpoints).

**[Compact package replay](#benchmark-results)** · On 24 synthetic reviewer comments, Veridex caught 9 of 9 planted errors, raised no false alerts on 9 controls and excluded 6 requests.

## What changed in 0.1.3

Veridex now traces calculations to the exact premise under review. It checks unit conversions, distinguishes measured values from targets and bounds, and flags conflicting measurements before using them in a conclusion. When a panel is unreadable, the reviewer must disclose the limitation and verify any independent evidence supporting the claim.

This release starts the 0.1.x series. If your plugin manager still shows the legacy 3.0.0 version, install v0.1.3 explicitly before starting a new review. Finish active reviews with the original installation.

The **opt-in SQLite pilot** keeps a review consistent across sessions. Choose the venue, track, cycle and paper type before sharing a manuscript. If a revised appendix changes the study population, the pilot reopens affected comparisons and requires a new assessment before export.

| Review step | What Veridex checks |
|---|---|
| Read the whole argument | Follow definitions, citations and results across sections. Compare each figure with its caption, legend, axes and claims. Separate scientific errors from style issues. |
| Test an objection | Check exact source locations, competing explanations, calculations, units, denominators and uncertainty. Preserve findings that still hold. |
| Decide whether to score | Record how each material limitation affects the recommendation. Withhold a score when the answer could change or the official scale is unavailable. |
| Verify the report | Match report clauses to evidence, explain summary inferences, and bind approval to the reviewed draft and current revision. |
| Resume safely | Recover committed work, reject stale replies and reconcile uncertain delivery before retrying. Keep manuscript and figure edits with the authors. |

> [!IMPORTANT]
> Check venue rules and permission to use your specific host **before opening or attaching a private paper**. Your cloud provider may receive the content. Local checks cannot certify provider retention. The pilot requires private POSIX storage. Confidential sessions disable delegation and external search.

**[Pilot instructions and upgrades](veridex/PILOT.md)** · [Host guide](veridex/HOST.md) · [Release notes](CHANGELOG.md) · [Compact ZIP](veridex-compact.zip)

## A reviewer challenges the 32% result

[![The abstract says 41%. The results say 32%. Which number is wrong?](docs/evidence-trail.svg)](examples/sample-review.md)

**A reviewer wants to reject the 32% result.** In this [fictional study](examples/response-study.md), the agent finds 32 responders in both rows of Table 1. The denominator changes from 100 enrolled students to 78 who completed the assessment. Keep both rates. Ask the authors to name the group in the abstract.

**A second finding stays open.** The paper reports *t*(50) = 0.83 and *p* = .002. A two-sided test gives *p* ≈ .41. The agent can flag the mismatch, but only the original analysis can tell the authors which number to correct.

[Read the sample review](examples/sample-review.md) · [Inspect the raw checks](examples/checks.json) · [Table 1](examples/response-study.md#results)

## What the agent does next

Each open question determines what the agent reads next. A disputed percentage sends it to the study population in Methods. A claim about a figure sends it to the panel, axis labels and caption. Before drafting the report, it reopens the cited evidence and tries to disprove each criticism.

| Research task | A request to give Veridex |
| --- | --- |
| **Before submission** | Trace the main claim to the exact table cells. Check units, sample sizes and uncertainty. |
| **Reviewer response** | Find the strongest evidence for and against the reviewer’s objection. Draft a reply with citations. |
| **Revision check** | Compare both drafts. Which requests are resolved, and which still need data? |

The pilot stores checkpoints in a protected local database and exports revision-specific Markdown when authorized. In the legacy workflow a completed review gives you **`review.md`** to read and **`review_log.json`** to inspect the claims, evidence and unresolved questions. Public sessions also record the investigation in **`steps.md`**.

<details>
<summary><strong>How the review works</strong></summary>

![How the review works](docs/veridex-architecture.svg)

[Skill instructions](veridex/SKILL.md) · [Host protocol](veridex/HOST.md) · [Evidence guide](veridex/EVIDENCE.md) · [Scientific checks](veridex/SCIENCE.md)

</details>

## Benchmark results

The [compact trial](benchmarks/review_skill/synthetic-fields/README.md) used short comments from engineering, computer science and science. The [biomedical replay](docs/precision-replay.md) measured how well the primary screen found annotated claims in abstracts. These tasks have different denominators.

[![Compact replay found 9 of 9 errors with zero false alerts on 9 controls. Biomedical recall was 95.27% and precision was 48.10%.](docs/veridex-evaluation.svg)](docs/validation.md)

### Results by task

| Test | Result | What was tested |
|---|---|---|
| [Synthetic visual test](docs/validation.md#synthetic-visual-test) | **100% accuracy, precision and recall** across 24 verdicts. All 10 invalid claims detected, zero false alarms. | Two versions of one paper with changed artwork. Both visually dependent verdicts changed correctly. |
| [Biomedical screening replay](docs/precision-replay.md#biomedical-screening) | **95.27% recall**, **48.10% precision** | Across 2,933 sentences in 375 abstracts from the original test set, 544 of 571 annotated claim sentences appeared among 1,131 flagged sentences. |
| [Exploratory manuscript trial](docs/validation.md#exploratory-manuscript-trial) | **5/8 seeded changes detected** | Two modified papers, text only. No clean controls completed. The remaining findings lack independent grading. |

**Whole-paper accuracy and precision remain unknown for Veridex 0.1.3.** The synthetic test measured individual claims. The manuscript trial measured discovery of known changes.

### ReviewFact comment screening · 19 December 2026

Each workflow screened the same 744 comments from 155 papers. The sample contained 372 erroneous and 372 valid comments. Abstentions counted as no alert.

| [Workflow](docs/validation.md#earlier-reviewfact-screening) | Errors caught | False alerts | Accuracy | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Revised search | 92 | 26 | 58.87% | 77.97% | 24.73% |
| Single-pass screen | 131 | 39 | 62.37% | 77.06% | 35.22% |
| **Paired screen (experimental)** | **170** | **61** | **64.65%** | **73.59%** | **45.70%** |

The paired screen caught 39 more errors than the single pass and raised 22 more false alerts. [Download the counts by field](docs/reviewfact.json).

[Version 2.0 retrieval results](docs/retrieval-v2.md) and [comment prioritization](docs/validation.md#comment-prioritization) measure separate tasks.

[How to interpret the measurements](docs/validation.md) · [Blinded evaluation protocol](benchmarks/review_skill/validation/README.md) · [Run the local checks](CONTRIBUTING.md)

<a name="install"></a>

## Quick install

Choose one installation method. Install the Python dependencies once in the assistant’s environment (Python 3.10+). The local examples below require a repository checkout.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

These commands use Node.js and npx. The `-g` flag installs the skill for your user account across projects. Start a fresh session, then ask the agent to load the `veridex` skill.

**Install for Codex, Claude Code and OpenCode**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a codex claude-code opencode
```

<details>
<summary><strong>Install for one agent</strong></summary>

**Codex**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a codex
```

**OpenCode**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a opencode
```

**Hermes Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a hermes-agent
```

**Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a pi
```

**Claude Code**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a claude-code
```

**Choose a different agent interactively**

```bash
npx skills add youseefhamdi/Veridex-Skill --skill veridex
```

</details>

<details>
<summary><strong>Plugin marketplaces · Codex / Claude Code</strong></summary>

**Codex**

```bash
codex plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
codex plugin add veridex@veridex-community
```

**Claude Code** · `/veridex:veridex`

```bash
claude plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
claude plugin install veridex@veridex-community
```

</details>

<details>
<summary><strong>Manual installation and examples</strong></summary>

Use Python 3.10+ in an environment your assistant can access. These commands assume a first installation. For Claude Code, use `~/.claude/skills/` as the destination instead.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

</details>

## Try it on the public sample

[![Watch with sound · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[Watch with sound · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Transcript](docs/film.md) · [Read the synthetic study](examples/response-study.md) · [Download the interactive example](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

Open a fresh session in the cloned repository. If you installed with npx, you can also save the [sample paper](examples/response-study.md) in your workspace and adjust the path in this prompt.

```text
Use the veridex skill for an unscored author review of the public fictional
study examples/response-study.md. Ask me for the target venue before reading.
Check both rates against Table 1 and recompute the two-sided p-value.
Quote the evidence. Suggest one edit and one question for the authors.
```

<details>
<summary><strong>Try the checks without a model</strong></summary>

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

The first command flags two discrepancies in a short excerpt. The second tests three fixed objections. All three verdicts are `insufficient`, even when the model suggestion is `contradicted`. A correct calculation can support the paper while undermining the objection.

[Inspect the raw checks](examples/checks.json) · [check_criticism.py → JSON](examples/objections.json)

</details>

<details>
<summary><strong>See the denominators and the two tails of the test</strong></summary>

![The two tails beyond ±0.83 give p ≈ .41, while the fictional study reports .002.](docs/veridex-notes.svg)

**Is the response rate 32% or 41%?** Both figures use the same 32 responders. The primary analysis covers all 100 enrolled students. The secondary analysis covers 78 who completed the assessment. The abstract needs to name the group.

The reported two-sided *t*(50) = 0.83 implies *p* ≈ .41. The paper reports .002. Ask for the original output before deciding which value to correct.

</details>

## Contribute

Help translate the guides, report a reproducible issue or add a test with fictional data. Please leave private submissions out of issues and pull requests.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Attribution and license

This standalone skill adapts the original ProReviewer skill and retains its copyright notice. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Upstream MIT notice](veridex/THIRD_PARTY_NOTICES.txt)
