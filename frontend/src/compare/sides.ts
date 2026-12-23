import type { Schema } from "../api/client";

/** One side of a comparison. A version or export also names its document, so the screen can list the others. */
export interface Side {
  documentId: string;
  kind: Schema["CompareSide"]["kind"];
  id: string;
}

/** "document-<id>", "version-<document>-<id>" or "export-<document>-<id>", used in the address. */
export function readSide(text: string | undefined): Side | null {
  const [kind, documentId, id] = (text ?? "").split("-");
  if (!documentId) return null;
  if (kind === "document") return { kind, documentId, id: documentId };
  return id && (kind === "version" || kind === "export") ? { kind, documentId, id } : null;
}

export const writeSide = (side: Side | null) =>
  !side ? "none" : side.kind === "document" ? `document-${side.id}` : `${side.kind}-${side.documentId}-${side.id}`;
