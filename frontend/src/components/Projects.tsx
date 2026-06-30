import type { Projects as ProjectsData } from "../api";
import { categoryColor } from "../api";

interface Props {
  projects: ProjectsData;
}

// Pick a category color for a project by sniffing its primary app, falling back to Other.
function projectColor(apps: string[]): string {
  const a = (apps[0] ?? "").toLowerCase();
  if (a.includes("code") || a.includes("ghostty") || a.includes("term"))
    return categoryColor("Coding");
  if (a.includes("chrome") || a.includes("firefox") || a.includes("safari"))
    return categoryColor("Browsing");
  if (a.includes("slack") || a.includes("mail") || a.includes("discord"))
    return categoryColor("Comms");
  return categoryColor("Other");
}

export default function Projects({ projects }: Props) {
  if (projects.projects.length === 0) return null;

  return (
    <section className="projects-section">
      <h2 className="section-title">What you worked on</h2>
      <div className="projects-grid">
        {projects.projects.map((p) => (
          <article className="card project-card" key={p.project}>
            <div className="project-head">
              <span
                className="project-dot"
                style={{ background: projectColor(p.apps) }}
              />
              <h3 className="project-name">{p.project}</h3>
            </div>
            <div className="project-meta mono">
              {Math.round(p.minutes)} min · {(p.confidence * 100).toFixed(0)}%
              confidence
            </div>
            <ul className="task-list">
              {p.tasks.map((t) => (
                <li key={t.task} className="task-row">
                  <span className="task-name">{t.task}</span>
                  <span className="task-min mono">{Math.round(t.minutes)}m</span>
                </li>
              ))}
            </ul>
          </article>
        ))}
      </div>
      {projects.unassigned_minutes > 0 && (
        <p className="unassigned mono">
          {Math.round(projects.unassigned_minutes)} min unassigned
        </p>
      )}
    </section>
  );
}
