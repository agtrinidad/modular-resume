import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { Schema } from "../api/client";
import { setScore } from "../api/tailoring";
import { TextField } from "../ui/fields";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";

/** A score the user got somewhere else for this exact file, kept beside it. */
export function ScoreField({ snapshot }: { snapshot: Schema["SnapshotInfo"] }) {
  const client = useQueryClient();
  const known = snapshot.external_score;
  const [editing, setEditing] = useState(false);
  const [source, setSource] = useState(known?.source ?? "VMock");
  const [score, setScoreText] = useState(known ? String(known.score) : "");
  const [outOf, setOutOf] = useState(String(known?.out_of ?? 100));
  const { busy, error, run } = useAction();
  const value = Number(score);
  const most = Number(outOf);
  const valid = score.trim() !== "" && value >= 0 && value <= 1000 && most > 0 && most <= 1000 && source.trim() !== "";
  const save = async (next: Schema["ExternalScore"] | null) => {
    const done = await run(async () => {
      await setScore(snapshot.id, next);
      await client.invalidateQueries({ queryKey: ["snapshots", snapshot.document_id] });
    });
    if (done) setEditing(false);
  };
  if (!editing) {
    return (
      <div className="row score">
        {known && (
          <p>
            {known.source}: {known.score} of {known.out_of}
          </p>
        )}
        <button type="button" className="btn btn-plain" aria-label={`${known ? "Change" : "Add"} score for ${snapshot.filename}`} onClick={() => setEditing(true)}>
          {known ? "Change score" : "Add a score from elsewhere"}
        </button>
      </div>
    );
  }
  return (
    <form
      className="stack-small"
      onSubmit={(event) => {
        event.preventDefault();
        if (valid) void save({ source: source.trim(), score: value, out_of: most });
      }}
    >
      <p className="hint">Write down what another service gave this file. This app never makes a score of its own.</p>
      <div className="row score">
        <TextField label="Service" value={source} onChange={setSource} />
        <TextField label="Score" type="number" value={score} onChange={setScoreText} />
        <TextField label="Out of" type="number" value={outOf} onChange={setOutOf} />
      </div>
      <div className="row">
        <button type="submit" className="btn" disabled={busy || !valid}>
          Save score
        </button>
        {known && (
          <button type="button" className="btn" disabled={busy} onClick={() => void save(null)}>
            Remove score
          </button>
        )}
        <button type="button" className="btn" onClick={() => setEditing(false)}>
          Cancel
        </button>
      </div>
      {error && <ErrorNote error={error} />}
    </form>
  );
}
