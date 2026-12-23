import { useQuery } from "@tanstack/react-query";
import { getDocument, useLibrary } from "../api/calls";
import { contentOf, entryName } from "../document/content";
import { hiddenPartsOf, partLine } from "../document/study";
import { toDraft, type Draft } from "../document/types";
import { AlertIcon } from "../ui/Icons";

interface Props {
  documentId: string;
  /** The document as it is on screen, when it is open and may be newer than the saved one. */
  open?: Draft;
}

/** A minor hidden for one kind of job may matter for the next, and a copy hides it too. */
export function HiddenInCopy({ documentId, open }: Props) {
  const library = useLibrary();
  const saved = useQuery({
    queryKey: ["base", documentId],
    queryFn: () => getDocument(documentId),
    enabled: !open && documentId !== "",
    gcTime: 0,
  });
  const draft = open ?? (saved.data && toDraft(saved.data));
  if (!draft || !library.data) return null;
  const items = new Map(library.data.map((item) => [item.id, item]));
  const found = draft.sections.flatMap((section) =>
    section.items.flatMap((item) => {
      const content = contentOf(item, items);
      if (content?.kind !== "entry") return [];
      return hiddenPartsOf(content, item.hidden_parts).map((part) => `${partLine(part)} (${entryName(content)})`);
    }),
  );
  if (found.length === 0) return null;
  return (
    <div className="notice" role="status">
      <AlertIcon />
      <div>
        <p>Hidden in this document, so also in the copy:</p>
        <ul>
          {found.map((text, index) => (
            <li key={index}>{text}</li>
          ))}
        </ul>
        <p>You can show each one again in the copy, on its entry.</p>
      </div>
    </div>
  );
}
