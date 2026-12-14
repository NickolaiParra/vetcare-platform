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
import { formatDateTime } from '../clients/format'
import { formatTime, veterinarianOptions } from './format'
import { schedulingQueryKeys, useSchedules, useTimeOff, useVeterinarians } from './hooks'
import { ScheduleFormModal } from './ScheduleFormModal'
import { TimeOffFormModal } from './TimeOffFormModal'

type Dialog =
  | { kind: 'schedule-form'; schedule?: VeterinarianSchedule }
  | { kind: 'time-off-form'; timeOff?: VeterinarianTimeOff }
  | { kind: 'delete-schedule'; schedule: VeterinarianSchedule }
  | { kind: 'delete-time-off'; timeOff: VeterinarianTimeOff }
  | null

type DeleteTarget = Extract<NonNullable<Dialog>, { kind: 'delete-schedule' | 'delete-time-off' }>

/**
 * Horarios semanales y ausencias de los veterinarios (FR_37, US_ADMIN_03).
 * Solo dentro de estos horarios, y fuera de las ausencias, se ofrecen franjas (BR_18).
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

  // La API los ordena por id de veterinario; aquí, por nombre, día y hora.
  const sortedSchedules = useMemo(
    () =>
      [...(schedules.data ?? [])].sort(
        (a, b) =>
          a.veterinarian_name.localeCompare(b.veterinarian_name, 'es') ||
          a.day_of_week - b.day_of_week ||
          a.start_time.localeCompare(b.start_time),
      ),
    [schedules.data],
  )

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

  const scheduleColumns: Column<VeterinarianSchedule>[] = [
    { key: 'veterinarian_name', header: 'Veterinario' },
    { key: 'day_of_week', header: 'Día', render: (schedule) => DAY_NAMES[schedule.day_of_week] },
    {
      key: 'hours',
      header: 'Horario',
      render: (schedule) => `${formatTime(schedule.start_time)} – ${formatTime(schedule.end_time)}`,
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (schedule) => (
        <div className="row-actions">
          <Button size="sm" variant="secondary" onClick={() => open({ kind: 'schedule-form', schedule })}>
            Editar
          </Button>
          <Button size="sm" variant="danger" onClick={() => open({ kind: 'delete-schedule', schedule })}>
            Eliminar
          </Button>
        </div>
      ),
    },
  ]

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
        subtitle="Horarios semanales y ausencias de los veterinarios. Solo dentro de sus horarios, y fuera de sus ausencias, se ofrecen horas para citas."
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

      <Card>
        <div className="filters">
          <Select
            label="Veterinario"
            placeholder="Todos"
            options={veterinarianOptions(vets.data)}
            value={vetFilter}
            onChange={(event) => setVetFilter(event.target.value)}
          />
        </div>
      </Card>

      <Card title={schedules.data ? `Horarios semanales (${schedules.data.length})` : 'Horarios semanales'}>
        {schedules.isError ? (
          <Alert tone="error">{apiErrorMessage(schedules.error)}</Alert>
        ) : (
          <DataTable
            caption="Bloques de horario semanal por veterinario"
            columns={scheduleColumns}
            rows={sortedSchedules}
            rowKey={(schedule) => schedule.id}
            loading={schedules.isPending}
            emptyMessage="No hay bloques de horario. Crea el primero con «Nuevo horario»."
          />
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
          onClose={() => setDialog(null)}
          onSaved={(saved, created) => {
            setDialog(null)
            setNotice(
              created
                ? `Horario creado para ${saved.veterinarian_name}.`
                : `Horario de ${saved.veterinarian_name} actualizado.`,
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
