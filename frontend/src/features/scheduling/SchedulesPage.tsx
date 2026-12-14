import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import {
  DAY_NAMES,
  deleteSchedule,
  deleteTimeOff,
  type VeterinarianSchedule,
  type VeterinarianTimeOff,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Card, Spinner } from '../../components/Feedback'
import { Select } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { TimeGrid, type GridEvent } from '../../components/TimeGrid'
import { minutesToTime } from '../../components/timeGridUtils'
import { formatDateTime } from '../clients/format'
import { addDays, mondayOf, scheduleRange, shortDate, shortName, timeOffOnDay, vetTone, visibleHours } from './calendar'
import { formatTime, veterinarianOptions } from './format'
import { schedulingQueryKeys, useSchedules, useTimeOff, useVeterinarians } from './hooks'
import { ScheduleFormModal, type ScheduleDraft } from './ScheduleFormModal'
import { TimeOffFormModal } from './TimeOffFormModal'

type Dialog =
  | { kind: 'schedule-form'; schedule?: VeterinarianSchedule; draft?: ScheduleDraft }
  | { kind: 'time-off-form'; timeOff?: VeterinarianTimeOff }
  | { kind: 'delete-schedule'; schedule: VeterinarianSchedule }
  | { kind: 'delete-time-off'; timeOff: VeterinarianTimeOff }
  | null

type DeleteTarget = Extract<NonNullable<Dialog>, { kind: 'delete-schedule' | 'delete-time-off' }>

/**
 * Horarios semanales y ausencias de los veterinarios (FR_37, US_ADMIN_03), en un calendario de
 * lunes a domingo: arrastrar sobre un día crea un bloque y hacer clic en uno lo edita. Las
 * ausencias de la semana que se mira aparecen rayadas. Solo dentro de los horarios, y fuera de
 * las ausencias, se ofrecen franjas (BR_18).
 */
