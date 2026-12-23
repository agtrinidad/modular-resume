# Adding a template

A template decides how a document looks on paper. It is a folder with a small settings file, the fonts it uses, and one file written in [Typst](https://typst.app/docs), a typesetting language. You do not need to change any Python.

If you have not used Typst before, copy `templates/classic` and change it a little at a time. The [Typst tutorial](https://typst.app/docs/tutorial) takes about an hour.

## The folder

```
templates/
  my-template/
    manifest.json     name, version and limits
    template.typ      the layout
    fonts/            every font file it uses, with their licenses
```

The app reads this folder each time it renders, so saved edits to `template.typ` show up on the next preview. Restart the app after adding or replacing a font.

Everything must be inside the folder. System fonts, files elsewhere on the computer and Typst packages from the internet are not available. This keeps the result the same on every computer, and lets each export store a complete copy of its template.

## manifest.json

```json
{
  "id": "my-template",
  "version": "1.0.0",
  "name": "My Template",
  "description": "One sentence shown when choosing a template.",
  "document_types": ["resume", "cv"],
  "fonts": ["PT Serif"],
  "layout_minimums": { "font_size_pt": 9, "margin_x_in": 0.5 }
}
```

- `id` must be unique. Documents store it, so do not change it later.
- Raise `version` whenever the layout changes.
- `fonts` lists the families a person can choose. A document that asks for another font is refused with an explanation. Do not list fonts that only fill gaps (see "Fallback fonts").
- `layout_minimums` is how far "Fit to page" may go. It accepts any number from `LayoutSettings` in `backend/modular_resume/schema/document.py`. A setting you leave out uses the normal default as its minimum, so it is never reduced below that.

A folder with a damaged manifest is skipped, and the reason is written to the log.

## The data

The document arrives as JSON text. Start every template with:

```typst
#let input = json(bytes(sys.inputs.data))
#let doc = input.document
#let lay = doc.layout
```

The shape is `RenderInput` in the schema. The main parts are:

| Value | Contents |
|---|---|
| `doc.type` | `resume`, `cv`, `cover_letter` or `linkedin` |
| `lay` | paper, font, sizes, spacing, margins and `date_format` |
| `doc.profile` | `name`, `headline`, `email`, `phone`, `location`, `links`; or `none` |
| `doc.sections` | list of sections, each with a `title`, `kind` and `condensed` |
| `section.entries` | jobs and degrees: facts in `entry.content`, plus `entry.bullets` |
| `section.bullets`, `.texts` | print `.text`, which already has the chosen wording |
| `section.skills` | `content.label` and `content.items` |
| `doc.letter` | recipient, date, salutation, paragraphs and closing; or `none` |

Text that was left blank is `""`. A missing date, profile or letter is `none`. Check for both, or an unfinished document will show stray commas and gaps. A date may have a year and no month: print only the year.

## User text is never source

Print user text as a value:

```typst
#text(weight: "bold", entry.content.title)
```

Typst prints a string exactly as it is, so a title such as `C# *lead* $5M` is safe. Never pass user text to `eval`, never use `eval(..., mode: "markup")` to allow bold or italics, and never build a `.typ` file from it. Otherwise a document could run code or fail to open.

Only make a link when the address starts with `http://`, `https://` or `mailto:`. The `live` function in Classic does this.

## Mark the end

Finish the file with this line. The app uses it to measure how full the page is:

```typst
#context [#metadata((page: here().page(), y: here().position().y / 1pt)) <document-end>]
```

## Let people click the page

Optional. In the preview, a click opens the field that printed the text. Classic does this with `mark(item_id, field)` just before each piece of text, and lists the marks in the last line of the file. Copy both. Leave no space before `<spot>`: it would print in the middle of a line. A template without marks works, but clicks do nothing.

## Details that are easy to miss

- **Spacing.** Use the numbers in `lay`. "Fit to page" works by changing them, so a fixed size in the template cannot be reduced.
- **Page breaks.** `block(sticky: true, ...)` keeps a heading with the next line. Do not make the last line of an entry sticky, or a list of short entries moves to the next page as a whole.
- **Long words.** Typst does not break a long address by itself. Classic's `break-long` does.
- **Missing characters.** The app checks every font in the folder first and refuses text none of them can draw. Classic covers Latin (including Vietnamese), Greek, Cyrillic and common symbols. It has no Arabic, Hebrew, Chinese, Japanese or Korean.
- **Reading order.** Software that reads resumes follows the order of the source. Write things in the order a person should read them, and avoid `place` for text.

## Fallback fonts

A name such as "Nguyễn" needs letters that PT Serif does not have. Classic lists other fonts after the main one, and Typst uses them only for characters the earlier fonts lack:

```typst
#set text(font: (lay.font, "Noto Serif", "Noto Sans Symbols", "Noto Sans Symbols 2"),
  top-edge: 1.039em, bottom-edge: -0.286em)
```

The two edges are the main font's own ascender and descender. Write them as numbers. With `"ascender"` and `"descender"`, a line with a fallback letter grows taller and pushes everything below it down.

| Files in `classic/fonts` | Source | License |
|---|---|---|
| `PT_Serif-Web-*` | PT Serif | `OFL.txt` |
| `NotoSerif-*` | notofonts/latin-greek-cyrillic | `OFL-NotoSerif.txt` |
| `NotoSansSymbols*` | notofonts/symbols | `OFL-NotoSansSymbols.txt` |

The Noto files are the complete, unmodified `unhinted/ttf` builds from the `notofonts/notofonts.github.io` repository on GitHub (commit `fbe71b8`). Only the symbol file names were changed, by adding `-Regular` where it was missing.

Classic also has a short list named `whole`: letters such as "ế" that PT Serif could only build from two pieces, which would not copy correctly out of the PDF. Those always come from Noto Serif.

Each export stores a copy of the template, so keep fonts to the styles you use.

## Check it

```
uv run pytest tests/unit/render
```

`test_render_geometry.py` holds Classic to measurements from a reference PDF. If you edit Classic and it fails, correct the template and leave the numbers alone. For a new template, try an empty document, a six-page CV, A4 paper and a very long web address.
