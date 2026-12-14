import type { StaffMember } from '../../api/staff'

/** "08:00:00" → "08:00" (las horas llegan de la API con segundos). */
export const formatTime = (value: string) => value.slice(0, 5)

/**
 * Opciones de veterinario para los selectores de Horarios. La lista solo trae a los activos: al
 * editar un registro de un veterinario ya desactivado se agrega él, para no perderlo del campo.
 */
export function veterinarianOptions(vets: StaffMember[], current?: { id: string; name: string }) {
  const options = vets.map((vet) => ({ value: vet.id, label: `${vet.first_name} ${vet.last_name}` }))
  if (current && !vets.some((vet) => vet.id === current.id)) {
    options.push({ value: current.id, label: `${current.name} (inactivo)` })
  }
  return options
}

/** Fecha local de un instante (p. ej. el inicio de la cita) como "AAAA-MM-DD", el formato del input de fecha. */
export function toISODate(value: string | Date): string {
  const date = new Date(value)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

/** Fecha de hoy en hora local como "AAAA-MM-DD" (valor inicial y mínimo de los selectores de día). */
export const todayISODate = () => toISODate(new Date())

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
