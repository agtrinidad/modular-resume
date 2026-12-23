import { expect, it } from "vitest";
import { record, redo, startHistory, undo } from "./history";

it("joins typing in one field into one step", () => {
  let history = startHistory("");
  history = record(history, "a", "field-1", 1000);
  history = record(history, "ab", "field-1", 1500);
  history = record(history, "abc", "field-2", 1600);
  history = record(history, "abcd", "field-2", 5000);
  expect(history.past).toEqual(["", "ab", "abc"]);
  expect(undo(history).present).toBe("abc");
  expect(undo(undo(history)).present).toBe("ab");
});

it("never joins separate actions, and starts a new step after an undo", () => {
  let history = record(record(startHistory(0), 1, null, 1), 2, null, 2);
  expect(history.past).toEqual([0, 1]);
  history = record(undo(record(history, 3, "t", 3)), 4, "t", 4);
  expect(undo(history).present).toBe(2);
});

it("redoes until a new edit, and is safe at both ends", () => {
  const edited = record(startHistory("a"), "b", null, 1);
  const back = undo(edited);
  expect(undo(back)).toBe(back);
  expect(redo(back).present).toBe("b");
  expect(redo(edited)).toBe(edited);
  expect(record(back, "c", null, 2).future).toEqual([]);
});
