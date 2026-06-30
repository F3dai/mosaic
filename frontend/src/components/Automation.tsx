import type { Automation as AutomationData } from "../api";

interface Props {
  automation: AutomationData;
}

export default function Automation({ automation }: Props) {
  const candidates = [...automation.candidates].sort((a, b) => a.rank - b.rank);
  if (candidates.length === 0) return null;

  return (
    <section className="automation-section">
      <h2 className="section-title">Worth automating</h2>
      <div className="automation-grid">
        {candidates.map((c) => (
          <article className="card automation-card" key={c.rank}>
            <div className="auto-head">
              <h3 className="auto-name">{c.workflow_name}</h3>
              <span className={`badge effort effort-${c.effort}`}>
                {c.effort} effort
              </span>
            </div>
            <p className="auto-desc">{c.description}</p>

            <div className="auto-chips">
              {c.evidence.apps.map((app) => (
                <span className="chip" key={app}>
                  {app}
                </span>
              ))}
            </div>

            <div className="auto-footer">
              <span className="auto-saves mono">
                saves ~{Math.round(c.est_reclaimed_minutes_per_day)} min/day
              </span>
              <span className="auto-tool mono">{c.suggested_tool}</span>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
