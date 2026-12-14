import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { listStaff } from '../../api/staff'
import {
  fetchAllPages,
  getAvailableSlots,
  getMyAgenda,
  listAppointments,
  listMyAppointments,
  listSchedules,
  listTimeOff,
  type CollectionFilters,
  type SlotsQuery,
} from '../../api/scheduling'

export const schedulingQueryKeys = {
  all: ['scheduling'] as const,
  pending: ['scheduling', 'appointments', 'pending'] as const,
  day: (date: string) => ['scheduling', 'appointments', 'day', date] as const,
  mine: ['scheduling', 'mine'] as const,
  vetAgenda: (date: string) => ['scheduling', 'vet-agenda', date] as const,
  slots: (query: SlotsQuery) => ['scheduling', 'slots', query] as const,
  schedules: (filters: CollectionFilters) => ['scheduling', 'schedules', filters] as const,
  timeOff: (filters: CollectionFilters) => ['scheduling', 'time-off', filters] as const,
}

/** Las listas de la agenda se refrescan solas para ver los cambios de otros recepcionistas. */
const AGENDA_REFRESH_MS = 30_000

/** Solicitudes pendientes de confirmar, de cualquier día (BR_16). */
export function usePendingAppointments() {
  return useQuery({
    queryKey: schedulingQueryKeys.pending,
    queryFn: () => fetchAllPages((page) => listAppointments({ status: 'PENDING', page })),
    refetchInterval: AGENDA_REFRESH_MS,
  })
}

/** Citas que empiezan ese día ("AAAA-MM-DD"); el servidor filtra en la hora de la clínica. */
export function useDayAppointments(date: string) {
  return useQuery({
    queryKey: schedulingQueryKeys.day(date),
    queryFn: () => fetchAllPages((page) => listAppointments({ date, page })),
    enabled: Boolean(date),
    placeholderData: keepPreviousData,
    refetchInterval: AGENDA_REFRESH_MS,
  })
}

/** Mis citas como propietario (portal). Se refresca para ver lo que confirme la recepción. */
export function useMyAppointments() {
  return useQuery({
    queryKey: schedulingQueryKeys.mine,
    queryFn: () => fetchAllPages((page) => listMyAppointments({ page })),
    refetchInterval: AGENDA_REFRESH_MS,
  })
}

/** Franjas disponibles de un día; `enabled` evita pedirlas hasta tener fecha y servicio. */
export function useAvailableSlots(query: SlotsQuery, enabled: boolean) {
  return useQuery({
    queryKey: schedulingQueryKeys.slots(query),
    queryFn: () => getAvailableSlots(query),
    enabled,
  })
}

/** Horarios semanales de los veterinarios (FR_37). */
export function useSchedules(filters: CollectionFilters = {}) {
  return useQuery({
    queryKey: schedulingQueryKeys.schedules(filters),
    queryFn: () => fetchAllPages((page) => listSchedules({ ...filters, page })),
    placeholderData: keepPreviousData,
  })
}

/** Ausencias de los veterinarios (FR_37, BR_18). */
export function useTimeOff(filters: CollectionFilters = {}) {
  return useQuery({
    queryKey: schedulingQueryKeys.timeOff(filters),
    queryFn: () => fetchAllPages((page) => listTimeOff({ ...filters, page })),
    placeholderData: keepPreviousData,
  })
}

/**
 * Veterinarios activos, para escoger a quién definir horario o ausencia (FR_37). Usa la lista
 * de personal, que es solo del administrador: igual que la pantalla de Horarios.
 */
export function useVeterinarians() {
  return useQuery({
    queryKey: ['staff', 'veterinarians'] as const,
    queryFn: () => fetchAllPages((page) => listStaff({ role: 'VETERINARIAN', is_active: 'true', page })),
  })
}

/** Mi agenda del veterinario en un día. Se refresca para ver lo que confirme la recepción. */
export function useMyAgenda(date: string) {
  return useQuery({
    queryKey: schedulingQueryKeys.vetAgenda(date),
    queryFn: () => getMyAgenda(date),
    placeholderData: keepPreviousData,
    refetchInterval: AGENDA_REFRESH_MS,
  })
}
