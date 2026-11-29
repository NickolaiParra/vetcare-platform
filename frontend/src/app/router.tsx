import { createBrowserRouter } from 'react-router'
import { ROLES, STAFF_ROLES } from '../auth/roles'
import { ActivatePage } from '../features/auth/ActivatePage'
import { LoginPage } from '../features/auth/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { OwnerLayout } from '../layouts/OwnerLayout'
import { StaffLayout } from '../layouts/StaffLayout'
import { NotFoundPage } from '../pages/ErrorPages'
import { PublicOnly, RedirectHome, RequireAuth } from './guards'
import { OWNER_ROUTES, STAFF_ROUTES, type AppRoute } from './routes'

const protect = (route: AppRoute) => ({
  path: route.path,
  element: <RequireAuth roles={route.roles}>{route.element}</RequireAuth>,
})

export const router = createBrowserRouter([
  {
    path: '/login',
    element: (
      <PublicOnly>
        <LoginPage />
      </PublicOnly>
    ),
  },
  {
    path: '/registro',
    element: (
      <PublicOnly>
        <RegisterPage />
      </PublicOnly>
    ),
  },
  {
    path: '/activar/:token',
    element: (
      <PublicOnly>
        <ActivatePage />
      </PublicOnly>
    ),
  },
  { path: '/', element: <RedirectHome /> },
  {
    element: (
      <RequireAuth roles={STAFF_ROLES}>
        <StaffLayout />
      </RequireAuth>
    ),
    children: STAFF_ROUTES.map(protect),
  },
  {
    element: (
      <RequireAuth roles={[ROLES.OWNER]}>
        <OwnerLayout />
      </RequireAuth>
    ),
    children: OWNER_ROUTES.map(protect),
  },
  { path: '*', element: <NotFoundPage /> },
])
