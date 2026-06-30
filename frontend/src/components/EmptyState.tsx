interface Props {
  title: string;
  message: string;
  onRun: () => void;
  running: boolean;
}

export default function EmptyState({ title, message, onRun, running }: Props) {
  return (
    <section className="card empty-state">
      <h2 className="section-title">{title}</h2>
      <p className="muted-text">{message}</p>
      <button className="btn btn-primary" onClick={onRun} disabled={running}>
        {running ? "Running coach…" : "Run coach to rebuild this day"}
      </button>
    </section>
  );
}
