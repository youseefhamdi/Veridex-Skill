# Contributing to Veridex

For a translation, copy README.md to README.<language>.md, translate the prose and example prompt, and add the language link to every README. Keep CLI flags, filenames and output labels intact.

For a bug report, include your Python version, client, command, expected result and a minimal fictional example. Never post unpublished papers, review logs, access tokens or private correspondence.

For code changes, run the following from the repository root on Linux with Python 3.10+ and libseccomp for the PDF worker.

```sh
python3 -m pip install -r requirements.txt pytest
python3 -m pytest -q tests
python3 examples/check_criticism.py
python3 package_skill.py
```

Include updated ZIPs and SHA256SUMS when the skill changes. Keep veridex/LICENSE identical to LICENSE. Describe which checks you ran and any remaining uncertainty in your pull request.

## Plugin distribution

Edit the source in `veridex/`. Run `python3 package_skill.py` to refresh the three ZIPs and the standalone skill under `plugins/veridex/skills/`. Remove obsolete files from the mirror when deleting or renaming source files. Run the tests before committing. Keep the portable and Claude plugin versions in sync and increment them when shipping changes so clients refresh their caches.
