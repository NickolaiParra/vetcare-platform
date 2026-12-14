import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import {
  APPOINTMENT_STATUS_LABELS,
  markNoShow,
  SERVICE_TYPE_LABELS,
  type Appointment,
  type AppointmentStatus,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { addDays, localDate } from './calendar'
import { formatSlotRange, toISODate, todayISODate } from './format'
import { schedulingQueryKeys, useMyAgenda } from './hooks'

const STATUS_BADGE: Partial<Record<AppointmentStatus, 'info' | 'success' | 'neutral'>> = {
  CONFIRMED: 'info',
  COMPLETED: 'success',
  NO_SHOW: 'neutral',
}

const formatDay = (date: string) =>
  localDate(date).toLocaleDateString('es-CO', { weekday: 'long', day: 'numeric', month: 'long' })

/**
 * Mi agenda (veterinario): las citas que la recepción le confirmó, día por día. Desde aquí abre la
 * consulta de la cita (al guardarla, la cita queda atendida) o marca que la mascota no llegó.
 */
export function MyAgendaPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [date, setDate] = useState(todayISODate)
  const agenda = useMyAgenda(date)
  const [notice, setNotice] = useState<string>()

  const noShow = useMutation({
    mutationFn: (appointment: Appointment) => markNoShow(appointment.id),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setNotice(`La cita de ${saved.pet_name} quedó como inasistencia.`)
    },
  })

  const shiftDay = (days: number) => setDate((current) => toISODate(addDays(localDate(current), days)))
  const isToday = date === todayISODate()
  const appointments = agenda.data ?? []
  const pending = appointments.filter((item) => item.status === 'CONFIRMED').length

  return (
    <>
      <PageHeader title="Mi agenda" subtitle="Tus citas confirmadas. Atiende al paciente o marca si no llegó." />
      {notice && <Alert tone="success">{notice}</Alert>}
      {noShow.isError && <Alert tone="error">{apiErrorMessage(noShow.error)}</Alert>}
      <Card title={`${isToday ? 'Hoy, ' : ''}${formatDay(date)}`}>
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
              if (event.target.value) setDate(event.target.value)
            }}
          />
        </div>

        {agenda.isPending ? (
          <Spinner />
        ) : agenda.isError ? (
          <Alert tone="error">{apiErrorMessage(agenda.error)}</Alert>
        ) : appointments.length === 0 ? (
          <p className="muted">No tienes citas confirmadas este día.</p>
        ) : (
          <>
            <p className="muted">
              {appointments.length} {appointments.length === 1 ? 'cita' : 'citas'}
              {pending > 0 && ` · ${pending} por atender`}
            </p>
            <ul className="vet-agenda">
              {appointments.map((item) => {
                const started = new Date(item.scheduled_start) <= new Date()
                const sameDayOrPast = toISODate(item.scheduled_start) <= todayISODate()
                return (
                  <li key={item.id} className={`vet-agenda-item ${item.status === 'CONFIRMED' ? '' : 'vet-agenda-closed'}`}>
                    <span className="vet-agenda-time">{formatSlotRange(item.scheduled_start, item.scheduled_end)}</span>
                    <div className="cell-stack">
                      <strong>
                        {item.pet_name} <span className="muted">· {item.owner_name}</span>
                      </strong>
                      <span className="muted">
                        {SERVICE_TYPE_LABELS[item.service_type]}
                        {item.room_name && ` · ${item.room_name}`}
                      </span>
                      {item.initial_reason && <span>Motivo: {item.initial_reason}</span>}
                    </div>
                    <div className="vet-agenda-actions">
                      <Badge tone={STATUS_BADGE[item.status] ?? 'neutral'}>{APPOINTMENT_STATUS_LABELS[item.status]}</Badge>
                      {item.status === 'CONFIRMED' && (
                        <div className="row-actions">
                          <Button
                            size="sm"
                            disabled={!sameDayOrPast}
                            title={sameDayOrPast ? undefined : 'Se atiende el día de la cita.'}
                            onClick={() => navigate(`/historias/mascota/${item.pet}/nueva?cita=${item.id}`)}
                          >
                            Atender
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={!started || noShow.isPending}
                            title={started ? undefined : 'Disponible cuando pase la hora de la cita.'}
                            onClick={() => {
                              setNotice(undefined)
                              noShow.mutate(item)
                            }}
                          >
                            No asistió
                          </Button>
                        </div>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </Card>
    </>
  )
}
