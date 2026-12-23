# Modular Resume

Tailor every resume from one private library, with checks you can inspect.

Modular Resume runs on your own computer. You write each job, project and bullet once, then arrange them into as many resumes as you need. Your data stays in one file on your disk, and the app makes no network calls.

## Start it

You need [uv](https://docs.astral.sh/uv/) and, to build the interface once, [Node](https://nodejs.org/) 22 or later.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
uv run modular-resume
```

Your browser opens on the start screen. Import a resume you already have (PDF, DOCX or JSON Resume), load the made-up sample, or start blank.

## What it does today

- **Import** a resume and review what was found before anything is saved.
- **Edit** with a live page beside you. An edit changes only the document you are in until you choose "Update everywhere".
- **Fit** a page limit by adjusting spacing within readable limits. It suggests bullets to hide but never hides them.
- **Check** writing, layout, dates and whether the PDF's text can be read back in order. Every rule explains itself and can be dismissed. There is no score.
- **Export** PDF, Markdown, plain text or JSON. Each export is kept, and the app can confirm that it still reproduces the same PDF.
- **Copy for AI** gives you Markdown to paste elsewhere, without contact details unless you ask for them.
- **Back up**, restore or erase everything from Settings.

Planned next: tailoring to a job posting, comparing versions, bringing edited Markdown back in, cover letters, long CVs, LinkedIn text and Word export.

## Your data

Your library lives in your user data folder, printed when the app starts. It is outside this repository. Backups are not encrypted, so store them somewhere private. The server listens only on your own machine and refuses requests from other websites.

## Limits worth knowing

- Import reads layout by rules, so check the review screen. Scanned PDFs are not supported.
- The bundled fonts do not cover Chinese, Japanese, Korean, Arabic or Hebrew.
- The checks were tuned on fictional resumes. They look at form, not at whether something is true or persuasive.

## Work on it

See [CLAUDE.md](CLAUDE.md) for the module rules and commands, [DESIGN.md](DESIGN.md) for the interface, and [docs/templates.md](docs/templates.md) to add a template.

## License

MIT. Bundled fonts keep their own open licenses, stored beside them. This project is independent and is not affiliated with VMock or any other resume service.
