import { useQuery } from '@tanstack/react-query'
import type { Page } from '../../api/staff'
import { listStaff } from '../../api/staff'
import {
  getAvailableSlots,
  listAllAppointments,
  listAllMyAppointments,
  listSchedules,
  listTimeOff,
  type CollectionFilters,
  type SlotsQuery,
} from '../../api/scheduling'

export const schedulingQueryKeys = {
  all: ['scheduling'] as const,
  appointments: ['scheduling', 'appointments'] as const,
  mine: ['scheduling', 'mine'] as const,
  slots: (query: SlotsQuery) => ['scheduling', 'slots', query] as const,
  schedules: (filters: CollectionFilters) => ['scheduling', 'schedules', filters] as const,
  timeOff: (filters: CollectionFilters) => ['scheduling', 'time-off', filters] as const,
}

/** Recorre la paginación de la API (page size 20) hasta juntar todos los registros. */
async function fetchAllPages<T>(fetcher: (page: number) => Promise<Page<T>>): Promise<T[]> {
  const all: T[] = []
  let page = 1
  for (;;) {
    const result = await fetcher(page)
    all.push(...result.results)
    if (!result.next) return all
    page += 1
  }
}

/** Todas las citas (la agenda diaria filtra por fecha en el cliente). Se refresca cada 30 s. */
export function useAppointments() {
  return useQuery({
    queryKey: schedulingQueryKeys.appointments,
    queryFn: listAllAppointments,
    refetchInterval: 30_000,
  })
}

/** Mis citas como propietario (portal). Se refresca cada 30 s para ver cambios de la recepción. */
export function useMyAppointments() {
  return useQuery({
    queryKey: schedulingQueryKeys.mine,
    queryFn: listAllMyAppointments,
    refetchInterval: 30_000,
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

/** Horarios semanales de todos los veterinarios (FR_37). */
export function useSchedules(filters: CollectionFilters = {}) {
  return useQuery({
    queryKey: schedulingQueryKeys.schedules(filters),
    queryFn: () => fetchAllPages((page) => listSchedules({ ...filters, page })),
  })
}

/** Ausencias de todos los veterinarios (FR_37, BR_18). */
export function useTimeOff(filters: CollectionFilters = {}) {
  return useQuery({
    queryKey: schedulingQueryKeys.timeOff(filters),
    queryFn: () => fetchAllPages((page) => listTimeOff({ ...filters, page })),
  })
}

/** Veterinarios activos de la clínica, para escoger a quién definir horario o ausencia (FR_37). */
export function useVeterinarians() {
  return useQuery({
    queryKey: ['staff', 'veterinarians'] as const,
    queryFn: () => fetchAllPages((page) => listStaff({ role: 'VETERINARIAN', is_active: 'true', page })),
  })
}
