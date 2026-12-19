![Veridex](docs/veridex-cinema.png)

**English** · [العربية](README.ar.md) · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh-CN.md)

# Veridex

**Trace a claim to its evidence. Check whether a reviewer’s objection holds up.** Veridex is a skill for AI assistants that reads PDF, LaTeX and Markdown manuscripts. It links review notes to passages, tables and figures and records open questions in `review_log.json`.

## Quick install

Choose one installation method. Install the Python dependencies once in the assistant’s environment (Python 3.10+). The local examples below require a repository checkout.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=1.24"
```

**npx · [Agent Skills](https://skills.sh/)**

```bash
npx skills add youseefhamdi/Veridex-Skill --skill veridex
```

### Plugin marketplaces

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

## A review in 30 seconds

[![Watch with sound · MP4](docs/veridex-cinema.gif)](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4)

[Watch with sound · MP4](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-cinema.mp4) · [Read the synthetic study](examples/response-study.md) · [Download the interactive example](https://github.com/youseefhamdi/Veridex-Skill/raw/main/docs/veridex-explorer.html)

**Is the response rate 32% or 41%?** Both figures use the same 32 responders. The primary analysis covers all 100 enrolled students. The secondary analysis covers 78 who completed the assessment. The abstract needs to name the group.

The reported two-sided *t*(50) = 0.83 implies *p* ≈ .41. The paper reports .002. Ask for the original output before deciding which value to correct.

![A review in 30 seconds](docs/veridex-notes.svg)

## Manual installation and examples

Use Python 3.10+ in an environment your assistant can access. These commands assume a first installation. For Claude Code, use `~/.claude/skills/` as the destination instead.

```bash
git clone https://github.com/youseefhamdi/Veridex-Skill.git
cd Veridex-Skill
python3 -m pip install -r requirements.txt
mkdir -p "$HOME/.agents/skills"
cp -R veridex "$HOME/.agents/skills/"
```

Start a new session in the cloned repository and paste this request. The standard workflow uses your signed-in assistant. It needs shell and file access. For figures, use a host that can inspect images.

```text
Use $veridex to review examples/response-study.md. Check both rates against Table 1, recompute the two-sided p-value, cite the source lines and suggest an edit.
```

[ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) · [Compact ZIP](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip)

## Try the checks without a model

```bash
python3 veridex/review_cli.py reason_batch --input examples/response-check.jsonl
python3 examples/check_criticism.py
```

The first command flags two discrepancies in a short excerpt. The second tests three fixed objections. All three verdicts are `insufficient`, even when the model suggestion is `contradicted`. A correct calculation can support the paper while undermining the objection.

## Before sharing a manuscript

Use the synthetic sample first. For unpublished or assigned work, confirm the venue’s policy, permission and provider retention terms before opening files. The host may receive the text. `--confidential` does not encrypt files or prevent host transmission. Keep the manuscript, logs and `review.md` private. A human reviewer makes the final decision.

## How the review works

![How the review works](docs/veridex-architecture.svg)

[Skill instructions](veridex/SKILL.md) · [Host protocol](veridex/HOST.md) · [Evidence guide](veridex/EVIDENCE.md) · [Scientific checks](veridex/SCIENCE.md)

## Contribute

Help translate the guides, report a reproducible issue or add a test with fictional data. Please leave private submissions out of issues and pull requests.

[CONTRIBUTING.md](CONTRIBUTING.md) · [GitHub Issues](https://github.com/youseefhamdi/Veridex-Skill/issues)

## Attribution and license

This standalone skill adapts the original ProReviewer skill and retains its copyright notice. [UKP Lab · ProReviewer](https://github.com/UKPLab/arxiv2026-ProReviewer) · [Fang, Feng & Gurevych (2026)](https://arxiv.org/abs/2606.13349) · [Apache License 2.0](LICENSE) · [Upstream MIT notice](veridex/THIRD_PARTY_NOTICES.txt)
