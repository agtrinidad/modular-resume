import { useState } from "react";
import { useDirections } from "../api/tailoring";
import { CATEGORY_NAMES } from "../document/content";
import { newId, type Content, type EntryContent, type ProfileContent, type WordedContent } from "../document/types";
import { AreaField, DateRangeFields, ListField, SelectField, TextField } from "./fields";

interface Props<C> {
  content: C;
  /** `field` names what changed, so typing in one field undoes as one step. */
  onChange: (content: C, field: string) => void;
  uncertain?: readonly string[];
}

const CATEGORIES = Object.entries(CATEGORY_NAMES) as [EntryContent["category"], string][];

export function EntryFactFields({ content, onChange, uncertain = [] }: Props<EntryContent>) {
  const study = content.category === "education";
  const set = (patch: Partial<EntryContent>, field: string) => onChange({ ...content, ...patch }, field);
  return (
    <>
      <TextField
        label={study ? "School" : "Organization"}
        name="organization"
        value={content.organization}
        uncertain={uncertain.includes("organization")}
        onChange={(organization) => set({ organization }, "organization")}
      />
      <TextField
        label={study ? "Degree" : "Title"}
        name="title"
        value={content.title}
        uncertain={uncertain.includes("title")}
        onChange={(title) => set({ title }, "title")}
      />
      <DateRangeFields
        value={content.dates}
        uncertain={uncertain.some((field) => field.startsWith("dates"))}
        onChange={(dates) => set({ dates }, "dates")}
      />
    </>
  );
}

export function EntryDetailFields({ content, onChange, uncertain = [] }: Props<EntryContent>) {
  const text = (key: "location" | "descriptor" | "scope_line" | "url", label: string, hint?: string) => (
    <TextField
      label={label}
      name={key}
      hint={hint}
      value={content[key]}
      uncertain={uncertain.includes(key)}
      onChange={(value) => onChange({ ...content, [key]: value }, key)}
    />
  );
  return (
    <>
      <SelectField
        label="Type of entry"
        name="category"
        value={content.category}
        options={CATEGORIES}
        uncertain={uncertain.includes("category")}
        onChange={(category) => onChange({ ...content, category }, "category")}
      />
      {text("location", "Location")}
      {text("descriptor", "Clarifier", "Printed in brackets after the title")}
      {text("scope_line", "Scope", "Team size, budget or region")}
      {text("url", "Link")}
      <ListField
        label="Detail lines"
        name="details"
        hint="One per line, such as GPA or coursework"
        as="lines"
        value={content.details ?? []}
        uncertain={uncertain.includes("details")}
        onChange={(details) => onChange({ ...content, details }, "details")}
      />
    </>
  );
}

function LinkFields({ content, onChange }: Props<ProfileContent>) {
  const [url, setUrl] = useState("");
  const [label, setLabel] = useState("");
  const links = content.links ?? [];
  const save = (next: typeof links) => onChange({ ...content, links: next }, "links");
  return (
    <fieldset className="stack-small" data-field="links">
      <legend>Links</legend>
      {links.map((link, index) => (
        <div className="row link-row" key={index}>
          <TextField
            label={`Link ${index + 1} text`}
            value={link.label}
            onChange={(value) => save(links.map((l, i) => (i === index ? { ...l, label: value } : l)))}
          />
          <TextField
            label={`Link ${index + 1} address`}
            value={link.url}
            onChange={(value) => save(links.map((l, i) => (i === index ? { ...l, url: value } : l)))}
          />
          <button type="button" className="btn" onClick={() => save(links.filter((_, i) => i !== index))}>
            Remove link {index + 1}
          </button>
        </div>
      ))}
      <div className="row link-row">
        <TextField label="New link text" value={label} onChange={setLabel} />
        <TextField label="New link address" value={url} onChange={setUrl} />
        <button
          type="button"
          className="btn"
          disabled={!url.trim()}
          onClick={() => {
            save([...links, { label: label.trim(), url: url.trim() }]);
            setUrl("");
            setLabel("");
          }}
        >
          Add link
        </button>
      </div>
    </fieldset>
  );
}

