import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import { APPOINTMENT_STATUS_LABELS, cancelAppointment, SERVICE_TYPE_LABELS, type Appointment } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime, formatDay } from '../clients/format'
import { AppointmentActionModal, type ActionMode } from './AppointmentActionModal'
import { APPOINTMENT_STATUS_TONE, hasStarted, isOpen } from './appointment'
import { formatSlotRange, todayISODate } from './format'
import { schedulingQueryKeys, useDayAppointments, usePendingAppointments } from './hooks'

type Dialog =
  | { kind: 'action'; mode: ActionMode; appointment: Appointment }
  | { kind: 'cancel'; appointment: Appointment }
  | null

/**
 * Agenda diaria de la recepción (FR_32–FR_36, US_RECEPTIONIST_02): solicitudes pendientes de
 * confirmar y citas del día, con asignación de veterinario y consultorio sin doble reserva
 * (BR_17). Las listas se refrescan solas para ver los cambios de otros recepcionistas (FR_35).
 */
export function AgendaPage() {
  const queryClient = useQueryClient()
  const [date, setDate] = useState(todayISODate)
  const pending = usePendingAppointments()
  const day = useDayAppointments(date)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const cancel = useMutation({
    mutationFn: (appointment: Appointment) => cancelAppointment(appointment.id),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setDialog(null)
      // Solo se ofrecen franjas futuras: la de una cita que ya pasó no vuelve a ofrecerse.
      setNotice(`La cita de ${saved.pet_name} quedó cancelada${hasStarted(saved) ? '.' : ' y su franja vuelve a ofrecerse.'}`)
    },
  })

  const open = (next: NonNullable<Dialog>) => {
    setNotice(null)
    cancel.reset()
    setDialog(next)
  }

  // Confirmar y asignar no mueven la cita, así que solo sirven antes de su hora (solo se
  // ofrecen franjas futuras); reprogramar y cancelar sirven mientras esté pendiente o confirmada.
  const rowActions = (appointment: Appointment) => {
    if (!isOpen(appointment)) return null
    const started = hasStarted(appointment)
    return (
      <div className="row-actions">
        {appointment.status === 'PENDING' && !started && (
          <Button size="sm" onClick={() => open({ kind: 'action', mode: 'confirm', appointment })}>
            Confirmar
          </Button>
        )}
        <Button size="sm" variant="secondary" onClick={() => open({ kind: 'action', mode: 'reschedule', appointment })}>
          Reprogramar
        </Button>
        {!started && (
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'action', mode: 'assign', appointment })}>
            Asignar
          </Button>
        )}
        <Button size="sm" variant="danger" onClick={() => open({ kind: 'cancel', appointment })}>
          Cancelar
        </Button>
      </div>
    )
  }

  const pendingColumns: Column<Appointment>[] = [
    {
      key: 'when',
      header: 'Franja solicitada',
      render: (a) => (
        <div className="cell-stack">
          <span>{formatDateTime(a.scheduled_start)}</span>
          {hasStarted(a) && <Badge tone="error">Fecha pasada</Badge>}
        </div>
      ),
    },
    { key: 'pet_name', header: 'Mascota' },
    { key: 'owner_name', header: 'Propietario' },
    { key: 'service', header: 'Servicio', render: (a) => SERVICE_TYPE_LABELS[a.service_type] },
    { key: 'initial_reason', header: 'Motivo', render: (a) => a.initial_reason || '—' },
    { key: 'actions', header: 'Acciones', align: 'right', render: rowActions },
  ]

  const dayColumns: Column<Appointment>[] = [
    { key: 'hour', header: 'Hora', render: (a) => formatSlotRange(a.scheduled_start, a.scheduled_end) },
    { key: 'pet_name', header: 'Mascota' },
    { key: 'owner_name', header: 'Propietario' },
    { key: 'service', header: 'Servicio', render: (a) => SERVICE_TYPE_LABELS[a.service_type] },
    { key: 'veterinarian_name', header: 'Veterinario', render: (a) => a.veterinarian_name ?? 'Sin asignar' },
    { key: 'room_name', header: 'Consultorio', render: (a) => a.room_name ?? 'Sin asignar' },
    {
      key: 'status',
      header: 'Estado',
      render: (a) => <Badge tone={APPOINTMENT_STATUS_TONE[a.status]}>{APPOINTMENT_STATUS_LABELS[a.status]}</Badge>,
    },
    { key: 'actions', header: 'Acciones', align: 'right', render: rowActions },
  ]

  return (
    <>
      <PageHeader
        title="Agenda de recepción"
        subtitle="Solicitudes por confirmar y citas del día con su veterinario y consultorio. Se actualiza sola con los cambios de los demás recepcionistas."
      />
      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}
      {cancel.isError && !dialog && <Alert tone="error">{apiErrorMessage(cancel.error)}</Alert>}

      <Card title={pending.data ? `Solicitudes pendientes (${pending.data.length})` : 'Solicitudes pendientes'}>
        {pending.isError ? (
          <Alert tone="error">{apiErrorMessage(pending.error)}</Alert>
        ) : (
          <DataTable
            caption="Solicitudes de cita pendientes de confirmar"
            columns={pendingColumns}
            rows={pending.data}
            rowKey={(a) => a.id}
            loading={pending.isPending}
            emptyMessage="No hay solicitudes pendientes."
          />
        )}
      </Card>

      <Card title="Agenda del día">
        <div className="filters">
          <TextField
            label="Día"
            type="date"
            value={date}
            onChange={(event) => {
              // El campo queda vacío mientras se escribe una fecha incompleta: se ignora.
              if (event.target.value) setDate(event.target.value)
            }}
          />
          <Button size="sm" variant="ghost" onClick={() => setDate(todayISODate())}>
            Hoy
          </Button>
        </div>
        {day.isError ? (
          <Alert tone="error">{apiErrorMessage(day.error)}</Alert>
        ) : (
          <DataTable
            caption={`Citas del ${formatDay(date)}`}
            columns={dayColumns}
            rows={day.data}
            rowKey={(a) => a.id}
            loading={day.isPending}
            emptyMessage="No hay citas ese día."
          />
        )}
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
              reschedule: `Cita de ${saved.pet_name} reprogramada para el ${formatDateTime(saved.scheduled_start)}`,
              assign: `Cita de ${saved.pet_name} actualizada: ${saved.veterinarian_name ?? 'veterinario sin asignar'} · ${saved.room_name ?? 'consultorio sin asignar'}.`,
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
              <Button variant="danger" loading={cancel.isPending} onClick={() => cancel.mutate(dialog.appointment)}>
                Cancelar cita
              </Button>
            </>
          }
        >
          {cancel.isError && <Alert tone="error">{apiErrorMessage(cancel.error)}</Alert>}
          <p>
            {dialog.appointment.pet_name} · {formatDateTime(dialog.appointment.scheduled_start)}
          </p>
          {!hasStarted(dialog.appointment) && <p>La franja quedará libre y volverá a ofrecerse a otras citas.</p>}
        </Modal>
      )}
    </>
  )
}
