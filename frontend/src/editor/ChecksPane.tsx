import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, unwrap, type Schema } from "../api/client";
import { SelectField, TextField } from "../ui/fields";
import { SeverityIcon } from "../ui/Icons";
import { ErrorNote, Loading } from "../ui/States";
import { useAction } from "../ui/useAction";
import { useDebouncedRequest } from "../ui/useDebouncedRequest";
import { useEditor } from "./EditorContext";
import { usePresets } from "./PresetControls";
import { TermsPane } from "./TermsPane";

type Finding = Schema["Finding"];
const CHECKS_DELAY_MS = 700;

const CATEGORIES: [Schema["CheckCategory"], string][] = [
  ["facts", "Facts"],
  ["writing", "Writing"],
  ["layout", "Layout"],
  ["extraction", "Text extraction"],
];
const SEVERITY: Record<Schema["Severity"], string> = { error: "Problem", suggestion: "Suggestion", note: "Note" };
const ORDER: Schema["Severity"][] = ["error", "suggestion", "note"];

function FindingRow({ finding, rule, onChanged }: {
  finding: Finding;
  rule: Schema["RuleInfo"] | undefined;
  onChanged: () => void;
}) {
  const { documentId, goTo } = useEditor();
  const [dismissing, setDismissing] = useState(false);
  const [reason, setReason] = useState("");
  const { busy, error, run } = useAction();
  const body = { document_id: documentId, rule_id: finding.rule_id, item_id: finding.item_id ?? null, reason: reason.trim() };
  const send = async (work: () => Promise<unknown>) => {
    if (await run(work)) onChanged();
  };
  return (
    <li className="finding">
      <p className="severity">
        <SeverityIcon severity={finding.severity} /> {SEVERITY[finding.severity]}
      </p>
      <button type="button" className="finding-link" onClick={() => goTo(finding)}>
        {finding.message}
      </button>
      {finding.excerpt && <blockquote>{finding.excerpt}</blockquote>}
      {rule && (
        <details>
          <summary>Why this is listed</summary>
          <p>
            {rule.explanation}
            {rule.experimental && " This check is experimental and can be wrong."}
          </p>
        </details>
      )}
      {finding.dismissed ? (
        <button type="button" className="btn" disabled={busy} onClick={() => void send(() => unwrap(api.POST("/api/dismissals/remove", { body })))}>
          Restore this check
        </button>
      ) : dismissing ? (
        <form
          className="stack-small"
          onSubmit={(event) => {
            event.preventDefault();
            void send(() => unwrap(api.POST("/api/dismissals", { body })));
          }}
        >
          <TextField label="Reason (optional)" value={reason} onChange={setReason} />
          <div className="row">
            <button type="submit" className="btn" disabled={busy}>
              Dismiss
            </button>
            <button type="button" className="btn" onClick={() => setDismissing(false)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <button type="button" className="btn btn-plain" aria-label={`Dismiss: ${finding.message}`} onClick={() => setDismissing(true)}>
          Dismiss
        </button>
      )}
      {error && <ErrorNote error={error} />}
    </li>
  );
}

interface Props {
  presetId: string | null;
  onPreset: (id: string | null) => void;
}

type Report = ReturnType<typeof useReport>;

function useReport(presetId: string | null) {
  const { draft, documentId } = useEditor();
  const input = useMemo(() => ({ document: draft, document_id: documentId, preset_id: presetId }), [draft, documentId, presetId]);
  return useDebouncedRequest(input, (body, signal) => unwrap(api.POST("/api/drafts/checks", { body, signal })), CHECKS_DELAY_MS);
}

function CheckList({ presetId, onPreset, report }: Props & { report: Report }) {
  const presets = usePresets();
  const rules = useQuery({ queryKey: ["rules"], queryFn: () => unwrap(api.GET("/api/rules")), staleTime: Infinity });
  const byId = new Map(rules.data?.map((rule) => [rule.id, rule]));
  const findings = report.data?.findings ?? [];
  const open = findings.filter((f) => !f.dismissed);
  const dismissed = findings.filter((f) => f.dismissed);
  const list = (items: Finding[]) => (
    <ul className="plain">
      {items.map((finding, index) => (
        <FindingRow
          key={`${finding.rule_id}-${finding.item_id}-${finding.field}-${finding.excerpt}-${index}`}
          finding={finding}
          rule={byId.get(finding.rule_id)}
          onChanged={report.refresh}
        />
      ))}
    </ul>
  );
  return (
    <>
      {(presets.data?.length ?? 0) > 0 && (
        <SelectField
          label="Compare with a saved format"
          value={presetId ?? ""}
          onChange={(id) => onPreset(id || null)}
          options={[["", "None"], ...(presets.data ?? []).map((p) => [p.id ?? "", p.name] as const)]}
        />
      )}
      {report.error && <ErrorNote error={report.error} onRetry={report.refresh} />}
      {!report.data && !report.error && <Loading what="checks" />}
      {report.data && (
        <p role="status">{open.length === 0 ? "Nothing open. These checks look at form, not at whether the content is true." : `${open.length} open`}</p>
      )}
      {CATEGORIES.map(([category, name]) => {
        const group = open
          .filter((f) => f.category === category)
          .sort((a, b) => ORDER.indexOf(a.severity) - ORDER.indexOf(b.severity));
        if (group.length === 0) return null;
        return (
          <section key={category} aria-label={name}>
            <h3>{name}</h3>
            {list(group)}
          </section>
        );
      })}
      {dismissed.length > 0 && (
        <details>
          <summary>Dismissed ({dismissed.length})</summary>
          {list(dismissed)}
        </details>
      )}
    </>
  );
}

/** Job terms share this pane with the checks, because both comment on the text being edited. */
export function ChecksPane(props: Props) {
  const { draft } = useEditor();
  const [terms, setTerms] = useState(true);
  // Runs while the terms are shown too, so its count can be seen from there.
  const report = useReport(props.presetId);
  const open = report.data?.findings.filter((f) => !f.dismissed).length ?? 0;
  const applicationId = draft.application_id;
  return (
    <section className="pane pane-checks" aria-label="Checks">
      <h2 className={applicationId ? "visually-hidden" : undefined}>{applicationId && terms ? "Job terms" : "Checks"}</h2>
      {applicationId && (
        <div className="row" role="group" aria-label="Show terms or checks">
          <button type="button" className="btn" aria-pressed={terms} onClick={() => setTerms(true)}>
            Job terms
          </button>
          <button type="button" className="btn" aria-pressed={!terms} onClick={() => setTerms(false)}>
            {open > 0 ? `Checks (${open} open)` : "Checks"}
          </button>
        </div>
      )}
      {applicationId && terms ? <TermsPane applicationId={applicationId} /> : <CheckList {...props} report={report} />}
    </section>
  );
}
