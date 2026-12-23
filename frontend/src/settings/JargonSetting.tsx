import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, unwrap, type Schema } from "../api/client";
import { TextField } from "../ui/fields";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";

type Word = Schema["JargonWord"];

export function JargonSetting() {
  const client = useQueryClient();
  const list = useQuery({ queryKey: ["jargon"], queryFn: () => unwrap(api.GET("/api/jargon")) });
  const [word, setWord] = useState("");
  const [instead, setInstead] = useState("");
  const { busy, error, run } = useAction();
  const words = list.data ?? [];
  const known = words.some((w) => w.word.toLowerCase() === word.trim().toLowerCase());
  const save = (next: Word[]) =>
    run(async () => {
      client.setQueryData(["jargon"], await unwrap(api.PUT("/api/jargon", { body: next })));
    });
  return (
    <section className="stack-small" aria-labelledby="jargon-heading">
      <h2 id="jargon-heading">Words to avoid</h2>
      <p>
        Internal names, or terms from a field you are leaving. The checks point them out in every document. A word in capitals, such as IT,
        only matches capitals.
      </p>
      {list.isPending && <Loading what="your list" />}
      {list.isError && <ErrorNote error={list.error} onRetry={() => void list.refetch()} />}
      {list.data?.length === 0 && <p className="hint">Your list is empty.</p>}
      <ul className="plain">
        {words.map((w) => (
          <li key={w.word} className="pick-row">
            <p>
              <strong>{w.word}</strong>
              {w.instead && `, say ${w.instead}`}
            </p>
            <button type="button" className="btn" disabled={busy} aria-label={`Remove ${w.word}`} onClick={() => void save(words.filter((x) => x !== w))}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {list.data && (
        <form
          className="row"
          onSubmit={async (event) => {
            event.preventDefault();
            if (await save([...words, { word: word.trim(), instead: instead.trim() }])) {
              setWord("");
              setInstead("");
            }
          }}
        >
          <TextField label="Word or phrase" value={word} onChange={setWord} />
          <TextField label="Say instead (optional)" value={instead} onChange={setInstead} />
          <button type="submit" className="btn" disabled={busy || !word.trim() || known}>
            Add word
          </button>
        </form>
      )}
      {known && <p role="status">That word is already on your list.</p>}
      {error && <ErrorNote error={error} />}
    </section>
  );
}
