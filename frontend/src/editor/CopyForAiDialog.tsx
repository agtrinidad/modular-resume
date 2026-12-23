import { useId, useMemo, useRef, useState } from "react";
import { api, unwrap } from "../api/client";
import { Dialog } from "../ui/Dialog";
import { CheckField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useDebouncedRequest } from "../ui/useDebouncedRequest";
import { useEditor } from "./EditorContext";

export function CopyForAiDialog({ onPaste, onClose }: { onPaste: () => void; onClose: () => void }) {
  const { draft, documentId } = useEditor();
  const [contact, setContact] = useState(false);
  const [result, setResult] = useState("");
  const area = useRef<HTMLTextAreaElement>(null);
  const id = useId();
  const input = useMemo(() => ({ document: draft, document_id: documentId, markers: true, include_contact: contact }), [draft, documentId, contact]);
  const { data, error, pending, refresh } = useDebouncedRequest(
    input,
    (body, signal) => unwrap(api.POST("/api/drafts/markdown", { body, signal })),
    0,
  );
  const copy = async () => {
    if (!data) return;
    try {
      await navigator.clipboard.writeText(data.text);
      setResult("Copied");
    } catch {
      area.current?.select();
      setResult("The browser did not allow copying. The text is selected: press Ctrl+C or Cmd+C.");
    }
  };
  return (
    <Dialog
      title="Copy for AI"
      wide
      onClose={onClose}
      actions={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
          <button type="button" className="btn" onClick={onPaste}>
            Paste edited text
          </button>
          <button type="button" className="btn btn-primary" disabled={!data || pending || !!error} onClick={() => void copy()}>
            Copy this text
          </button>
        </>
      }
    >
      <p>
        Employers, schools and dates in this text can still identify you, even without your name. Once you paste it somewhere, it is out
        of this app&apos;s control.
      </p>
      <p>To bring edits back, ask for the markers in curly brackets to be kept. Then open this again and choose Paste edited text.</p>
      <CheckField
        label="Include my contact details"
        checked={contact}
        onChange={(next) => {
          setContact(next);
          setResult("");
        }}
      />
      {error && <ErrorNote error={error} onRetry={refresh} />}
      {!data && !error && <Loading what="the text" />}
      {data && (
        <>
          <p>{data.withheld.length > 0 ? `Left out: ${data.withheld.join(", ")}` : "Nothing was left out."}</p>
          {data.warnings.length > 0 && (
            <div className="notice">
              <div>
                <p>
                  <strong>Check before copying</strong>
                </p>
                <ul>
                  {data.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
          <div className="field">
            <label htmlFor={id}>Exactly what will be copied</label>
            <textarea id={id} ref={area} className="copy-text" readOnly rows={12} value={data.text} />
          </div>
        </>
      )}
      <p role="status">{result}</p>
    </Dialog>
  );
}
