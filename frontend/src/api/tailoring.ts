import { useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schema } from "./client";

export type Application = Schema["Application"];
export type Direction = Schema["Direction"];

const application = (id: string) => ({ params: { path: { application_id: id } } });
const direction = (id: string) => ({ params: { path: { direction_id: id } } });
const document = (id: string) => ({ params: { path: { document_id: id } } });
const version = (id: string) => ({ params: { path: { version_id: id } } });

/** The generated types mark fields with defaults as optional; the forms need them present. */
export function applicationInput(from: Partial<Application> = {}): Required<Schema["ApplicationInput"]> {
  return {
    company: from.company ?? "",
    role: from.role ?? "",
    deadline: from.deadline ?? null,
    url: from.url ?? "",
    posting: from.posting ?? "",
    notes: from.notes ?? "",
    direction_id: from.direction_id ?? null,
    added_terms: from.added_terms ?? [],
    ignored_terms: from.ignored_terms ?? [],
  };
}

export const useDirections = () =>
  useQuery({ queryKey: ["directions"], queryFn: () => unwrap(api.GET("/api/directions")) });

export const saveDirection = (input: Schema["DirectionInput"], old?: Direction) =>
  old
    ? unwrap(api.PUT("/api/directions/{direction_id}", { ...direction(old.id), body: { ...input, base_version: old.version } }))
    : unwrap(api.POST("/api/directions", { body: input }));

export const deleteDirection = (id: string) => unwrap(api.DELETE("/api/directions/{direction_id}", direction(id)));

export const useApplications = () =>
  useQuery({
    queryKey: ["applications"],
    queryFn: () => unwrap(api.GET("/api/applications", { params: { query: { include_archived: true } } })),
  });

export const useApplication = (id: string | null) =>
  useQuery({
    queryKey: ["applications", id],
    queryFn: () => unwrap(api.GET("/api/applications/{application_id}", application(id!))),
    enabled: id !== null,
  });

export const startApplication = (input: Schema["ApplicationInput"], baseId: string | null) =>
  unwrap(api.POST("/api/applications", { body: { application: input, base_document_id: baseId } }));

export const saveApplication = (old: Application, patch: Partial<Schema["ApplicationInput"]>) =>
  unwrap(
    api.PUT("/api/applications/{application_id}", {
      ...application(old.id),
      body: { ...applicationInput(old), ...patch, base_version: old.version },
    }),
  );

export const archiveApplication = (id: string, archived: boolean) =>
  unwrap(api.POST("/api/applications/{application_id}/archive", { ...application(id), body: { archived } }));

export const deleteApplication = (id: string) => unwrap(api.DELETE("/api/applications/{application_id}", application(id)));

export const addApplicationDocument = (id: string, baseId: string) =>
  unwrap(api.POST("/api/applications/{application_id}/documents", { ...application(id), body: { base_document_id: baseId } }));

export const jobTerms = (id: string, body: Schema["DocumentInput"], signal: AbortSignal) =>
  unwrap(api.POST("/api/applications/{application_id}/terms", { ...application(id), body, signal }));

export const useVersions = (documentId: string) =>
  useQuery({
    queryKey: ["versions", documentId],
    queryFn: () => unwrap(api.GET("/api/documents/{document_id}/versions", document(documentId))),
    enabled: documentId !== "",
  });

export const createVersion = (documentId: string, name: string) =>
  unwrap(api.POST("/api/documents/{document_id}/versions", { ...document(documentId), body: { name } }));

export const restoreVersion = (id: string, documentVersion: number) =>
  unwrap(api.POST("/api/versions/{version_id}/restore", { ...version(id), body: { version: documentVersion } }));

export const deleteVersion = (id: string) => unwrap(api.DELETE("/api/versions/{version_id}", version(id)));

export const useSnapshots = (documentId: string) =>
  useQuery({
    queryKey: ["snapshots", documentId],
    queryFn: () => unwrap(api.GET("/api/documents/{document_id}/snapshots", document(documentId))),
    enabled: documentId !== "",
  });

export const setScore = (snapshotId: string, score: Schema["ExternalScore"] | null) =>
  unwrap(api.PUT("/api/snapshots/{snapshot_id}/score", { params: { path: { snapshot_id: snapshotId } }, body: { score } }));

export const reviewMarkdown = (documentId: string, text: string, draft: Schema["DocumentInput"]) =>
  unwrap(api.POST("/api/documents/{document_id}/markdown-review", { ...document(documentId), body: { text, document: draft } }));
