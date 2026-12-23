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
// Only web and mail addresses become live links; anything else prints as plain text.
// "example.com/me" counts as a web address. Typst refuses very long links.
#let live(url, body) = {
  let bare = url.contains(regex("^[\w-]+(\.[\w-]+)+(/\S*)?$"))
  if url.len() > 2000 { body }
  else if url.contains(regex("(?i)^(https?://|mailto:)\S+$")) { link(url, body) }
  else if bare { link("https://" + url, body) }
  else { body }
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
#let column = (us-letter: 612pt, a4: 595.28pt).at(lay.paper) - lay.margin_x_in * 2in
// A word wider than its line, such as a long address, may break anywhere. An empty
// box allows the break without adding a character to copied text.
#let break-long(width, body) = {
  show regex("\S{30,}"): it => context {
    if measure(it).width <= width { it } else { it.text.clusters().join(box()) }
  }
  body
}
// Later fonts only supply characters the first one lacks. The line edges are PT Serif's own
// ascender and descender, written out so that a taller fallback font cannot stretch a line.
// PT Serif would build the letters in `whole` from a base and a separate accent, which then
// copy as garbage. They come from Noto Serif, which has each as one character.
#let whole = "ǗǘǺǻǼǽǾǿ΅ΏḈḉḖḗḮḯṌṍṒṓẂẃẤấẮắẾếỐố"
#set text(font: ((name: lay.font, covers: regex("[^" + whole + "]")), "Noto Serif", "Noto Sans Symbols", "Noto Sans Symbols 2"),
  size: base, lang: "en", hyphenate: false, kerning: false, ligatures: false,
  top-edge: 1.039em, bottom-edge: -0.286em)
#set par(leading: (lay.line_spacing - 1) * natural, spacing: (lay.line_spacing - 1) * natural,
  justify: false, linebreaks: "simple")
#set block(spacing: (lay.line_spacing - 1) * natural)

// A gap is one blank line set at the chosen size, as in a word processor.
#let gap(size) = v(size * 1pt * 1.325, weak: false)

#show heading: it => block(sticky: true, below: 0pt, above: 0pt,
  text(size: base + 1pt, weight: "bold",
    underline(offset: 1pt, stroke: 0.5pt, evade: false, upper(it.body))))

#let bullet(body) = block(breakable: true, grid(
  columns: (18.7pt, 1fr), h(1.1pt) + sym.bullet, break-long(column - 18.7pt, body)))

#let bullet-text(b) = b.text + if b.origin != "" { " (at " + b.origin + ")" }

// Records where a field starts, so a click on the preview can find it. Prints nothing.
#let mark(item, field, section: none) = [#metadata((item: item, section: section, field: field))<spot>]

// Text on the left, a date or place on the right. `low` lines the right side up with the last
// line of a long name: beside the first line, software would read it in the middle of the name.
#let sided(item, body, field, value, low: false) = context grid(
  columns: (1fr, auto), column-gutter: 12pt, align: if low { bottom } else { auto },
  break-long(column - measure(value).width - 12pt, body),
  if low { place(top, mark(item, field)) } else { mark(item, field) } + value)

