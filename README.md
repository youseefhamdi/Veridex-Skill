![Veridex](docs/veridex-cinema.png)

**English** · [العربية](README.ar.md) · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Agentic peer review for scientific papers

**Veridex turns your AI assistant into a scientific reviewer.** It traces claims to tables and figures, reruns calculations and challenges its own objections before drafting a report. Works with PDF, LaTeX and Markdown.

**[Watch the 30-second demo](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)** · **[Read the sample review](examples/sample-review.md)** · **[Install](#install)** · [skills.sh](https://skills.sh/youseefhamdi/veridex-skill/veridex)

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

A completed review gives you **`review.md`** to read and **`review_log.json`** to inspect the claims, evidence and unresolved questions. Public sessions also record the investigation in **`steps.md`**.

<details>
<summary><strong>How the review works</strong></summary>

![How the review works](docs/veridex-architecture.svg)

[Skill instructions](veridex/SKILL.md) · [Host protocol](veridex/HOST.md) · [Evidence guide](veridex/EVIDENCE.md) · [Scientific checks](veridex/SCIENCE.md)

</details>

<a name="install"></a>

## Review a disputed claim

Run `reason --deep` to trace each clause to source passages, then examine
alternative evidence for claims that received no alert. The [advanced workflow](veridex/DEEP.md)
covers table coordinates, optional OCR, local encoders, independent review
packets, recovery and held-out calibration. The published ReviewFact numbers
describe the earlier workflow. No new review accuracy is implied by this release.

## Quick install

Choose one installation method. Install the Python dependencies once in the assistant’s environment (Python 3.10+). The local examples below require a repository checkout.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

These commands use Node.js and npx. The `-g` flag installs the skill for your user account across projects. Start a fresh session, then ask the agent to load the `veridex` skill.

**Install for all four agents · OpenCode, Hermes Agent, Pi Agent, Claude Code**

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex -g -a opencode hermes-agent pi claude-code
```

<details>
<summary><strong>Install for one agent</strong></summary>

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

[Watch with sound · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Read the synthetic study](examples/response-study.md) · [Download the interactive example](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

Open a fresh session in the cloned repository. If you installed with npx, you can also save the [sample paper](examples/response-study.md) in your workspace and adjust the path in this prompt.

```text
Use the veridex skill to review examples/response-study.md.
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

![A review in 30 seconds](docs/veridex-notes.svg)

**Is the response rate 32% or 41%?** Both figures use the same 32 responders. The primary analysis covers all 100 enrolled students. The secondary analysis covers 78 who completed the assessment. The abstract needs to name the group.

The reported two-sided *t*(50) = 0.83 implies *p* ≈ .41. The paper reports .002. Ask for the original output before deciding which value to correct.

</details>

## Contribute

Help translate the guides, report a reproducible issue or add a test with fictional data. Please leave private submissions out of issues and pull requests.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Attribution and license

This standalone skill adapts the original ProReviewer skill and retains its copyright notice. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Upstream MIT notice](veridex/THIRD_PARTY_NOTICES.txt)
