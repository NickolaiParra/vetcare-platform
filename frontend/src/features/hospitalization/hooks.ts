import { useQuery } from '@tanstack/react-query'
import { getOccupancyMap, getTimeline } from '../../api/hospitalization'

export const hospitalizationQueryKeys = {
  all: ['hospitalization'] as const,
  map: ['hospitalization', 'map'] as const,
  timeline: (id: string) => ['hospitalization', 'timeline', id] as const,
}

/** Rondas y cambios de estado de una internación; se refresca con el mapa. */
export function useTimeline(id: string) {
  return useQuery({ queryKey: hospitalizationQueryKeys.timeline(id), queryFn: () => getTimeline(id), refetchInterval: 30_000 })
}

/** Mapa de jaulas. Se refresca cada 30 s para ver los ingresos y altas de otros colegas. */
export function useOccupancyMap() {
  return useQuery({ queryKey: hospitalizationQueryKeys.map, queryFn: getOccupancyMap, refetchInterval: 30_000 })
}
