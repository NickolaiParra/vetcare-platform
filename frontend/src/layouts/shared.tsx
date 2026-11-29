import { useNavigate } from 'react-router'
import { useLogout } from '../auth/hooks'
import { ROLE_LABELS } from '../auth/roles'
import { useCurrentUser } from '../auth/store'
import unal from '../assets/unal-bogota.png'
import { Icon } from '../components/Icon'
import logo from '../logo.png'

/** Logo y nombre de VetCare. */
export function Brand({ size = 'md' }: { size?: 'md' | 'lg' }) {
  return (
    <span className="brand-lockup">
      <img src={logo} alt="" className={`brand-logo brand-logo-${size}`} />
      <span className={`brand brand-${size}`}>VetCare</span>
    </span>
  )
}

/** Escudo y nombre de la Universidad Nacional de Colombia, sede Bogotá. */
export function UniversityBadge() {
  return (
    <span className="university">
      <img src={unal} alt="Universidad Nacional de Colombia" className="university-logo" />
      <span className="university-campus">Sede Bogotá</span>
    </span>
  )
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
