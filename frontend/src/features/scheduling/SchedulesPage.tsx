import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import { DAY_NAMES, deleteSchedule, deleteTimeOff, type VeterinarianSchedule, type VeterinarianTimeOff } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Card, Spinner } from '../../components/Feedback'
import { Select } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { formatTime } from './format'
import { useSchedules, useTimeOff, useVeterinarians, schedulingQueryKeys } from './hooks'
import { ScheduleFormModal } from './ScheduleFormModal'
import { TimeOffFormModal } from './TimeOffFormModal'

type Dialog =
  | { kind: 'schedule-form'; schedule?: VeterinarianSchedule }
  | { kind: 'time-off-form'; timeOff?: VeterinarianTimeOff }
  | { kind: 'delete-schedule'; schedule: VeterinarianSchedule }
  | { kind: 'delete-time-off'; timeOff: VeterinarianTimeOff }
  | null

/**
 * Horarios semanales y ausencias de los veterinarios (FR_37, US_ADMIN_03).
 * Solo dentro de estos horarios, y fuera de las ausencias, se ofrecen franjas (BR_18).
 */
export function SchedulesPage() {
  const queryClient = useQueryClient()
  const vets = useVeterinarians()
  const [vetFilter, setVetFilter] = useState('')
  const schedules = useSchedules(vetFilter ? { veterinarian: vetFilter } : {})
  const timeOff = useTimeOff(vetFilter ? { veterinarian: vetFilter } : {})
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const remove = useMutation({
    mutationFn: (target: NonNullable<Dialog>) =>
      target.kind === 'delete-schedule'
        ? deleteSchedule(target.schedule.id)
        : deleteTimeOff(target.timeOff.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      setDialog(null)
      setNotice('Registro eliminado. Las franjas se recalculan sin él.')
    },
  })

  if (vets.isPending || schedules.isPending || timeOff.isPending) return <Spinner />
  if (vets.isError) return <Alert tone="error">{apiErrorMessage(vets.error)}</Alert>

  const vetOptions = vets.data.map((vet) => ({
    value: vet.id,
    label: `${vet.first_name} ${vet.last_name}`,
  }))

  const scheduleColumns: Column<VeterinarianSchedule>[] = [
    { key: 'veterinarian_name', header: 'Veterinario' },
    {
      key: 'day_of_week',
      header: 'Día',
      render: (schedule) => DAY_NAMES[schedule.day_of_week],
    },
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
          <Button size="sm" variant="secondary" onClick={() => setDialog({ kind: 'schedule-form', schedule })}>
            Editar
          </Button>
          <Button size="sm" variant="danger" onClick={() => setDialog({ kind: 'delete-schedule', schedule })}>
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
          <Button size="sm" variant="secondary" onClick={() => setDialog({ kind: 'time-off-form', timeOff: period })}>
            Editar
          </Button>
          <Button size="sm" variant="danger" onClick={() => setDialog({ kind: 'delete-time-off', timeOff: period })}>
            Eliminar
          </Button>
        </div>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title="Horarios"
        subtitle="Horarios semanales y ausencias de los veterinarios. Solo dentro de ellos se ofrecen franjas para citas (FR_37, BR_18)."
        actions={
          <>
            <Button
              icon="plus"
              variant="secondary"
              onClick={() => setDialog({ kind: 'schedule-form' })}
              disabled={vets.data.length === 0}
            >
              Nuevo horario
            </Button>
            <Button
              icon="plus"
              onClick={() => setDialog({ kind: 'time-off-form' })}
              disabled={vets.data.length === 0}
            >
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
      {remove.isError && (
        <div className="page-notice">
          <Alert tone="error">{apiErrorMessage(remove.error)}</Alert>
        </div>
      )}

      <Card>
        <div className="filters">
          <Select
            label="Veterinario"
            placeholder="Todos"
            options={vetOptions}
            value={vetFilter}
            onChange={(event) => setVetFilter(event.target.value)}
          />
        </div>
        {schedules.isError || timeOff.isError ? (
          <Alert tone="error">{apiErrorMessage(schedules.error ?? timeOff.error)}</Alert>
        ) : (
          <p className="muted">
            {schedules.data.length} bloque(s) de horario y {timeOff.data.length} ausencia(s) registrado(s).
          </p>
        )}
      </Card>

      <Card title="Horarios semanales">
        <DataTable
          caption="Bloques de horario semanal por veterinario"
          columns={scheduleColumns}
          rows={schedules.data}
          rowKey={(schedule) => schedule.id}
          loading={schedules.isPending}
          emptyMessage="No hay bloques de horario. Crea el primero con «Nuevo horario»."
        />
      </Card>

      <Card title="Ausencias">
        <DataTable
          caption="Ausencias de los veterinarios"
          columns={timeOffColumns}
          rows={timeOff.data}
          rowKey={(period) => period.id}
          loading={timeOff.isPending}
          emptyMessage="No hay ausencias registradas."
        />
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
          <p>
            {dialog.kind === 'delete-schedule'
              ? `Se quitará el bloque del ${DAY_NAMES[dialog.schedule.day_of_week]} de ${dialog.schedule.veterinarian_name} (${formatTime(dialog.schedule.start_time)} – ${formatTime(dialog.schedule.end_time)}). Las franjas que dependían de él dejarán de ofrecerse.`
              : `Se quitará la ausencia de ${dialog.timeOff.veterinarian_name} (${formatDateTime(dialog.timeOff.start_at)} – ${formatDateTime(dialog.timeOff.end_at)}). Sus franjas volverán a ofrecerse.`}
          </p>
        </Modal>
      )}
    </>
  )
}
