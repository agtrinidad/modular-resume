import { useQuery } from "@tanstack/react-query";
import { getDocument } from "../api/calls";
import { useDirections } from "../api/tailoring";
import { AlertIcon } from "../ui/Icons";

/** Says so before copying when a direction names sections the document does not have. */
export function DirectionFit({ directionId, documentId }: { directionId: string | null; documentId: string }) {
  const directions = useDirections();
  const wanted = directions.data?.find((d) => d.id === directionId)?.section_order ?? [];
  const document = useQuery({
    queryKey: ["base", documentId],
    queryFn: () => getDocument(documentId),
    enabled: wanted.length > 0 && documentId !== "",
    gcTime: 0,
  });
  const titles = (document.data?.sections ?? []).map((s) => s.title.trim());
  const known = new Set(titles.map((t) => t.toLowerCase()));
  const missing = wanted.filter((t) => !known.has(t.trim().toLowerCase()));
  if (!document.data || missing.length === 0) return null;
  return (
    <div className="notice" role="status">
      <AlertIcon />
      <p>
        This document has no section called {missing.join(" or ")}, so the direction cannot move it. Its sections are{" "}
        {titles.filter(Boolean).join(", ")}.
      </p>
    </div>
  );
}
