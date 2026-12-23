import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { downloadBackup, restoreBackup } from "../api/calls";
import { api, unwrap } from "../api/client";
import { useTheme, type Theme } from "../app/theme";
import { QuitSection } from "../app/QuitSection";
import { usePageTitle } from "../app/usePageTitle";
import { useConfirm } from "../ui/Confirm";
import { TextField } from "../ui/fields";
import { ErrorNote } from "../ui/States";
import { useAction } from "../ui/useAction";
import { JargonSetting } from "./JargonSetting";

const THEMES: [Theme, string][] = [
  ["dark", "Dark"],
  ["light", "Light"],
];

function ThemeSetting() {
  const [theme, setTheme] = useTheme();
  return (
    <fieldset className="stack-small">
      <legend>
        <h2>Theme</h2>
      </legend>
      <div className="row">
        {THEMES.map(([value, name]) => (
          <label className="check" key={value}>
            <input type="radio" name="theme" checked={theme === value} onChange={() => setTheme(value)} />
            <span>{name}</span>
          </label>
        ))}
      </div>
      <p className="hint">Saved in this browser. The resume page is always white, like paper.</p>
    </fieldset>
  );
}

function BackupSetting() {
  const client = useQueryClient();
  const confirm = useConfirm();
  const input = useRef<HTMLInputElement>(null);
  const [done, setDone] = useState("");
  const { busy, error, run } = useAction();
  const restore = async (file: File) => {
    const yes = await confirm({
      title: "Replace everything with this backup?",
      body: (
        <p>
          Everything now in the app is deleted and replaced with the contents of {file.name}. Download a backup first if you may
          want it back.
        </p>
      ),
      confirm: "Replace everything",
    });
    if (!yes) return;
    const ok = await run(() => restoreBackup(file));
    if (ok) {
      client.clear();
      setDone(`Restored from ${file.name}`);
    }
  };
  return (
    <section className="stack-small" aria-labelledby="backup-heading">
      <h2 id="backup-heading">Backup</h2>
      <p>
        A backup holds your whole library, every document, private notes and saved exports. <strong>Backups are not encrypted</strong>,
        so anyone who gets the file can read it. Keep it somewhere private.
      </p>
      <div className="row">
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={async () => {
            setDone("");
            if (await run(downloadBackup)) setDone("Backup downloaded");
          }}
        >
          Download backup
        </button>
        <button type="button" className="btn" disabled={busy} onClick={() => input.current?.click()}>
          Restore from a backup
        </button>
        <input
          ref={input}
          type="file"
          accept=".zip"
          hidden
          aria-label="Backup file"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            setDone("");
            if (file) void restore(file);
          }}
        />
      </div>
      <p role="status">{busy ? "Working" : done}</p>
      {error && <ErrorNote error={error} />}
    </section>
  );
}

function EraseSetting() {
  const client = useQueryClient();
  const [typed, setTyped] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();
  return (
    <section className="stack-small" aria-labelledby="erase-heading">
      <h2 id="erase-heading">Erase everything</h2>
      <p>Permanently deletes your library, documents, imports and saved exports from this computer. Backups you downloaded are not touched.</p>
      <form
        className="row"
        onSubmit={async (event) => {
          event.preventDefault();
          if (typed !== "ERASE") return;
          if (await run(() => unwrap(api.POST("/api/erase", { body: { confirm: typed } })))) {
            client.clear();
            setTyped("");
            setDone(true);
          }
        }}
      >
        <TextField
          label="Type ERASE to confirm"
          value={typed}
          onChange={(value) => {
            setTyped(value);
            setDone(false);
          }}
        />
        <button type="submit" className="btn" disabled={busy || typed !== "ERASE"}>
          Erase everything
        </button>
      </form>
      <p role="status">{done ? "Everything was erased" : ""}</p>
      {error && <ErrorNote error={error} />}
    </section>
  );
}

export function SettingsScreen() {
  usePageTitle("Settings");
  return (
    <div className="page page-narrow">
      <h1>Settings</h1>
      <ThemeSetting />
      <JargonSetting />
      <BackupSetting />
      <EraseSetting />
      <QuitSection />
    </div>
  );
}
