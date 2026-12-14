import { useNavigate } from 'react-router'
import { useCurrentUser } from '../auth/store'
import { Button } from '../components/Button'
import { Card } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { PageHeader } from '../components/PageHeader'

/** Inicio del propietario. Las mascotas y citas reales llegan con los módulos de clientes y agenda. */
export function OwnerHomePage() {
  const user = useCurrentUser()
  const navigate = useNavigate()
  if (!user) return null

  return (
    <>
      <PageHeader
        title={
          <>
            Bienvenido, <em>{user.first_name}</em>
          </>
        }
        subtitle="Consulta a tus mascotas y sus citas en la clínica."
        actions={
          <Button icon="plus" onClick={() => navigate('/portal/citas/nueva')}>
            Solicitar cita
          </Button>
        }
      />
      <Card title="Mis mascotas">
        <div className="empty-state">
          <Icon name="paw" size={32} />
          <p>Aún no hay mascotas registradas a tu nombre.</p>
          <p className="muted">La recepción las registra en tu primera visita.</p>
        </div>
      </Card>
    </>
  )
}
