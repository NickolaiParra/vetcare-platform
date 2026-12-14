import { useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react'
import { minutesToTime } from './timeGridUtils'

/** Tonos de color de los bloques de la grilla (ver `.tg-tone-*` en index.css). */
export type GridTone =
  | 'vet-0'
  | 'vet-1'
  | 'vet-2'
  | 'vet-3'
  | 'vet-4'
  | 'vet-5'
  | 'pending'
  | 'confirmed'
  | 'completed'
  | 'no-show'
  | 'cancelled'
  | 'off'

export interface GridColumn {
  key: string
  label: ReactNode
  sublabel?: ReactNode
}

/** Fondo de una columna: horario disponible, ausencia o franja ofrecida (clic para elegirla). */
export interface GridBand {
  key: string
  column: string
  /** Minutos desde la medianoche (local). */
  start: number
  end: number
  kind: 'available' | 'off' | 'slot'
  label?: string
  onClick?: () => void
}

/** Bloque encima del fondo: un horario, una ausencia o una cita. */
export interface GridEvent {
  key: string
  column: string
  start: number
  end: number
  tone: GridTone
  title: string
  detail?: string
  /** Carril dentro de la columna (para bloques que coinciden en hora) y total de carriles. */
  lane?: number
  lanes?: number
  selected?: boolean
  onClick?: () => void
}

interface Props {
  caption: string
  columns: GridColumn[]
  /** Horas visibles: [startHour, endHour). */
  startHour: number
  endHour: number
  bands?: GridBand[]
  events?: GridEvent[]
  /** Paso al arrastrar, en minutos. */
  step?: number
  /** Si viene, arrastrar sobre una columna selecciona un rango (p. ej. para crear un horario). */
  onSelectRange?: (column: string, start: number, end: number) => void
  emptyMessage?: string
  /** Alto de una hora en píxeles (más alto en la vista de un día, para leer bloques de 15 min). */
  hourHeight?: number
}

interface Drag {
  column: string
  anchor: number
  current: number
}

/**
 * Grilla de tiempo por columnas (días de la semana o veterinarios), al estilo de un calendario:
 * eje de horas, fondos de disponibilidad, bloques posicionados y, opcionalmente, selección de un
 * rango arrastrando. En pantallas angostas se desplaza horizontalmente.
 */
export function TimeGrid({
  caption,
  columns,
  startHour,
  endHour,
  bands = [],
  events = [],
  step = 15,
  onSelectRange,
  emptyMessage,
  hourHeight: HOUR_PX = 48,
}: Props) {
  const [drag, setDrag] = useState<Drag | null>(null)
  const dragRef = useRef<Drag | null>(null)
  const firstMinute = startHour * 60
  const lastMinute = endHour * 60
  const height = (endHour - startHour) * HOUR_PX
  const hours = Array.from({ length: endHour - startHour }, (_, index) => startHour + index)

  const top = (minute: number) => ((Math.max(minute, firstMinute) - firstMinute) / 60) * HOUR_PX
  const span = (start: number, end: number) =>
    Math.max(((Math.min(end, lastMinute) - Math.max(start, firstMinute)) / 60) * HOUR_PX, 4)
  const visible = (item: { start: number; end: number }) => item.end > firstMinute && item.start < lastMinute

  const minuteAt = (event: ReactPointerEvent<HTMLDivElement>, snap: (value: number) => number = Math.round) => {
    const rect = event.currentTarget.getBoundingClientRect()
    const raw = firstMinute + ((event.clientY - rect.top) / HOUR_PX) * 60
    return Math.min(Math.max(snap(raw / step) * step, firstMinute), lastMinute - step)
  }

  const setDragState = (next: Drag | null) => {
    dragRef.current = next
    setDrag(next)
  }

  const onPointerDown = (column: string) => (event: ReactPointerEvent<HTMLDivElement>) => {
    // Solo el fondo de la columna inicia la selección: los bloques tienen su propio clic.
    if (!onSelectRange || event.button !== 0 || event.target !== event.currentTarget) return
    event.currentTarget.setPointerCapture(event.pointerId)
    const minute = minuteAt(event, Math.floor)
    setDragState({ column, anchor: minute, current: minute + step })
  }
  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const current = dragRef.current
    if (!current) return
    const minute = minuteAt(event)
    // Hacia abajo, el fin queda en la línea de 15 min más cercana (al menos un paso).
    setDragState({ ...current, current: minute === current.anchor ? minute + step : minute })
  }
  const onPointerUp = () => {
    const current = dragRef.current
    setDragState(null)
    if (!current || !onSelectRange) return
    let start = Math.min(current.anchor, current.current)
    let end = Math.max(current.anchor, current.current)
    // Un clic sin arrastrar propone una hora.
    if (end - start <= step) end = Math.min(start + 60, lastMinute)
    if (end <= start) start = end - step
    onSelectRange(current.column, start, end)
  }

  // Los carriles de una misma columna van pegados entre sí; solo hay margen contra los bordes
  // de la columna, para que se lea dónde termina un día (o un veterinario) y empieza el otro.
  const position = (lane = 0, lanes = 1) => {
    const leftGap = lane === 0 ? 4 : 0
    const rightGap = lane === lanes - 1 ? 4 : 0
    return {
      left: `calc(${(lane / lanes) * 100}% + ${leftGap}px)`,
      width: `calc(${100 / lanes}% - ${leftGap + rightGap}px)`,
      borderRadius: lanes === 1 ? 6 : `${lane === 0 ? 6 : 0}px ${lane === lanes - 1 ? 6 : 0}px ${lane === lanes - 1 ? 6 : 0}px ${lane === 0 ? 6 : 0}px`,
    }
  }

  return (
    <div className="tg-scroll">
      <div
        className="tg"
        role="table"
        aria-label={caption}
        style={{ gridTemplateColumns: `3.5rem repeat(${Math.max(columns.length, 1)}, minmax(7.5rem, 1fr))` }}
      >
        <div className="tg-corner" role="presentation" />
        {columns.map((column) => (
          <div key={column.key} className="tg-head" role="columnheader">
            <span className="tg-head-label">{column.label}</span>
            {column.sublabel && <span className="tg-head-sub">{column.sublabel}</span>}
          </div>
        ))}
        {columns.length === 0 && <div className="tg-head tg-empty-head">{emptyMessage}</div>}

        <div className="tg-axis" style={{ height }} aria-hidden="true">
          {hours.map((hour) => (
            <span key={hour} className="tg-hour" style={{ top: (hour - startHour) * HOUR_PX }}>
              {minutesToTime(hour * 60)}
            </span>
          ))}
        </div>

        {columns.map((column) => {
          const preview =
            drag && drag.column === column.key
              ? { start: Math.min(drag.anchor, drag.current), end: Math.max(drag.anchor, drag.current) }
              : null
          return (
            <div
              key={column.key}
              className={`tg-col ${onSelectRange ? 'tg-col-selectable' : ''}`}
              style={{ height, backgroundSize: `100% ${HOUR_PX}px` }}
              role="cell"
              onPointerDown={onPointerDown(column.key)}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerCancel={() => setDragState(null)}
            >
              {bands
                .filter((band) => band.column === column.key && visible(band))
                .map((band) => {
                  const style = { top: top(band.start), height: span(band.start, band.end) }
                  return band.onClick ? (
                    <button
                      key={band.key}
                      type="button"
                      className={`tg-band tg-band-${band.kind}`}
                      style={style}
                      onClick={band.onClick}
                      title={band.label}
                    >
                      {band.label}
                    </button>
                  ) : (
                    <div key={band.key} className={`tg-band tg-band-${band.kind}`} style={style} title={band.label} />
                  )
                })}
              {events
                .filter((event) => event.column === column.key && visible(event))
                .map((event) => {
                  const style = {
                    top: top(event.start),
                    height: span(event.start, event.end),
                    ...position(event.lane, event.lanes),
                  }
                  const content = (
                    <>
                      <span className="tg-event-title">{event.title}</span>
                      {/* En bloques cortos solo cabe el título; el detalle queda en el tooltip. */}
                      {event.detail && style.height >= 34 && <span className="tg-event-detail">{event.detail}</span>}
                    </>
                  )
                  const className = `tg-event tg-tone-${event.tone} ${event.selected ? 'tg-event-selected' : ''}`
                  const label = event.detail ? `${event.title}, ${event.detail}` : event.title
                  return event.onClick ? (
                    <button
                      key={event.key}
                      type="button"
                      className={className}
                      style={style}
                      onClick={event.onClick}
                      title={label}
                    >
                      {content}
                    </button>
                  ) : (
                    <div key={event.key} className={className} style={style} title={label}>
                      {content}
                    </div>
                  )
                })}
              {preview && (
                <div className="tg-preview" style={{ top: top(preview.start), height: span(preview.start, preview.end) }}>
                  {minutesToTime(preview.start)} – {minutesToTime(preview.end)}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
