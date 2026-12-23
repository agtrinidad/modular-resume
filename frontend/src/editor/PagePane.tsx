import { useEffect, useState } from "react";
import { api, unwrap, type Schema } from "../api/client";
import { updateItem } from "../document/edit";
import { spotAt } from "../document/spots";
import type { Layout } from "../document/types";
import { SelectField } from "../ui/fields";
import { AlertIcon } from "../ui/Icons";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useDebouncedRequest } from "../ui/useDebouncedRequest";
import { useEditor } from "./EditorContext";

const PREVIEW_DELAY_MS = 150;
const PAPER_PT = { "us-letter": [612, 792], a4: [595.28, 841.89] } as const;
const PX_PER_PT = 96 / 72;
const ZOOMS = [
  ["fit", "Fit width"],
  ["0.5", "50%"],
  ["0.75", "75%"],
  ["1", "100%"],
  ["1.5", "150%"],
  ["2", "200%"],
] as const;
type Zoom = (typeof ZOOMS)[number][0];

/** An image, never injected markup, so nothing in the page can run or restyle the app. */
function PageImage({ svg, number, count, zoom, paper, onPick }: {
  svg: string;
  number: number;
  count: number;
  zoom: Zoom;
  paper: Layout["paper"];
  /** Where the click landed, in points. */
  onPick?: (x: number, y: number) => void;
}) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    const next = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [svg]);
  const [width, height] = PAPER_PT[paper].map((pt) => Math.round(pt * PX_PER_PT)) as [number, number];
  return (
    <img
      className={onPick ? "paper paper-live" : "paper"}
      // A shortcut for the mouse. The outline reaches every field by keyboard.
      onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        const [wide, high] = PAPER_PT[paper];
        onPick?.(((event.clientX - box.left) / box.width) * wide, ((event.clientY - box.top) / box.height) * high);
      }}
      src={url}
      width={width}
      height={height}
      alt={`Page ${number} of ${count}`}
      style={{ width: zoom === "fit" ? "100%" : width * Number(zoom), height: "auto", aspectRatio: `${width} / ${height}` }}
    />
  );
}

function pageSummary(preview: Schema["Preview"]): string {
  const pages = preview.page_count === 1 ? "1 page" : `${preview.page_count} pages`;
  return preview.page_limit ? `${pages}, limit ${preview.page_limit}` : pages;
}

