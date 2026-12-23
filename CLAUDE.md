# Working agreement

Read `DESIGN.md` before touching the interface, and the rules (R-01 onward) in `docs/antislop.md` before writing UI, copy or comments. That file is a pinned reference: apply its rules while building, and skip its install wizard, pointer block and mode questions.

- `backend/modular_resume/schema`, `interfaces.py`, `registry.py` and `api/app.py` are the shared contract. Change them only on purpose, and rerun `npm --prefix frontend run types` afterwards.
- Modules depend on `schema` and `interfaces`, never on each other's internals.
- Importers, exporters and check rules are discovered by `registry.discover`: one file with `PLUGIN` or `PLUGINS`.
- User text reaches Typst only through `sys_inputs` JSON. Never build Typst source from it.
- `evidence_note` and tags never appear in a `ResolvedDocument` or any shared export.
- Fixtures are fictional. Use `example.com` addresses and 555-01xx phone numbers. Never commit a real resume.
- Messages in `InvalidInputError` are shown to users: say what happened and what to do.
- Comments explain why, not what. Keep files small and single-purpose.

Commands (from the repo root):
- `uv run pytest -n 4` , `uv run ruff check .` , `uv run mypy`
- `npm --prefix frontend run check|test|build|e2e|e2e:real` (the last one needs the virtual environment active and a built interface)
- `uv run modular-resume` serves the built interface
