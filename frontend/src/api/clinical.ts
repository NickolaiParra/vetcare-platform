import { api } from './client'
import type { PetStatus, SpeciesGroup } from './clients'

export type VitalSign = 'temperature' | 'heart_rate' | 'respiratory_rate'

export const VITAL_LABELS: Record<VitalSign, string> = {
  temperature: 'Temperatura',
  heart_rate: 'Frecuencia cardiaca',
  respiratory_rate: 'Frecuencia respiratoria',
}

/** Campo propio de la especie, como lo define el backend en species_fields.py. */
export interface SpeciesField {
  key: string
  label: string
  kind: 'integer' | 'decimal' | 'choice' | 'text'
  choices: { value: string; label: string }[]
  min: string | null
  max: string | null
  unit: string
}

export interface VitalSignRange {
  key: VitalSign
  unit: string
  normal_min: string | null
  normal_max: string | null
}

export interface PetSummary {
  id: string
  name: string
  species: string
  consultation_group: SpeciesGroup
  owner: string
}

/** Qué mostrar en el formulario de la consulta para una mascota (FR_19, BR_10). */
export interface ConsultationForm {
  pet: PetSummary
  species: string
  consultation_group: SpeciesGroup
  species_fields: SpeciesField[]
  vital_signs: VitalSignRange[]
}

export interface Veterinarian {
  id: string
  first_name: string
  last_name: string
}

export type SpeciesDetails = Record<string, string | number>

/** Medicamento recetado y entregado del inventario (FR_28). */
export interface Prescription {
  id: string
  item: string
  medicine: string
  quantity: number
  dose: string
  frequency: string
  duration: string
  instructions: string
}

export interface PrescriptionInput {
  item: string
  quantity: number
  dose: string
  frequency: string
  duration: string
  instructions?: string
}

export interface Consultation {
  id: string
  pet: PetSummary
  veterinarian: Veterinarian
  version: number
  previous_version: string | null
  is_latest: boolean
  consultation_date: string
  reason_for_visit: string
  weight: string | null
  temperature: string | null
  heart_rate: number | null
  respiratory_rate: number | null
  /** Signos vitales fuera del rango normal de la especie. */
  out_of_range: Partial<Record<VitalSign, 'LOW' | 'HIGH'>>
  diagnosis: string
  treatment: string
  evolution_notes: string
  surgical_history: string
  species_details: SpeciesDetails
  /** Receta de la consulta: es la de su versión 1 y no cambia al corregirla. */
  prescriptions: Prescription[]
}

export interface ConsultationDetail extends Consultation {
  versions: { id: string; version: number; veterinarian: Veterinarian }[]
}

export interface ConsultationInput {
  reason_for_visit: string
  consultation_date?: string
  weight?: string | null
  temperature?: string | null
  heart_rate?: number | null
  respiratory_rate?: number | null
  diagnosis?: string
  treatment?: string
  evolution_notes?: string
  surgical_history?: string
  species_details?: SpeciesDetails
}

export interface PatientHistory {
  patient: {
    id: string
    name: string
    species: string
    consultation_group: SpeciesGroup
    breed: string
    date_of_birth: string | null
    gender: string
    current_weight: string | null
    allergies: string
    status: PetStatus
    owner: { id: string; first_name: string; last_name: string; phone: string }
  }
  consultations: Consultation[]
  vaccinations: Vaccination[]
}

/** Vacuna aplicada con su lote y la próxima dosis calculada (FR_26, FR_27). */
export interface Vaccination {
  id: string
  vaccine: string
  target_disease: string
  lot_number: string
  administered_by: Veterinarian
  administered_date: string
  /** null si la vacuna es de dosis única. */
  next_due_date: string | null
  notes: string
}

/** Vacuna con los lotes que se pueden aplicar hoy: con dosis y sin vencer. */
export interface AvailableVaccine {
  id: string
  name: string
  target_disease: string
  /** null si es de dosis única. */
  revaccination_interval_days: number | null
  batches: { id: string; lot_number: string; expiration_date: string; quantity_remaining: number }[]
}

export interface VaccinationInput {
  batch: string
  administered_date?: string
  notes?: string
}

export async function listAvailableVaccines(): Promise<AvailableVaccine[]> {
  const { data } = await api.get<AvailableVaccine[]>('/clinical/vaccines/')
  return data
}

/** Registra la vacuna aplicada; la API calcula la próxima dosis y descuenta la dosis del lote. */
export async function registerVaccination(petId: string, input: VaccinationInput): Promise<Vaccination> {
  const { data } = await api.post<Vaccination>(`/clinical/pets/${petId}/vaccinations/`, input)
  return data
}

export async function getConsultationForm(petId: string): Promise<ConsultationForm> {
  const { data } = await api.get<ConsultationForm>('/clinical/consultation-form/', { params: { pet: petId } })
  return data
}

/** Abre una consulta (versión 1) con su receta. Solo el veterinario (FR_20, FR_28). */
export async function openConsultation(
  petId: string,
  input: ConsultationInput,
  prescriptions: PrescriptionInput[] = [],
): Promise<ConsultationDetail> {
  const { data } = await api.post<ConsultationDetail>('/clinical/consultations/', { pet: petId, ...input, prescriptions })
  return data
}

/** Crea la versión siguiente con los campos que cambian; la anterior no se toca (BR_11). */
export async function correctConsultation(
  id: string,
  changes: Partial<ConsultationInput>,
): Promise<ConsultationDetail> {
  const { data } = await api.post<ConsultationDetail>(`/clinical/consultations/${id}/correct/`, changes)
  return data
}

export async function getConsultation(id: string): Promise<ConsultationDetail> {
  const { data } = await api.get<ConsultationDetail>(`/clinical/consultations/${id}/`)
  return data
}

/** Datos del paciente, alergias y consultas en su última versión (FR_21, FR_24). */
export async function getPatientHistory(petId: string): Promise<PatientHistory> {
  const { data } = await api.get<PatientHistory>(`/clinical/pets/${petId}/history/`)
  return data
}

/** Resumen médico de una mascota para su propietario (portal, US_OWNER_02). */
export interface OwnerPetSummary {
  patient: PatientHistory['patient']
  consultations: {
    id: string
    consultation_date: string
    veterinarian: string
    reason_for_visit: string
    weight: string | null
    diagnosis: string
    treatment: string
    prescriptions: Prescription[]
  }[]
  vaccinations: {
    id: string
    vaccine: string
    target_disease: string
    administered_date: string
    next_due_date: string | null
  }[]
  /** Hospitalización en curso, o null si la mascota no está hospitalizada. */
  hospitalization: {
    admission_date: string
    admission_reason: string
    current_status: string
    current_status_label: string
  } | null
}

export async function getMyPetSummary(petId: string): Promise<OwnerPetSummary> {
  const { data } = await api.get<OwnerPetSummary>(`/clinical/my-pets/${petId}/summary/`)
  return data
}
