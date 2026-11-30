import { useQuery } from '@tanstack/react-query'
import { getConsultation, getConsultationForm, getPatientHistory } from '../../api/clinical'

export const clinicalQueryKeys = {
  all: ['clinical'] as const,
  history: (petId: string) => ['clinical', 'history', petId] as const,
  consultation: (id: string) => ['clinical', 'consultation', id] as const,
  form: (petId: string) => ['clinical', 'form', petId] as const,
}

/** Cada consulta del historial queda en la bitácora como vista (T21): no se repite sin necesidad. */
export function usePatientHistory(petId: string) {
  return useQuery({ queryKey: clinicalQueryKeys.history(petId), queryFn: () => getPatientHistory(petId) })
}

export function useConsultation(id: string) {
  return useQuery({ queryKey: clinicalQueryKeys.consultation(id), queryFn: () => getConsultation(id) })
}

/** Campos y rangos de la especie. Espera a tener la mascota (p. ej. mientras carga la consulta). */
export function useConsultationForm(petId: string) {
  return useQuery({
    queryKey: clinicalQueryKeys.form(petId),
    queryFn: () => getConsultationForm(petId),
    enabled: Boolean(petId),
    staleTime: Infinity,
  })
}
