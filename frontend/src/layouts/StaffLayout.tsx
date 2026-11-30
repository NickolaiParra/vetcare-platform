import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router'
import { activeParent, menuRoutes, STAFF_ROUTES } from '../app/routes'
import { useMe } from '../auth/hooks'
import { hasAnyRole } from '../auth/roles'
import { useCurrentUser } from '../auth/store'
import { Icon } from '../components/Icon'
import { Brand, UniversityBadge, UserBox } from './shared'

const today = () => {
  const text = new Intl.DateTimeFormat('es-CO', { weekday: 'long', day: 'numeric', month: 'long' }).format(
    new Date(),
  )
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Vista del personal: menú lateral con las pantallas que permiten sus roles. */
export function StaffLayout() {
  useMe()
  const user = useCurrentUser()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const [lastPath, setLastPath] = useState(location.pathname)
  if (lastPath !== location.pathname) {
    // Cierra el menú móvil al navegar.
    setLastPath(location.pathname)
    setMenuOpen(false)
  }

  const items = menuRoutes(STAFF_ROUTES).filter((route) => user && hasAnyRole(user.roles, route.roles))
  const parent = activeParent(STAFF_ROUTES, location.pathname)

  return (
    <div className="staff-shell">
      <aside className={`sidebar ${menuOpen ? 'sidebar-open' : ''}`} aria-label="Menú principal">
        <div className="sidebar-head">
          <Brand />
          <button
            type="button"
            className="icon-btn sidebar-close"
            onClick={() => setMenuOpen(false)}
            aria-label="Cerrar menú"
          >
            <Icon name="close" />
          </button>
        </div>
        <nav className="sidebar-nav">
          {items.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end
              className={({ isActive }) => `nav-item ${isActive || item.path === parent ? 'active' : ''}`}
            >
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <UserBox />
      </aside>
      {menuOpen && <div className="backdrop" onClick={() => setMenuOpen(false)} aria-hidden="true" />}

      <div className="staff-main">
        <header className="topbar">
          <button
            type="button"
            className="icon-btn menu-toggle"
            onClick={() => setMenuOpen(true)}
            aria-label="Abrir menú"
          >
            <Icon name="menu" />
          </button>
          <UniversityBadge />
          <span className="topbar-date">{today()}</span>
        </header>
        <main className="page">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
