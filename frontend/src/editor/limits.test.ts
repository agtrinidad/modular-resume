import { expect, it } from "vitest";
import openapi from "../../openapi.json";
import { DEFAULT_LAYOUT } from "../document/types";
import { LIMITS } from "./limits";

type Bounds = { minimum?: number; maximum?: number; default?: unknown; anyOf?: Bounds[] };

it("matches the bounds and defaults in the API schema", () => {
  const properties = openapi.components.schemas.LayoutSettings.properties as Record<string, Bounds>;
  for (const [key, { min, max }] of Object.entries(LIMITS)) {
    const found = properties[key]?.anyOf?.find((b) => b.minimum !== undefined) ?? properties[key];
    expect([key, min, max]).toEqual([key, found?.minimum, found?.maximum]);
  }
  for (const [key, value] of Object.entries(DEFAULT_LAYOUT)) expect([key, value]).toEqual([key, properties[key]?.default]);
});
