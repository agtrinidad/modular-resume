import { expect, it } from "vitest";
import { readSide, writeSide } from "./sides";

it("reads back what it wrote", () => {
  for (const text of ["document-a1", "version-a1-b2", "export-a1-b2"]) expect(writeSide(readSide(text))).toBe(text);
});

it("treats an incomplete address as nothing chosen", () => {
  for (const text of [undefined, "none", "version-a1", "photo-a1-b2", "document-"]) expect(readSide(text)).toBeNull();
});
