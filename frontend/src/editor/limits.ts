import type { Layout } from "../document/types";

/** The bounds of LayoutSettings. limits.test.ts compares them with openapi.json. */
export const LIMITS = {
  font_size_pt: { min: 8, max: 13, step: 0.5, label: "Font size", unit: "pt" },
  margin_x_in: { min: 0.4, max: 1.5, step: 0.05, label: "Side margins", unit: "in" },
  margin_y_in: { min: 0.4, max: 1.5, step: 0.05, label: "Top and bottom margins", unit: "in" },
  line_spacing: { min: 0.9, max: 1.5, step: 0.05, label: "Line spacing", unit: "times" },
  section_spacing_pt: { min: 0, max: 24, step: 1, label: "Space between sections", unit: "pt" },
  entry_spacing_pt: { min: 0, max: 24, step: 1, label: "Space between entries", unit: "pt" },
  page_limit: { min: 1, max: 30, step: 1, label: "Page limit", unit: "pages" },
} as const satisfies Partial<Record<keyof Layout, unknown>>;

export type LimitedKey = keyof typeof LIMITS;
