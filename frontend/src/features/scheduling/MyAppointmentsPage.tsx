import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { APPOINTMENT_STATUS_LABELS, cancelAppointment, SERVICE_TYPE_LABELS, type Appointment } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { Icon } from '../../components/Icon'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { APPOINTMENT_STATUS_TONE, hasStarted, isOpen } from './appointment'
import { schedulingQueryKeys, useMyAppointments } from './hooks'
import { OwnerRescheduleModal } from './OwnerRescheduleModal'

type Dialog = { kind: 'reschedule' | 'cancel'; appointment: Appointment } | null

const baseColumns: Column<Appointment>[] = [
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
 * una (FR_30). Las pendientes o confirmadas que aún no empiezan se pueden reprogramar o
 * cancelar (FR_40, FR_41); la recepción recibe un aviso.
 */
export function MyAppointmentsPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const appointments = useMyAppointments()
  const [dialog, setDialog] = useState<Dialog>(null)
  const [actionNotice, setActionNotice] = useState<string | null>(null)
  // Aviso que deja la solicitud de cita al volver aquí; el de una acción aquí lo reemplaza.
  const notice = actionNotice ?? (location.state as { notice?: string } | null)?.notice

  const cancel = useMutation({
    mutationFn: (appointment: Appointment) => cancelAppointment(appointment.id),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setDialog(null)
      setActionNotice(`La cita de ${saved.pet_name} del ${formatDateTime(saved.scheduled_start)} quedó cancelada.`)
    },
  })

  const open = (next: NonNullable<Dialog>) => {
    cancel.reset()
    setActionNotice(null)
    setDialog(next)
  }

  const columns: Column<Appointment>[] = [
    ...baseColumns,
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (a) =>
        isOpen(a) && !hasStarted(a) ? (
          <div className="row-actions">
            <Button size="sm" variant="secondary" onClick={() => open({ kind: 'reschedule', appointment: a })}>
              Reprogramar
            </Button>
            <Button size="sm" variant="danger" onClick={() => open({ kind: 'cancel', appointment: a })}>
              Cancelar
            </Button>
          </div>
        ) : null,
    },
  ]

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
              <DataTable caption="Citas anteriores" columns={baseColumns} rows={past} rowKey={(a) => a.id} />
            </Card>
          )}
        </>
      )}

      {dialog?.kind === 'reschedule' && (
        <OwnerRescheduleModal
          appointment={dialog.appointment}
          onClose={() => setDialog(null)}
          onSaved={(saved) => {
            setDialog(null)
            setActionNotice(
              `Cita de ${saved.pet_name} movida al ${formatDateTime(saved.scheduled_start)}; queda pendiente hasta que la recepción la confirme.`,
            )
          }}
        />
      )}

      {dialog?.kind === 'cancel' && (
        <Modal
          title="¿Cancelar esta cita?"
          onClose={() => setDialog(null)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setDialog(null)}>
                Volver
              </Button>
              <Button variant="danger" loading={cancel.isPending} onClick={() => cancel.mutate(dialog.appointment)}>
                Cancelar cita
              </Button>
            </>
          }
        >
          {cancel.isError && <Alert tone="error">{apiErrorMessage(cancel.error)}</Alert>}
          <p>
            {dialog.appointment.pet_name} · {SERVICE_TYPE_LABELS[dialog.appointment.service_type]} ·{' '}
            {formatDateTime(dialog.appointment.scheduled_start)}
          </p>
          <p className="muted">La hora quedará libre para otras personas y la clínica recibirá un aviso.</p>
        </Modal>
      )}
    </>
  )
}
