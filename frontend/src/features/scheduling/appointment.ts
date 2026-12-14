import type { Appointment, AppointmentStatus, AvailableSlot } from '../../api/scheduling'

/** Color de la insignia de cada estado de cita (agenda de recepción y Mis citas). */
export const APPOINTMENT_STATUS_TONE: Record<AppointmentStatus, 'info' | 'success' | 'warning' | 'error' | 'neutral'> = {
  PENDING: 'warning',
  CONFIRMED: 'success',
  CANCELLED: 'neutral',
  COMPLETED: 'info',
  NO_SHOW: 'error',
}

/** Mismo instante aunque el texto ISO venga con otro formato (p. ej. "Z" frente a "-05:00"). */
export const sameInstant = (a: string, b: string) => new Date(a).getTime() === new Date(b).getTime()

/** La cita ya empezó: no se puede confirmar ni reasignar a esa hora (solo se ofrecen franjas futuras). */
export const hasStarted = (appointment: Appointment) => new Date(appointment.scheduled_start).getTime() <= Date.now()

/** Pendiente o confirmada: las únicas que la recepción puede reprogramar, reasignar o cancelar. */
export const isOpen = (appointment: Appointment) =>
  appointment.status === 'PENDING' || appointment.status === 'CONFIRMED'

export interface VetSlots {
  veterinarian: string
  name: string
  slots: AvailableSlot[]
}

/** Franjas agrupadas por veterinario, en el orden en que llegan (por hora y apellido). */
export function groupSlotsByVet(slots: AvailableSlot[] | undefined): VetSlots[] {
  const grouped = new Map<string, VetSlots>()
  for (const slot of slots ?? []) {
    const entry = grouped.get(slot.veterinarian) ?? {
      veterinarian: slot.veterinarian,
      name: slot.veterinarian_name,
      slots: [],
    }
    entry.slots.push(slot)
    grouped.set(slot.veterinarian, entry)
  }
  return [...grouped.values()]
}

/**
 * Una franja por hora de inicio. Para quien no escoge veterinario — el propietario al solicitar
 * (FR_30) o la recepción al mover una solicitud que aún no lo tiene —: la recepción lo asigna al
 * confirmar, así que basta con que a esa hora haya alguno libre.
 */
export function uniqueSlotTimes(slots: AvailableSlot[] | undefined): AvailableSlot[] {
  const seen = new Set<number>()
  const unique: AvailableSlot[] = []
  for (const slot of slots ?? []) {
    const instant = new Date(slot.start).getTime()
    if (seen.has(instant)) continue
    seen.add(instant)
    unique.push(slot)
  }
  return unique.sort((a, b) => new Date(a.start).getTime() - new Date(b.start).getTime())
}
