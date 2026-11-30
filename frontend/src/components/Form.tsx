import {
  useId,
  useState,
  type FormHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'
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
  /** Aviso que no impide guardar (p. ej. un signo vital fuera de lo normal). Se muestra en vez de `hint`. */
  warning?: string
  children: (props: { id: string; describedBy?: string; invalid: boolean }) => ReactNode
}

/** Etiqueta + control + mensaje de ayuda o error, con los atributos de accesibilidad conectados. */
export function Field({ label, error, hint, warning, children }: FieldProps) {
  const id = useId()
  const messageId = `${id}-msg`
  const message = error ?? warning ?? hint
  const messageClass = error ? 'field-error' : warning ? 'field-warning' : 'field-hint'
  return (
    <div className={`field ${error ? 'field-invalid' : warning ? 'field-warn' : ''}`}>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      {children({ id, describedBy: message ? messageId : undefined, invalid: Boolean(error) })}
      {message && (
        <p id={messageId} className={messageClass}>
          {message}
        </p>
      )}
    </div>
  )
}

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string
  hint?: string
  warning?: string
}

export function TextField({ label, error, hint, warning, className = '', type, ...rest }: TextFieldProps) {
  const [visible, setVisible] = useState(false)
  const isPassword = type === 'password'
  return (
    <Field label={label} error={error} hint={hint} warning={warning}>
      {({ id, describedBy, invalid }) => {
        const input = (
          <input
            id={id}
            type={isPassword && visible ? 'text' : type}
            className={`input ${isPassword ? 'input-with-action' : ''} ${className}`}
            aria-invalid={invalid}
            aria-describedby={describedBy}
            {...rest}
          />
        )
        if (!isPassword) return input
        return (
          <div className="input-wrap">
            {input}
            <button
              type="button"
              className="input-action"
              onClick={() => setVisible((value) => !value)}
              aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
              aria-pressed={visible}
              title={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
            >
              <Icon name={visible ? 'eyeOff' : 'eye'} size={18} />
            </button>
          </div>
        )
      }}
    </Field>
  )
}

interface TextAreaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  error?: string
  hint?: string
}

/** Texto de varias líneas (diagnóstico, tratamiento, notas). */
export function TextArea({ label, error, hint, className = '', rows = 3, ...rest }: TextAreaProps) {
  return (
    <Field label={label} error={error} hint={hint}>
      {({ id, describedBy, invalid }) => (
        <textarea
          id={id}
          rows={rows}
          className={`input textarea ${className}`}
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

interface CheckboxGroupProps {
  label: string
  options: SelectOption[]
  value: string[]
  onChange: (value: string[]) => void
  error?: string
  hint?: string
}

/** Selección múltiple con casillas (por ejemplo, los roles de un usuario). */
export function CheckboxGroup({ label, options, value, onChange, error, hint }: CheckboxGroupProps) {
  const id = useId()
  const messageId = `${id}-msg`
  const toggle = (option: string) =>
    onChange(value.includes(option) ? value.filter((item) => item !== option) : [...value, option])
  return (
    <fieldset
      className={`field checkbox-group ${error ? 'field-invalid' : ''}`}
      aria-describedby={error || hint ? messageId : undefined}
    >
      <legend className="field-label">{label}</legend>
      <div className="checkbox-options">
        {options.map((option) => (
          <label key={option.value} className="checkbox">
            <input
              type="checkbox"
              checked={value.includes(option.value)}
              onChange={() => toggle(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
      {(error || hint) && (
        <p id={messageId} className={error ? 'field-error' : 'field-hint'}>
          {error ?? hint}
        </p>
      )}
    </fieldset>
  )
}
