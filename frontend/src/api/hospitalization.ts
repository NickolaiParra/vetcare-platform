import { api } from './client'

export type CageStatus = 'FREE' | 'OCCUPIED' | 'OUT_OF_SERVICE'
export type HealthStatus = 'CRITICAL' | 'STABLE' | 'UNDER_OBSERVATION'

export const CAGE_STATUS_LABELS: Record<CageStatus, string> = {
  FREE: 'Libre',
  OCCUPIED: 'Ocupada',
  OUT_OF_SERVICE: 'Fuera de servicio',
}

export const HEALTH_STATUS_LABELS: Record<HealthStatus, string> = {
  CRITICAL: 'Crítico',
  STABLE: 'Estable',
  UNDER_OBSERVATION: 'En observación',
}

export interface Hospitalization {
  id: string
  pet: {
    id: string
    name: string
    species: string
    breed: string
    allergies: string
    owner: string
    owner_phone: string
  }
  cage: string
  cage_id: number
  admitted_by: { id: string; first_name: string; last_name: string }
  admission_date: string
  admission_reason: string
  current_status: HealthStatus
  discharge_date: string | null
  discharge_summary: string
  is_active: boolean
}

/** Jaula del mapa con su paciente internado, o null si no tiene (FR_42, FR_43). */
export interface CageOnMap {
  id: number
  cage_code: string
  ward_location: string
  occupancy_status: CageStatus
  hospitalization: Hospitalization | null
}

export interface AdmissionInput {
  pet: string
  cage: number
  initial_status: HealthStatus
  admission_reason: string
}

export interface DischargeInput {
  discharge_summary: string
}

export async function getOccupancyMap(): Promise<CageOnMap[]> {
  const { data } = await api.get<CageOnMap[]>('/hospitalization/cages/')
  return data
}

/** Interna al paciente en una jaula libre con su estado inicial. Solo el veterinario (FR_44, FR_45). */
export async function admitPatient(input: AdmissionInput): Promise<Hospitalization> {
  const { data } = await api.post<Hospitalization>('/hospitalization/hospitalizations/', input)
  return data
}

/** Registra el alta con su resumen y libera la jaula. Solo el veterinario (FR_46, FR_47). */
export async function dischargePatient(id: string, input: DischargeInput): Promise<Hospitalization> {
  const { data } = await api.post<Hospitalization>(`/hospitalization/hospitalizations/${id}/discharge/`, input)
  return data
}

/** Una ronda o un cambio de estado de la internación (FR_45, FR_46, BR_24). */
export interface TimelineEvent {
  kind: 'ROUND' | 'STATUS'
  at: string
  by: string
  notes: string
  /** null en el estado inicial, al ingresar. */
  previous_status: HealthStatus | null
  new_status: HealthStatus | null
}

export async function getTimeline(id: string): Promise<TimelineEvent[]> {
  const { data } = await api.get<TimelineEvent[]>(`/hospitalization/hospitalizations/${id}/timeline/`)
  return data
}

/** Anota una ronda. Veterinario o asistente. */
export async function recordRound(id: string, notes: string): Promise<TimelineEvent> {
  const { data } = await api.post<TimelineEvent>(`/hospitalization/hospitalizations/${id}/rounds/`, { notes })
  return data
}

/** Cambia el estado del paciente; queda en la bitácora. Solo el veterinario. */
export async function changeStatus(id: string, newStatus: HealthStatus): Promise<Hospitalization> {
  const { data } = await api.post<Hospitalization>(`/hospitalization/hospitalizations/${id}/status/`, {
    new_status: newStatus,
  })
  return data
}
