import type { ReactNode } from "react";
import type { Schema } from "../api/client";

/** The original text on the left, what was made of it on the right. */
export function SourceBeside({ source, lines, children }: {
  source: Schema["SourceLine"][];
  lines: number[];
  children: ReactNode;
}) {
  const wanted = new Set(lines);
  const found = source.filter((line) => wanted.has(line.number));
  if (source.length === 0) return <div className="import-fields">{children}</div>;
  return (
    <div className="beside">
      <div className="source" role="group" aria-label="From your file">
        <p className="source-title">From your file</p>
        {found.length === 0 ? (
          <p>No matching line in the file</p>
        ) : (
          <ol>
            {found.map((line) => (
              <li key={line.number} value={line.number}>
                {line.text}
              </li>
            ))}
          </ol>
        )}
      </div>
      <div className="import-fields">{children}</div>
    </div>
  );
}
