import { Link } from 'react-router'
import { menuRoutes, STAFF_ROUTES } from '../app/routes'
import { hasAnyRole, ROLE_LABELS } from '../auth/roles'
import { useCurrentUser } from '../auth/store'
import { Icon } from '../components/Icon'
import { PageHeader } from '../components/PageHeader'

/** Inicio del personal: accesos a los módulos que permiten sus roles. */
export function HomePage() {
  const user = useCurrentUser()
  if (!user) return null

  const shortcuts = menuRoutes(STAFF_ROUTES).filter(
    (route) => route.path !== '/inicio' && hasAnyRole(user.roles, route.roles),
  )

  return (
    <>
      <PageHeader
        title={
          <>
            Hola, <em>{user.first_name}</em>
          </>
        }
        subtitle={`Entraste como ${user.roles.map((role) => ROLE_LABELS[role]).join(', ')}.`}
      />

      <div className="shortcut-grid">
        {shortcuts.map((route) => (
          <Link key={route.path} to={route.path} className="shortcut">
            <span className="shortcut-icon">
              <Icon name={route.icon} size={22} />
            </span>
            <span className="shortcut-label">{route.label}</span>
          </Link>
        ))}
      </div>
    </>
  )
}
