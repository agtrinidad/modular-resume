import type { Schema } from "../api/client";

type Spot = Schema["PageSpot"];

/** The field printed at a point on the page: the last one that starts at or above it. */
export function spotAt(spots: readonly Spot[], page: number, x: number, y: number): Spot | undefined {
  let line: Spot | undefined;
  for (const spot of spots) {
    const above = spot.page < page || (spot.page === page && spot.y <= y);
    if (above && (!line || spot.page > line.page || (spot.page === line.page && spot.y > line.y))) line = spot;
  }
  if (!line) return spots[0];
  const { page: onPage, y: top } = line;
  const row = spots.filter((spot) => spot.page === onPage && spot.y === top).sort((a, b) => a.x - b.x);
  return row.findLast((spot) => spot.x <= x) ?? row[0];
}
