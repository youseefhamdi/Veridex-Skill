# Build the Veridex film

Run these commands from this directory with Node.js, npm, Python 3, NumPy and FFmpeg installed.

```sh
npm ci
python3 figures.py
python3 score.py
npm run cover
npm run render
bash preview.sh
```

To use an installed Chrome browser, run `npm run render -- --browser-executable=/usr/bin/google-chrome` for the render step. The composition produces a 30-second 1920 × 1080 film at 24 fps. The preview script converts it to an 8 fps looping GIF. The cover, five SVG figures and both video outputs go in [docs](../docs/).

Check the [fictional study](../examples/sample-review.md), [compact trial](../benchmarks/review_skill/synthetic-fields/README.md) and [biomedical replay](../docs/precision-replay.md) before editing the numbers. Keep the [transcript](../docs/film.md) and [review notes](REVIEW.md) in sync.

## Six-field research video

From the repository root, run `python3 media/fields.py` with Pillow 10.2,
FFmpeg with libx264 and the Debian Lato and DejaVu fonts installed.
The script generates the 24-second silent video and PNG chart from
[the recorded judgments](../benchmarks/review_skill/six-field/results.json).
The [transcript](../benchmarks/review_skill/six-field/README.md) includes
the study scope and limitations.
