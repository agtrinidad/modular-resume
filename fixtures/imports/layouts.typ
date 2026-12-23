// Page layouts for the fictional import fixtures. Text arrives only through sys.inputs.data.
#let d = json(bytes(sys.inputs.data))
#let L = d.layout
#let base = d.at("size", default: 10) * 1pt
#set document(title: "Fictional import fixture")
#set page(paper: "us-letter", margin: d.at("margin", default: 0.75) * 1in,
  header: if d.at("running", default: false) {
    context if here().page() > 1 { align(right, text(8pt, d.name + " | Resume")) } },
  footer: if d.at("paged", default: false) {
    context align(center, text(8pt, "Page " + str(here().page()) + " of " + str(counter(page).final().first()))) })
#set text(font: d.at("font", default: "Libertinus Serif"), size: base, lang: "en",
  hyphenate: d.at("hyphenate", default: false))
#set par(justify: d.at("justify", default: false), leading: 0.5em, spacing: 0.55em)
#let filled(a) = a.filter(x => x != none and x != "")
#let bullets(xs, mark: "•", indent: 14pt) = for x in xs {
  block(spacing: 0.55em, grid(columns: (indent, 1fr), mark, x))
}
#let plain-kinds(s, mark: "•") = {
  for t in s.texts { block(spacing: 0.75em, t) }
  bullets(s.bullets, mark: mark)
  for k in s.skills {
    block(spacing: 0.55em, if k.label != "" { strong(k.label + ": ") } + k.items.join(", "))
  }
}
#let row(a, b) = block(spacing: 0.55em, grid(columns: (1fr, auto), column-gutter: 10pt, a, b))

#let rule-heading(t) = block(above: 1.2em, below: 0.6em, text(size: base + 2pt, weight: "bold", upper(t))
  + v(-0.7em) + line(length: 100%, stroke: 0.5pt))

