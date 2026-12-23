import { useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schema } from "./client";

type FileBody = { file: string };

/** The generated type says `string` for uploads, so the real File goes in through the serializer. */
function upload(file: File) {
  return {
    body: { file: file.name } as FileBody,
    bodySerializer: () => {
      const form = new FormData();
      form.append("file", file);
      return form;
    },
  };
}

export const startImport = (file: File) => unwrap(api.POST("/api/imports", upload(file)));
export const restoreBackup = (file: File) => unwrap(api.POST("/api/restore", upload(file)));

export function useDocuments(archived: boolean) {
  return useQuery({
    queryKey: ["documents", archived],
    queryFn: () =>
      unwrap(api.GET("/api/documents", { params: { query: { include_archived: archived } } })),
  });
}

/** Archived items are included because documents may still show them. */
export function useLibrary() {
  return useQuery({
    queryKey: ["library"],
    queryFn: () => unwrap(api.GET("/api/library", { params: { query: { include_archived: true } } })),
  });
}

export const getDocument = (id: string) =>
  unwrap(api.GET("/api/documents/{document_id}", { params: { path: { document_id: id } } }));

export const saveDocument = (body: Schema["Document-Input"]) =>
  unwrap(
    api.PUT("/api/documents/{document_id}", { params: { path: { document_id: body.id } }, body }),
  );

export const createDocument = (body: Schema["DocumentInput"]) =>
  unwrap(api.POST("/api/documents", { body }));

export const createLibraryItem = (
  content: Schema["LibraryItem"]["content"],
  parentId: string | null = null,
) =>
  unwrap(api.POST("/api/library", { body: { content, parent_id: parentId, tags: [], evidence_note: "" } }));

export const updateLibraryItem = (
  item: Schema["LibraryItem"],
  patch: Partial<Schema["LibraryItemInput"]>,
) =>
  unwrap(
    api.PUT("/api/library/{item_id}", {
      params: { path: { item_id: item.id } },
      body: {
        content: item.content,
        parent_id: item.parent_id ?? null,
        tags: item.tags ?? [],
        evidence_note: item.evidence_note,
        ...patch,
        base_revision: item.revision,
      },
    }),
  );

export const itemUsage = (id: string) =>
  unwrap(api.GET("/api/library/{item_id}/usage", { params: { path: { item_id: id } } }));

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  // The browser reads the URL after the click returns.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export async function downloadSnapshot(snapshot: Schema["SnapshotInfo"]) {
  const blob = await unwrap<unknown>(
    api.GET("/api/snapshots/{snapshot_id}/file", {
      params: { path: { snapshot_id: snapshot.id } },
      parseAs: "blob",
    }),
  );
  saveBlob(blob as Blob, snapshot.filename);
}

export async function downloadBackup() {
  const blob = await unwrap<unknown>(api.GET("/api/backup", { parseAs: "blob" }));
  const day = new Date().toLocaleDateString("en-CA");
  saveBlob(blob as Blob, `modular-resume-${day}.mrbackup.zip`);
}
