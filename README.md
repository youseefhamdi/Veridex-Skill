[![Veridex. Trace each claim to its evidence.](docs/veridex-cinema.png)](https://youseefhamdi.github.io/Veridex-Skill/)

**English** · [العربية](README.ar.md) · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Veridex · Scientific peer review for AI agents

**The abstract says 41%. The results say 32%. Which number should change?**

In the [sample paper](examples/response-study.md#results), both numbers are right. The same 32 responders make up 41% of the 78 students who completed the assessment and 32% of all 100 enrolled. The review should ask the authors to name the group.

Veridex helps authors trace claims through **PDF, LaTeX and Markdown** manuscripts. Your agent reads the argument and challenges its own objections. Local Python tools check quotations, repeat calculations and record open questions.

**[Install](#install)** · [Try the sample](#try-it-on-the-public-sample) · [Watch both videos](https://youseefhamdi.github.io/Veridex-Skill/watch.html) · [Explore the results](#benchmark-results) · [Download 0.1.7](INSTALL.md#local-plugin-pack)

[![Animated sample review. Follow 32 responders through two calculations and check a reported p-value.](docs/veridex-cinema.gif)](https://youseefhamdi.github.io/Veridex-Skill/watch.html#review)

[Watch the 30-second walkthrough](https://youseefhamdi.github.io/Veridex-Skill/watch.html#review) · [Transcript](docs/film.md) · [Sample review](examples/sample-review.md) · [Interactive example](https://youseefhamdi.github.io/Veridex-Skill/veridex-explorer.html)

> [!IMPORTANT]
> Before sharing an unpublished manuscript, confirm that the venue and authors permit the proposed use of your assistant. A cloud provider may receive manuscript content. Local checks cannot guarantee confidentiality or provider retention. [Private review instructions](veridex/HOST.md#private-session-boundaries)

<a name="install"></a>

## Quick install

**[0.1.7 on main](CHANGELOG.md)** checks citations, numerical claims and [versioned visual evidence](veridex/EVIDENCE.md#visual-evidence). PDF input requires Linux and libseccomp. Other platforms can use checked text. Assigned reviews are disabled. [Archive checksums](SHA256SUMS)

Install the dependencies in the Python 3.11+ environment your assistant uses. The command-line examples below require a repository checkout.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

With Node.js and npx installed, the command below installs the skill across projects for your account. Start a fresh session after installation.

**Install for Codex, Claude Code and OpenCode**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex claude-code opencode
```

**Already installed with npx?** Finish active reviews before switching builds. Update only Veridex and start a fresh agent session.

```bash
npx skills@latest update veridex --global
```

[Install or update a plugin](INSTALL.md) · [Plugin ZIP](veridex-plugins.zip) · [Compact ZIP](veridex-compact.zip) · [Editable ZIP](veridex.zip) · [Release notes](CHANGELOG.md)

<details>
<summary><strong>Install for one agent</strong></summary>

**Codex**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex
```

**OpenCode**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent opencode
```

**Hermes Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent hermes-agent
```

**Pi Agent**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent pi
```

**Claude Code**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent claude-code
```

**Choose a different agent interactively**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex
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

Use Python 3.11+ in an environment your assistant can access. These commands assume a first installation. For Claude Code, use `~/.claude/skills/` as the destination instead.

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

Open a fresh session in a [local checkout](https://github.com/youseefhamdi/Veridex-Skill). If you installed with npx, you can also save the [sample paper](examples/response-study.md) in your workspace and adjust the path in this prompt.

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

### What a useful review looks like

[![Table 1 gives two valid rates. The shaded tails of the t distribution expose a separate discrepancy.](docs/veridex-notes.svg)](examples/sample-review.md)

**Suggested edit** — “At week four, 32 of 100 enrolled students responded (32%). Among the 78 who completed the assessment, the response rate was 41%.”

**Open question** — The paper pairs *t*(50) = 0.83 with *p* = .002. The stated two-sided test gives *p* ≈ .41. Ask for the original output before changing either number. [Inspect the calculations](examples/checks.json)

## What the agent does next

Each open question determines what the agent reads next. A disputed percentage sends it to the study population in Methods. A claim about a figure sends it to the panel, axis labels and caption. Before drafting the report, it reopens the cited evidence and tries to disprove each criticism.

| Research task | A request to give Veridex |
| --- | --- |
| **Before submission** | Trace the main claim to the exact table cells. Check units, sample sizes and uncertainty. |
| **Reviewer response** | Find the strongest evidence for and against the reviewer’s objection. Draft a reply with citations. |
| **Revision check** | Compare both drafts. Which requests are resolved, and which still need data? |

The pilot stores checkpoints in a protected local database and exports revision-specific Markdown when authorized. In the legacy workflow a completed review gives you **`review.md`** to read and **`review_log.json`** to inspect the claims, evidence and unresolved questions. Public sessions also record the investigation in **`steps.md`**.

![How the review works](docs/veridex-architecture.svg)

[Skill instructions](veridex/SKILL.md) · [Host protocol](veridex/HOST.md) · [Evidence guide](veridex/EVIDENCE.md) · [Scientific checks](veridex/SCIENCE.md)

### Full reviews and revision handoffs

The [optional SQLite pilot](veridex/PILOT.md) records the venue, track, cycle and paper type. When an appendix changes the population, the pilot reopens relevant comparisons. Use private POSIX storage for the pilot. Confidential sessions disable delegation and external search.

For full contract reviews, run `proofread --output` and `proofread --reply` after the decision and before export. Follow the [host checkpoints](veridex/HOST.md#full-review-checkpoints). Finish active sessions with the installation that created them. If a plugin manager shows legacy 3.0.0, select [v0.1.7](CHANGELOG.md) explicitly for new reviews.

## Benchmark results

### Six fields, 12 papers, 48 synthetic statements

An **experimental checker** evaluated four statements per arXiv paper. It got **45 of 48 right**. A false alert, a missed error and one undecided case account for the other three. These results describe a research prototype separate from the v0.1.4 package.

[![Correct out of eight per field. Engineering 7, AI 7, Security 8, Computer Science 8, Physics 8, Mathematics 7.](docs/six-fields.png)](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields)

**[Watch the 24-second results video](https://youseefhamdi.github.io/Veridex-Skill/watch.html#fields)** · [Transcript and methods](benchmarks/review_skill/six-field/README.md) · [Download counts](benchmarks/review_skill/six-field/results.json)

| Measure | Previous checker | Experimental checker | What counts |
|---|---:|---:|---|
| Precision | 22/23 (95.65%) | **23/24 (95.83%)** | Correct alerts among all alerts |
| Strict accuracy | 44/48 (91.67%) | **45/48 (93.75%)** | Correct judgments among all cases, including abstentions in the denominator |
| Recall | 22/24 (91.67%) | **23/24 (95.83%)** | Planted errors detected |

Wording mattered. The checker got **24/24** literal statements and negations right, compared with **21/24** paraphrases. Only two papers represented each field, and the labels lack independent expert grading. **Whole-paper precision and accuracy remain unknown.**

After seeing the failures, we changed how the prototype reads grouped digits and angles. The [development replay](benchmarks/review_skill/six-field/post-study.json) reached 47/48 on those same cases. It needs a fresh test.

### Other evaluations

| Task | Outcome | Scope |
|---|---|---|
| [Compact package](benchmarks/review_skill/synthetic-fields/README.md) | 9/9 planted errors caught, 0/9 false alerts, 6 requests excluded | 24 short synthetic comments |
| [Visual checks](docs/validation.md#synthetic-visual-test) | 24/24 verdicts correct | Two renderings of one synthetic paper |
| [Manuscript review](docs/validation.md#exploratory-manuscript-trial) | 5/8 planted changes found | Two modified papers, no completed clean controls |

<details>
<summary><strong>Earlier ReviewFact screening on 744 comments</strong></summary>

Each workflow screened the same 744 comments from 155 papers. The sample contained 372 erroneous and 372 valid comments. Abstentions counted as no alert.

| [Workflow](docs/validation.md#earlier-reviewfact-screening) | Errors caught | False alerts | Accuracy | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Revised search | 92 | 26 | 58.87% | 77.97% | 24.73% |
| Single-pass screen | 131 | 39 | 62.37% | 77.06% | 35.22% |
| **Paired screen (experimental)** | **170** | **61** | **64.65%** | **73.59%** | **45.70%** |

The paired screen caught 39 more errors than the single pass and raised 22 more false alerts. [Download the counts by field](docs/reviewfact.json).

[Version 2.0 retrieval results](docs/retrieval-v2.md) and [comment prioritization](docs/validation.md#comment-prioritization) measure separate tasks.

[How to interpret the measurements](docs/validation.md) · [Blinded evaluation protocol](benchmarks/review_skill/validation/README.md) · [Run the local checks](CONTRIBUTING.md)

</details>

## Contribute

Help translate the guides, report a reproducible issue or add a test with fictional data. Please leave private submissions out of issues and pull requests.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Contributors

[OpenAI Codex](https://github.com/openai/codex) contributed to the benchmark tools, automated tests, documentation and plugin packaging.

## Attribution and license

This standalone skill adapts the original ProReviewer skill and retains its copyright notice. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Upstream MIT notice](veridex/THIRD_PARTY_NOTICES.txt)
