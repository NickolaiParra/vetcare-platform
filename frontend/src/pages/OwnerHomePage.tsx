import { Link, useNavigate } from 'react-router'
import { apiErrorMessage } from '../api/client'
import { PET_STATUS_LABELS } from '../api/clients'
import { APPOINTMENT_STATUS_LABELS, SERVICE_TYPE_LABELS } from '../api/scheduling'
import { useCurrentUser } from '../auth/store'
import { Button } from '../components/Button'
import { Alert, Badge, Card, Spinner } from '../components/Feedback'
import { Icon } from '../components/Icon'
import { PageHeader } from '../components/PageHeader'
import { useMyOwnerProfile } from '../features/clients/hooks'
import { formatDateTime, petAge } from '../features/clients/format'
import { APPOINTMENT_STATUS_TONE, isOpen } from '../features/scheduling/appointment'
import { useMyAppointments } from '../features/scheduling/hooks'

/**
 * Inicio del propietario (US_OWNER_02): sus mascotas, con acceso al resumen médico de cada una,
 * y sus próximas citas.
 */
export function OwnerHomePage() {
  const user = useCurrentUser()
  const navigate = useNavigate()
  const profile = useMyOwnerProfile()
  const appointments = useMyAppointments()
  if (!user) return null

  const now = Date.now()
  const upcoming = (appointments.data ?? [])
    .filter((a) => isOpen(a) && new Date(a.scheduled_end).getTime() > now)
    .sort((a, b) => new Date(a.scheduled_start).getTime() - new Date(b.scheduled_start).getTime())
    .slice(0, 3)

  return (
    <>
      <PageHeader
        title={
          <>
            Bienvenido, <em>{user.first_name}</em>
          </>
        }
        subtitle="Consulta a tus mascotas, su historia en la clínica y tus citas."
        actions={
          <Button icon="plus" onClick={() => navigate('/portal/citas/nueva')}>
            Solicitar cita
          </Button>
        }
      />

      <Card title="Mis mascotas">
        {profile.isPending ? (
          <Spinner />
        ) : profile.isError ? (
          <Alert tone="error">{apiErrorMessage(profile.error)}</Alert>
        ) : profile.data.pets.length === 0 ? (
          <div className="empty-state">
            <Icon name="paw" size={32} />
            <p>Aún no hay mascotas registradas a tu nombre.</p>
            <p className="muted">La recepción las registra en tu primera visita.</p>
          </div>
        ) : (
          <div className="pet-cards">
            {profile.data.pets.map((pet) => (
              <Link key={pet.id} to={`/portal/mascotas/${pet.id}`} className="pet-card">
                <span className="pet-card-icon">
                  <Icon name="paw" size={22} />
                </span>
                <span className="pet-card-body">
                  <strong>{pet.name}</strong>
                  <span className="muted">
                    {pet.species.species_name}
                    {pet.breed && ` · ${pet.breed}`} · {petAge(pet.date_of_birth)}
                  </span>
                  {pet.status !== 'ACTIVE' && <Badge tone="neutral">{PET_STATUS_LABELS[pet.status]}</Badge>}
                </span>
                <span className="pet-card-link">Ver resumen</span>
              </Link>
            ))}
          </div>
        )}
      </Card>

      <Card
        title="Próximas citas"
        actions={
          <Button size="sm" variant="ghost" onClick={() => navigate('/portal/citas')}>
            Ver todas
          </Button>
        }
      >
        {appointments.isPending ? (
          <Spinner />
        ) : appointments.isError ? (
          <Alert tone="error">{apiErrorMessage(appointments.error)}</Alert>
        ) : upcoming.length === 0 ? (
          <p className="muted">No tienes citas próximas.</p>
        ) : (
          <ul className="upcoming-list">
            {upcoming.map((a) => (
              <li key={a.id}>
                <span>
                  <strong>{a.pet_name}</strong> · {SERVICE_TYPE_LABELS[a.service_type]}
                </span>
                <span className="muted">{formatDateTime(a.scheduled_start)}</span>
                <Badge tone={APPOINTMENT_STATUS_TONE[a.status]}>{APPOINTMENT_STATUS_LABELS[a.status]}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  )
}
