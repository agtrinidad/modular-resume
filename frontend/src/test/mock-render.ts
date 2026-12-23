import type { Schema } from "../api/client";

/** A rough stand-in for the real renderer: right shape and size, approximate line breaks. */

type Doc = Schema["ResolvedDocument"];
type Layout = Schema["LayoutSettings"];

interface Line {
  text: string;
  size: number;
  bold?: boolean;
  italic?: boolean;
  align?: "center";
  right?: string;
  indent?: number;
  rule?: boolean;
  gap?: number;
  /** What a click on this line opens. */
  spot?: [item: string | null, section: string | null, field: string];
}

export const PAPER = { "us-letter": [612, 792], a4: [595.28, 841.89] } as const;

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];

function date(value: Schema["PartialDate"] | null | undefined, format: Layout["date_format"]) {
  if (!value) return "";
  if (!value.month || format === "yyyy") return String(value.year);
  const month = MONTHS[value.month - 1]!;
  if (format === "mm_yyyy") return `${String(value.month).padStart(2, "0")}/${value.year}`;
  return `${format === "mon_yyyy" ? month.slice(0, 3) : month} ${value.year}`;
}

function dates(range: Schema["DateRange"] | undefined, format: Layout["date_format"]) {
  const end = range?.present ? "Present" : date(range?.end, format);
  return [date(range?.start, format), end].filter(Boolean).join(" - ");
}

function wrap(text: string, width: number, size: number): string[] {
  const limit = Math.max(10, Math.floor(width / (size * 0.47)));
  const lines: string[] = [];
  let current = "";
  for (const word of text.split(/\s+/)) {
    if (current && current.length + word.length + 1 > limit) {
      lines.push(current);
      current = word;
    } else current = current ? `${current} ${word}` : word;
  }
  return [...lines, current];
}

function linesOf(doc: Doc): Line[] {
  const { layout } = doc;
  const size = layout.font_size_pt;
  const width = PAPER[layout.paper][0] - layout.margin_x_in * 144;
  const lines: Line[] = [];
  const paragraph = (text: string, extra: Partial<Line> = {}) => {
    for (const part of wrap(text, width, size)) lines.push({ text: part, size, ...extra });
  };
  const bullet = (item: Schema["ResolvedBullet"]) => {
    const text = item.text + (item.origin ? ` (${item.origin})` : "");
    wrap(text, width - 18, size).forEach((part, index) => {
      if (index === 0) lines.push({ text: "\u2022", size, indent: 2, gap: -size * 1.325 * layout.line_spacing });
      lines.push({ text: part, size, indent: 18, spot: index === 0 ? [item.item_id, null, "text"] : undefined });
    });
  };
  if (doc.profile) {
    const p = doc.profile;
    lines.push({ text: p.name, size: size * 2, bold: true, align: "center", spot: ["profile", null, "name"] });
    if (p.headline) lines.push({ text: p.headline, size, align: "center" });
    const contact = [p.location, p.email, p.phone, ...(p.links ?? []).map((l) => l.label || l.url)];
    lines.push({ text: contact.filter(Boolean).join(" | "), size, align: "center", rule: true });
  }
  for (const section of doc.sections ?? []) {
    lines.push({ text: "", size: layout.section_spacing_pt });
    if (section.title) lines.push({ text: section.title.toUpperCase(), size: size + 1, bold: true, spot: [null, section.id, "title"] });
    (section.entries ?? []).forEach((entry, index) => {
      const c = entry.content;
      const right = dates(c.dates, layout.date_format);
      if (index > 0 && !section.condensed) lines.push({ text: "", size: layout.entry_spacing_pt });
      const place = [c.organization, c.location].filter(Boolean).join(", ");
      if (section.condensed) {
        lines.push({ text: [c.organization, c.title].filter(Boolean).join(", "), size, right });
        return;
      }
      lines.push({ text: place || c.title, size, bold: true, right, spot: [entry.item_id, null, "organization"] });
      if (c.organization && c.title) lines.push({ text: c.title, size, spot: [entry.item_id, null, "title"] });
      if (c.scope_line) paragraph(c.scope_line, { italic: true });
      for (const detail of c.details ?? []) paragraph(detail);
      for (const item of entry.bullets ?? []) bullet(item);
    });
    for (const item of section.bullets ?? []) bullet(item);
    for (const item of section.texts ?? []) paragraph(item.text);
    for (const { content } of section.skills ?? []) {
      paragraph([content.label, (content.items ?? []).join(", ")].filter(Boolean).join(": "));
    }
  }
  return lines;
}

