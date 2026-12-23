# Install or update Veridex 0.1.7

This guide covers the main branch. PDF decoding needs Linux with libseccomp (on Debian or Ubuntu, the `libseccomp2` package). Elsewhere, supply a verified text transcription and record any missing visual evidence. Assigned reviews are disabled in this build.

Choose one installation route for each agent to avoid duplicate skills.
Finish active reviews with the version that opened them. Use Python 3.11+
in the environment your agent can access.

```bash
python3 -m pip install "pydantic>=2,<3" "pymupdf>=2.3,<3"
```

## Standalone skill with npx

With Node.js and npm installed, choose the clients you use after `--agent`.
This command installs the skill for your user account from the GitHub repository.

```bash
npx skills@latest add youseefhamdi/Veridex-Skill --skill veridex --global --agent codex claude-code opencode
```

To update an existing global installation and check its version on macOS or Linux, run the following commands.

```bash
npx skills@latest update veridex --global
python3 "$HOME/.agents/skills/veridex/review_cli.py" --version
```

For a project installation, use `--project` instead of `--global` in both commands.
If the old skill came from a manual copy, use the original installation method.
Start a fresh session and ask the agent to load `veridex`.

## Codex plugin

```bash
codex plugin marketplace add https://github.com/youseefhamdi/Veridex-Skill.git
codex plugin add veridex@veridex-community
```

For an existing Git marketplace, refresh its snapshot and install the refreshed version.

```bash
codex plugin marketplace upgrade veridex-community
codex plugin add veridex@veridex-community
```

## Claude Code plugin

```bash
claude plugin marketplace add youseefhamdi/Veridex-Skill
claude plugin install veridex@veridex-community
```

For an existing marketplace, update the catalog and plugin.

```bash
claude plugin marketplace update veridex-community
claude plugin update veridex@veridex-community
```

Restart Claude Code and invoke `/veridex:veridex`.

## Local plugin pack

Download the [plugin pack](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-plugins.zip) and [SHA256SUMS](https://github.com/youseefhamdi/Veridex-Skill/raw/main/SHA256SUMS) from the same revision. Standalone users can choose the [full skill](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex.zip) or [compact skill](https://github.com/youseefhamdi/Veridex-Skill/raw/main/veridex-compact.zip).
Verify the archive against the listed digest, then extract to a fresh directory.
The pack contains both marketplace manifests, the plugin, skill sources,
license and Python dependency list. Keep the extracted directory in place.

```bash
python3 -m zipfile -e veridex-plugins.zip ./veridex-0.1.7
cd veridex-0.1.7/veridex-plugins
python3 -m pip install -r requirements.txt
python3 plugins/veridex/skills/veridex/review_cli.py --version
```

Expect `Veridex 0.1.7`. From the extracted marketplace root, choose one client.

**Codex**

```bash
codex plugin marketplace add "$PWD"
codex plugin add veridex@veridex-community
```

**Claude Code**

```bash
claude plugin marketplace add "$PWD"
claude plugin install veridex@veridex-community
```

Local marketplace snapshots do not track Git updates. Keep one source for
`veridex-community` per client. A local installation still uses your authorized
assistant for manuscript reasoning. Check permissions before opening private material.
