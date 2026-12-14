import { api } from './client'
import type { Page } from './staff'

export type AppointmentStatus = 'PENDING' | 'CONFIRMED' | 'CANCELLED' | 'COMPLETED' | 'NO_SHOW'
export type ServiceType = 'GENERAL_CONSULTATION' | 'VACCINATION' | 'FOLLOW_UP'
export type RoomStatus = 'AVAILABLE' | 'OCCUPIED' | 'MAINTENANCE'

export const APPOINTMENT_STATUS_LABELS: Record<AppointmentStatus, string> = {
  PENDING: 'Pendiente',
  CONFIRMED: 'Confirmada',
  CANCELLED: 'Cancelada',
  COMPLETED: 'Completada',
  NO_SHOW: 'No asistió',
}

export const SERVICE_TYPE_LABELS: Record<ServiceType, string> = {
  GENERAL_CONSULTATION: 'Consulta general',
  VACCINATION: 'Vacunación',
  FOLLOW_UP: 'Control de seguimiento',
}

export const ROOM_STATUS_LABELS: Record<RoomStatus, string> = {
  AVAILABLE: 'Disponible',
  OCCUPIED: 'Ocupado',
  MAINTENANCE: 'En mantenimiento',
}

export const DAY_NAMES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']

export interface Appointment {
  id: string
  pet: string
  pet_name: string
  owner: string
  owner_name: string
  veterinarian: string | null
  veterinarian_name: string | null
  room: number | null
  room_name: string | null
  service_type: ServiceType
  scheduled_start: string
  scheduled_end: string
  status: AppointmentStatus
  initial_reason: string
  created_at: string
}

export interface AppointmentRequest {
  pet: string
  service_type: ServiceType
  scheduled_start: string
  initial_reason?: string
}

export interface Room {
  id: number
  room_number_name: string
  location: string
  status: RoomStatus
}

export interface VeterinarianSchedule {
  id: string
  veterinarian: string
  veterinarian_name: string
  /** 0 = lunes ... 6 = domingo. */
  day_of_week: number
  start_time: string
  end_time: string
}

export interface ScheduleInput {
  veterinarian: string
  day_of_week: number
  start_time: string
  end_time: string
}

export interface VeterinarianTimeOff {
  id: string
  veterinarian: string
  veterinarian_name: string
  start_at: string
  end_at: string
  reason: string
}

export interface TimeOffInput {
  veterinarian: string
  start_at: string
  end_at: string
  reason?: string
}

/** Franja ofrecida: `rooms` solo llega a la recepción (FR_36); el propietario solo ve la franja. */
export interface AvailableSlot {
  veterinarian: string
  veterinarian_name: string
  start: string
  end: string
  rooms?: { id: number; room_number_name: string }[]
}

export interface AvailableSlots {
  date: string
  service_type: ServiceType
  slot_duration_minutes: number
  slots: AvailableSlot[]
}

const APPOINTMENTS = '/scheduling/appointments/'
const SCHEDULES = '/scheduling/schedules/'
const TIME_OFF = '/scheduling/time-off/'
const SLOTS = '/scheduling/available-slots/'

export interface AppointmentFilters {
  status?: AppointmentStatus | ''
  page?: number
}

export async function listAppointments(filters: AppointmentFilters): Promise<Page<Appointment>> {
  const params = Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== '' && value != null),
  )
  const { data } = await api.get<Page<Appointment>>(APPOINTMENTS, { params })
  return data
}

/** Todas las citas (recorre la paginación): la agenda diaria filtra por fecha en el cliente. */
export async function listAllAppointments(): Promise<Appointment[]> {
  const all: Appointment[] = []
  let page = 1
  for (;;) {
    const result = await listAppointments({ page })
    all.push(...result.results)
    if (!result.next) return all
    page += 1
  }
}

/** Mis citas: las del propietario en sesión (portal). */
export async function listMyAppointments(filters: AppointmentFilters = {}): Promise<Page<Appointment>> {
  const params = Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== '' && value != null),
  )
  const { data } = await api.get<Page<Appointment>>(`${APPOINTMENTS}mine/`, { params })
  return data
}