export function SchedulesPage() {
  const queryClient = useQueryClient()
  const vets = useVeterinarians()
  const [vetFilter, setVetFilter] = useState('')
  const filters = vetFilter ? { veterinarian: vetFilter } : {}
  const schedules = useSchedules(filters)
  const timeOff = useTimeOff(filters)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [weekStart, setWeekStart] = useState(() => mondayOf(new Date()))

  // Cada veterinario con su color (según su lugar en la lista de personal) y su carril en el
  // día: así los bloques de varios veterinarios quedan lado a lado y siempre en el mismo sitio.
  const calendar = useMemo(() => {
    const allVets = vets.data ?? []
    const toneOf = new Map(allVets.map((vet, index) => [vet.id, vetTone(index)]))
    const names = new Map<string, string>()
    for (const item of [...(schedules.data ?? []), ...(timeOff.data ?? [])]) names.set(item.veterinarian, item.veterinarian_name)
    const shown = [...names.entries()].sort((a, b) => a[1].localeCompare(b[1], 'es'))
    const laneOf = new Map(shown.map(([id], index) => [id, index]))
    const lanes = Math.max(shown.length, 1)

    const events: GridEvent[] = (schedules.data ?? []).map((schedule) => ({
      key: `s-${schedule.id}`,
      column: String(schedule.day_of_week),
      ...scheduleRange(schedule),
      tone: toneOf.get(schedule.veterinarian) ?? 'vet-0',
      title: lanes > 1 ? shortName(schedule.veterinarian_name) : schedule.veterinarian_name,
      detail: `${formatTime(schedule.start_time)}–${formatTime(schedule.end_time)}`,
      lane: laneOf.get(schedule.veterinarian),
      lanes,
      onClick: () => open({ kind: 'schedule-form', schedule }),
    }))
    for (let day = 0; day < 7; day += 1) {
      const date = addDays(weekStart, day)
      for (const [id] of shown) {
        for (const { period, range } of timeOffOnDay(timeOff.data ?? [], id, date)) {
          events.push({
            key: `t-${period.id}-${day}`,
            column: String(day),
            ...range,
            tone: 'off',
            title: `Ausencia · ${period.veterinarian_name}`,
            detail: period.reason || `${minutesToTime(range.start)} – ${minutesToTime(range.end === 1440 ? 1439 : range.end)}`,
            lane: laneOf.get(id),
            lanes,
            onClick: () => open({ kind: 'time-off-form', timeOff: period }),
          })
        }
      }
    }
    // Las ausencias de día completo no amplían la grilla a 24 horas: solo los horarios cuentan.
    const hours = visibleHours((schedules.data ?? []).map(scheduleRange))
    const legend = shown.map(([id, name]) => ({ id, name, tone: toneOf.get(id) ?? 'vet-0' }))
    return { events, hours, legend }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vets.data, schedules.data, timeOff.data, weekStart])

  const columns = DAY_NAMES.map((name, index) => ({
    key: String(index),
    label: name,
    sublabel: shortDate(addDays(weekStart, index)),
  }))
  const weekEnd = addDays(weekStart, 6)

  const remove = useMutation({
    mutationFn: (target: DeleteTarget) =>
      target.kind === 'delete-schedule' ? deleteSchedule(target.schedule.id) : deleteTimeOff(target.timeOff.id),
    onSuccess: (_, target) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setDialog(null)
      setNotice(
        target.kind === 'delete-schedule'
          ? 'Bloque de horario eliminado. Sus franjas dejan de ofrecerse.'
          : 'Ausencia eliminada. Sus franjas vuelven a ofrecerse.',
      )
    },
  })

  const open = (next: NonNullable<Dialog>) => {
    setNotice(null)
    remove.reset()
    setDialog(next)
  }

  if (vets.isPending) return <Spinner />
  if (vets.isError) return <Alert tone="error">{apiErrorMessage(vets.error)}</Alert>

  const timeOffColumns: Column<VeterinarianTimeOff>[] = [
    { key: 'veterinarian_name', header: 'Veterinario' },
    { key: 'start_at', header: 'Desde', render: (period) => formatDateTime(period.start_at) },
    { key: 'end_at', header: 'Hasta', render: (period) => formatDateTime(period.end_at) },
    { key: 'reason', header: 'Motivo', render: (period) => period.reason || '—' },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (period) => (
        <div className="row-actions">
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'time-off-form', timeOff: period })}>
            Editar
          </Button>
          <Button size="sm" variant="danger" onClick={() => open({ kind: 'delete-time-off', timeOff: period })}>
            Eliminar
          </Button>
        </div>
      ),
    },
  ]

  const noVets = vets.data.length === 0

  return (
    <>
      <PageHeader
        title="Horarios"
        subtitle="Arrastra sobre un día para crear un bloque de horario y haz clic en un bloque para editarlo. Solo dentro de los horarios, y fuera de las ausencias, se ofrecen horas para citas."
        actions={
          <>
            <Button icon="plus" variant="secondary" onClick={() => open({ kind: 'schedule-form' })} disabled={noVets}>
              Nuevo horario
            </Button>
            <Button icon="plus" onClick={() => open({ kind: 'time-off-form' })} disabled={noVets}>
              Nueva ausencia
            </Button>
          </>
        }
      />

      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}
      {remove.isError && !dialog && <Alert tone="error">{apiErrorMessage(remove.error)}</Alert>}
      {noVets && (
        <div className="page-notice">
          <Alert tone="info">
            No hay veterinarios activos. Crea sus cuentas en Personal y roles para definirles horarios.
          </Alert>
        </div>
      )}

      <Card title="Horario semanal">
        <div className="tg-toolbar">
          <Select
            label="Veterinario"
            placeholder="Todos"
            options={veterinarianOptions(vets.data)}
            value={vetFilter}
            onChange={(event) => setVetFilter(event.target.value)}
          />
          <div className="row-actions">
            <Button size="sm" variant="secondary" onClick={() => setWeekStart((week) => addDays(week, -7))} aria-label="Semana anterior">
              ‹
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setWeekStart(mondayOf(new Date()))}>
              Esta semana
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setWeekStart((week) => addDays(week, 7))} aria-label="Semana siguiente">
              ›
            </Button>
          </div>
          <span className="tg-week-label">
            Semana del {shortDate(weekStart)} al {shortDate(weekEnd)}
          </span>
        </div>
        {schedules.isError ? (
          <Alert tone="error">{apiErrorMessage(schedules.error)}</Alert>
        ) : timeOff.isError ? (
          <Alert tone="error">{apiErrorMessage(timeOff.error)}</Alert>
        ) : schedules.isPending || timeOff.isPending ? (
          <Spinner />
        ) : (
          <>
            <TimeGrid
              caption="Horario semanal de los veterinarios"
              columns={columns}
              startHour={calendar.hours.startHour}
              endHour={calendar.hours.endHour}
              events={calendar.events}
              step={15}
              onSelectRange={
                noVets
                  ? undefined
                  : (column, start, end) =>
                      open({
                        kind: 'schedule-form',
                        draft: {
                          veterinarian: vetFilter,
                          day_of_week: Number(column),
                          start_time: minutesToTime(start),
                          end_time: minutesToTime(end),
                        },
                      })
              }
            />
            <div className="tg-legend">
              {calendar.legend.map((vet) => (
                <span key={vet.id} className="tg-legend-item">
                  <span className={`tg-swatch tg-tone-${vet.tone}`} />
                  {vet.name}
                </span>
              ))}
              <span className="tg-legend-item">
                <span className="tg-swatch tg-swatch-off" />
                Ausencia (de la semana que se mira)
              </span>
              {calendar.legend.length === 0 && <span>Aún no hay horarios: arrastra sobre un día para crear el primero.</span>}
            </div>
          </>
        )}
      </Card>

      <Card title={timeOff.data ? `Ausencias (${timeOff.data.length})` : 'Ausencias'}>
        {timeOff.isError ? (
          <Alert tone="error">{apiErrorMessage(timeOff.error)}</Alert>
        ) : (
          <DataTable
            caption="Ausencias de los veterinarios"
            columns={timeOffColumns}
            rows={timeOff.data}
            rowKey={(period) => period.id}
            loading={timeOff.isPending}
            emptyMessage="No hay ausencias registradas."
          />
        )}
      </Card>

      {dialog?.kind === 'schedule-form' && (
        <ScheduleFormModal
          vets={vets.data}
          schedule={dialog.schedule}
          draft={dialog.draft}
          onClose={() => setDialog(null)}
          onDelete={(schedule) => open({ kind: 'delete-schedule', schedule })}
          onSaved={(saved, created, failed) => {
            setDialog(null)
            const name = saved[0].veterinarian_name
            const skipped = failed.length
              ? ` No se creó el de ${failed.join(', ')}: se solapa con otro bloque de ${name}.`
              : ''
            setNotice(
              created
                ? `${saved.length === 1 ? 'Horario creado' : `${saved.length} bloques de horario creados`} para ${name}.${skipped}`
                : `Horario de ${name} actualizado.`,
            )
          }}
        />
      )}
      {dialog?.kind === 'time-off-form' && (
        <TimeOffFormModal
          vets={vets.data}
          timeOff={dialog.timeOff}
          onClose={() => setDialog(null)}
          onSaved={(saved, created) => {
            setDialog(null)
            setNotice(
              created
                ? `Ausencia registrada para ${saved.veterinarian_name}.`
                : `Ausencia de ${saved.veterinarian_name} actualizada.`,
            )
          }}
        />
      )}
      {(dialog?.kind === 'delete-schedule' || dialog?.kind === 'delete-time-off') && (
        <Modal
          title={dialog.kind === 'delete-schedule' ? '¿Eliminar este bloque de horario?' : '¿Eliminar esta ausencia?'}
          onClose={() => setDialog(null)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setDialog(null)}>
                Cancelar
              </Button>
              <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate(dialog)}>
                Eliminar
              </Button>
            </>
          }
        >
          {remove.isError && <Alert tone="error">{apiErrorMessage(remove.error)}</Alert>}
          <p>
            {dialog.kind === 'delete-schedule'
              ? `Se quitará el bloque del ${DAY_NAMES[dialog.schedule.day_of_week]} de ${dialog.schedule.veterinarian_name} (${formatTime(dialog.schedule.start_time)} – ${formatTime(dialog.schedule.end_time)}). Las horas que dependían de él dejarán de ofrecerse.`
              : `Se quitará la ausencia de ${dialog.timeOff.veterinarian_name} (${formatDateTime(dialog.timeOff.start_at)} – ${formatDateTime(dialog.timeOff.end_at)}). Sus horas volverán a ofrecerse.`}
          </p>
        </Modal>
      )}
    </>
  )
}
