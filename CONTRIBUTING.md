# Contributing

Issues and pull requests are welcome.

- **Bugs:** open an issue with what you ran (`azd up`, a script, a demo step), what you expected, and the output.
  Remove tenant, subscription and user identifiers from logs before posting.
- **Ideas:** open an issue first for anything larger than a fix, so we can agree on the approach.
- **Pull requests:** keep them small, one topic each, with conventional commit messages (`feat:`, `fix:`, `docs:`).
  Run the unit tests before submitting:
  ```bash
  uv run --no-project --with-requirements orchestrator/requirements.txt --with pytest pytest orchestrator/tests -q
  ```
- **House rules** (they're part of what the demo shows): no credentials in code, images or environment variables;
  the AI never approves its own work; the demo company stays fictional, so no real brands, people or customer data.

By contributing you agree that your contributions are licensed under the MIT License and that you follow the
[Code of Conduct](CODE_OF_CONDUCT.md).
