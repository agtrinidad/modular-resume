// Input: sys.inputs.data, a RenderInput as JSON. User text is only ever a string value.
#let input = json(bytes(sys.inputs.data))
#let doc = input.document
#let lay = doc.layout
#let base = lay.font_size_pt * 1pt
#let natural = 1.325em // PT Serif ascent + descent: one single-spaced line

#let months = ("January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December")
#let show-date(d) = {
  if d == none { return "" }
  let y = str(d.year)
  if d.month == none or lay.date_format == "yyyy" { return y }
  let m = months.at(d.month - 1)
  if lay.date_format == "month_yyyy" { m + " " + y }
  else if lay.date_format == "mon_yyyy" { m.slice(0, 3) + " " + y }
  else { (if d.month < 10 { "0" } else { "" }) + str(d.month) + "/" + y }
}
#let show-range(r) = {
  let last = if r.present { "Present" } else { show-date(r.end) }
  (show-date(r.start), last).filter(x => x != "").dedup().join(" - ")
}
#let filled(items) = items.filter(x => x != none and x != "")
// Only these schemes become live links; anything else prints as plain text.
#let live(url, body) = {
  if url.starts-with("https://") or url.starts-with("http://") or url.starts-with("mailto:") {
    link(url, body)
  } else { body }
}
#let short(url) = url.replace(regex("^(https?://)?(www\.)?"), "").trim("/", at: end)

#let author = if doc.profile != none { doc.profile.name } else { "" }
#let kind-name = (resume: "Resume", cv: "CV", cover_letter: "Cover Letter").at(doc.type, default: "Document")
#set document(title: filled((author, kind-name)).join(" "), author: author)
#set page(
  paper: lay.paper,
  margin: (
    x: lay.margin_x_in * 1in,
    y: lay.margin_y_in * 1in,
  ),
)
// Kerning and ligatures are off so line widths match word-processor output.
#set text(font: lay.font, size: base, lang: "en", hyphenate: false, kerning: false,
  ligatures: false, top-edge: "ascender", bottom-edge: "descender")
#set par(leading: (lay.line_spacing - 1) * natural, spacing: (lay.line_spacing - 1) * natural,
  justify: false, linebreaks: "simple")
#set block(spacing: (lay.line_spacing - 1) * natural)

// A gap is one blank line set at the chosen size, as in a word processor.
#let gap(size) = v(size * 1pt * 1.325, weak: false)

#show heading: it => block(sticky: true, below: 0pt, above: 0pt,
  text(size: base + 1pt, weight: "bold",
    underline(offset: 1pt, stroke: 0.5pt, evade: false, upper(it.body))))

#let bullet(body) = block(breakable: true, grid(
  columns: (18.7pt, 1fr), h(1.1pt) + sym.bullet, body))

#let bullet-text(b) = b.text + if b.origin != "" { " (" + b.origin + ")" }

#let entry(e, condensed) = {
  let c = e.content
  let place = filled((c.organization, c.location)).join(", ")
  let role = c.title + if c.descriptor != "" { " (" + c.descriptor + ")" }
  let dates = show-range(c.dates)
  if condensed {
    grid(columns: (1fr, auto), column-gutter: 12pt,
      filled((strong(c.organization), role)).join(", "), dates)
    return
  }
  let first = if c.organization != "" {
    strong(c.organization) + if c.location != "" { ", " + c.location }
  } else { strong(role) }
  block(sticky: true, grid(columns: (1fr, auto), column-gutter: 12pt, live(c.url, first), dates))
  if c.organization != "" and role != "" { block(sticky: e.bullets.len() > 0, role) }
  if c.scope_line != "" { block(emph(c.scope_line)) }
  for d in c.details { block(d) }
  for b in e.bullets { bullet(bullet-text(b)) }
}

#let header(p) = {
  align(center, {
    block(text(size: base * 2, weight: "bold", p.name))
    if p.headline != "" { block(p.headline) }
    let parts = filled((p.location, p.email, p.phone)).map(x =>
      if x == p.email { link("mailto:" + x, x) } else { x })
    let links = p.links.map(l => live(l.url, if l.label != "" { l.label } else { short(l.url) }))
    let all = parts + links
    if all.len() > 0 { block(all.join(" | ")) }
  })
  block(height: 0.75pt, place(dx: -1.5pt, dy: 0.375pt, line(length: 100% + 3pt, stroke: 0.75pt)))
}

#let letter(l) = {
  if l.date_text != "" { block(l.date_text); gap(base / 1pt) }
  for r in l.recipient_lines { block(r) }
  if l.recipient_lines.len() > 0 { gap(base / 1pt) }
  if l.salutation != "" { block(l.salutation); gap(base / 1pt) }
  for p in l.paragraphs { block(p); gap(base / 1pt) }
  block(l.closing)
  gap(base * 2 / 1pt)
  block(author)
}

#if doc.profile != none { header(doc.profile) }
#for s in doc.sections {
  gap(lay.section_spacing_pt)
  if s.title != "" { heading(level: 1, s.title) }
  for (i, e) in s.entries.enumerate() {
    if i > 0 and not s.condensed { gap(lay.entry_spacing_pt) }
    entry(e, s.condensed)
  }
  for b in s.bullets { bullet(bullet-text(b)) }
  for t in s.texts { block(t.text) }
  // The reference layout leaves room for a rule after plain-text sections.
  if s.texts.len() > 0 { v(0.75pt) }
  for k in s.skills {
    block(if k.content.label != "" { strong(k.content.label + ": ") } + k.content.items.join(", "))
  }
}
#if doc.letter != none { gap(lay.section_spacing_pt); letter(doc.letter) }
#context [#metadata((page: here().page(), y: here().position().y / 1pt)) <document-end>]
