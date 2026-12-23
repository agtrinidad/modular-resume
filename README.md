# Modular Resume

A proof of concept application testing the capabilities of front-of-line coding agents. Tailor every resume from one private library, with checks you can inspect.

Modular Resume runs on your own computer. You write each job, project and bullet once, then arrange them into as many resumes as you need. Your data stays in one file on your disk, and the app itself makes no network calls. Only setting it up needs the internet.

## Start it

### On Windows: double-click

1. Install [Node](https://nodejs.org/) 22 or later. It prepares the screens the first time and after an update.
2. Double-click **Modular Resume.exe** in this folder. The first start needs the internet and sets everything up. If something is missing, the window says what to do.

Your browser then opens on your documents. You can copy the program to your Desktop: it remembers where this folder is.

- **Stopping.** Close the browser tab. Modular Resume stops by itself 10 minutes after its last tab closes. "Quit Modular Resume" on the start screen or in Settings stops it at once.
- **If a tab says that Modular Resume has stopped**, keep the tab open and double-click again. The tab reconnects and unsaved changes to a document are then saved.
- **"Windows protected your PC".** The program is not signed, so Windows may show this message if you downloaded it. If you trust where you got it, choose "More info", then "Run anyway". Its source is in [launcher](launcher).

### On a Mac, on Linux, or from a terminal

You need [uv](https://docs.astral.sh/uv/) and, to build the interface once, [Node](https://nodejs.org/) 22 or later.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
uv run modular-resume
```

The app runs until you press Ctrl+C or choose Quit. Starting it again while it runs opens the running app; `--data-dir` keeps a separate library, which can run beside it.

### First steps

Import a resume you already have (PDF, DOCX, Markdown or JSON Resume), load the made-up sample, or start blank.

## Current features

- **Import** a resume and review what was found before anything is saved.
- **Edit** with a live page beside you. An edit changes only the document you are in until you choose "Update everywhere".
- **Describe a degree properly**: majors, minors, concentrations, GPA, honors and coursework have their own fields. A degree you have not finished says so in every output. You can hide a minor in one resume without changing the others.
- **Tailor** a copy to a job posting and see which of its terms your resume already shows. The app never adds a term for you.
- **Compare** two documents or versions side by side.
- **Fit** a page limit by adjusting spacing within readable limits. It suggests bullets to hide but never hides them.
- **Check** writing, layout, dates and whether the PDF's text can be read back in order. Every rule explains itself and can be dismissed. There is no score.
- **Formats** keep a layout under a name. "Graduate student" is built in, and you choose which of its settings to use.
- **Export** PDF, Markdown, plain text or JSON. Each export is kept, and the app can confirm that it still reproduces the same PDF.
- **Copy for AI** gives you Markdown to paste elsewhere, without contact details unless you ask for them. Paste the edited text back, and accept or refuse each change.
- **Back up**, restore or erase everything from Settings.

Planned: cover letters, long CVs, LinkedIn text and Word export.

## Your data

Your library lives in your user data folder, printed when the app starts. It is outside this repository. Backups are not encrypted, so store them somewhere private. The server listens only on your own machine and refuses requests from other websites.

## Limitations

- Import reads layout by rules, so check the review screen. Scanned PDFs are not supported.
- The bundled fonts do not cover Chinese, Japanese, Korean, Arabic or Hebrew.
- The checks were tuned on fictional resumes. They look at form, not at whether something is true or persuasive.
- The double-click program is for Windows only.

## Work on it

See [CLAUDE.md](CLAUDE.md) for the module rules and commands, [DESIGN.md](DESIGN.md) for the interface, and [docs/templates.md](docs/templates.md) to add a template.

## License

MIT. Bundled fonts keep their own open licenses, stored beside them. This project is independent and is not affiliated with any particular resume service.
