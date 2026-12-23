import { dateText, sameValue } from "../document/content";
import { STATUS_NAMES, claimsOf, newFacts, partLine, printedTitle, withoutFacts, type Fact } from "../document/study";
import type { DocItem, EntryContent } from "../document/types";
import { useChoice } from "../ui/Confirm";
import { useEditor } from "./EditorContext";

const FACT_NAMES: Record<Fact, string> = {
  organization: "Organization", title: "Title", dates: "Dates", status: "Finished or not", study: "Field of study, grade or honors",
};

/** The names the form uses. */
function factName(entry: EntryContent, fact: Fact): string {
  if (entry.category === "education" && fact === "organization") return "School";
  if (entry.category === "education" && fact === "title") return "Degree or program";
  return FACT_NAMES[fact];
}

function factText(entry: EntryContent, fact: Fact): string {
  switch (fact) {
    case "dates":
      return dateText(entry.dates);
    case "status":
      return entry.status === "not_completed" ? printedTitle(entry) : STATUS_NAMES[entry.status ?? "not_stated"];
    case "study":
      return claimsOf(entry).map(partLine).join("; ");
    default:
      return entry[fact];
  }
}

/** Asks about facts that neither the library nor the document said before, then makes the edit. */
export function useFactEdit() {
  const { library, editContent, statuses, updateEverywhere } = useEditor();
  const choose = useChoice();
  /** `content` is what the document says now. False when the facts were refused; other typing is kept either way. */
  return async (item: DocItem, content: EntryContent, typed: EntryContent): Promise<boolean> => {
    if (sameValue(typed, content)) return true;
    const found = library.get(item.library_id)?.content;
    const source = found?.kind === "entry" ? found : content;
    const facts = newFacts(typed, content, source);
    const used = statuses.get(item.id)?.used_in ?? 1;
    // Edits already made only here must not slip into the library along with the fact.
    const canShare = item.mode === "shared";
    const answer = facts.length > 0
      ? await choose({
        title: facts.length === 1 ? "Change a fact in this document?" : `Change ${facts.length} facts in this document?`,
        body: (
          <>
            <dl className="facts">
              {facts.map((fact) => (
                <div key={fact}>
                  <dt>{factName(typed, fact)}</dt>
                  <dd>Your library says: {factText(source, fact) || "nothing"}</dd>
                  <dd>This document will say: {factText(typed, fact) || "nothing"}</dd>
                </div>
              ))}
            </dl>
            <p>Documents that state different facts about you can raise questions, so check that this is right.</p>
            {canShare ? (
              <p>
                To correct or complete your history, change it everywhere. That updates your library
                {used > 1 && ` and the ${used} documents that use this entry, except where it was edited separately`}.
              </p>
            ) : (
              <p>To change it in your library too, open More on this entry afterwards and choose "Update everywhere".</p>
            )}
          </>
        ),
        // Most changes to a shared entry correct it, and those belong in the library.
        confirm: canShare ? "Change it everywhere" : "Yes, change it here",
        other: canShare ? "Yes, change it here" : undefined,
        cancel: canShare ? "Go back to the library version" : "Go back to what it said",
      })
      : "yes";
    const next = answer === "no" ? withoutFacts(typed, content, source, facts) : typed;
    if (!sameValue(next, content)) editContent(item, next, "facts", true);
    if (facts.length > 0 && canShare && answer === "yes") await updateEverywhere(item, true);
    return answer !== "no";
  };
}
