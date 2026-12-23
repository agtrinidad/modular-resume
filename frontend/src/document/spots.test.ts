import { expect, it } from "vitest";
import { spotAt } from "./spots";

const spot = (page: number, x: number, y: number, field: string) => ({ page, x, y, field, item_id: field, section_id: null });
const SPOTS = [spot(1, 200, 36, "name"), spot(1, 36, 100, "organization"), spot(1, 450, 100, "dates"), spot(1, 54, 124, "text"), spot(2, 36, 36, "items")];
const at = (page: number, x: number, y: number) => spotAt(SPOTS, page, x, y)?.field;

it("finds the field a click lands on", () => {
  expect(at(1, 60, 130)).toBe("text");
  expect(at(1, 60, 105)).toBe("organization");
  expect(at(1, 500, 105)).toBe("dates");
  expect(at(1, 10, 105)).toBe("organization");
});

it("uses the nearest field above blank space and page breaks", () => {
  expect(at(1, 300, 700)).toBe("text");
  expect(at(2, 300, 20)).toBe("text");
  expect(at(2, 300, 40)).toBe("items");
  expect(at(1, 5, 5)).toBe("name");
  expect(spotAt([], 1, 0, 0)).toBeUndefined();
});
