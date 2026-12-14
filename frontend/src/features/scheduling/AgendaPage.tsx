import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import {
  APPOINTMENT_STATUS_LABELS,
  cancelAppointment,
  SERVICE_TYPE_LABELS,
  type Appointment,
  type AppointmentStatus,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { AppointmentActionModal, type ActionMode } from './AppointmentActionModal'
import { formatSlotRange, toISODate, todayISODate } from './format'
import { useAppointments, schedulingQueryKeys } from './hooks'

const STATUS_TONE: Record<AppointmentStatus, 'info' | 'success' | 'warning' | 'error' | 'neutral'> = {
  PENDING: 'warning',
  CONFIRMED: 'success',
  CANCELLED: 'neutral',
  COMPLETED: 'info',
  NO_SHOW: 'error',
}

type Dialog =
  | { kind: 'action'; mode: ActionMode; appointment: Appointment }
  | { kind: 'cancel'; appointment: Appointment }
  | null

/**
 * Agenda diaria de la recepción (FR_32–FR_36, US_RECEPTIONIST_02): solicitudes pendientes de
 * confirmar y citas del día, con asignación de veterinario y consultorio sin doble reserva
 * (BR_17). Se refresca sola cada 30 s para ver los cambios de otros recepcionistas (FR_35).
 */
export function AgendaPage() {
  const queryClient = useQueryClient()
  const appointments = useAppointments()
  const [date, setDate] = useState(todayISODate())
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const pending = useMemo(
    () =>
      (appointments.data ?? [])
        .filter((appointment) => appointment.status === 'PENDING')
        .sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start)),
    [appointments.data],
  )
  const dayAppointments = useMemo(
    () =>
      (appointments.data ?? [])
        .filter((appointment) => toISODate(appointment.scheduled_start) === date)
        .sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start)),
    [appointments.data, date],
  )

  const cancel = useMutation({
    mutationFn: (appointment: Appointment) => cancelAppointment(appointment.id),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setDialog(null)
      setNotice(`La cita de ${saved.pet_name} quedó cancelada y su franja vuelve a ofrecerse.`)
    },
  })

  const actionColumns = (appointment: Appointment) => (
    <div className="row-actions">
      {appointment.status === 'PENDING' && (
        <Button size="sm" onClick={() => setDialog({ kind: 'action', mode: 'confirm', appointment })}>
          Confirmar
        </Button>
      )}
      {(appointment.status === 'PENDING' || appointment.status === 'CONFIRMED') && (
        <>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setDialog({ kind: 'action', mode: 'reschedule', appointment })}
          >
            Reprogramar
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setDialog({ kind: 'action', mode: 'assign', appointment })}
          >
            Asignar
          </Button>
          <Button size="sm" variant="danger" onClick={() => setDialog({ kind: 'cancel', appointment })}>
            Cancelar
          </Button>
        </>
      )}
    </div>
  )

  const pendingColumns: Column<Appointment>[] = [
    { key: 'when', header: 'Franja solicitada', render: (a) => formatDateTime(a.scheduled_start) },
    { key: 'pet_name', header: 'Mascota' },
    { key: 'owner_name', header: 'Propietario' },
    { key: 'service', header: 'Servicio', render: (a) => SERVICE_TYPE_LABELS[a.service_type] },
    { key: 'initial_reason', header: 'Motivo', render: (a) => a.initial_reason || '—' },
    { key: 'actions', header: 'Acciones', align: 'right', render: actionColumns },
  ]

  const dayColumns: Column<Appointment>[] = [
    { key: 'hour', header: 'Hora', render: (a) => formatSlotRange(a.scheduled_start, a.scheduled_end) },
    { key: 'pet_name', header: 'Mascota' },
    { key: 'service', header: 'Servicio', render: (a) => SERVICE_TYPE_LABELS[a.service_type] },
    { key: 'veterinarian_name', header: 'Veterinario', render: (a) => a.veterinarian_name ?? 'Sin asignar' },
    { key: 'room_name', header: 'Consultorio', render: (a) => a.room_name ?? '—' },
    {
      key: 'status',
      header: 'Estado',
      render: (a) => <Badge tone={STATUS_TONE[a.status]}>{APPOINTMENT_STATUS_LABELS[a.status]}</Badge>,
    },
    { key: 'actions', header: 'Acciones', align: 'right', render: actionColumns },
  ]

  if (appointments.isPending) return <Spinner />
  if (appointments.isError) return <Alert tone="error">{apiErrorMessage(appointments.error)}</Alert>

  return (
    <>
      <PageHeader
        title="Agenda de recepción"
        subtitle="Solicitudes pendientes de confirmar y citas del día. Al confirmar, reprogramar o cancelar, las franjas disponibles se actualizan solas (FR_35, BR_20)."
      />
      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}
      {cancel.isError && (
        <div className="page-notice">
          <Alert tone="error">{apiErrorMessage(cancel.error)}</Alert>
        </div>
      )}

      <Card title="Solicitudes pendientes">
        <DataTable
          caption="Solicitudes de cita pendientes de confirmar (BR_16)"
          columns={pendingColumns}
          rows={pending}
          rowKey={(a) => a.id}
          emptyMessage="No hay solicitudes pendientes."
        />
      </Card>

      <Card title="Agenda del día">
        <div className="filters">
          <TextField
            label="Día"
            type="date"
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
          <Button size="sm" variant="ghost" onClick={() => setDate(todayISODate())}>
            Hoy
          </Button>
        </div>
        <DataTable
          caption={`Citas del ${date}`}
          columns={dayColumns}
          rows={dayAppointments}
          rowKey={(a) => a.id}
          emptyMessage="No hay citas ese día."
        />
      </Card>

      {dialog?.kind === 'action' && (
        <AppointmentActionModal
          mode={dialog.mode}
          appointment={dialog.appointment}
          onClose={() => setDialog(null)}
          onSaved={(saved, mode) => {
            setDialog(null)
            const messages: Record<ActionMode, string> = {
              confirm: `Cita de ${saved.pet_name} confirmada con ${saved.veterinarian_name} en ${saved.room_name}.`,
              reschedule: `Cita de ${saved.pet_name} reprogramada al ${formatDateTime(saved.scheduled_start)}.`,
              assign: `Cita de ${saved.pet_name} actualizada: ${saved.veterinarian_name ?? 'veterinario sin asignar'}${saved.room_name ? ` · ${saved.room_name}` : ''}.`,
            }
            setNotice(messages[mode])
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
              <Button
                variant="danger"
                loading={cancel.isPending}
                onClick={() => cancel.mutate(dialog.appointment)}
              >
                Cancelar cita
              </Button>
            </>
          }
        >
          <p>
            {dialog.appointment.pet_name} · {formatDateTime(dialog.appointment.scheduled_start)}. La franja
            quedará libre y volverá a ofrecerse en el listado de franjas disponibles (BR_20).
          </p>
        </Modal>
      )}
    </>
  )
}
