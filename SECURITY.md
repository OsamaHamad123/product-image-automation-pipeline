# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Report it privately through GitHub's [private vulnerability reporting](https://github.com/OsamaHamad123/product-image-automation-pipeline/security/advisories/new)
(Security tab, "Report a vulnerability"). Include the affected file or endpoint, steps to reproduce, and the impact you expect.

You can expect an acknowledgement within 5 working days and a status update after the report has been triaged.

## Scope

- The Python pipeline in this repository and its CLI bridge.
- The Laravel review dashboard in `dashboard/`.
- The deployment files in `deploy/`.

Third-party services the pipeline calls (Google Sheets, Serper.dev, Open Food Facts, Gemini, Cloudinary) are out of scope;
report issues with them to their vendors.

## Secrets

No keys or credentials belong in this repository. Configuration is read from `.env` (see `.env.example`), which is
ignored by git. If you find a secret in the history, report it as above.
