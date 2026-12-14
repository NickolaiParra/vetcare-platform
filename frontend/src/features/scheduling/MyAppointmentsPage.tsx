import { useLocation, useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { APPOINTMENT_STATUS_LABELS, SERVICE_TYPE_LABELS, type Appointment } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { Icon } from '../../components/Icon'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { APPOINTMENT_STATUS_TONE } from './appointment'
import { useMyAppointments } from './hooks'

const columns: Column<Appointment>[] = [
  { key: 'when', header: 'Fecha y hora', render: (a) => formatDateTime(a.scheduled_start) },
  { key: 'pet_name', header: 'Mascota' },
  { key: 'service', header: 'Servicio', render: (a) => SERVICE_TYPE_LABELS[a.service_type] },
  { key: 'veterinarian_name', header: 'Veterinario', render: (a) => a.veterinarian_name ?? 'Por asignar' },
  { key: 'room_name', header: 'Consultorio', render: (a) => a.room_name ?? 'Por asignar' },
  {
    key: 'status',
    header: 'Estado',
    render: (a) => <Badge tone={APPOINTMENT_STATUS_TONE[a.status]}>{APPOINTMENT_STATUS_LABELS[a.status]}</Badge>,
  },
]

const startOf = (appointment: Appointment) => new Date(appointment.scheduled_start).getTime()

/**
 * Mis citas (portal del propietario): las próximas primero, de la más cercana a la más lejana, y
 * después las anteriores, de la más reciente hacia atrás. Si no hay citas, invita a solicitar
 * una (FR_30).
 */
export function MyAppointmentsPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const appointments = useMyAppointments()
  // Aviso que deja la solicitud de cita al volver aquí.
  const notice = (location.state as { notice?: string } | null)?.notice

  if (appointments.isPending) return <Spinner />
  if (appointments.isError) return <Alert tone="error">{apiErrorMessage(appointments.error)}</Alert>

  const now = Date.now()
  const upcoming = appointments.data
    .filter((a) => new Date(a.scheduled_end).getTime() > now)
    .sort((a, b) => startOf(a) - startOf(b))
  const past = appointments.data
    .filter((a) => new Date(a.scheduled_end).getTime() <= now)
    .sort((a, b) => startOf(b) - startOf(a))
  const requestButton = (
    <Button icon="plus" onClick={() => navigate('/portal/citas/nueva')}>
      Solicitar cita
    </Button>
  )

  return (
    <>
      <PageHeader
        title="Mis citas"
        subtitle="Tus solicitudes y citas en la clínica. La recepción confirma las pendientes y les asigna veterinario y consultorio."
        actions={requestButton}
      />
      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}
      {appointments.data.length === 0 ? (
        <Card>
          <div className="empty-state">
            <Icon name="calendar" size={32} />
            <p>Aún no tienes citas solicitadas.</p>
            <p className="muted">Solicita una cita para tu mascota y aquí verás su estado.</p>
            {requestButton}
          </div>
        </Card>
      ) : (
        <>
          <Card title="Próximas citas">
            <DataTable
              caption="Próximas citas"
              columns={columns}
              rows={upcoming}
              rowKey={(a) => a.id}
              emptyMessage="No tienes citas próximas."
            />
          </Card>
          {past.length > 0 && (
            <Card title="Citas anteriores">
              <DataTable caption="Citas anteriores" columns={columns} rows={past} rowKey={(a) => a.id} />
            </Card>
          )}
        </>
      )}
    </>
  )
}
