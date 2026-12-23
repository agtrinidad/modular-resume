import sample from "../../../fixtures/sample/import-draft.json";
import type { Schema } from "../api/client";
import { changedFacts, printStudy, withoutHidden } from "../document/study";
import { fitDocument, renderPreview } from "./mock-render";
import { MockTailoring } from "./mock-tailoring";

/**
 * An in-memory server behind fetch, for unit tests and `npm run dev:mock`.
 * main.tsx loads it only in the "mock" mode, so production builds never include it.
 */

type Content = Schema["LibraryItem"]["content"];
type Item = Schema["DocItem-Output"];
type Doc = Schema["Document-Output"];
type Input = Schema["DocumentInput"];
type LibraryItem = Schema["LibraryItem"];
type ImportDraft = Schema["ImportDraft"];

class Refusal extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const id = () => crypto.randomUUID().replaceAll("-", "");
const now = () => new Date().toISOString();
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

const GRADUATE: Schema["FormatPreset"] = {
  id: "graduate-student", name: "Graduate student", template_id: "classic", built_in: true,
  description: "Suits current students and recent graduates in the United States: one page, 10 pt text and locations on the right.",
  layout: {
    paper: "us-letter", font: "PT Serif", font_size_pt: 10, line_spacing: 1, section_spacing_pt: 8, entry_spacing_pt: 8,
    margin_x_in: 0.5, margin_y_in: 0.5, date_format: "month_yyyy", page_limit: 1, location_place: "right", study_style: "lines",
  },
  section_order: ["Education", "Skills", "Experience", "Projects", "Leadership"], required_sections: [], checks: ["gpa_scale"],
};

const RULES: Schema["RuleInfo"][] = [
  {
    id: "no-number", version: 1, name: "Bullet without a number", category: "writing", severity: "suggestion",
    explanation: "Looks for bullets with no figure. A count, amount or time helps a reader judge scale.",
    document_types: ["resume", "cv"], experimental: false, needs_format: false,
  },
  {
    id: "missing-email", version: 1, name: "No email address", category: "facts", severity: "error",
    explanation: "Looks for an email address in the contact details, so a reader can reply.",
    document_types: ["resume", "cv"], experimental: false, needs_format: false,
  },
  {
    id: "page-limit", version: 1, name: "Over the page limit", category: "layout", severity: "error",
    explanation: "Compares the rendered page count with the limit you set for this document.",
    document_types: ["resume", "cv"], experimental: false, needs_format: false,
  },
  {
    id: "date-gap", version: 1, name: "Start date missing", category: "facts", severity: "note",
    explanation: "Points out entries with only an end date. This is often intended, for example for a degree.",
    document_types: ["resume", "cv"], experimental: false, needs_format: false,
  },
  {
    id: "future_graduation", version: 1, name: "Graduation date ahead", category: "facts", severity: "note",
    explanation: "A private note when a degree ends in the future and nothing says that it is not finished yet.",
    document_types: ["resume", "cv"], experimental: true, needs_format: false,
  },
];

export class MockServer {
  library = new Map<string, LibraryItem>();
  revisions = new Map<string, Schema["LibraryRevision"][]>();
  documents = new Map<string, Doc>();
  imports = new Map<string, ImportDraft>();
  presets = new Map<string, Schema["FormatPreset"]>();
  dismissals: Schema["Dismissal"][] = [];
  snapshots = new Map<string, { info: Schema["SnapshotInfo"]; body: string; state: string }>();
  tailoring = new MockTailoring({
    library: this.library,
    documents: this.documents,
    snapshots: this.snapshots,
    document: (key) => this.document(key),
    createDocument: (input) => this.createDocument(input),
    resolve: (input) => this.resolve(input),
    refuse: (status, message) => {
      throw new Refusal(status, message);
    },
  });
  /** False makes every request fail, as when the app has stopped. */
  running = true;
  build = "one";
  private tabs = new Set<ReadableStreamDefaultController<Uint8Array>>();
  /** Every request seen, as "METHOD /path". */
  log: string[] = [];
  private failures: { match: RegExp; status: number; detail: string; skip: number }[] = [];
  private held: { match: RegExp; until: Promise<void> } | null = null;
  /** Lets the request stopped by `holdNext` go on. */
  release = () => {};

  stop() {
    this.running = false;
    for (const tab of this.tabs) tab.close();
    this.tabs.clear();
  }

