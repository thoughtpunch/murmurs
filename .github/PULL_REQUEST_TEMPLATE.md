## Summary
Describe what changed and why.

## Checklist
- [ ] Synthetic tests added/updated (no real voice memos or personal data)
- [ ] `uv run ruff check src tests` passes
- [ ] `uv run pytest --cov=src/murmurs --cov-branch --cov-report=term-missing` passes with 100% coverage
- [ ] `python3 -m unittest discover -s tests -v` passes
- [ ] Documentation / `CHANGELOG.md` updated if user-facing behavior changed
