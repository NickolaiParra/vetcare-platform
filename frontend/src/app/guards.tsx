import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { hasAnyRole, homePathFor, type Role } from '../auth/roles'
import { useAuthStore } from '../auth/store'
import { ForbiddenPage } from '../pages/ErrorPages'

/**
 * Protege una ruta: sin sesión manda al login; sin un rol permitido muestra "Sin acceso".
 * Es solo para la interfaz: la API vuelve a validar el rol en cada petición (NFR_04).
 */
export function RequireAuth({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const user = useAuthStore((state) => state.user)
  const access = useAuthStore((state) => state.access)
  const location = useLocation()

  if (!access || !user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (roles && !hasAnyRole(user.roles, roles)) {
    return <ForbiddenPage />
  }
  return children
}

/** Para el login: si ya hay sesión, va directo a la pantalla de inicio del usuario. */
export function PublicOnly({ children }: { children: ReactNode }) {
  const user = useAuthStore((state) => state.user)
  const access = useAuthStore((state) => state.access)
  if (access && user) return <Navigate to={homePathFor(user.roles)} replace />
  return children
}

/** Ruta "/": redirige al inicio que corresponde a los roles del usuario. */
export function RedirectHome() {
  const user = useAuthStore((state) => state.user)
  return <Navigate to={user ? homePathFor(user.roles) : '/login'} replace />
}