export function ProfileFields({ content, onChange, uncertain = [] }: Props<ProfileContent>) {
  const text = (key: "name" | "headline" | "email" | "phone" | "location", label: string) => (
    <TextField
      label={label}
      name={key}
      value={content[key]}
      uncertain={uncertain.includes(key)}
      onChange={(value) => onChange({ ...content, [key]: value }, key)}
    />
  );
  return (
    <>
      {text("name", "Name")}
      {text("headline", "Headline")}
      {text("email", "Email")}
      {text("phone", "Phone")}
      {text("location", "Location")}
      <LinkFields content={content} onChange={onChange} />
    </>
  );
}

function WordingFields({ content, onChange }: Props<WordedContent>) {
  const directions = useDirections();
  const phrasings = content.phrasings ?? [];
  const save = (next: typeof phrasings, field: string) => onChange({ ...content, phrasings: next }, field);
  return (
    <>
      <AreaField
        label={phrasings.length ? "Main wording" : "Text"}
        name="text"
        singleParagraph
        value={content.text}
        onChange={(text) => onChange({ ...content, text }, "text")}
      />
      {phrasings.map((phrasing, index) => (
        <div className="stack-small" key={phrasing.id ?? index}>
          <AreaField
            label={`Alternate wording ${index + 1}`}
            singleParagraph
            value={phrasing.text}
            onChange={(text) => save(phrasings.map((p, i) => (i === index ? { ...p, text } : p)), `phrasing-${index}`)}
          />
          {(directions.data?.length ?? 0) > 0 && (
            <SelectField
              label={`Prefer wording ${index + 1} for`}
              value={phrasing.direction_id ?? ""}
              options={[["", "No direction"], ...(directions.data ?? []).map((d) => [d.id, d.name] as const)]}
              onChange={(id) => save(phrasings.map((p, i) => (i === index ? { ...p, direction_id: id || null } : p)), "phrasings")}
            />
          )}
          <button type="button" className="btn" onClick={() => save(phrasings.filter((_, i) => i !== index), "phrasings")}>
            Remove wording {index + 1}
          </button>
        </div>
      ))}
      <button type="button" className="btn" onClick={() => save([...phrasings, { id: newId(), text: content.text, direction_id: null }], "phrasings")}>
        Add another wording
      </button>
    </>
  );
}

export function ContentFields({ content, onChange, uncertain }: Props<Content>) {
  switch (content.kind) {
    case "profile":
      return <ProfileFields content={content} onChange={onChange} uncertain={uncertain} />;
    case "entry":
      return (
        <>
          <EntryFactFields content={content} onChange={onChange} uncertain={uncertain} />
          <EntryDetailFields content={content} onChange={onChange} uncertain={uncertain} />
        </>
      );
    case "skill":
      return <SkillFields content={content} onChange={onChange} />;
    default:
      return <WordingFields content={content} onChange={onChange} />;
  }
}

export function SkillFields({ content, onChange }: Props<Extract<Content, { kind: "skill" }>>) {
  return (
    <>
      <TextField label="Group name" name="label" value={content.label} onChange={(label) => onChange({ ...content, label }, "label")} />
      <ListField
        label="Skills, separated by commas"
        name="items"
        as="commas"
        value={content.items ?? []}
        onChange={(items) => onChange({ ...content, items }, "items")}
      />
    </>
  );
}

/** Empty content of each kind, for forms that create something new. */
export function blankContent(kind: Content["kind"]): Content {
  switch (kind) {
    case "profile":
      return { kind, name: "", headline: "", email: "", phone: "", location: "", links: [] };
    case "entry":
      return {
        kind, category: "work", organization: "", title: "", descriptor: "", location: "",
        dates: { start: null, end: null, present: false }, url: "", scope_line: "", details: [],
        study: [], status: "not_stated", unfinished_wording: "",
      };
    case "skill":
      return { kind, label: "", items: [] };
    default:
      return { kind, text: "", phrasings: [] };
  }
}

export function isBlank(content: Content): boolean {
  switch (content.kind) {
    case "profile":
      return !content.name.trim();
    case "entry":
      return !(content.organization.trim() || content.title.trim());
    case "skill":
      return !(content.items ?? []).length;
    default:
      return !content.text.trim();
  }
}
