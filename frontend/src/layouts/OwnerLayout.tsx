import { NavLink, Outlet } from 'react-router'
import { menuRoutes, OWNER_ROUTES } from '../app/routes'
import { useMe } from '../auth/hooks'
import { hasAnyRole } from '../auth/roles'
import { useCurrentUser } from '../auth/store'
import { PrivacyLink } from '../components/PrivacyPolicy'
import { Brand, UniversityBadge, UserBox } from './shared'

/** Portal del propietario: menú superior y pie de página, como en el mockup del dashboard. */
export function OwnerLayout() {
  useMe()
  const user = useCurrentUser()
  const items = menuRoutes(OWNER_ROUTES).filter((route) => user && hasAnyRole(user.roles, route.roles))

  return (
    <div className="owner-shell">
      <header className="owner-header">
        <Brand />
        <nav className="owner-nav" aria-label="Menú principal">
          {items.map((item) => (
            <NavLink key={item.path} to={item.path} end className="owner-nav-item">
              {item.label}
            </NavLink>
          ))}
        </nav>
        <UserBox compact />
      </header>
      <main className="page page-owner">
        <Outlet />
      </main>
      <footer className="owner-footer">
        <span>Sistema de gestión para clínicas veterinarias.</span>
        <PrivacyLink />
        <UniversityBadge />
      </footer>
    </div>
  )
}
