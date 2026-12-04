import type { ReactNode } from 'react';

export interface FieldProps {
  label: string;
  help?: string;
  unit?: string;
  error?: string | null;
  children: ReactNode;
  htmlFor?: string;
}

export function Field({ label, help, unit, error, children, htmlFor }: FieldProps) {
  return (
    <div className="field">
      <label className="field" htmlFor={htmlFor}>
        <span className="field-label">
          {label}
          {unit ? <span className="field-unit"> {unit}</span> : null}
        </span>
        {children}
      </label>
      {help ? <span className="field-help">{help}</span> : null}
      {error ? <span className="field-error">{error}</span> : null}
    </div>
  );
}
