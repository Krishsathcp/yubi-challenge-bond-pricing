import { FlaskConical } from 'lucide-react';

export function SyntheticBanner({ provenance }: { provenance?: string | null }) {
  return (
    <div className="synthetic-banner" role="note">
      <FlaskConical size={14} aria-hidden="true" />
      <span>
        <strong>Synthetic data.</strong> Sample instruments, curves and demand observations are fictional test fixtures — not live market data, not investment advice.
        {provenance ? <span className="muted"> ({provenance})</span> : null}
      </span>
    </div>
  );
}
