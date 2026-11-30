import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { getHealth } from '../api/client'
import { menuRoutes, STAFF_ROUTES } from '../app/routes'
import { hasAnyRole, ROLE_LABELS } from '../auth/roles'
import { useCurrentUser } from '../auth/store'
import { Badge, Card } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { PageHeader } from '../components/PageHeader'

/** Inicio del personal: accesos a los módulos que permiten sus roles. */
export function HomePage() {
  const user = useCurrentUser()
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth, retry: false })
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

      <Card title="Estado del sistema">
        <p className="status-row">
          Conexión con la API{' '}
          {health.isPending ? (
            <Badge tone="neutral">Comprobando…</Badge>
          ) : health.isSuccess ? (
            <Badge tone="success">En línea</Badge>
          ) : (
            <Badge tone="error">Sin conexión</Badge>
          )}
        </p>
      </Card>
    </>
  )
}
