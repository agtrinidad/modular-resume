import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { DEFAULT_LAYOUT, type EntryContent } from "../document/types";
import { EntryFactFields, blankContent } from "./ContentFields";
import { PrintsAs } from "./StudyFields";

afterEach(cleanup);

const degree = (more: Partial<EntryContent>) =>
  ({ ...blankContent("entry", "education"), organization: "Oak College", title: "Bachelor of Arts", ...more }) as EntryContent;
const line = (kind: "major" | "minor" | "gpa", text: string) => ({ id: `${kind}-${text}`, kind, label: "", text, in_progress: false });

let latest: EntryContent;
function Form({ start, uncertain }: { start: EntryContent; uncertain?: string[] }) {
  const [content, setContent] = useState(start);
  latest = content;
  return <EntryFactFields content={content} uncertain={uncertain} onChange={(next) => setContent(next)} />;
}

it("prints only the title, the dates and a shown location in a one-line section", () => {
  const content = degree({ location: "Erie, PA", study: [line("major", "Law"), line("gpa", "3.8/4.0")] });
  const shown = (section: { condensed: boolean; condensed_location: boolean }) => {
    cleanup();
    render(<PrintsAs content={content} inDocument={{ hidden: [], onHide: vi.fn(), say: vi.fn(), layout: DEFAULT_LAYOUT, section }} />);
    return screen.getByRole("group", { name: "Prints as" }).textContent;
  };
  const oneLine = shown({ condensed: true, condensed_location: false });
  expect(oneLine).toContain("Bachelor of Arts");
  expect(oneLine).toContain("not printed in a one-line section");
  expect(oneLine).not.toMatch(/GPA|Law|Erie/);
  expect(shown({ condensed: true, condensed_location: true })).toContain("Erie, PA");
  expect(shown({ condensed: false, condensed_location: false })).toContain("GPA: 3.8/4.0");
});

it("does not let a degree that is over also be current", () => {
  render(<Form start={degree({ dates: { start: null, end: null, present: true, text: "" } as never })} />);
  fireEvent.click(screen.getByLabelText("Still studying"));
  expect(latest.dates!.present).toBe(true);
  expect(screen.queryByLabelText("Still current")).not.toBeNull();
  for (const name of ["Finished", "Left before finishing"]) {
    fireEvent.click(screen.getByLabelText(name));
    expect(latest.dates!.present).toBe(false);
    expect(screen.queryByLabelText("Still current")).toBeNull();
  }
  fireEvent.click(screen.getByRole("button", { name: "Clear this choice" }));
  expect(screen.queryByLabelText("Still current")).not.toBeNull();
});

it("puts the doubt about study lines on the lines that have text", () => {
  const doubts = () => screen.getAllByText("Check this").map((flag) => flag.closest("[data-part]")?.getAttribute("data-part"));
  render(<Form start={degree({ study: [line("minor", "Art"), line("gpa", "3.8/4.0")] })} uncertain={["study"]} />);
  expect(doubts()).toEqual(["minor-Art", "gpa-3.8/4.0"]);
  cleanup();
  render(<Form start={degree({ study: [line("major", "Law")] })} uncertain={["study"]} />);
  expect(doubts()).toEqual(["major-Law"]);
});

it("moves old lines, says how many and goes to the first one", () => {
  render(<Form start={degree({ details: ["GPA: 3.8/4.0"] })} />);
  fireEvent.click(screen.getByRole("button", { name: "Move to education fields" }));
  expect((document.activeElement as HTMLTextAreaElement).value).toBe("3.8/4.0");
  expect(screen.getByRole("status").textContent).toBe("Moved 1 line");
});

it("says which line moved", () => {
  render(<Form start={degree({ study: [line("minor", "Art"), line("gpa", "3.8/4.0")] })} />);
  fireEvent.click(screen.getByRole("button", { name: "More for minor" }));
  fireEvent.click(screen.getByRole("button", { name: "Move down" }));
  expect(latest.study!.map((p) => p.kind)).toEqual(["gpa", "minor"]);
  expect(screen.getByRole("status").textContent).toBe("Moved down: Minor in Art");
});
