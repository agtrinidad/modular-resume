import type { Schema } from "../api/client";

type Row = Schema["CompareRow"];

const KINDS: Record<Row["kind"], string> = {
  profile: "Contact details", section: "Section", entry: "Entry", bullet: "Bullet", text: "Text", skill: "Skills", letter: "Letter",
};

function status(row: Row, left: string, right: string): string {
  const base = {
    same: row.moved ? "" : "Same",
    changed: "Changed",
    left_only: `Only in ${left}`,
    right_only: `Only in ${right}`,
  }[row.status];
  const facts = row.facts_differ ? "Organization, title or dates differ" : "";
  return [base, row.moved && "Moved", facts].filter(Boolean).join(". ");
}

/** One side's text with its own changes marked: struck out on the left, underlined on the right. */
function Text({ row, side }: { row: Row; side: "left" | "right" }) {
  const mine = side === "left" ? "removed" : "added";
  const Mark = side === "left" ? "del" : "ins";
  if (row.status !== "changed") return <>{row[side]}</>;
  return (
    <>
      {(row.parts ?? [])
        .filter((part) => part.change === "same" || part.change === mine)
        .map((part, index) => (part.change === "same" ? part.text : <Mark key={index}>{part.text}</Mark>))}
    </>
  );
}

export function CompareRows({ rows, left, right }: { rows: Row[]; left: string; right: string }) {
  return (
    <table className="compare">
      <thead>
        <tr>
          <th scope="col">What</th>
          <th scope="col">{left}</th>
          <th scope="col">{right}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={index} data-status={row.status}>
            <th scope="row">
              <span className="compare-kind">{KINDS[row.kind]}</span>
              <span className={row.status === "same" && !row.moved ? "tag" : "tag tag-edited"}>{status(row, left, right)}</span>
              {row.kind !== "section" && row.section && <span className="tag">{[row.section, row.under].filter(Boolean).join(": ")}</span>}
            </th>
            {(["left", "right"] as const).map((side) => (
              <td key={side} data-label={side === "left" ? left : right}>
                {row[side] ? <Text row={row} side={side} /> : <span className="hint">Not here</span>}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
