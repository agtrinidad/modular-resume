import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { getDocument, useLibrary } from "../api/calls";
import type { Library } from "../document/types";
import { ErrorNote, Loading } from "../ui/States";
import { Editor } from "./Editor";

export function EditorScreen({ documentId }: { documentId: string }) {
  const client = useQueryClient();
  const found = useQuery({
    queryKey: ["document", documentId],
    queryFn: () => getDocument(documentId),
    // The editor owns the draft once loaded, so background reloads would only get in the way.
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const items = useLibrary();
  const [note, setNote] = useState("");
  const library: Library = useMemo(() => new Map((items.data ?? []).map((item) => [item.id, item])), [items.data]);
  if (found.isPending || items.isPending) return <Loading what="the document" />;
  const failed = found.isError ? found : items.isError && !items.data ? items : null;
  if (failed || !found.data) {
    return (
      <div className="page">
        <h1>Document</h1>
        <ErrorNote error={failed?.error} onRetry={() => void failed?.refetch()}>
          <a href="#/">Go to your documents</a>
        </ErrorNote>
      </div>
    );
  }
  return (
    <Editor
      key={`${found.data.id}-${found.dataUpdatedAt}`}
      initial={found.data}
      library={library}
      note={note}
      onReload={(next = "") => {
        setNote(next);
        return client.refetchQueries({ queryKey: ["document", documentId] });
      }}
    />
  );
}
