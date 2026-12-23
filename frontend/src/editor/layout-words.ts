import type { Layout } from "../document/types";
import { LIMITS, type LimitedKey } from "./limits";

type Choices<K extends keyof Layout> = readonly (readonly [Layout[K], string])[];

export const PAPERS: Choices<"paper"> = [["us-letter", "US Letter"], ["a4", "A4"]];
export const DATES: Choices<"date_format"> = [["month_yyyy", "June 2024"], ["mon_yyyy", "Jun 2024"], ["mm_yyyy", "06/2024"], ["yyyy", "2024"]];
export const PLACES: Choices<"location_place"> = [["beside", "Beside the organization"], ["right", "On the right, dates below"]];
export const STUDY_STYLES: Choices<"study_style"> = [["lines", "On lines of their own"], ["compact", "On the degree line"]];

const CHOICES: Partial<Record<keyof Layout, readonly (readonly [unknown, string])[]>> = {
  paper: PAPERS, date_format: DATES, location_place: PLACES, study_style: STUDY_STYLES,
};
export const CHOICE_NAMES = {
  paper: "Paper", font: "Font", date_format: "Dates look like", location_place: "Location", study_style: "Majors and minors",
} as const satisfies Partial<Record<keyof Layout, string>>;

const isLimited = (key: keyof Layout): key is LimitedKey => key in LIMITS;

function shown(key: keyof Layout, layout: Layout): string {
  const value = layout[key];
  if (value === null) return "no limit";
  if (!isLimited(key)) return CHOICES[key]?.find(([choice]) => choice === value)?.[1] ?? String(value);
  return `${value} ${key === "page_limit" && value === 1 ? "page" : LIMITS[key].unit}`;
}

export interface LayoutChange {
  key: keyof Layout;
  text: string;
}

/** What a saved format would change, one readable line per setting. */
export function layoutChanges(from: Layout, to: Layout): LayoutChange[] {
  return (Object.keys(to) as (keyof Layout)[])
    .filter((key) => from[key] !== to[key])
    .map((key) => {
      const name = isLimited(key) ? LIMITS[key].label : CHOICE_NAMES[key];
      return { key, text: `${name}: ${shown(key, to)} (now ${shown(key, from)})` };
    });
}
