import type { ReactNode } from 'react'
import { Icon } from './Icon'

type Tone = 'info' | 'success' | 'warning' | 'error'

const TONE_ICON = { info: 'info', success: 'check', warning: 'alert', error: 'alert' } as const

/** Mensaje destacado (errores de formulario, avisos de sesión, confirmaciones). */
export function Alert({ tone = 'info', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <div className={`alert alert-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      <Icon name={TONE_ICON[tone]} size={18} />
      <div>{children}</div>
    </div>
  )
}

/** Contenedor con fondo y borde suave, base de los paneles de cada pantalla. */
export function Card({ title, actions, children }: { title?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-header">
          {title && <h2 className="card-title">{title}</h2>}
          {actions}
        </header>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

export function Badge({ tone = 'info', children }: { tone?: Tone | 'neutral'; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

export function Spinner({ label = 'Cargando…' }: { label?: string }) {
  return (
    <div className="page-loading" role="status">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
