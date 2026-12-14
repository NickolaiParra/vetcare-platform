import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import {
  APPOINTMENT_STATUS_LABELS,
  cancelAppointment,
  SERVICE_TYPE_LABELS,
  type Appointment,
  type AvailableSlot,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { TimeGrid, type GridBand, type GridColumn, type GridEvent } from '../../components/TimeGrid'
import { assignLanes, instantToMinutes } from '../../components/timeGridUtils'
import { formatDateTime, formatDay } from '../clients/format'
import { AppointmentActionModal, type ActionMode } from './AppointmentActionModal'
import { APPOINTMENT_STATUS_TONE, hasStarted, isOpen, sameInstant } from './appointment'
import { addDays, localDate, scheduleRange, STATUS_TONE, subtractRanges, timeOffOnDay, visibleHours, weekdayOf } from './calendar'
import { formatSlotHour, formatSlotRange, toISODate, todayISODate } from './format'
import { schedulingQueryKeys, useAvailableSlots, useDayAppointments, usePendingAppointments, useSchedules, useTimeOff } from './hooks'
import { PlaceSlotModal } from './PlaceSlotModal'

type Dialog =
  | { kind: 'action'; mode: ActionMode; appointment: Appointment }
  | { kind: 'cancel'; appointment: Appointment }
  | { kind: 'detail'; appointment: Appointment }
  | { kind: 'place'; appointment: Appointment; slot: AvailableSlot }
  | null

/** Columna de las citas que aún no tienen veterinario (solicitudes por confirmar). */
const UNASSIGNED = 'sin-asignar'

const SHORT_SERVICE: Record<Appointment['service_type'], string> = {
  GENERAL_CONSULTATION: 'Consulta',
  VACCINATION: 'Vacunación',
  FOLLOW_UP: 'Control',
}

/**
 * Agenda diaria de la recepción (FR_32–FR_36, US_RECEPTIONIST_02): solicitudes pendientes de
 * confirmar y un diagrama del día con una columna por veterinario, su horario disponible, sus
 * ausencias y sus citas. «Ubicar» marca en verde las franjas libres para una cita y basta un clic
 * para confirmarla o moverla allí, sin doble reserva (BR_17). Todo se refresca solo para ver los
 * cambios de otros recepcionistas (FR_35).
 */
export function AgendaPage() {
  const queryClient = useQueryClient()
  const [date, setDate] = useState(todayISODate)
  const pending = usePendingAppointments()
  const day = useDayAppointments(date)
  const schedules = useSchedules()
  const timeOff = useTimeOff()
  const [placing, setPlacing] = useState<Appointment | null>(null)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const gridRef = useRef<HTMLDivElement>(null)

  const isPastDay = date < todayISODate()
  const isToday = date === todayISODate()
  const slots = useAvailableSlots(
    { date, service_type: placing?.service_type ?? 'GENERAL_CONSULTATION', exclude_appointment: placing?.id },
    placing !== null && !isPastDay,
  )

  const cancel = useMutation({
    mutationFn: (appointment: Appointment) => cancelAppointment(appointment.id),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setDialog(null)
      if (placing?.id === saved.id) setPlacing(null)
      // Solo se ofrecen franjas futuras: la de una cita que ya pasó no vuelve a ofrecerse.
      setNotice(`La cita de ${saved.pet_name} quedó cancelada${hasStarted(saved) ? '.' : ' y su franja vuelve a ofrecerse.'}`)
    },
  })

  const open = (next: NonNullable<Dialog>) => {
    setNotice(null)
    cancel.reset()
    setDialog(next)
  }

  /** Muestra en el diagrama las franjas libres para la cita, desde su día (o desde hoy si ya pasó). */
  const startPlacing = (appointment: Appointment) => {
    setNotice(null)
    setDialog(null)
    setPlacing(appointment)
    const ownDay = toISODate(appointment.scheduled_start)
    setDate(ownDay < todayISODate() ? todayISODate() : ownDay)
    gridRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  // Confirmar y asignar no mueven la cita, así que solo sirven antes de su hora (solo se
  // ofrecen franjas futuras); reprogramar, ubicar y cancelar sirven mientras esté pendiente o confirmada.
  const rowActions = (appointment: Appointment) => {
    if (!isOpen(appointment)) return null
    const started = hasStarted(appointment)
    return (
      <div className="row-actions">
        <Button size="sm" onClick={() => startPlacing(appointment)}>
          Ubicar
        </Button>
        {appointment.status === 'PENDING' && !started && (
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'action', mode: 'confirm', appointment })}>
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

  // Diagrama del día: una columna por veterinario que trabaja ese día o tiene citas en él.
  const diagram = useMemo(() => {
    const dayDate = localDate(date)
    const weekday = weekdayOf(dayDate)
    const appointments = (day.data ?? []).filter((a) => a.status !== 'CANCELLED')
    const blocks = (schedules.data ?? []).filter((schedule) => schedule.day_of_week === weekday)

    const names = new Map<string, string>()
    for (const block of blocks) names.set(block.veterinarian, block.veterinarian_name)
    for (const a of appointments) if (a.veterinarian && a.veterinarian_name) names.set(a.veterinarian, a.veterinarian_name)
    for (const slot of slots.data?.slots ?? []) names.set(slot.veterinarian, slot.veterinarian_name)

    const columns: GridColumn[] = [...names.entries()]
      .sort((a, b) => a[1].localeCompare(b[1], 'es'))
      .map(([id, name]) => {
        const hours = blocks
          .filter((block) => block.veterinarian === id)
          .sort((a, b) => a.start_time.localeCompare(b.start_time))
          .map((block) => `${block.start_time.slice(0, 5)}–${block.end_time.slice(0, 5)}`)
        return { key: id, label: name, sublabel: hours.length ? hours.join(' · ') : 'Sin horario este día' }
      })
    const unassigned = appointments.filter((a) => !a.veterinarian)
    if (unassigned.length > 0) {
      columns.push({ key: UNASSIGNED, label: 'Sin asignar', sublabel: 'Solicitudes sin veterinario' })
    }

    const bands: GridBand[] = []
    for (const column of columns) {
      if (column.key === UNASSIGNED) continue
      const absences = timeOffOnDay(timeOff.data ?? [], column.key, dayDate)
      for (const block of blocks.filter((item) => item.veterinarian === column.key)) {
        subtractRanges(scheduleRange(block), absences.map((entry) => entry.range)).forEach((range, index) =>
          bands.push({ key: `a-${block.id}-${index}`, column: column.key, ...range, kind: 'available' }),
        )
      }
      for (const { period, range } of absences) {
        bands.push({
          key: `o-${period.id}`,
          column: column.key,
          ...range,
          kind: 'off',
          label: `Ausencia${period.reason ? `: ${period.reason}` : ''}`,
        })
      }
    }

    if (placing && !isPastDay) {
      // Las franjas empiezan cada pocos minutos y duran más que eso: cada botón ocupa solo hasta
      // el inicio de la siguiente franja del mismo veterinario, para que no se encimen.
      const offered = [...(slots.data?.slots ?? [])].sort(
        (a, b) => a.veterinarian.localeCompare(b.veterinarian) || a.start.localeCompare(b.start),
      )
      offered.forEach((slot, index) => {
        // La franja que la cita ya ocupa no cambiaría nada (salvo confirmar una solicitud).
        const current =
          placing.status === 'CONFIRMED' &&
          slot.veterinarian === placing.veterinarian &&
          sameInstant(slot.start, placing.scheduled_start)
        if (current) return
        const start = instantToMinutes(slot.start)
        const next = offered[index + 1]
        const nextStart = next?.veterinarian === slot.veterinarian ? instantToMinutes(next.start) : Infinity
        bands.push({
          key: `s-${slot.veterinarian}-${slot.start}`,
          column: slot.veterinarian,
          start,
          end: Math.min(instantToMinutes(slot.end) || 1440, nextStart),
          kind: 'slot',
          label: formatSlotHour(slot.start),
          onClick: () => open({ kind: 'place', appointment: placing, slot }),
        })
      })
    }

    const byColumn = new Map<string, { appointment: Appointment; start: number; end: number }[]>()
    for (const appointment of appointments) {
      const column = appointment.veterinarian ?? UNASSIGNED
      const list = byColumn.get(column) ?? []
      list.push({
        appointment,
        start: instantToMinutes(appointment.scheduled_start),
        end: instantToMinutes(appointment.scheduled_end) || 1440,
      })
      byColumn.set(column, list)
    }
    const events: GridEvent[] = [...byColumn.entries()].flatMap(([column, items]) =>
      assignLanes(items).map(({ appointment, start, end, lane, lanes }) => ({
        key: appointment.id,
        column,
        start,
        end,
        lane,
        lanes,
        tone: STATUS_TONE[appointment.status],
        title: `${appointment.pet_name} · ${SHORT_SERVICE[appointment.service_type]}`,
        detail: `${APPOINTMENT_STATUS_LABELS[appointment.status]} · ${appointment.room_name ?? 'sin consultorio'}`,
        selected: placing?.id === appointment.id,
        onClick: () => open({ kind: 'detail', appointment }),
      })),
    )

    const hours = visibleHours([...blocks.map(scheduleRange), ...events])
    return { columns, bands, events, hours, cancelled: (day.data ?? []).length - appointments.length }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, day.data, schedules.data, timeOff.data, slots.data, placing, isPastDay])

  const freeSlots = diagram.bands.filter((band) => band.kind === 'slot').length
  const shiftDay = (days: number) => setDate((current) => toISODate(addDays(localDate(current), days)))

  return (
    <>
      <PageHeader
        title="Agenda de recepción"
        subtitle="Solicitudes por confirmar y el diagrama del día por veterinario. Usa «Ubicar» para ver en verde las franjas libres de una cita y elegir una con un clic."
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

      <div ref={gridRef}>
        <Card title={`Agenda del ${formatDay(date)}`}>
          <div className="tg-toolbar">
            <div className="row-actions">
              <Button size="sm" variant="secondary" onClick={() => shiftDay(-1)} aria-label="Día anterior">
                ‹
              </Button>
              <Button
                size="sm"
                variant={isToday ? 'primary' : 'ghost'}
                aria-pressed={isToday}
                onClick={() => setDate(todayISODate())}
              >
                Hoy
              </Button>
              <Button size="sm" variant="secondary" onClick={() => shiftDay(1)} aria-label="Día siguiente">
                ›
              </Button>
            </div>
            <TextField
              label="Día"
              type="date"
              value={date}
              onChange={(event) => {
                // El campo queda vacío mientras se escribe una fecha incompleta: se ignora.
                if (event.target.value) setDate(event.target.value)
              }}
            />
          </div>

          {placing && (
            <div className="placing-banner" role="status">
              <span>
                Ubicando la cita de <strong>{placing.pet_name}</strong> ({placing.owner_name}) ·{' '}
                {SERVICE_TYPE_LABELS[placing.service_type]} · ahora: {formatDateTime(placing.scheduled_start)}
                <br />
                {isPastDay
                  ? 'Ese día ya pasó: elige hoy o un día siguiente.'
                  : slots.isPending
                    ? 'Calculando franjas…'
                    : slots.isError
                      ? apiErrorMessage(slots.error)
                      : freeSlots > 0
                        ? 'Haz clic en una franja verde para dejarla allí.'
                        : 'No hay franjas libres este día: prueba con otro.'}
              </span>
              <Button size="sm" variant="ghost" onClick={() => setPlacing(null)}>
                Dejar de ubicar
              </Button>
            </div>
          )}

          {day.isError ? (
            <Alert tone="error">{apiErrorMessage(day.error)}</Alert>
          ) : schedules.isError ? (
            <Alert tone="error">{apiErrorMessage(schedules.error)}</Alert>
          ) : (
            <>
              <TimeGrid
                caption={`Agenda del ${formatDay(date)} por veterinario`}
                columns={diagram.columns}
                startHour={diagram.hours.startHour}
                endHour={diagram.hours.endHour}
                bands={diagram.bands}
                events={diagram.events}
                emptyMessage={day.isPending || schedules.isPending ? 'Cargando…' : 'Ningún veterinario trabaja este día.'}
                hourHeight={80}
              />
              <div className="tg-legend">
                <span className="tg-legend-item">
                  <span className="tg-swatch tg-swatch-available" /> Horario disponible
                </span>
                <span className="tg-legend-item">
                  <span className="tg-swatch tg-swatch-off" /> Ausencia
                </span>
                <span className="tg-legend-item">
                  <span className="tg-swatch tg-tone-pending" /> Pendiente
                </span>
                <span className="tg-legend-item">
                  <span className="tg-swatch tg-tone-confirmed" /> Confirmada
                </span>
                <span className="tg-legend-item">
                  <span className="tg-swatch tg-tone-completed" /> Completada
                </span>
                <span className="tg-legend-item">
                  <span className="tg-swatch tg-tone-no-show" /> No asistió
                </span>
                {placing && (
                  <span className="tg-legend-item">
                    <span className="tg-swatch tg-swatch-slot" /> Franja libre para la cita
                  </span>
                )}
                {diagram.cancelled > 0 && <span>{diagram.cancelled} cancelada(s) no se muestran.</span>}
              </div>
            </>
          )}
        </Card>
      </div>

      {dialog?.kind === 'detail' && (
        <Modal
          title={`Cita de ${dialog.appointment.pet_name}`}
          onClose={() => setDialog(null)}
          footer={rowActions(dialog.appointment)}
        >
          <dl className="info-grid">
            <div>
              <dt>Franja</dt>
              <dd>{formatSlotRange(dialog.appointment.scheduled_start, dialog.appointment.scheduled_end)}</dd>
            </div>
            <div>
              <dt>Estado</dt>
              <dd>
                <Badge tone={APPOINTMENT_STATUS_TONE[dialog.appointment.status]}>
                  {APPOINTMENT_STATUS_LABELS[dialog.appointment.status]}
                </Badge>
              </dd>
            </div>
            <div>
              <dt>Propietario</dt>
              <dd>{dialog.appointment.owner_name}</dd>
            </div>
            <div>
              <dt>Servicio</dt>
              <dd>{SERVICE_TYPE_LABELS[dialog.appointment.service_type]}</dd>
            </div>
            <div>
              <dt>Veterinario</dt>
              <dd>{dialog.appointment.veterinarian_name ?? 'Sin asignar'}</dd>
            </div>
            <div>
              <dt>Consultorio</dt>
              <dd>{dialog.appointment.room_name ?? 'Sin asignar'}</dd>
            </div>
            {dialog.appointment.initial_reason && (
              <div>
                <dt>Motivo</dt>
                <dd>{dialog.appointment.initial_reason}</dd>
              </div>
            )}
          </dl>
        </Modal>
      )}

      {dialog?.kind === 'place' && (
        <PlaceSlotModal
          appointment={dialog.appointment}
          slot={dialog.slot}
          onClose={() => setDialog(null)}
          onSaved={(saved) => {
            setDialog(null)
            setPlacing(null)
            setNotice(
              `Cita de ${saved.pet_name} ${saved.status === 'CONFIRMED' ? 'confirmada' : 'ubicada'} el ${formatDateTime(saved.scheduled_start)} con ${saved.veterinarian_name} en ${saved.room_name}.`,
            )
          }}
        />
      )}

      {dialog?.kind === 'action' && (
        <AppointmentActionModal
          mode={dialog.mode}
          appointment={dialog.appointment}
          onClose={() => setDialog(null)}
          onSaved={(saved, mode) => {
            setDialog(null)
            setPlacing(null)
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