// Title first with dates at the right, organization and place in italics below.
#let title-first() = {
  align(center, text(20pt, weight: "bold", d.name))
  align(center, d.contact.join("  •  "))
  for s in d.sections {
    rule-heading(s.title)
    for e in s.entries {
      v(0.3em)
      row(strong(if e.title != "" { e.title } else { e.org }), e.dates)
      if e.title != "" and e.org != "" { block(spacing: 0.55em, emph(filled((e.org, e.loc)).join(", "))) }
      for x in e.details { block(spacing: 0.55em, x) }
      bullets(e.bullets)
    }
    plain-kinds(s)
  }
}
// Dates in a narrow column at the left.
#let left-dates() = {
  text(22pt, d.name)
  if d.headline != "" { block(text(12pt, d.headline)) }
  block(d.contact.join(" | "))
  for s in d.sections {
    block(above: 1.3em, below: 0.6em, text(13pt, weight: "bold", s.title))
    for e in s.entries {
      block(spacing: 0.9em, grid(columns: (95pt, 1fr), e.dates, {
        block(spacing: 0.5em, strong(e.title) + if e.org != "" { ", " + e.org } + if e.loc != "" { ", " + e.loc })
        for x in e.details { block(spacing: 0.5em, x) }
        bullets(e.bullets)
      }))
    }
    plain-kinds(s)
  }
}
// Everything about a job on one line, split by a separator.
#let one-line() = {
  let sep = d.at("sep", default: " | ")
  text(18pt, weight: "bold", d.name)
  for c in d.contact { block(spacing: 0.4em, c) }
  for s in d.sections {
    block(above: 1.3em, below: 0.6em, strong(upper(s.title)))
    for e in s.entries {
      block(above: 0.9em, below: 0.5em, strong(filled((e.title, e.org, e.loc, e.dates)).join(sep)))
      for x in e.details { block(spacing: 0.5em, x) }
      bullets(e.bullets, mark: "-", indent: 9pt)
    }
    plain-kinds(s, mark: "-")
  }
}
#let section-body(s) = {
  for e in s.entries {
    block(above: 0.9em, below: 0.4em, strong(if e.title != "" { e.title } else { e.org }))
    if e.title != "" and e.org != "" { block(spacing: 0.4em, filled((e.org, e.loc)).join(", ")) }
    if e.dates != "" { block(spacing: 0.4em, text(fill: luma(80), e.dates)) }
    for x in e.details { block(spacing: 0.4em, x) }
    bullets(e.bullets, indent: 10pt)
  }
  for t in s.texts { block(spacing: 0.7em, t) }
  bullets(s.bullets, indent: 10pt)
  for k in s.skills {
    if k.label != "" { block(above: 0.8em, below: 0.4em, strong(k.label)) }
    for i in k.items { block(spacing: 0.4em, i) }
  }
}
#let side-heading(t) = block(above: 1.4em, below: 0.6em, text(size: base + 2pt, weight: "bold", fill: rgb("#234"), upper(t)))
// Sidebar with contact and skills beside the main column.
#let sidebar(on-left) = {
  let narrow = d.sections.filter(s => s.title in d.side)
  let wide = d.sections.filter(s => s.title not in d.side)
  let side = {
    side-heading("Contact")
    for c in d.contact { block(spacing: 0.45em, text(size: base - 1pt, c)) }
    for s in narrow { side-heading(s.title); section-body(s) }
  }
  let main = {
    if on-left { text(22pt, weight: "bold", d.name) }
    for s in wide { side-heading(s.title); section-body(s) }
  }
  if not on-left { block(text(24pt, weight: "bold", d.name)); v(0.5em) }
  if on-left { grid(columns: (150pt, 1fr), column-gutter: 24pt, side, main) }
  else { grid(columns: (1fr, 145pt), column-gutter: 26pt, main, side) }
}
// Newspaper columns under a centered header.
#let newspaper() = {
  align(center, text(22pt, weight: "bold", d.name))
  align(center, d.contact.join(" | "))
  v(0.6em)
  let half = d.at("split")
  let col(ss) = for s in ss { side-heading(s.title); section-body(s) }
  grid(columns: (1fr, 1fr), column-gutter: 24pt, col(d.sections.slice(0, half)), col(d.sections.slice(half)))
}
// Place and dates both at the right, on separate lines.
#let two-right() = {
  row(text(20pt, weight: "bold", d.name), text(9pt, d.contact.join(", ")))
  for s in d.sections {
    block(above: 1.4em, below: 0.6em, text(14pt, fill: rgb("#1a5"), s.title))
    for e in s.entries {
      v(0.4em)
      row(strong(if e.org != "" { e.org } else { e.title }), e.loc)
      row(if e.org != "" { emph(e.title) } else { [] }, e.dates)
      for x in e.details { block(spacing: 0.55em, x) }
      bullets(e.bullets, mark: "–")
    }
    plain-kinds(s, mark: "–")
  }
}
// Centered headings; organization, title and dates in one phrase.
#let phrase() = {
  align(center, text(20pt, d.name))
  align(center, d.contact.join(" · "))
  for s in d.sections {
    align(center, block(above: 1.3em, below: 0.7em, underline(strong(s.title))))
    for e in s.entries {
      block(above: 0.9em, below: 0.5em, strong(e.org) + (if e.org != "" and e.title != "" { " – " }) + e.title
        + if e.dates != "" { " (" + e.dates + ")" })
      for x in e.details { block(spacing: 0.5em, x) }
      bullets(e.bullets)
    }
    plain-kinds(s)
  }
}
// Section names in the margin at the left, with everything else to the right of them.
#let margin-heads() = {
  text(21pt, weight: "bold", d.name)
  block(d.contact.join(" | "))
  for s in d.sections {
    block(above: 1.6em, grid(columns: (100pt, 1fr), column-gutter: 12pt, strong(upper(s.title)), {
      for e in s.entries {
        row(strong(filled((e.title, e.org)).join(", ")), e.dates)
        if e.loc != "" { block(spacing: 0.55em, emph(e.loc)) }
        for x in e.details { block(spacing: 0.55em, x) }
        bullets(e.bullets)
        v(0.4em)
      }
      plain-kinds(s)
    }))
  }
}
// Dates open each entry; headings sit in shaded bands.
#let dates-open() = {
  align(right, text(20pt, d.name))
  align(right, d.contact.join(" | "))
  for s in d.sections {
    block(above: 1.4em, below: 0.7em, fill: luma(225), width: 100%, inset: 3pt, strong(s.title))
    for e in s.entries {
      block(above: 1em, below: 0.5em, e.dates + ": " + strong(filled((e.title, e.org)).join(", ")) + if e.loc != "" { ", " + e.loc })
      for x in e.details { block(spacing: 0.5em, x) }
      bullets(e.bullets, mark: "▪")
    }
    plain-kinds(s, mark: "▪")
  }
}
// Place beside the organization; title and dates share one italic line.
#let comma-dates() = {
  align(center, text(19pt, weight: "bold", upper(d.name)))
  align(center, d.contact.slice(0, 3).join(" | "))
  align(center, d.contact.slice(3).join(" | "))
  for s in d.sections {
    block(above: 1.3em, below: 0.6em, text(weight: "bold", size: base + 1pt, s.title + ":"))
    for e in s.entries {
      block(above: 0.8em, below: 0.5em, strong(if e.org != "" { e.org } else { e.title }) + if e.loc != "" { " (" + e.loc + ")" })
      block(spacing: 0.5em, emph(filled((if e.org != "" { e.title }, e.dates)).join(", ")))
      for x in e.details { block(spacing: 0.5em, x) }
      bullets(e.bullets, mark: "○")
    }
    plain-kinds(s, mark: "○")
  }
}
// One line per entry with dates at the right and no weight or slant to go by.
#let compact() = {
  text(17pt, d.name)
  block(d.contact.join("   "))
  for s in d.sections {
    block(above: 1.2em, below: 0.5em, underline(upper(s.title)))
    for e in s.entries {
      row(filled((e.org, e.title, e.loc)).join(", "), e.dates)
      for x in e.details { block(spacing: 0.5em, x) }
      bullets(e.bullets)
    }
    plain-kinds(s)
  }
}
#(("comma-dates": comma-dates, "compact": compact, "margin-heads": margin-heads, "dates-open": dates-open, "title-first": title-first, "left-dates": left-dates, "one-line": one-line,
  "sidebar-left": () => sidebar(true), "sidebar-right": () => sidebar(false),
  "newspaper": newspaper, "two-right": two-right, "phrase": phrase).at(L))()
