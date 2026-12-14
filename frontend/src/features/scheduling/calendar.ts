import type { GridTone } from '../../components/TimeGrid'
import { timeToMinutes } from '../../components/timeGridUtils'
import type { AppointmentStatus, VeterinarianSchedule, VeterinarianTimeOff } from '../../api/scheduling'

/** Medianoche local de una fecha "AAAA-MM-DD" (sin el desfase de `new Date("AAAA-MM-DD")`, que es UTC). */
export function localDate(iso: string): Date {
  const [year, month, day] = iso.split('-').map(Number)
  return new Date(year, month - 1, day)
}

export function addDays(date: Date, days: number): Date {
  const next = new Date(date)
  next.setDate(next.getDate() + days)
  return next
}

/** Lunes de la semana de `date` (la semana de la clínica va de lunes a domingo, como el horario). */
export function mondayOf(date: Date): Date {
  const monday = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7))
  return monday
}

/** 0 = lunes ... 6 = domingo, como `day_of_week` del horario. */
export const weekdayOf = (date: Date) => (date.getDay() + 6) % 7

/** "14 dic". */
export const shortDate = (date: Date) =>
  new Intl.DateTimeFormat('es-CO', { day: 'numeric', month: 'short' }).format(date).replace('.', '')

/**
 * Parte de [inicio, fin) que cae en el día `day`, en minutos desde su medianoche; null si no lo
 * toca. Sirve para dibujar una ausencia de varios días en cada columna.
 */
export function clipToDay(start: string, end: string, day: Date): { start: number; end: number } | null {
  const dayStart = day.getTime()
  const dayEnd = addDays(day, 1).getTime()
  const from = Math.max(new Date(start).getTime(), dayStart)
  const to = Math.min(new Date(end).getTime(), dayEnd)
  if (to <= from) return null
  return { start: Math.round((from - dayStart) / 60_000), end: Math.round((to - dayStart) / 60_000) }
}

/** Horas visibles de la grilla: de 7:00 a 19:00, ampliadas si algún bloque se sale de ahí. */
export function visibleHours(ranges: { start: number; end: number }[], from = 7, to = 19) {
  let startHour = from
  let endHour = to
  for (const range of ranges) {
    startHour = Math.min(startHour, Math.floor(range.start / 60))
    endHour = Math.max(endHour, Math.ceil(range.end / 60))
  }
  return { startHour: Math.max(startHour, 0), endHour: Math.min(endHour, 24) }
}

/** Rango en minutos de un bloque de horario. */
export const scheduleRange = (schedule: VeterinarianSchedule) => ({
  start: timeToMinutes(schedule.start_time),
  end: timeToMinutes(schedule.end_time),
})

/** Resta a un rango los tramos ocupados (p. ej. un horario menos las ausencias de ese día). */
export function subtractRanges(
  base: { start: number; end: number },
  busy: { start: number; end: number }[],
): { start: number; end: number }[] {
  let pieces = [base]
  for (const cut of busy) {
    pieces = pieces.flatMap((piece) => {
      if (cut.end <= piece.start || cut.start >= piece.end) return [piece]
      const parts = []
      if (cut.start > piece.start) parts.push({ start: piece.start, end: cut.start })
      if (cut.end < piece.end) parts.push({ start: cut.end, end: piece.end })
      return parts
    })
  }
  return pieces
}

/** Ausencias de un veterinario que tocan un día, recortadas a ese día. */
export function timeOffOnDay(periods: VeterinarianTimeOff[], veterinarian: string, day: Date) {
  return periods
    .filter((period) => period.veterinarian === veterinarian)
    .map((period) => ({ period, range: clipToDay(period.start_at, period.end_at, day) }))
    .filter((entry): entry is { period: VeterinarianTimeOff; range: { start: number; end: number } } => entry.range !== null)
}

/** Color de cada veterinario en los calendarios, estable según su posición en la lista. */
export const vetTone = (index: number): GridTone => `vet-${index % 6}` as GridTone

export const STATUS_TONE: Record<AppointmentStatus, GridTone> = {
  PENDING: 'pending',
  CONFIRMED: 'confirmed',
  COMPLETED: 'completed',
  NO_SHOW: 'no-show',
  CANCELLED: 'cancelled',
}

/** "Ana María Ruiz" → "Ana R.": cabe en los carriles angostos del calendario semanal. */
export function shortName(fullName: string): string {
  const parts = fullName.trim().split(/\s+/)
  return parts.length > 1 ? `${parts[0]} ${parts[parts.length - 1][0]}.` : fullName
}
