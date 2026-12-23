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
    >
      <h2 id={titleId}>{title}</h2>
      <div className="dialog-body">{children}</div>
      <div className="row dialog-actions">
        {actions ?? (
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
        )}
      </div>
    </dialog>
  );
}
