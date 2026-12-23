import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { Dialog } from "./Dialog";

interface Question {
  title: string;
  body: ReactNode;
  confirm: string;
  cancel?: string;
}

const ConfirmContext = createContext<(question: Question) => Promise<boolean>>(async () => false);

export const useConfirm = () => useContext(ConfirmContext);

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<{ question: Question; answer: (yes: boolean) => void } | null>(null);
  const ask = useCallback(
    (question: Question) => new Promise<boolean>((answer) => setOpen({ question, answer })),
    [],
  );
  const finish = (yes: boolean) => {
    open?.answer(yes);
    setOpen(null);
  };
  return (
    <ConfirmContext value={ask}>
      {children}
      {open && (
        <Dialog
          title={open.question.title}
          onClose={() => finish(false)}
          actions={
            <>
              <button type="button" className="btn" onClick={() => finish(false)}>
                {open.question.cancel ?? "Cancel"}
              </button>
              <button type="button" className="btn btn-primary" onClick={() => finish(true)}>
                {open.question.confirm}
              </button>
            </>
          }
        >
          {open.question.body}
        </Dialog>
      )}
    </ConfirmContext>
  );
}
