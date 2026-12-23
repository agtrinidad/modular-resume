import { useKeepFocus } from "./keepFocus";
import { useId, useLayoutEffect, useRef, type ReactNode } from "react";

interface Props {
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Buttons that finish the task. "Close" is added when this is left out. */
  actions?: ReactNode;
  wide?: boolean;
}

/** The native dialog supplies the focus trap, Escape and the return of focus. */
export function Dialog({ title, onClose, children, actions, wide }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useKeepFocus(ref);
  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  const actionsRow = useRef<HTMLDivElement>(null);
  // The buttons stay in view over the fields, so a field that gets focus must stop above them.
  useLayoutEffect(() => {
    const row = actionsRow.current;
    if (!row || !("ResizeObserver" in globalThis)) return;
    const observer = new ResizeObserver(() => ref.current?.style.setProperty("scroll-padding-bottom", `${row.offsetHeight + 8}px`));
    observer.observe(row);
    return () => observer.disconnect();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "dialog dialog-wide" : "dialog"}
      aria-labelledby={titleId}
      onCancel={(event) => {
        if (event.target !== ref.current) return;
        event.preventDefault();
        onClose();
      }}
      // Escape is answered here because a browser that gets it twice in a row closes every open
      // dialog without asking, and with it any typed text.
      onKeyDown={(event) => {
        if (event.key !== "Escape" || event.defaultPrevented || event.nativeEvent.isComposing) return;
        if ((event.target as Element).closest("dialog") !== ref.current) return;
        event.preventDefault();
        onClose();
      }}
    >
      <h2 id={titleId}>{title}</h2>
      <div className="dialog-body">{children}</div>
      <div ref={actionsRow} className="row dialog-actions">
        {actions ?? (
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
        )}
      </div>
    </dialog>
  );
}
