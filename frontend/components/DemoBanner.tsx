/** Permanent banner shown on every page when the API reports demo_mode: true. */
export function DemoBanner({ text }: { text: string }) {
  return (
    <div className="demo-banner" role="note">
      <span aria-hidden="true">⚠ </span>
      {text}
    </div>
  );
}