function FitReport({ result, onClose }: { result: Schema["FitResult"]; onClose: () => void }) {
  const { draft, change, say, goTo } = useEditor();
  const hidden = new Set(
    draft.sections.flatMap((s) => s.items.flatMap((i) => [i, ...i.children])).filter((i) => !i.visible).map((i) => i.id),
  );
  const cuts = (result.suggestions ?? []).filter((s) => s.cut_words > 0);
  const suggestions = (result.suggestions ?? []).filter((s) => s.cut_words === 0);
  return (
    <div className="notice fit-report">
      <div className="stack-small">
        <p role="status">
          <strong>{result.fits ? "It fits." : "It still does not fit."}</strong>{" "}
          {result.changes.length > 0 ? "Layout changes, which Undo reverses:" : "No layout change was needed or possible."}
        </p>
        {result.changes.length > 0 && (
          <ul>
            {result.changes.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        )}
        {cuts.length > 0 && (
          <>
            <p>These run just past a line, so a small cut saves a whole one:</p>
            <ul className="plain">
              {cuts.map((s) => (
                <li key={s.item_id} className="pick-row">
                  <p>
                    {s.text} (about {s.cut_words === 1 ? "1 word" : `${s.cut_words} words`} too long)
                  </p>
                  <button
                    type="button"
                    className="btn"
                    aria-label={`Edit bullet: ${s.text}`}
                    onClick={() => goTo({ item_id: s.item_id, section_id: null, field: "text" })}
                  >
                    Edit
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
        {suggestions.length > 0 && (
          <>
            <p>Hiding a bullet also saves space. Later bullets without a figure come first. Nothing is hidden unless you choose it.</p>
            <ul className="plain">
              {suggestions.map((s) => (
                <li key={s.item_id} className="pick-row">
                  <p>
                    {s.text} (saves {s.lines_saved === 1 ? "1 line" : `${s.lines_saved} lines`})
                  </p>
                  <button
                    type="button"
                    className="btn"
                    aria-label={`Hide bullet: ${s.text}`}
                    disabled={hidden.has(s.item_id)}
                    onClick={() => {
                      change((old) => updateItem(old, s.item_id, (i) => ({ ...i, visible: false })));
                      say("Hidden in this document. Undo brings it back.");
                    }}
                  >
                    {hidden.has(s.item_id) ? "Hidden" : "Hide"}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
        <button type="button" className="btn" onClick={onClose}>
          Close this report
        </button>
      </div>
    </div>
  );
}

export function PagePane() {
  const { draft, change, goTo } = useEditor();
  const [zoom, setZoom] = useState<Zoom>("fit");
  const [report, setReport] = useState<Schema["FitResult"] | null>(null);
  const fit = useAction();
  const preview = useDebouncedRequest(
    draft,
    (body, signal) => unwrap(api.POST("/api/drafts/preview", { body, signal })),
    PREVIEW_DELAY_MS,
  );
  const { data } = preview;
  const over = data?.overflow_lines ?? 0;
  const tooLong = !!data?.page_limit && data.page_count > data.page_limit;
  const spots = data?.spots ?? [];
  const pick = (page: number) => (x: number, y: number) => {
    const spot = spotAt(spots, page, x, y);
    if (!spot) return;
    // The page has no id for the contact details; a document has only one set.
    const item_id = spot.item_id === "profile" ? draft.profile?.id : spot.item_id;
    goTo({ item_id: item_id ?? null, section_id: spot.section_id ?? null, field: spot.field });
  };
  const runFit = () =>
    fit.run(async () => {
      const result = await unwrap(api.POST("/api/drafts/fit", { body: draft }));
      if (result.changes.length > 0) change((old) => ({ ...old, layout: result.layout }));
      setReport(result);
    });
  return (
    <section className="pane pane-page" aria-label="Page">
      <div className="row page-tools">
        <SelectField label="Zoom" value={zoom} onChange={setZoom} options={ZOOMS} />
        <div className="page-facts" aria-live="polite">
          {data && <p>{pageSummary(data)}</p>}
          {spots.length > 0 && <p className="hint">Click the page to edit that text</p>}
          {(over > 0 || tooLong) && (
            <p className="over">
              <AlertIcon /> {over > 0 ? `Over by ${over === 1 ? "1 line" : `${over} lines`}` : "Over the page limit"}
            </p>
          )}
        </div>
        {draft.layout.page_limit !== null && (
          <button type="button" className="btn" disabled={fit.busy || !data} onClick={() => void runFit()}>
            {fit.busy ? "Fitting" : draft.layout.page_limit === 1 ? "Fit to 1 page" : `Fit to ${draft.layout.page_limit} pages`}
          </button>
        )}
      </div>
      {fit.error && <ErrorNote error={fit.error} onRetry={() => void runFit()} />}
      {report && <FitReport result={report} onClose={() => setReport(null)} />}
      {preview.error && (
        <ErrorNote error={preview.error} onRetry={preview.refresh}>
          {data && <p>The page below is the last one that worked.</p>}
        </ErrorNote>
      )}
      {!data && !preview.error && <Loading what="the page" />}
      {data && (
        <div className="papers" tabIndex={0} role="group" aria-label="Page preview" aria-busy={preview.pending}>
          {data.pages.map((svg, index) => (
            <PageImage key={index} svg={svg} number={index + 1} count={data.pages.length} zoom={zoom} paper={draft.layout.paper} onPick={spots.length > 0 ? pick(index + 1) : undefined} />
          ))}
        </div>
      )}
    </section>
  );
}