/** Todas mis citas como propietario, recorriendo la paginación. */
export async function listAllMyAppointments(): Promise<Appointment[]> {
  const all: Appointment[] = []
  let page = 1
  for (;;) {
    const result = await listMyAppointments({ page })
    all.push(...result.results)
    if (!result.next) return all
    page += 1
  }
}

/** Solicitud de cita en línea del propietario (FR_30, US_OWNER_01); queda PENDING (BR_16). */
export async function createAppointment(input: AppointmentRequest): Promise<Appointment> {
  const { data } = await api.post<Appointment>(APPOINTMENTS, input)
  return data
}

/** Confirmar una solicitud pendiente asignándole veterinario y consultorio (FR_32, FR_36). */
export async function confirmAppointment(
  id: string,
  input: { veterinarian: string; room: number },
): Promise<Appointment> {
  const { data } = await api.post<Appointment>(`${APPOINTMENTS}${id}/confirm/`, input)
  return data
}

/** Reprogramar (FR_33) y, si se envían, reasignar veterinario/consultorio (FR_36). */
export async function rescheduleAppointment(
  id: string,
  input: { scheduled_start: string; veterinarian?: string; room?: number },
): Promise<Appointment> {
  const { data } = await api.post<Appointment>(`${APPOINTMENTS}${id}/reschedule/`, input)
  return data
}

/** Reasignar veterinario y/o consultorio sin cambiar la franja (FR_36). */
export async function assignAppointment(
  id: string,
  input: { veterinarian?: string; room?: number },
): Promise<Appointment> {
  const { data } = await api.post<Appointment>(`${APPOINTMENTS}${id}/assign/`, input)
  return data
}

/** Cancelar una cita pendiente o confirmada (FR_34). */
export async function cancelAppointment(id: string): Promise<Appointment> {
  const { data } = await api.post<Appointment>(`${APPOINTMENTS}${id}/cancel/`, {})
  return data
}

export interface SlotsQuery {
  date: string
  service_type: ServiceType
  veterinarian?: string
  /** Solo recepción: aparta la cita que se está gestionando para que no se bloquee a sí misma. */
  exclude_appointment?: string
}

/** Franjas disponibles de un día (FR_38, BR_18). La recepción recibe además los consultorios. */
export async function getAvailableSlots(query: SlotsQuery): Promise<AvailableSlots> {
  const params = Object.fromEntries(
    Object.entries(query).filter(([, value]) => value !== '' && value != null),
  )
  const { data } = await api.get<AvailableSlots>(SLOTS, { params })
  return data
}

export interface CollectionFilters {
  veterinarian?: string
  page?: number
}

export async function listSchedules(filters: CollectionFilters = {}): Promise<Page<VeterinarianSchedule>> {
  const params = Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== '' && value != null),
  )
  const { data } = await api.get<Page<VeterinarianSchedule>>(SCHEDULES, { params })
  return data
}

export async function createSchedule(input: ScheduleInput): Promise<VeterinarianSchedule> {
  const { data } = await api.post<VeterinarianSchedule>(SCHEDULES, input)
  return data
}

export async function updateSchedule(id: string, input: Partial<ScheduleInput>): Promise<VeterinarianSchedule> {
  const { data } = await api.patch<VeterinarianSchedule>(`${SCHEDULES}${id}/`, input)
  return data
}

export async function deleteSchedule(id: string): Promise<void> {
  await api.delete(`${SCHEDULES}${id}/`)
}

export async function listTimeOff(filters: CollectionFilters = {}): Promise<Page<VeterinarianTimeOff>> {
  const params = Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== '' && value != null),
  )
  const { data } = await api.get<Page<VeterinarianTimeOff>>(TIME_OFF, { params })
  return data
}

export async function createTimeOff(input: TimeOffInput): Promise<VeterinarianTimeOff> {
  const { data } = await api.post<VeterinarianTimeOff>(TIME_OFF, input)
  return data
}

export async function updateTimeOff(id: string, input: Partial<TimeOffInput>): Promise<VeterinarianTimeOff> {
  const { data } = await api.patch<VeterinarianTimeOff>(`${TIME_OFF}${id}/`, input)
  return data
}

export async function deleteTimeOff(id: string): Promise<void> {
  await api.delete(`${TIME_OFF}${id}/`)
}
