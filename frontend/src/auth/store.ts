import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'
import type { Role } from './roles'

export interface User {
  id: string
  email: string
  first_name: string
  last_name: string
  phone: string
  is_active: boolean
  roles: Role[]
}

interface AuthState {
  access: string | null
  refresh: string | null
  user: User | null
  /** Motivo del último cierre de sesión, para mostrarlo en el login. */
  endedReason: 'expired' | 'logout' | null
  setSession: (session: { access: string; refresh: string; user: User }) => void
  setTokens: (tokens: { access: string; refresh: string }) => void
  setUser: (user: User) => void
  clear: (reason?: 'expired' | 'logout') => void
}

/**
 * Sesión del usuario (tokens JWT y datos básicos).
 * Se guarda en sessionStorage: se borra al cerrar la pestaña.
 */
export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      access: null,
      refresh: null,
      user: null,
      endedReason: null,
      setSession: ({ access, refresh, user }) => set({ access, refresh, user, endedReason: null }),
      setTokens: ({ access, refresh }) => set({ access, refresh }),
      setUser: (user) => set({ user }),
      clear: (reason) => set({ access: null, refresh: null, user: null, endedReason: reason ?? null }),
    }),
    {
      name: 'vetcare-session',
      storage: createJSONStorage(() => sessionStorage),
      partialize: ({ access, refresh, user }) => ({ access, refresh, user }),
    },
  ),
)

export const useCurrentUser = () => useAuthStore((state) => state.user)
export const useIsAuthenticated = () => useAuthStore((state) => Boolean(state.access && state.user))
