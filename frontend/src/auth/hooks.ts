import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import * as authApi from '../api/auth'
import { useAuthStore } from './store'

/** Debe coincidir con SESSION_INACTIVITY_MINUTES del backend (BR_06). */
export const INACTIVITY_MINUTES = 10

export function useLogin() {
  const setSession = useAuthStore((state) => state.setSession)
  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      authApi.login(email, password),
    onSuccess: (data) => setSession(data),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => authApi.logout(useAuthStore.getState().refresh),
    // Aunque la API falle (por ejemplo, sesión ya vencida), la sesión local se cierra.
    onSettled: () => {
      useAuthStore.getState().clear('logout')
      queryClient.clear()
    },
  })
}

/** Refresca los datos y roles del usuario al abrir la aplicación. */
export function useMe() {
  const setUser = useAuthStore((state) => state.setUser)
  const enabled = useAuthStore((state) => Boolean(state.access))
  const query = useQuery({ queryKey: ['me'], queryFn: authApi.getMe, enabled, staleTime: 60_000 })
  useEffect(() => {
    if (query.data) setUser(query.data)
  }, [query.data, setUser])
  return query
}

const ACTIVITY_EVENTS = ['mousedown', 'keydown', 'scroll', 'touchstart'] as const

/**
 * Cierra la sesión tras INACTIVITY_MINUTES sin interacción del usuario (FR_11, BR_06).
 * El backend aplica la misma regla; esto solo evita que la pantalla quede abierta.
 */
export function useIdleLogout() {
  const isLoggedIn = useAuthStore((state) => Boolean(state.access))
  useEffect(() => {
    if (!isLoggedIn) return
    let timer: number
    const reset = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => {
        authApi
          .logout(useAuthStore.getState().refresh)
          .catch(() => undefined)
          .finally(() => useAuthStore.getState().clear('expired'))
      }, INACTIVITY_MINUTES * 60_000)
    }
    reset()
    ACTIVITY_EVENTS.forEach((event) => window.addEventListener(event, reset, { passive: true }))
    return () => {
      window.clearTimeout(timer)
      ACTIVITY_EVENTS.forEach((event) => window.removeEventListener(event, reset))
    }
  }, [isLoggedIn])
}
