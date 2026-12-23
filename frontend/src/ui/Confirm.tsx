import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { Dialog } from "./Dialog";

interface Question {
  title: string;
  body: ReactNode;
  confirm: string;
  cancel?: string;
  /** A second way to say yes, for `useChoice`. */
  other?: string;
}

type Choice = "yes" | "other" | "no";

const ConfirmContext = createContext<(question: Question) => Promise<Choice>>(async () => "no");

/** For closing a form that holds typed or pasted text. */
export const loseText = (what: string): Question => ({
  title: "Close without saving?",
  body: <p>{what} will be lost.</p>,
  confirm: "Close without saving",
  cancel: "Keep editing",
});

export const useChoice = () => useContext(ConfirmContext);

export function useConfirm() {
  const choose = useChoice();
  return useCallback(async (question: Question) => (await choose(question)) === "yes", [choose]);
}

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<{ question: Question; answer: (choice: Choice) => void } | null>(null);
  const ask = useCallback(
    (question: Question) => new Promise<Choice>((answer) => setOpen({ question, answer })),
    [],
  );
  const finish = (choice: Choice) => {
    open?.answer(choice);
    setOpen(null);
  };
  return (
    <ConfirmContext value={ask}>
      {children}
      {open && (
        <Dialog
          title={open.question.title}
          onClose={() => finish("no")}
          actions={
            <>
              <button type="button" className="btn" onClick={() => finish("no")}>
                {open.question.cancel ?? "Cancel"}
              </button>
              {open.question.other && (
                <button type="button" className="btn" onClick={() => finish("other")}>
                  {open.question.other}
                </button>
              )}
              <button type="button" className="btn btn-primary" onClick={() => finish("yes")}>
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
