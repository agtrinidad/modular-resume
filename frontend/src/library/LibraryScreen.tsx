import { useMemo, useState } from "react";
import { useLibrary } from "../api/calls";
import { usePageTitle } from "../app/usePageTitle";
import { KIND_NAMES, contentLabel, dateText } from "../document/content";
import type { ContentKind, LibraryItem } from "../document/types";
import { CheckField, SelectField, TextField } from "../ui/fields";
import { Empty, ErrorNote, Loading } from "../ui/States";
import { LibraryEditor } from "./LibraryEditor";
import { searchLibrary } from "./search";

const KINDS = [["", "Everything"], ...Object.entries(KIND_NAMES)] as [ContentKind | "", string][];

export function LibraryScreen() {
  usePageTitle("Library");
  const library = useLibrary();
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<ContentKind | "">("");
  const [archived, setArchived] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const items = useMemo(() => library.data ?? [], [library.data]);
  const byId = useMemo(() => new Map(items.map((item) => [item.id, item])), [items]);
  const shown = searchLibrary(items, { query, kind, archived });
  const open = openId ? byId.get(openId) : undefined;
  if (library.isPending) return <Loading what="your library" />;
  if (library.isError) {
    return (
      <div className="page">
        <h1>Library</h1>
        <ErrorNote error={library.error} onRetry={() => void library.refetch()} />
      </div>
    );
  }
  const parentName = (item: LibraryItem) => (item.parent_id ? contentLabel(byId.get(item.parent_id)?.content) : "");
  return (
    <div className="page">
      <h1>Library</h1>
      <p>Everything you have written, stored once. Documents show these items, so a change here reaches each of them.</p>
      <div className="row filters" role="search">
        <TextField label="Search text and tags" type="search" value={query} onChange={setQuery} />
        <SelectField label="Show" value={kind} onChange={setKind} options={KINDS} />
        <CheckField label="Include archived" checked={archived} onChange={setArchived} />
      </div>
      {items.length === 0 ? (
        <Empty>
          <p>
            Your jobs, bullets and skills are listed here once you add some. <a href="#/">Import a resume or start a document</a>
          </p>
        </Empty>
      ) : (
        <p role="status">
          {shown.length} of {items.length} items
        </p>
      )}
      {items.length > 0 && shown.length === 0 && <Empty>No item matches. Try fewer words, or show everything.</Empty>}
      <ul className="plain library-list">
        {shown.map((item) => (
          <li key={item.id}>
            <button type="button" className="library-row" onClick={() => setOpenId(item.id)}>
              <span className="library-kind">{KIND_NAMES[item.content.kind]}</span>
              <span>
                {contentLabel(item.content)}
                {item.content.kind === "entry" && dateText(item.content.dates) && `, ${dateText(item.content.dates)}`}
                {(parentName(item) || (item.tags ?? []).length > 0 || item.archived) && (
                  <span className="library-meta">
                    {[parentName(item) && `From ${parentName(item)}`, (item.tags ?? []).length > 0 && `Tags: ${item.tags?.join(", ")}`, item.archived && "Archived"]
                      .filter(Boolean)
                      .join(". ")}
                  </span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {open && <LibraryEditor key={open.id} item={open} onClose={() => setOpenId(null)} />}
    </div>
  );
}
