import { useId, type FormHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from 'react'
import { Icon } from './Icon'

/** Formulario con espaciado estándar. Evita la validación nativa del navegador para mostrar mensajes propios. */
export function Form({ className = '', children, ...rest }: FormHTMLAttributes<HTMLFormElement>) {
  return (
    <form className={`form ${className}`} noValidate {...rest}>
      {children}
    </form>
  )
}

interface FieldProps {
  label: string
  error?: string
  hint?: string
  children: (props: { id: string; describedBy?: string; invalid: boolean }) => ReactNode
}

/** Etiqueta + control + mensaje de ayuda o error, con los atributos de accesibilidad conectados. */
export function Field({ label, error, hint, children }: FieldProps) {
  const id = useId()
  const messageId = `${id}-msg`
  return (
    <div className={`field ${error ? 'field-invalid' : ''}`}>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      {children({ id, describedBy: error || hint ? messageId : undefined, invalid: Boolean(error) })}
      {(error || hint) && (
        <p id={messageId} className={error ? 'field-error' : 'field-hint'}>
          {error ?? hint}
        </p>
      )}
    </div>
  )
}

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string
  hint?: string
}

export function TextField({ label, error, hint, className = '', ...rest }: TextFieldProps) {
  return (
    <Field label={label} error={error} hint={hint}>
      {({ id, describedBy, invalid }) => (
        <input
          id={id}
          className={`input ${className}`}
          aria-invalid={invalid}
          aria-describedby={describedBy}
          {...rest}
        />
      )}
    </Field>
  )
}

export interface SelectOption {
  value: string
  label: string
}

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  options: SelectOption[]
  placeholder?: string
  error?: string
  hint?: string
}

export function Select({ label, options, placeholder, error, hint, className = '', ...rest }: SelectProps) {
  return (
    <Field label={label} error={error} hint={hint}>
      {({ id, describedBy, invalid }) => (
        <div className="select-wrap">
          <select
            id={id}
            className={`input select ${className}`}
            aria-invalid={invalid}
            aria-describedby={describedBy}
            {...rest}
          >
            {placeholder !== undefined && <option value="">{placeholder}</option>}
            {options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <Icon name="chevronDown" size={16} className="select-icon" />
        </div>
      )}
    </Field>
  )
}
