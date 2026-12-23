import type { Schema } from "../api/client";

type Doc = Schema["Document-Output"];
type Resolved = Schema["ResolvedDocument"];

/** What this part needs from the rest of the mock server. */
export interface MockHost {
  library: Map<string, Schema["LibraryItem"]>;
  documents: Map<string, Doc>;
  snapshots: Map<string, { info: Schema["SnapshotInfo"]; body: string; state: string }>;
  document: (id: string) => Doc;
  createDocument: (input: Schema["DocumentInput"]) => Doc;
  resolve: (input: Schema["DocumentInput"]) => Resolved;
  refuse: (status: number, message: string) => never;
}

const id = () => crypto.randomUUID().replaceAll("-", "");
const now = () => new Date().toISOString();

interface Line {
  item: string;
  kind: "section" | "entry" | "bullet" | "text" | "skill";
  text: string;
  section: string;
  under: string;
}

function lines(document: Resolved): Line[] {
  return (document.sections ?? []).flatMap((s): Line[] => {
    const line = (item: string, kind: Line["kind"], text: string, under = ""): Line => ({ item, kind, text, section: s.title, under });
    return [
      line(s.id, "section", s.title),
      ...(s.entries ?? []).flatMap((e) => {
        const name = [e.content.organization, e.content.title].filter(Boolean).join(", ");
        return [line(e.item_id, "entry", name), ...(e.bullets ?? []).map((b) => line(b.item_id, "bullet", b.text, name))];
      }),
      ...(s.bullets ?? []).map((b) => line(b.item_id, "bullet", b.text)),
      ...(s.texts ?? []).map((t) => line(t.item_id, "text", t.text)),
      ...(s.skills ?? []).map((k) => line(k.item_id, "skill", (k.content.items ?? []).join(", "))),
    ];
  });
}

/** The words that differ, without the real server's grouping. */
const parts = (before: string, after: string): Schema["DiffPart"][] => [
  { text: before, change: "removed" },
  { text: after, change: "added" },
];

/** Directions, applications, versions and the other parts that aim a document at a job. */
export class MockTailoring {
  directions = new Map<string, Schema["Direction"]>();
  applications = new Map<string, Schema["Application"]>();
  versions = new Map<string, { info: Schema["DocumentVersion"]; document: Doc; resolved: Resolved }>();
  jargon: Schema["JargonWord"][] = [];
  /** What the next pasted text is answered with, set by a test. */
  review: Schema["MarkdownReview"] | null = null;

  constructor(private readonly host: MockHost) {}

  clear() {
    for (const store of [this.directions, this.applications, this.versions]) store.clear();
    this.jargon = [];
  }

  /** Undefined when the request belongs to another part of the mock. */
  answer(line: string, body: any, all: boolean): { value: unknown } | undefined {
    const [method, path = ""] = line.split(" ");
    const [area, key = "", action = ""] = path.split("/");
    const reply = (value: unknown) => ({ value });
    if (area === "directions") return reply(this.record(this.directions, method, key, body));
    if (area === "jargon") return reply(method === "PUT" ? (this.jargon = body) : this.jargon);
    if (area === "compare") return reply(this.compare(body));
    if (area === "snapshots" && action === "score") {
      const found = this.host.snapshots.get(key)!;
      found.info = { ...found.info, external_score: body.score && { ...body.score, recorded_at: now() } };
      return reply(found.info);
    }
    if (area === "versions") return reply(this.version(method, key, action, body));
    if (area === "documents" && action === "versions") {
      if (method === "GET") return reply([...this.versions.values()].map((v) => v.info).filter((v) => v.document_id === key).reverse());
      return reply(this.keep(key, body.name));
    }
    if (area === "documents" && action === "markdown-review") {
      const none = { changes: [], unplaced: [], not_returned: [], unchanged: 0, matched_by_marker: true, warnings: [] };
      return reply(this.review ?? none);
    }
    if (area !== "applications") return undefined;
    if (method === "POST" && !key) {
      const application = this.record(this.applications, "POST", "", { archived: false, ...body.application });
      const made = body.base_document_id ? this.copyFor(application as Schema["Application"], body.base_document_id) : null;
      return reply({ application, document_id: made?.id ?? null });
    }
    if (action === "documents") return reply(this.copyFor(this.applications.get(key)!, body.base_document_id));
    if (action === "terms") return reply(this.terms(this.applications.get(key)!, body));
    if (action === "archive") {
      this.applications.set(key, { ...this.applications.get(key)!, archived: body.archived });
      return reply(this.applications.get(key));
    }
    const found = this.record(this.applications, method, key, body);
    return reply(Array.isArray(found) && !all ? found.filter((a) => !a.archived) : found);
  }

