# Product Image Automation Pipeline

[![CI](https://github.com/OsamaHamad123/product-image-automation-pipeline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/OsamaHamad123/product-image-automation-pipeline/actions/workflows/ci.yml)
[![CodeQL](https://github.com/OsamaHamad123/product-image-automation-pipeline/actions/workflows/codeql.yml/badge.svg)](https://github.com/OsamaHamad123/product-image-automation-pipeline/actions/workflows/codeql.yml)
[![License: all rights reserved](https://img.shields.io/badge/license-all%20rights%20reserved-lightgrey)](LICENSE)

> **Finds, verifies and publishes a clean product photo for every SKU in a grocery catalogue. Gemini reads the label, the code decides, and a person reviews anything it cannot prove.**

<img src="docs/screenshots/overview.png" alt="Pipeline overview: Google Sheet, search and scoring, Gemini label reading, Laravel review, Cloudinary" width="720">

## What it does

A UAE grocery catalogue lives in a Google Sheet. For every SKU, the pipeline:

1. **Reads the row** (headers matched in English and Arabic) and parses brand, size, pack, variant and GTIN.
2. **Searches** Serper.dev Google Images and Open Food Facts with at most 4 deterministic queries.
3. **Scores every candidate** on brand, size, variant, pack and GTIN, with hard rejects for any conflict.
4. **Reads the label** of the top candidates with Gemini Vision. Timeouts, quota errors and bad answers fail closed and never approve an image.
5. **Decides**: send to a reviewer, report not found, or (only for brands where it has been switched on after an accuracy check) auto-publish. Auto-publishing is off by default.
6. **Publishes** an approved image as a square white packshot (OpenCV processing) on Cloudinary and writes the link back to the sheet through a MariaDB outbox.

Staff approve, reject with a reason code, or upload their own image in a Laravel 11 dashboard, and every correction feeds later searches.

## What I built

- The `catalog_match/` decision core: identity parsing, query plan, search providers, scoring, Gemini verification and the decision rules.
- Image processing and publishing (OpenCV, Cloudinary).
- The sheet outbox in MariaDB, with re-checks of the target row before every write, and the optional Redis write-behind worker.
- The Laravel 11 review dashboard.
- An offline evaluation harness that runs in CI with a hard gate: zero wrong auto-publishes.
- Ubuntu deployment scripts (systemd, nginx, logrotate).

**Tech stack:** Python (requests, OpenCV, NumPy/SciPy, Pillow, gspread, google-generativeai, Cloudinary SDK) ·
Serper.dev + Open Food Facts · Gemini Vision · MariaDB (task queue + sheet outbox) · optional Redis ·
Laravel 11 · pytest · GitHub Actions + CodeQL.

## Run it

- **Windows:** put `credentials.json` in the project root and run `scripts\windows\setup_and_launch.bat`. See [`docs/walkthrough.md`](docs/walkthrough.md) (in Arabic).
- **Manually:**

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # fill in the keys
python main.py --enqueue && python main.py --worker    # batch pre-search
cd dashboard && composer install && php artisan serve --port=8000
```

The environment variables are listed under [Configuration](docs/ARCHITECTURE.md#configuration). Never commit `.env` or `credentials.json`.

**Tests**

```bash
pip install -r requirements-dev.txt
pytest                 # everything that runs offline, including tests/eval
ruff check .            # lint (rules in pyproject.toml); CI runs it on every pull request
```

The tests never use the network or API keys; live-provider tests carry the `network` marker and are deselected. Tests run against the MariaDB database `automation_test`, never `automation_db`. The real-database tests in `tests/test_automation_flow.py` skip when MariaDB is unreachable. CI runs the suite against a MariaDB service container.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): how a search works, human review and corrections, publishing, the Google Sheets outbox, what runs, configuration.
- [Evaluation](docs/EVALUATION.md): the offline harness, the CI gate and the rules for switching on auto-publish.
- [Ubuntu deployment](docs/deploy_ubuntu.md) and [Windows walkthrough](docs/walkthrough.md) (in Arabic).
- [Changelog](CHANGELOG.md).

## Known limits

- The dashboard has no login and must stay on localhost.
- A dashboard search blocks the single-threaded PHP server while it runs. The per-SKU caps bound how long.
