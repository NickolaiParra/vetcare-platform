import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import {
  APPOINTMENT_STATUS_LABELS,
  SERVICE_TYPE_LABELS,
  type Appointment,
  type AppointmentStatus,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { Icon } from '../../components/Icon'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { useMyAppointments } from './hooks'

const STATUS_TONE: Record<AppointmentStatus, 'info' | 'success' | 'warning' | 'error' | 'neutral'> = {
  PENDING: 'warning',
  CONFIRMED: 'success',
  CANCELLED: 'neutral',
  COMPLETED: 'info',
  NO_SHOW: 'error',
}

const columns: Column<Appointment>[] = [
  { key: 'when', header: 'Fecha y hora', render: (a) => formatDateTime(a.scheduled_start) },
  { key: 'pet_name', header: 'Mascota' },
  { key: 'service', header: 'Servicio', render: (a) => SERVICE_TYPE_LABELS[a.service_type] },
  { key: 'veterinarian_name', header: 'Veterinario', render: (a) => a.veterinarian_name ?? 'Por asignar' },
  { key: 'room_name', header: 'Consultorio', render: (a) => a.room_name ?? '—' },
  {
    key: 'status',
    header: 'Estado',
    render: (a) => <Badge tone={STATUS_TONE[a.status]}>{APPOINTMENT_STATUS_LABELS[a.status]}</Badge>,
  },
]

/**
 * Mis citas (portal del propietario): solicitudes pendientes y citas confirmadas, con la más
 * próxima primero. Si no hay citas, invita a solicitar una en /portal/citas/nueva (FR_30).
 */
export function MyAppointmentsPage() {
  const navigate = useNavigate()
  const appointments = useMyAppointments()

  if (appointments.isPending) return <Spinner />
  if (appointments.isError) return <Alert tone="error">{apiErrorMessage(appointments.error)}</Alert>

  const rows = [...appointments.data].sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start))

  return (
    <>
      <PageHeader
        title="Mis citas"
        subtitle="Tus solicitudes y citas en la clínica. La recepción confirma las pendientes asignando veterinario y consultorio."
        actions={
          <Button icon="plus" onClick={() => navigate('/portal/citas/nueva')}>
            Solicitar cita
          </Button>
        }
      />
      <Card title="Mis citas">
        {rows.length === 0 ? (
          <div className="empty-state">
            <Icon name="calendar" size={32} />
            <p>Aún no tienes citas solicitadas.</p>
            <p className="muted">Solicita una cita para tu mascota y aquí verás su estado.</p>
            <Button icon="plus" onClick={() => navigate('/portal/citas/nueva')}>
              Solicitar cita
            </Button>
          </div>
        ) : (
          <DataTable
            caption="Mis citas"
            columns={columns}
            rows={rows}
            rowKey={(a) => a.id}
            emptyMessage="No tienes citas."
          />
        )}
      </Card>
    </>
  )
}
