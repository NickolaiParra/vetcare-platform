import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getMyOwnerProfile, getOwner, listSpecies, searchOwners } from '../../api/clients'

export const clientsQueryKeys = {
  all: ['clients'] as const,
  search: (search: string, page: number) => ['clients', 'owners', { search, page }] as const,
  owner: (id: string) => ['clients', 'owner', id] as const,
  species: ['clients', 'species'] as const,
  me: ['clients', 'me'] as const,
}

/** Búsqueda paginada de propietarios con sus mascotas (FR_25). */
export function useOwnerSearch(search: string, page: number) {
  return useQuery({
    queryKey: clientsQueryKeys.search(search, page),
    queryFn: () => searchOwners(search, page),
    placeholderData: keepPreviousData,
  })
}

export function useOwner(id: string) {
  return useQuery({ queryKey: clientsQueryKeys.owner(id), queryFn: () => getOwner(id) })
}

/** Las especies casi no cambian: se piden una vez por sesión. */
export function useSpecies() {
  return useQuery({ queryKey: clientsQueryKeys.species, queryFn: listSpecies, staleTime: Infinity })
}

/** Ficha del propietario en sesión, con sus mascotas (portal; para solicitar cita, FR_30). */
export function useMyOwnerProfile() {
  return useQuery({ queryKey: clientsQueryKeys.me, queryFn: getMyOwnerProfile })
}
