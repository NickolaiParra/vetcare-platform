import { useNavigate } from 'react-router'
import { useLogout } from '../auth/hooks'
import { ROLE_LABELS } from '../auth/roles'
import { useCurrentUser } from '../auth/store'
import { Icon } from '../components/Icon'

export function Brand({ size = 'md' }: { size?: 'md' | 'lg' }) {
  return <span className={`brand brand-${size}`}>VetCare</span>
}

function initials(first: string, last: string) {
  return `${first.charAt(0)}${last.charAt(0)}`.toUpperCase()
}

/** Avatar, nombre, roles y botón de cerrar sesión. */
export function UserBox({ compact = false }: { compact?: boolean }) {
  const user = useCurrentUser()
  const logout = useLogout()
  const navigate = useNavigate()
  if (!user) return null

  const roles = user.roles.map((role) => ROLE_LABELS[role]).join(' · ')
  const onLogout = () => logout.mutate(undefined, { onSettled: () => navigate('/login', { replace: true }) })

  return (
    <div className={`userbox ${compact ? 'userbox-compact' : ''}`}>
      <span className="avatar" aria-hidden="true">
        {initials(user.first_name, user.last_name)}
      </span>
      <span className="userbox-text">
        <span className="userbox-name">
          {user.first_name} {user.last_name}
        </span>
        <span className="userbox-role">{roles || 'Sin rol asignado'}</span>
      </span>
      <button
        type="button"
        className="icon-btn"
        onClick={onLogout}
        disabled={logout.isPending}
        title="Cerrar sesión"
        aria-label="Cerrar sesión"
      >
        <Icon name="logout" />
      </button>
    </div>
  )
}