// Wording about degrees comes ready in `e.printed`. Building it here could contradict the text export.
#let entry(e, s) = {
  let c = e.content
  let id = e.item_id
  let dates = filled((e.printed.before_date, show-range(c.dates), e.printed.after_date)).join(" ")
  let names = (("organization", c.organization), ("title", e.printed.title))
  if s.title_first { names = names.rev() }
  names = names.filter(((_, value)) => value != "")
  if s.condensed {
    let bold = if s.title_first and e.printed.title != "" { "title" } else { "organization" }
    let parts = names.map(((field, value)) => if field == bold { strong(value) } else { value })
    if s.condensed_location { parts.push(c.location) }
    sided(id, mark(id, bold) + live(c.url, filled(parts).join(", ")), "dates", dates,
      low: s.title_first or s.condensed_location)
  } else {
    // Sticky lines stay with what follows. The last line of an entry must not be sticky, or
    // a list of one-line entries would move to the next page as a whole.
    let more = (c.scope_line != "" or e.printed.lines.len() > 0 or c.details.len() > 0
      or e.bullets.len() > 0)
    let row(n, apart, side) = {
      let (field, value) = names.at(n, default: ("title", ""))
      // The place belongs to the organization, on whichever line that is.
      let place = if not apart and c.location != "" and (field == "organization" or names.len() < 2) {
        if value != "" { ", " } + c.location
      }
      let body = mark(id, field) + if n == 0 { live(c.url, strong(value) + place) } else { value + place }
      block(sticky: more or n + 1 < names.len(), if side == none { body } else {
        sided(id, body, ..side, low: apart or s.title_first)
      })
    }
    let rows(apart) = {
      let when = ("dates", dates)
      if names.len() > 0 or c.location != "" or dates != none {
        row(0, apart, if apart { ("location", c.location) } else { when })
      }
      if names.len() > 1 { row(1, apart, if apart and dates != none { when }) }
    }
    // One name with a place and dates stays on one line: a second would be empty on the left.
    let two-sided = (lay.location_place == "right" and c.location != ""
      and (names.len() > 1 or names.len() == 1 and dates == none))
    if two-sided {
      // A place too long for the right side goes back beside the organization.
      context rows(measure(c.location).width <= column * 0.4)
    } else { rows(false) }
    if c.scope_line != "" { block(mark(id, "scope_line") + emph(c.scope_line)) }
    for (n, l) in e.printed.lines.enumerate() { block(mark(id, "study." + str(n)) + l) }
    for d in c.details { block(mark(id, "details") + d) }
    for b in e.bullets { bullet(mark(b.item_id, "text") + bullet-text(b)) }
  }
}

#let header(p) = {
  align(center, {
    let at(field) = mark("profile", field)
    if p.name != "" { block(text(size: base * 2, weight: "bold", at("name") + p.name)) }
    if p.headline != "" { block(at("headline") + p.headline) }
    let parts = ("location", "email", "phone").filter(f => p.at(f) != "").map(f =>
      at(f) + if f == "email" { link("mailto:" + p.email, p.email) } else { p.at(f) })
    let links = p.links.map(l =>
      at("links") + live(l.url, if l.label != "" { l.label } else { short(l.url) }))
    let all = parts + links
    if all.len() > 0 { block(all.join(" | ")) }
  })
  block(height: 0.75pt, place(dx: -1.5pt, dy: 0.375pt, line(length: 100% + 2.25pt, stroke: 0.75pt)))
}

#let letter(l) = {
  let line = base / 1pt
  if l.date_text != "" { block(l.date_text); gap(line) }
  for r in l.recipient_lines { block(r) }
  if l.recipient_lines.len() > 0 { gap(line) }
  if l.salutation != "" { block(sticky: true, l.salutation); gap(line) }
  for p in l.paragraphs { block(p); gap(line) }
  // The signature never lands alone on a new page.
  block(breakable: false, {
    if l.closing != "" { block(l.closing); gap(line * 2) }
    block(author)
  })
}

#show: body => break-long(column, body)
#if doc.profile != none { header(doc.profile) }
#for s in doc.sections {
  gap(lay.section_spacing_pt)
  if s.title != "" { heading(level: 1, mark(none, "title", section: s.id) + s.title) }
  for (i, e) in s.entries.enumerate() {
    if i > 0 and not s.condensed { gap(lay.entry_spacing_pt) }
    entry(e, s)
  }
  for b in s.bullets { bullet(mark(b.item_id, "text") + bullet-text(b)) }
  for t in s.texts { block(mark(t.item_id, "text") + t.text) }
  // The reference layout leaves room for a rule after plain-text sections.
  if s.texts.len() > 0 or s.skills.len() > 0 { v(0.75pt) }
  for k in s.skills {
    block(mark(k.item_id, "items") + if k.content.label != "" { strong(k.content.label + ": ") } + k.content.items.join(", "))
  }
}
#if doc.letter != none { gap(lay.section_spacing_pt); letter(doc.letter) }
#context {
  let spots = query(<spot>).map(m => {
    let at = m.location().position()
    (..m.value, page: at.page, x: at.x / 1pt, y: at.y / 1pt)
  })
  [#metadata((page: here().page(), y: here().position().y / 1pt, spots: spots)) <document-end>]
}
