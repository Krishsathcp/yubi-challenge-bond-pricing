export function EmptyState({ title, detail }: { title: string; detail?: string }) {
  return (
    <div className="state-block state-block--empty" role="note">
      <strong>{title}</strong>
      {detail ? <span className="muted">{detail}</span> : null}
    </div>
  );
}
