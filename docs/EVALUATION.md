# Evaluation

Back to the [README](../README.md). The pipeline stages are described in [ARCHITECTURE.md](ARCHITECTURE.md).

Changes to image choice are measured, not assumed.

- **Offline harness** (`pytest tests/eval`). Runs in CI with no network, keys or database.
  - 63 realistic UAE SKUs (370 candidates) are replayed through the engine. Candidate images are synthetic, and the vision-model answers come from a recorded cassette.
  - Metrics: auto-publish precision and wrong-auto rate, correct-pick rate, preselect precision, review rate, false NOT_FOUND rate, pool recall, and how often each rule rejected a correct image.
  - The v1 baseline (`tests/eval/fixtures/baseline_v1.json`, kept as data after the v1 engine was removed) picked the right image for 39.7% of SKUs and auto-published a wrong one for 55.6%.
  - The v2 gate (`tests/eval/test_eval_v2_gate.py`) requires:
    - zero wrong auto-publishes;
    - auto-publish precision of at least 0.98;
    - correct-pick of at least 0.85, and at least v1 + 0.25;
    - no correct image rejected by a quality rule;
    - false NOT_FOUND of at most 5%;
    - no auto picks while Gemini is down;
    - at most 4 queries and 2 VLM calls per SKU.
- **Scorecard:** `python scripts/eval_report.py --engine v2` (or `--scenario gemini_down`; `--stored original` prints the recorded v1 baseline, and `--engine v1` stops with an error).
- **Real golden set** (owner's machine, with keys):
  1. `python scripts/eval_record.py --rows 2-201` records providers, image blobs and Gemini verdicts. It never writes to the sheet.
  2. Staff fill the `label` column of the exported `labels.csv` with one of: `correct_exact`, `wrong_variant`, `wrong_size`, `wrong_pack`, `wrong_brand`, `wrong_product`, `not_packshot` or `unusable`.
  3. `--import-labels` brings the labels back in, and the set replays offline with `eval_report.py --golden ... --cassette ...`.
- **Live dry run** before switching the live sheet: `python scripts/smoke_live.py --rows 2-31 --dry-run`.

Auto-publish is turned on for a brand or category only when both hold:

- the real golden set shows ACCEPT precision of at least 98%, with a Wilson lower bound of at least 95%;
- two weeks of reviews show at most 2% wrong among the picks that would have been auto-published.
