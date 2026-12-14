/** "08:00:00" → "08:00" (las horas llegan de la API con segundos). */
export const formatTime = (value: string) => value.slice(0, 5)

/** Fecha local de un ISO con zona (p. ej. la cita) como "AAAA-MM-DD", para comparar con el input de fecha. */
export function toISODate(value: string): string {
  const date = new Date(value)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

/** Fecha de hoy en hora local como "AAAA-MM-DD" (valor inicial del selector de día). */
export function todayISODate(): string {
  return toISODate(new Date().toISOString())
}

/** Hora de un ISO con zona en formato corto es-CO ("10:00 a. m."). */
export const formatSlotHour = (value: string) =>
  new Intl.DateTimeFormat('es-CO', { hour: 'numeric', minute: '2-digit' }).format(new Date(value))

/** Rango de una franja: "10:00 a. m. – 10:30 a. m.". */
export const formatSlotRange = (start: string, end: string) => `${formatSlotHour(start)} – ${formatSlotHour(end)}`

/** ISO con zona → valor de un input datetime-local ("AAAA-MM-DDTHH:MM") en hora local. */
export function toLocalInputValue(iso: string): string {
  const date = new Date(iso)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}
