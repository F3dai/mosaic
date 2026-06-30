import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { Narrative } from "../api";
import { api } from "../api";

interface Props {
  date: string;
  narrative: Narrative;
}

// Render simple markdown: split on blank lines into paragraphs, strip a few inline marks.
function renderMarkdown(md: string) {
  const paras = md.split(/\n\s*\n/).filter((p) => p.trim().length > 0);
  return paras.map((p, i) => <p key={i}>{p.trim()}</p>);
}

export default function Summary({ date, narrative }: Props) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [headline, setHeadline] = useState(narrative.headline);
  const [body, setBody] = useState(narrative.narrative_markdown);

  // Re-sync local draft when the underlying narrative changes (e.g. date switch / refetch).
  useEffect(() => {
    setHeadline(narrative.headline);
    setBody(narrative.narrative_markdown);
    setEditing(false);
  }, [narrative]);

  const save = useMutation({
    mutationFn: () =>
      api.putSummary(date, {
        ...narrative,
        headline,
        narrative_markdown: body,
        edited_by_user: true,
      }),
    onSuccess: () => {
      setEditing(false);
      qc.invalidateQueries({ queryKey: ["summary", date] });
    },
  });

  return (
    <section className="card summary-card">
      <div className="card-head">
        <h2 className="section-title">Your day, rebuilt</h2>
        <div className="summary-actions">
          {(narrative.edited_by_user || save.isSuccess) && !editing && (
            <span className="badge badge-saved">Day finished</span>
          )}
          {!editing ? (
            <button className="btn btn-ghost" onClick={() => setEditing(true)}>
              Edit
            </button>
          ) : (
            <button
              className="btn btn-ghost"
              onClick={() => {
                setHeadline(narrative.headline);
                setBody(narrative.narrative_markdown);
                setEditing(false);
              }}
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {!editing ? (
        <>
          <h3 className="headline">{narrative.headline}</h3>
          <div className="narrative">
            {renderMarkdown(narrative.narrative_markdown)}
          </div>
          {narrative.highlights.length > 0 && (
            <ul className="highlights">
              {narrative.highlights.map((h, i) => (
                <li key={i}>{h}</li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <div className="edit-form">
          <label className="field-label" htmlFor="headline-input">
            Headline
          </label>
          <input
            id="headline-input"
            className="text-input headline-input"
            value={headline}
            onChange={(e) => setHeadline(e.target.value)}
          />
          <label className="field-label" htmlFor="narrative-input">
            Narrative
          </label>
          <textarea
            id="narrative-input"
            className="text-input narrative-input"
            rows={8}
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
          <div className="edit-footer">
            <button
              className="btn btn-primary"
              onClick={() => save.mutate()}
              disabled={save.isPending}
            >
              {save.isPending ? "Saving…" : "Finish day"}
            </button>
            {save.isError && (
              <span className="error-text">Could not save. Try again.</span>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
