# Veridex

Review scientific manuscripts and check reviewer objections against quoted
evidence, tables, figures and calculations. Install the Python dependencies
in the environment your assistant uses.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

After installing the plugin, open a fresh session. Ask Codex to use Veridex
or invoke `/veridex:veridex` in Claude Code. Try this with a public manuscript.

> Trace the main claim to its table cells. Check the denominator and
> uncertainty. Report one supported finding and one unresolved question.

Only share material with an authorized host. The agent reads the manuscript
and the Python tools run locally. Read the [workflow](skills/veridex/SKILL.md)
and [installation guide](https://github.com/youseefhamdi/Veridex-Skill/blob/main/INSTALL.md).