  private openTab(signal: AbortSignal): Response {
    let tab: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({
      start: (controller) => void this.tabs.add((tab = controller)),
    });
    signal.addEventListener("abort", () => this.tabs.delete(tab) && tab.error(signal.reason));
    return new Response(body, { headers: { "X-App-Build": this.build } });
  }

  /** Makes the next request whose "METHOD /path" matches fail, after letting `skip` of them through. */
  failNext(match: string, status = 500, detail = "The mock was told to fail", skip = 0) {
    this.failures.push({ match: new RegExp(match), status, detail, skip });
  }

  /** Stops the next matching request until `release`, so a test can act while it is under way. */
  holdNext(match: string) {
    this.held = { match: new RegExp(match), until: new Promise((done) => (this.release = done)) };
  }

  /** Stands in for a second window saving the same library item. */
  editItemElsewhere(match: string, text: string) {
    const old = [...this.library.values()].find((i) => i.content.kind === "bullet" && i.content.text.startsWith(match))!;
    this.updateItem(old.id, {
      ...old, content: { kind: "bullet", text, phrasings: [] }, parent_id: old.parent_id ?? null, base_revision: old.revision,
    });
  }

  /** Stands in for a second window saving the same document. */
  editElsewhere(documentId: string) {
    const document = this.document(documentId);
    this.documents.set(documentId, { ...document, title: "Changed in another window", version: document.version + 1 });
  }

  fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const request = input instanceof Request ? input : new Request(input, init);
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) throw new Error(`The mock has no answer for ${url.pathname}`);
    const line = `${request.method} ${url.pathname}`;
    this.log.push(line);
    if (!this.running) throw new TypeError("Failed to fetch");
    if (this.held?.match.test(line)) {
      const { until } = this.held;
      this.held = null;
      await until;
    }
    const failure = this.failures.findIndex((f) => f.match.test(line) && f.skip-- <= 0);
    try {
      if (failure >= 0) {
        const { status, detail } = this.failures.splice(failure, 1)[0]!;
        throw new Refusal(status, detail);
      }
      const answer = await this.answer(request, url);
      if (answer instanceof Response) return answer;
      if (answer === undefined) return new Response(null, { status: 204 });
      return Response.json(answer);
    } catch (error) {
      if (error instanceof Refusal) return Response.json({ detail: error.message }, { status: error.status });
      throw error;
    }
  };

  private async answer(request: Request, url: URL): Promise<unknown> {
    const parts = url.pathname.slice("/api/".length).split("/");
    const [area, key = "", action = "", sub = "", last = ""] = parts;
    const type = request.headers.get("content-type") ?? "";
    const body = type.includes("json") ? await request.json() : undefined;
    const archived = url.searchParams.get("include_archived") === "true";
    const tailored = this.tailoring.answer(`${request.method} ${parts.join("/")}`, body, archived);
    if (tailored) return tailored.value;
    switch (`${request.method} ${area}`) {
      case "GET status":
        return {
          version: "0.1.0", renderer: "mock", has_documents: this.documents.size > 0,
          instance: "mock", stops_after_seconds: 600,
        };
      case "POST presence":
        return this.openTab(request.signal);
      case "POST quit":
        this.stop();
        return undefined;
      case "GET library":
        if (action === "revisions") return [...(this.revisions.get(key) ?? [])].reverse();
        if (action === "usage") {
          return this.usage(key).map((d) => ({
            ...this.summary(d),
            keeps_own_text: this.placed(d).every((i) => i.library_id !== key || i.mode === "edited"),
          }));
        }
        return [...this.library.values()].filter((i) => archived || !i.archived);
      case "POST library":
        if (action === "archive") return this.putItem({ ...this.item(key), archived: body.archived });
        return this.createItem(body);
      case "PUT library":
        return this.updateItem(key, body);
      case "DELETE library":
        if (this.usage(key).length) throw new Refusal(422, "A document still uses this item. Remove it there first");
        this.library.delete(key);
        return undefined;
      case "GET documents":
        if (action === "snapshots") {
          return [...this.snapshots.values()].map((s) => s.info).filter((i) => i.document_id === key).reverse();
        }
        if (key) return this.document(key);
        return [...this.documents.values()].filter((d) => archived || !d.archived).map((d) => this.summary(d));
      case "POST documents":
        if (!key) return this.createDocument(body);
        if (action === "duplicate") return this.createDocument({ ...this.document(key), title: body.title });
        if (action === "archive") {
          this.documents.set(key, { ...this.document(key), archived: body.archived });
          return undefined;
        }
        if (action === "export") return this.exportDocument(key, body);
        if (action === "items" && last === "update-everywhere") return this.updateEverywhere(key, sub, body.version);
        break;
      case "PUT documents":
        return this.saveDocument(key, body);
      case "DELETE documents":
        this.documents.delete(key);
        return undefined;
      case "POST drafts":
        if (key === "resolve") return this.resolve(body);
        if (key === "item-statuses") return this.statuses(body);
        if (key === "preview") return renderPreview(this.resolve(body));
        if (key === "fit") return fitDocument(this.resolve(body));
        if (key === "checks") return this.checks(body);
        if (key === "markdown") return this.markdown(body);
        break;
      case "GET rules":
        return RULES;
      case "POST dismissals": {
        const matches = (d: Schema["Dismissal"]) =>
          d.document_id === body.document_id && d.rule_id === body.rule_id && (d.item_id ?? null) === (body.item_id ?? null);
        this.dismissals = this.dismissals.filter((d) => !matches(d));
        if (key !== "remove") this.dismissals.push(body);
        return undefined;
      }
      case "GET templates":
        return [];
      case "GET presets":
        return [GRADUATE, ...this.presets.values()];
      case "PUT presets":
        if (key === GRADUATE.id) throw new Refusal(422, "This format comes with the app and cannot be changed. Save yours under a new name");
        this.presets.set(key, body);
        return body;
      case "DELETE presets":
        if (key === GRADUATE.id) throw new Refusal(422, "This format comes with the app and cannot be changed. Save yours under a new name");
        this.presets.delete(key);
        return undefined;
      case "POST imports":
        if (action === "commit") {
          if (!this.imports.delete(key)) throw new Refusal(404, "That import was already added or discarded");
          return this.commit(body.draft, body.title);
        }
        return this.parseImport(request);
      case "GET imports": {
        const draft = this.imports.get(key);
        if (!draft) throw new Refusal(404, "That import was not found. It may already be saved");
        return draft;
      }
      case "DELETE imports":
        this.imports.delete(key);
        return undefined;
      case "POST sample":
        return this.commit(sample as ImportDraft, "Sample resume");
      case "GET snapshots": {
        const found = this.snapshots.get(key);
        if (!found) throw new Refusal(404, "That export was not found");
        return new Response(found.body);
      }
      case "POST snapshots":
        return { original_intact: true, rerender_matches: true, message: "The saved file is intact and renders the same today." };
      case "GET backup":
        return new Response("mock backup");
      case "POST restore":
        return undefined;
      case "POST erase":
        if (body.confirm !== "ERASE") throw new Refusal(422, "Type ERASE to delete everything");
        for (const store of [this.library, this.documents, this.imports, this.presets, this.snapshots, this.revisions]) store.clear();
        this.tailoring.clear();
        return undefined;
    }
    throw new Refusal(404, `The mock has no answer for ${request.method} ${url.pathname}`);
  }

  private item(key: string): LibraryItem {
    const found = this.library.get(key);
    if (!found) throw new Refusal(404, "That library item was not found");
    return found;
  }

  document(key: string): Doc {
    const found = this.documents.get(key);
    if (!found) throw new Refusal(404, "That document was not found");
    return found;
  }

  private putItem(item: LibraryItem): LibraryItem {
    this.library.set(item.id, item);
    return item;
  }

  private createItem(input: Schema["LibraryItemInput"]): LibraryItem {
    // The server fills in fields that a file or an older entry does not have.
    const content = input.content.kind === "entry" ? { ...input.content, study: input.content.study ?? [], status: input.content.status ?? "not_stated", unfinished_wording: input.content.unfinished_wording ?? "" } : input.content;
    const item: LibraryItem = { ...input, content, id: id(), revision: 1, archived: false, created_at: now(), updated_at: now() };
    this.revisions.set(item.id, [{ item_id: item.id, revision: 1, content: item.content, created_at: now() }]);
    return this.putItem(item);
  }

  private updateItem(key: string, update: Schema["LibraryUpdate"]): LibraryItem {
    const old = this.item(key);
    const { base_revision, ...input } = update;
    if (base_revision !== old.revision) throw new Refusal(409, "This item changed since you opened it");
    const revision = same(old.content, input.content) ? old.revision : old.revision + 1;
    if (revision > old.revision) {
      this.revisions.get(key)?.push({ item_id: key, revision, content: input.content, created_at: now() });
    }
    return this.putItem({ ...old, ...input, revision, updated_at: now() });
  }

  private placed(document: Input): Item[] {
    const items = (document.sections ?? []).flatMap((s) => (s.items ?? []).flatMap((i) => [i, ...(i.children ?? [])]));
    return document.profile ? [document.profile, ...items] : items;
  }

  private usage(libraryId: string): Doc[] {
    return [...this.documents.values()].filter((d) => this.placed(d).some((i) => i.library_id === libraryId));
  }

  private summary(document: Doc): Schema["DocumentSummary"] {
    const exports = [...this.snapshots.values()].filter((s) => s.info.document_id === document.id);
    const latest = exports.at(-1);
    return {
      id: document.id, type: document.type, title: document.title, version: document.version,
      direction_id: document.direction_id ?? null, application_id: document.application_id ?? null,
      updated_at: document.updated_at, last_exported_at: latest?.info.created_at ?? null,
      changed_since_export: latest !== undefined && latest.state !== JSON.stringify(this.resolve(document)),
    };
  }

  private createDocument(input: Input): Doc {
    const document: Doc = { ...structuredClone(input), id: id(), version: 1, archived: false, created_at: now(), updated_at: now() };
    this.documents.set(document.id, document);
    return document;
  }

  private saveDocument(key: string, body: Doc): Doc {
    const old = this.document(key);
    if (old.version !== body.version) throw new Refusal(409, "This document was changed in another window");
    for (const item of this.placed(body)) {
      const shared = this.item(item.library_id).content;
      const edited = item.override;
      if (item.mode !== "edited" || edited?.kind !== "entry" || shared.kind !== "entry" || item.facts_confirmed) continue;
      if (changedFacts(edited, shared).length > 0) throw new Refusal(422, "Confirm the changed facts before saving");
    }
    const saved = { ...body, version: old.version + 1, updated_at: now() };
    this.documents.set(key, saved);
    return saved;
  }

  private updateEverywhere(documentId: string, itemId: string, version: number): Doc {
    const document = structuredClone(this.document(documentId));
    if (document.version !== version) throw new Refusal(409, "This was changed somewhere else since you opened it");
    const item = this.placed(document).find((i) => i.id === itemId);
    if (!item?.override) throw new Refusal(422, "That item has no edits to share");
    const old = this.item(item.library_id);
    const updated = this.updateItem(old.id, {
      content: item.override, parent_id: old.parent_id ?? null, tags: old.tags ?? [], evidence_note: old.evidence_note, base_revision: old.revision,
    });
    Object.assign(item, { mode: "shared", override: null, facts_confirmed: false, source_revision: updated.revision });
    document.version += 1;
    this.documents.set(documentId, document);
    return document;
  }

  private content(item: Item): Content {
    return (item.mode === "edited" && item.override) || this.item(item.library_id).content;
  }

  private resolve(document: Input): Schema["ResolvedDocument"] {
    const text = (item: Item, content: Schema["BulletContent"] | Schema["TextContent"]) =>
      content.phrasings?.find((p) => p.id === item.phrasing_id)?.text ?? content.text;
    const bullet = (item: Item): Schema["ResolvedBullet"] => {
      const content = this.content(item) as Schema["BulletContent"];
      const parent = this.item(item.library_id).parent_id;
      const origin = parent ? this.library.get(parent)?.content : undefined;
      return {
        item_id: item.id!, library_id: item.library_id, content, text: text(item, content),
        origin: item.show_origin && origin?.kind === "entry" ? origin.organization || origin.title : "",
      };
    };
    return {
      type: document.type, title: document.title, template_id: document.template_id, layout: document.layout!,
      profile: document.profile?.visible ? (this.content(document.profile) as Schema["ProfileContent"]) : null,
      letter: document.letter ?? null,
      sections: (document.sections ?? []).filter((s) => s.visible).map((section) => {
        const items = (section.items ?? []).filter((i) => i.visible);
        const ids = (item: Item) => ({ item_id: item.id!, library_id: item.library_id });
        return {
          id: section.id!, kind: section.kind, title: section.title, condensed: section.condensed,
          condensed_location: section.condensed_location, title_first: section.title_first,
          entries: section.kind !== "entries" ? [] : items.map((item) => {
            const printed = (c: Schema["EntryContent"]) => {
              const { parts: _, ...rest } = printStudy(c, document.layout?.study_style === "compact");
              return rest;
            };
            const content = withoutHidden(this.content(item) as Schema["EntryContent"], item.hidden_parts ?? []);
            return {
              ...ids(item), content, printed: printed(content),
              bullets: section.condensed ? [] : (item.children ?? []).filter((c) => c.visible).map(bullet),
            };
          }),
          bullets: section.kind === "bullets" ? items.map(bullet) : [],
          texts: section.kind !== "text" ? [] : items.map((item) => {
            const content = this.content(item) as Schema["TextContent"];
            return { ...ids(item), content, text: text(item, content) };
          }),
          skills: section.kind !== "skills" ? [] : items.map((item) => ({ ...ids(item), content: this.content(item) as Schema["SkillContent"] })),
        };
      }),
    };
  }

  private statuses(document: Input): Schema["ItemStatus"][] {
    return this.placed(document).map((item) => ({
      item_id: item.id!, library_id: item.library_id, mode: item.mode,
      used_in: Math.max(1, this.usage(item.library_id).length),
      shared_changed: item.mode === "edited" && item.source_revision < this.item(item.library_id).revision,
    }));
  }

  private checks(input: Schema["CheckInput"]): Schema["CheckReport"] {
    const document = this.resolve(input.document);
    const findings: Schema["Finding"][] = [];
    const add = (rule: string, message: string, where: Partial<Schema["Finding"]> = {}) => {
      const { severity, category } = RULES.find((r) => r.id === rule)!;
      const dismissed = this.dismissals.some(
        (d) => d.document_id === input.document_id && d.rule_id === rule && (d.item_id ?? null) === (where.item_id ?? null),
      );
      findings.push({ rule_id: rule, severity, category, message, excerpt: "", dismissed, ...where });
    };
    if (!document.profile?.email) add("missing-email", "Add an email address to the contact details", { item_id: input.document.profile?.id, field: "email" });
    const { overflow_lines: over } = renderPreview(document);
    if (over) add("page-limit", `The document runs over its page limit by about ${over} lines`);
    for (const section of document.sections ?? []) {
      for (const entry of section.entries ?? []) {
        const { category, status, dates } = entry.content;
        // A fixed day, so the tests mean the same next year.
        if (category === "education" && (status ?? "not_stated") === "not_stated" && (dates?.end?.year ?? 0) > 2026) {
          add("future_graduation", `${entry.content.organization} ends in the future`, { section_id: section.id, item_id: entry.item_id, field: "status" });
        }
        if (!entry.content.dates?.start) add("date-gap", `${entry.content.organization || entry.content.title} has no start date`, { section_id: section.id, item_id: entry.item_id, field: "dates" });
        for (const item of entry.bullets ?? []) {
          if (!/\d/.test(item.text)) add("no-number", "This bullet has no number", { section_id: section.id, item_id: item.item_id, field: "text", excerpt: item.text });
        }
      }
    }
    return { ruleset_version: "mock", findings, rules_run: RULES.map((r) => r.id) };
  }

  private markdown(input: Schema["MarkdownInput"]): Schema["MarkdownExport"] {
    const document = this.resolve(input.document);
    const { profile } = document;
    const lines = [`# ${input.include_contact && profile ? profile.name : "[name withheld]"}`];
    if (input.include_contact && profile) lines.push([profile.email, profile.phone, profile.location].filter(Boolean).join(" | "));
    const mark = (key: string) => (input.markers ? ` <!-- ${key.slice(0, 8)} -->` : "");
    for (const section of document.sections ?? []) {
      lines.push("", `## ${section.title}`);
      for (const entry of section.entries ?? []) {
        lines.push("", `### ${[entry.content.organization, entry.content.title].filter(Boolean).join(", ")}`);
        for (const b of entry.bullets ?? []) lines.push(`- ${b.text}${mark(b.item_id)}`);
      }
      for (const b of section.bullets ?? []) lines.push(`- ${b.text}${mark(b.item_id)}`);
      for (const t of section.texts ?? []) lines.push(`${t.text}${mark(t.item_id)}`);
      for (const s of section.skills ?? []) lines.push(`- ${s.content.label}: ${(s.content.items ?? []).join(", ")}`);
    }
    return {
      text: lines.join("\n"), markers: input.markers, export_id: id(),
      withheld: input.include_contact ? [] : ["name", "email", "phone", "location", "links"],
      warnings: [],
    };
  }

  private exportDocument(key: string, body: Schema["ExportInput"]): Schema["SnapshotInfo"] {
    const document = this.document(key);
    const resolved = this.resolve(document);
    const ending = { pdf: "pdf", markdown: "md", text: "txt", json: "json", docx: "docx" }[body.format];
    const words = `${resolved.profile?.name ?? ""} ${document.type} ${body.company}`.match(/\w+/g) ?? [];
    const info: Schema["SnapshotInfo"] = {
      id: id(), document_id: key, label: body.label, format: body.format, filename: `${words.join("-")}.${ending}`,
      sha256: "0".repeat(64), renderer: "mock", template_id: "classic", template_version: "1.0.0", ruleset_version: "mock", created_at: now(),
    };
    const content = body.format === "json" ? JSON.stringify(resolved) : this.markdown({ document, markers: false, include_contact: true }).text;
    this.snapshots.set(info.id, { info, body: content, state: JSON.stringify(resolved) });
    return info;
  }

  private commit(draft: ImportDraft, title: string): Doc {
    const place = (content: Content, parent: string | null = null): Item => {
      const source = this.createItem({ content, parent_id: parent, tags: [], evidence_note: "" });
      return {
        id: id(), library_id: source.id, mode: "shared", source_revision: 1, override: null, facts_confirmed: false,
        phrasing_id: null, hidden_parts: [], visible: true, show_origin: false, children: [],
      };
    };
    return this.createDocument({
      type: "resume", title, template_id: "classic",
      layout: {
        paper: "us-letter", font: "PT Serif", font_size_pt: 9, line_spacing: 1, section_spacing_pt: 8, entry_spacing_pt: 8,
        margin_x_in: 0.5, margin_y_in: 0.5, date_format: "month_yyyy", page_limit: 1,
        location_place: "beside", study_style: "lines",
      },
      profile: place(draft.profile), letter: null, direction_id: null, application_id: null, preset_id: null,
      sections: (draft.sections ?? []).map((section) => ({
        id: id(), kind: section.kind, title: section.title, visible: true, condensed: false, condensed_location: false, title_first: false,
        items: [
          ...(section.entries ?? []).map((entry) => {
            const item = place(entry.content);
            return { ...item, children: (entry.bullets ?? []).map((text) => place({ kind: "bullet", text, phrasings: [] }, item.library_id)) };
          }),
          ...(section.texts ?? []).map((text) => place({ kind: section.kind === "bullets" ? "bullet" : "text", text, phrasings: [] })),
          ...(section.skills ?? []).map((skill) => place(skill)),
        ],
      })),
    });
  }

  /** Numbers the sample's own text as source lines, and leaves some doubt in it to review. */
  private async parseImport(request: Request): Promise<ImportDraft> {
    const file = (await request.formData()).get("file") as File;
    if (!/\.(pdf|docx|json)$/i.test(file.name)) throw new Refusal(422, "This file type cannot be imported. Use one of: .docx, .json, .pdf");
    const draft = structuredClone(sample) as ImportDraft;
    const source: Schema["SourceLine"][] = [];
    const line = (text: string) => source.push({ number: source.length + 1, text, page: 1 });
    line(draft.profile.name);
    line([draft.profile.location, draft.profile.email, draft.profile.phone].join(" | "));
    draft.profile_source_lines = [1, 2];
    for (const section of draft.sections ?? []) {
      section.source_lines = [line(section.title.toUpperCase())];
      for (const entry of section.entries ?? []) {
        const { organization, title, dates } = entry.content;
        entry.source_lines = [line([organization || title, dates?.end?.year ?? "Present"].join("   "))];
        if (organization) entry.source_lines.push(line(title));
        for (const bullet of entry.bullets ?? []) entry.source_lines.push(line(`\u2022 ${bullet}`));
      }
      for (const skill of section.skills ?? []) section.source_lines.push(line(`${skill.label}: ${(skill.items ?? []).join(", ")}`));
    }
    draft.sections![2]!.entries![0]!.uncertain_fields = ["title", "dates"];
    draft.uncertain_profile_fields = ["location"];
    draft.unassigned = [line("Volunteer tax preparer, winter 2023"), line("References available on request")];
    Object.assign(draft, { id: id(), filename: file.name, format: "pdf", source, warnings: ["Two lines could not be matched to a section."] });
    this.imports.set(draft.id!, draft);
    return draft;
  }
}

export function installMockApi(): MockServer {
  const server = new MockServer();
  const real = globalThis.fetch;
  globalThis.fetch = (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input, globalThis.location.origin);
    return url.pathname.startsWith("/api/") ? server.fetch(input, init) : real(input, init);
  };
  return server;
}
