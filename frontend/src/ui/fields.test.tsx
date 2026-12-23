import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it } from "vitest";
import type { DateRange } from "../document/types";
import { DateRangeFields, ListField } from "./fields";

it("lets a comma be typed before the next item", async () => {
  let latest: string[] = [];
  function Host() {
    const [value, setValue] = useState(["SQL"]);
    latest = value;
    return <ListField label="Skills" as="commas" value={value} onChange={setValue} />;
  }
  render(<Host />);
  await userEvent.type(screen.getByLabelText("Skills"), ", Py");
  expect(screen.getByLabelText("Skills")).toHaveValue("SQL, Py");
  expect(latest).toEqual(["SQL", "Py"]);
});

it("never invents a month, and clears the end when a range is current", async () => {
  let latest: DateRange | undefined;
  function Host() {
    const [value, setValue] = useState<DateRange>({ start: null, end: { year: 2024, month: 5 }, present: false });
    latest = value;
    return <DateRangeFields value={value} onChange={setValue} />;
  }
  render(<Host />);
  await userEvent.type(screen.getByLabelText("Start year"), "202");
  expect(latest?.start).toBeNull();
  await userEvent.type(screen.getByLabelText("Start year"), "2");
  expect(latest?.start).toEqual({ year: 2022, month: null });
  await userEvent.click(screen.getByLabelText("Still current"));
  expect(latest).toMatchObject({ end: null, present: true });
});
