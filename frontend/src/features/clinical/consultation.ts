import axios from 'axios'
import type {
  Consultation,
  ConsultationInput,
  SpeciesDetails,
  SpeciesField,
  VitalSign,
  VitalSignRange,
} from '../../api/clinical'

/** Datos de la consulta mientras se llenan: todo como texto, igual que los campos del formulario. */
export interface ConsultationDraft {
  consultation_date: string
  reason_for_visit: string
  weight: string
  temperature: string
  heart_rate: string
  respiratory_rate: string
  diagnosis: string
  treatment: string
  evolution_notes: string
  surgical_history: string
  species_details: Record<string, string>
}

export type ConsultationErrors = Partial<Record<keyof ConsultationDraft, string>>

/** Fecha y hora local en el formato de <input type="datetime-local">. */
function toLocalInput(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

export const emptyConsultation = (): ConsultationDraft => ({
  consultation_date: toLocalInput(new Date()),
  reason_for_visit: '',
  weight: '',
  temperature: '',
  heart_rate: '',
  respiratory_rate: '',
  diagnosis: '',
  treatment: '',
  evolution_notes: '',
  surgical_history: '',
  species_details: {},
})

/** Borrador con los datos de una versión existente, para corregirla. */
export function fromConsultation(record: Consultation): ConsultationDraft {
  const text = (value: string | number | null) => (value === null ? '' : String(value))
  return {
    consultation_date: toLocalInput(new Date(record.consultation_date)),
    reason_for_visit: record.reason_for_visit,
    weight: text(record.weight),
    temperature: text(record.temperature),
    heart_rate: text(record.heart_rate),
    respiratory_rate: text(record.respiratory_rate),
    diagnosis: record.diagnosis,
    treatment: record.treatment,
    evolution_notes: record.evolution_notes,
    surgical_history: record.surgical_history,
    species_details: Object.fromEntries(
      Object.entries(record.species_details).map(([key, value]) => [key, String(value)]),
    ),
  }
}

export function validateConsultation(draft: ConsultationDraft): ConsultationErrors {
  const errors: ConsultationErrors = {}
  if (!draft.reason_for_visit.trim()) errors.reason_for_visit = 'Escribe el motivo de la consulta.'
  if (!draft.consultation_date) errors.consultation_date = 'Indica la fecha y hora.'
  else if (new Date(draft.consultation_date) > new Date()) {
    errors.consultation_date = 'La fecha de la consulta no puede ser futura.'
  }
  return errors
}

const decimal = (value: string) => (value.trim() === '' ? null : value.trim())
const integer = (value: string) => (value.trim() === '' ? null : Number(value))

function speciesDetails(values: Record<string, string>, fields: SpeciesField[]): SpeciesDetails {
  const details: SpeciesDetails = {}
  for (const field of fields) {
    const value = values[field.key]?.trim()
    if (!value) continue
    details[field.key] = field.kind === 'integer' ? Number(value) : value
  }
  return details
}

/** Lo que se envía a la API. Los campos vacíos van como null o se omiten. */
export function toConsultationInput(draft: ConsultationDraft, fields: SpeciesField[]): ConsultationInput {
  return {
    consultation_date: new Date(draft.consultation_date).toISOString(),
    reason_for_visit: draft.reason_for_visit.trim(),
    weight: decimal(draft.weight),
    temperature: decimal(draft.temperature),
    heart_rate: integer(draft.heart_rate),
    respiratory_rate: integer(draft.respiratory_rate),
    diagnosis: draft.diagnosis.trim(),
    treatment: draft.treatment.trim(),
    evolution_notes: draft.evolution_notes.trim(),
    surgical_history: draft.surgical_history.trim(),
    species_details: speciesDetails(draft.species_details, fields),
  }
}

/** Solo los campos que cambiaron frente a la versión que se corrige (BR_11). */
export function changedFields(
  original: ConsultationDraft,
  current: ConsultationDraft,
  fields: SpeciesField[],
): Partial<ConsultationInput> {
  const before = toConsultationInput(original, fields)
  const after = toConsultationInput(current, fields)
  const changes: Partial<ConsultationInput> = {}
  for (const key of Object.keys(after) as (keyof ConsultationInput)[]) {
    const same =
      key === 'species_details'
        ? JSON.stringify(before[key]) === JSON.stringify(after[key])
        : before[key] === after[key] || (key === 'consultation_date' && original[key] === current[key])
    if (!same) Object.assign(changes, { [key]: after[key] })
  }
  return changes
}

/** Aviso si un signo vital queda fuera del rango normal de la especie. Se guarda igual. */
export function vitalWarning(range: VitalSignRange | undefined, value: string): string | undefined {
  if (!range || value.trim() === '' || range.normal_min === null || range.normal_max === null) return undefined
  const number = Number(value)
  if (Number.isNaN(number)) return undefined
  if (number < Number(range.normal_min)) return `Por debajo de lo normal (${range.normal_min}–${range.normal_max} ${range.unit}).`
  if (number > Number(range.normal_max)) return `Por encima de lo normal (${range.normal_min}–${range.normal_max} ${range.unit}).`
  return undefined
}

export function normalRangeHint(range: VitalSignRange | undefined): string {
  if (!range || range.normal_min === null || range.normal_max === null) return 'Sin rango de referencia para esta especie.'
  return `Normal: ${range.normal_min}–${range.normal_max} ${range.unit}`
}

export const rangeFor = (ranges: VitalSignRange[], key: VitalSign) => ranges.find((range) => range.key === key)

/** Errores de validación de la API: por campo, por campo de la especie y un mensaje general. */
export function consultationApiErrors(error: unknown): {
  fields: ConsultationErrors
  species: Record<string, string>
  general: string | null
} {
  const result = { fields: {} as ConsultationErrors, species: {} as Record<string, string>, general: null as string | null }
  if (!axios.isAxiosError(error) || !error.response) {
    result.general = 'No se pudo conectar con el servidor.'
    return result
  }
  const data = error.response.data as Record<string, unknown>
  if (error.response.status !== 400 || typeof data !== 'object' || data === null) {
    result.general = typeof data?.detail === 'string' ? data.detail : 'Ocurrió un error. Intenta de nuevo.'
    return result
  }
  for (const [key, value] of Object.entries(data)) {
    if (key === 'species_details' && value && typeof value === 'object' && !Array.isArray(value)) {
      for (const [field, message] of Object.entries(value)) result.species[field] = String(message)
    } else if (key === 'detail' || key === 'non_field_errors') {
      result.general = Array.isArray(value) ? value.join(' ') : String(value)
    } else if (key !== 'code') {
      result.fields[key as keyof ConsultationDraft] = Array.isArray(value) ? value.join(' ') : String(value)
    }
  }
  return result
}