const escape = (text: string) =>
  text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

export function renderPreview(doc: Doc): Schema["Preview"] {
  const { layout } = doc;
  const [width, height] = PAPER[layout.paper];
  const left = layout.margin_x_in * 72;
  const top = layout.margin_y_in * 72;
  const bottom = height - top;
  const pages: string[][] = [[]];
  let y = top;
  let overflow = 0;
  const spots: Schema["PageSpot"][] = [];
  for (const line of linesOf(doc)) {
    const step = line.size * 1.325 * layout.line_spacing;
    if (y + step > bottom) {
      pages.push([]);
      y = top;
    }
    if (line.text && layout.page_limit && pages.length > layout.page_limit) overflow += 1;
    const base = y + line.size * 1.05;
    const style = `font-size="${line.size}"${line.bold ? ' font-weight="bold"' : ""}${line.italic ? ' font-style="italic"' : ""}`;
    const page = pages.at(-1)!;
    if (line.spot) {
      const [item_id, section_id, field] = line.spot;
      spots.push({ page: pages.length, x: left, y, item_id, section_id, field });
      if (line.right) spots.push({ page: pages.length, x: width - left - 100, y, item_id, section_id, field: "dates" });
    }
    const x = line.align === "center" ? width / 2 : left + (line.indent ?? 0);
    const anchor = line.align === "center" ? ' text-anchor="middle"' : "";
    page.push(`<text x="${x}" y="${base}" ${style}${anchor}>${escape(line.text)}</text>`);
    if (line.right) {
      page.push(`<text x="${width - left}" y="${base}" font-size="${line.size}" text-anchor="end">${escape(line.right)}</text>`);
    }
    if (line.rule) {
      page.push(`<path d="M${left} ${y + step + 1}H${width - left}" stroke="black" stroke-width="0.75"/>`);
    }
    y += step + (line.gap ?? 0);
  }
  return {
    pages: pages.map(
      (body) =>
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" font-family="PT Serif, Georgia, serif">${body.join("")}</svg>`,
    ),
    page_count: pages.length,
    page_limit: layout.page_limit,
    spots,
    overflow_lines: overflow,
    fill_percent: Math.round(((y - top) / (bottom - top)) * 100),
  };
}

const MINIMUMS = { margin_x_in: 0.4, margin_y_in: 0.4, section_spacing_pt: 4, entry_spacing_pt: 3, font_size_pt: 8.5 };
const NAMES: Record<keyof typeof MINIMUMS, string> = {
  margin_x_in: "Side margins",
  margin_y_in: "Top and bottom margins",
  section_spacing_pt: "Space between sections",
  entry_spacing_pt: "Space between entries",
  font_size_pt: "Font size",
};

export function fitDocument(doc: Doc): Schema["FitResult"] {
  let layout = doc.layout;
  const changes: string[] = [];
  const fits = () => renderPreview({ ...doc, layout }).overflow_lines === 0;
  for (const key of Object.keys(MINIMUMS) as (keyof typeof MINIMUMS)[]) {
    if (fits()) break;
    if (layout[key] <= MINIMUMS[key]) continue;
    const unit = key.endsWith("_in") ? "in" : "pt";
    changes.push(`${NAMES[key]} ${layout[key]} to ${MINIMUMS[key]} ${unit}`);
    layout = { ...layout, [key]: MINIMUMS[key] };
  }
  const bullets = (doc.sections ?? []).flatMap((s) => [
    ...(s.bullets ?? []),
    ...(s.entries ?? []).flatMap((e) => e.bullets ?? []),
  ]);
  const done = fits();
  return {
    fits: done,
    layout,
    changes,
    suggestions: done
      ? []
      : bullets.slice(-3).map((b) => ({ item_id: b.item_id, text: b.text, lines_saved: b.text.length > 110 ? 2 : 1, cut_words: 0 })),
  };
}