  private record(store: Map<string, any>, method: string | undefined, key: string, body: any): unknown {
    if (method === "GET") return key ? (store.get(key) ?? this.host.refuse(404, "That was not found")) : [...store.values()];
    if (method === "DELETE") return void store.delete(key);
    const old = store.get(key);
    if (method === "PUT" && !old) this.host.refuse(404, "That was not found");
    const { base_version, ...input } = body;
    if (old && base_version !== old.version) this.host.refuse(409, "This was changed somewhere else since you opened it");
    const saved = { id: id(), created_at: now(), ...old, ...input, version: (old?.version ?? 0) + 1, updated_at: now() };
    store.set(saved.id, saved);
    return saved;
  }

  private copyFor(application: Schema["Application"], baseId: string): Doc {
    const title = [application.company, application.role].filter(Boolean).join(", ");
    return this.host.createDocument({ ...this.host.document(baseId), title, application_id: application.id, direction_id: application.direction_id });
  }

  private keep(documentId: string, name: string): Schema["DocumentVersion"] {
    const document = structuredClone(this.host.document(documentId));
    const info = { id: id(), document_id: documentId, name, created_at: now() };
    this.versions.set(info.id, { info, document, resolved: this.host.resolve(document) });
    return info;
  }

  private version(method: string | undefined, key: string, action: string, body: any): unknown {
    if (method === "DELETE") return void this.versions.delete(key);
    const found = this.versions.get(key) ?? this.host.refuse(404, "That version no longer exists");
    const current = this.host.document(found.info.document_id);
    if (action !== "restore" || current.version !== body.version) this.host.refuse(409, "This was changed somewhere else since you opened it");
    this.keep(current.id, `Before going back to ${found.info.name}`);
    const restored = { ...structuredClone(found.document), version: current.version + 1, updated_at: now() };
    this.host.documents.set(current.id, restored);
    return restored;
  }

  /** Capitalized words of the posting, looked up as plain text. */
  private terms(application: Schema["Application"], input: Schema["DocumentInput"]): Schema["TermReport"] {
    const posting = application.posting ?? "";
    const ignored = application.ignored_terms ?? [];
    const words = [...new Set(posting.match(/\b(?:SQL|Tableau|Kubernetes|Python|Excel)\b/g) ?? [])];
    const placed = lines(this.host.resolve(input));
    const has = (text: string, term: string) => text.toLowerCase().includes(term.toLowerCase());
    const all = [
      ...words.map((term) => ({ term, source: "posting" as const })),
      ...(application.added_terms ?? []).map((term) => ({ term, source: "added" as const })),
    ];
    return {
      terms: all.filter((t) => !ignored.includes(t.term)).map(({ term, source }) => {
        const places = placed.filter((l) => has(l.text, term)).map((l) => ({ item_id: l.item, section_id: null, excerpt: l.text, written: term, match: "exact" as const }));
        const hits = [...this.host.library.values()].filter((i) => i.content.kind === "bullet" && has(i.content.text, term));
        return {
          term, source, heading: "", mentions: 1, places,
          sentence: source === "posting" ? (posting.split(/(?<=[.!?])\s+/).find((s) => has(s, term)) ?? "") : "",
          in_library: places.length ? [] : hits.map((i) => ({ library_id: i.id, excerpt: i.content.kind === "bullet" ? i.content.text : "" })),
        };
      }),
      ignored: ignored.filter((term) => has(posting, term)),
      skipped_headings: /benefits/i.test(posting) ? ["Benefits"] : [],
    };
  }

  private side({ kind, id: key }: Schema["CompareSide"]): { title: string; lines: Line[] } {
    if (kind === "document") return { title: this.host.document(key).title, lines: lines(this.host.resolve(this.host.document(key))) };
    if (kind === "version") {
      const found = this.versions.get(key) ?? this.host.refuse(404, "That version no longer exists");
      return { title: found.info.name, lines: lines(found.resolved) };
    }
    const found = this.host.snapshots.get(key) ?? this.host.refuse(404, "That export was not found");
    return { title: found.info.label || found.info.filename, lines: lines(JSON.parse(found.state)) };
  }

  private compare(body: { left: Schema["CompareSide"]; right: Schema["CompareSide"] }): Schema["Comparison"] {
    const [left, right] = [this.side(body.left), this.side(body.right)];
    const row = (a: Line | undefined, b: Line | undefined): Schema["CompareRow"] => {
      const { kind, section, under } = (b ?? a)!;
      const status = !a ? "right_only" : !b ? "left_only" : a.text === b.text ? "same" : "changed";
      return {
        kind, section, under, status, moved: false, facts_differ: false, left: a?.text ?? "", right: b?.text ?? "",
        parts: status === "changed" ? parts(a!.text, b!.text) : [],
      };
    };
    const gone = left.lines.filter((a) => !right.lines.some((b) => b.item === a.item));
    return {
      left_title: left.title, right_title: right.title, layout_changes: [],
      rows: [...right.lines.map((b) => row(left.lines.find((a) => a.item === b.item), b)), ...gone.map((a) => row(a, undefined))],
    };
  }
}
