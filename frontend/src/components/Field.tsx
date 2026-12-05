import { cloneElement, isValidElement, useId } from 'react';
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
  const hintId = useId();
  const errorId = useId();
  const control = isValidElement<{ 'aria-describedby'?: string; 'aria-invalid'?: boolean }>(children)
    && typeof children.type === 'string' && ['input', 'select', 'textarea'].includes(children.type)
    ? cloneElement(children, {
        'aria-describedby': [children.props['aria-describedby'], help && hintId, error && errorId].filter(Boolean).join(' ') || undefined,
        'aria-invalid': error ? true : children.props['aria-invalid'],
      })
    : children;
  return (
    <div className="field">
      <label className="field" htmlFor={htmlFor}>
        <span className="field-label">
          {label}
          {unit ? <span className="field-unit"> {unit}</span> : null}
        </span>
        {control}
      </label>
      {help ? <span id={hintId} className="field-help">{help}</span> : null}
      {error ? <span id={errorId} className="field-error">{error}</span> : null}
    </div>
  );
}
