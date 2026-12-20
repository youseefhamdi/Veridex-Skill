# Build the Veridex film

Run these commands from this directory with Node.js, npm, Python 3, NumPy and FFmpeg installed.

```sh
npm ci
python3 score.py
npm run render
bash preview.sh
```

To use an installed Chrome browser, run `npm run render -- --browser-executable=/usr/bin/google-chrome` for the render step. The composition produces a 30-second 1920 × 1080 film at 24 fps. The preview script converts it to an 8 fps looping GIF. Both outputs go in [docs](../docs/).

Before changing the numbers in `index.jsx`, check the [validation record](../docs/validation.md). Keep the fictional study, release checks, visual test and biomedical screening results separate. Update the [transcript](../docs/film.md) and [evaluation figure](../docs/veridex-evaluation.svg) with each revision.
