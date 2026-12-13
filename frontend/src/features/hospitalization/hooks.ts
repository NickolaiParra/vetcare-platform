import { useQuery } from '@tanstack/react-query'
import { getOccupancyMap } from '../../api/hospitalization'

export const hospitalizationQueryKeys = {
  all: ['hospitalization'] as const,
  map: ['hospitalization', 'map'] as const,
}

/** Mapa de jaulas. Se refresca cada 30 s para ver los ingresos y altas de otros colegas. */
export function useOccupancyMap() {
  return useQuery({ queryKey: hospitalizationQueryKeys.map, queryFn: getOccupancyMap, refetchInterval: 30_000 })
}
