import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import {
  assignAppointment,
  confirmAppointment,
  rescheduleAppointment,
  type Appointment,
  type AvailableSlot,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { formatSlotHour, toISODate } from './format'
import { schedulingQueryKeys, useAvailableSlots } from './hooks'

export type ActionMode = 'confirm' | 'reschedule' | 'assign'

interface Props {
  mode: ActionMode
  appointment: Appointment
  onClose: () => void
  onSaved: (appointment: Appointment, mode: ActionMode) => void
}

const MODE_TITLE: Record<ActionMode, string> = {
  confirm: 'Confirmar solicitud',
  reschedule: 'Reprogramar cita',
  assign: 'Asignar veterinario / consultorio',
}

/** Franjas agrupadas por veterinario, como en la solicitud del propietario. */
function groupByVet(slots: AvailableSlot[] | undefined) {
  const grouped = new Map<string, { name: string; slots: AvailableSlot[] }>()
  for (const slot of slots ?? []) {
    const entry = grouped.get(slot.veterinarian) ?? { name: slot.veterinarian_name, slots: [] }
    entry.slots.push(slot)
    grouped.set(slot.veterinarian, entry)
  }
  return [...grouped.values()]
}

/**
 * Acciones de recepción sobre una cita (FR_32–FR_36): confirmar asignando veterinario y
 * consultorio, reprogramar a otra franja o reasignar sin moverla. Todas calculan las franjas
 * con `exclude_appointment` para que la cita no se bloquee a sí misma.
 */
export function AppointmentActionModal({ mode, appointment, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const ownDay = toISODate(appointment.scheduled_start)
  const [date, setDate] = useState(ownDay)
  const [chosen, setChosen] = useState<AvailableSlot | null>(null)
  const [vetId, setVetId] = useState('')
  const [roomId, setRoomId] = useState('')
  const [errors, setErrors] = useState<{ slot?: string; veterinarian?: string; room?: string }>({})

  const slots = useAvailableSlots(
    {
      date: mode === 'reschedule' ? date : ownDay,
      service_type: appointment.service_type,
      exclude_appointment: appointment.id,
    },
    true,
  )
  const byVet = useMemo(() => groupByVet(slots.data?.slots), [slots.data])
  // En confirm y assign la franja no cambia: solo valen las franjas a la hora actual de la cita.
  const atStart = useMemo(
    () => (slots.data?.slots ?? []).filter((slot) => slot.start === appointment.scheduled_start),
    [slots.data, appointment.scheduled_start],
  )
  const vetsAtStart = useMemo(() => {
    const map = new Map<string, string>()
    for (const slot of atStart) map.set(slot.veterinarian, slot.veterinarian_name)
    return [...map.entries()].map(([value, label]) => ({ value, label }))
  }, [atStart])
  const roomsAtStart = atStart[0]?.rooms ?? []
  const roomsOfChosen = chosen?.rooms ?? []

  const run = useMutation({
    mutationFn: (): Promise<Appointment> => {
      if (mode === 'confirm') {
        return confirmAppointment(appointment.id, { veterinarian: vetId, room: Number(roomId) })
      }
      if (mode === 'reschedule') {
        const input: { scheduled_start: string; veterinarian?: string; room?: number } = {
          scheduled_start: chosen!.start,
        }
        if (chosen!.veterinarian !== appointment.veterinarian) input.veterinarian = chosen!.veterinarian
        if (roomId && Number(roomId) !== appointment.room) input.room = Number(roomId)
        return rescheduleAppointment(appointment.id, input)
      }
      const input: { veterinarian?: string; room?: number } = {}
      if (vetId) input.veterinarian = vetId
      if (roomId) input.room = Number(roomId)
      return assignAppointment(appointment.id, input)
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved, mode)
    },
    onError: (error) => setErrors(apiFieldErrors(error) as typeof errors),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: typeof errors = {}
    if (mode === 'confirm') {
      if (!vetId) found.veterinarian = 'Elige el veterinario.'
      if (!roomId) found.room = 'Elige el consultorio.'
    } else if (mode === 'reschedule') {
      if (!chosen) found.slot = 'Elige la nueva franja.'
    } else if (!vetId && !roomId) {
      found.veterinarian = 'Elige al menos un cambio: veterinario o consultorio.'
    }
    setErrors(found)
    if (Object.keys(found).length === 0) run.mutate()
  }

  const generalError =
    run.isError && Object.keys(apiFieldErrors(run.error)).length === 0 ? apiErrorMessage(run.error) : null

  return (
    <Modal
      title={MODE_TITLE[mode]}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="appointment-action-form" loading={run.isPending}>
            {mode === 'confirm' ? 'Confirmar cita' : mode === 'reschedule' ? 'Reprogramar' : 'Asignar'}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="appointment-action-form" onSubmit={onSubmit}>
        <p className="muted">
          {appointment.pet_name} · {appointment.owner_name} · franja actual{' '}
          {new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium', timeStyle: 'short' }).format(
            new Date(appointment.scheduled_start),
          )}
        </p>

        {mode === 'reschedule' && (
          <TextField
            label="Nuevo día"
            type="date"
            min={toISODate(new Date().toISOString())}
            value={date}
            onChange={(event) => {
              setDate(event.target.value)
              setChosen(null)
            }}
          />
        )}

        {slots.isPending ? (
          <Spinner label="Calculando franjas…" />
        ) : slots.isError ? (
          <Alert tone="error">{apiErrorMessage(slots.error)}</Alert>
        ) : mode === 'reschedule' ? (
          <fieldset className="field">
            <legend className="field-label">Nueva franja</legend>
            {byVet.length === 0 ? (
              <p className="muted">No hay franjas disponibles ese día. Prueba con otro día.</p>
            ) : (
              <div className="slot-groups">
                {byVet.map((group) => (
                  <div key={group.name} className="slot-group">
                    <span className="slot-vet">{group.name}</span>
                    <div className="slot-grid">
                      {group.slots.map((slot) => (
                        <button
                          key={slot.start}
                          type="button"
                          className={`slot-btn ${chosen?.start === slot.start && chosen?.veterinarian === slot.veterinarian ? 'slot-btn-selected' : ''}`}
                          onClick={() => {
                            setChosen(slot)
                            setRoomId(
                              slot.rooms?.some((room) => room.id === appointment.room)
                                ? String(appointment.room)
                                : '',
                            )
                          }}
                        >
                          {formatSlotHour(slot.start)}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
            {errors.slot && <p className="field-error">{errors.slot}</p>}
          </fieldset>
        ) : atStart.length === 0 ? (
          <Alert tone="warning">
            Esa franja ya no está disponible para ningún veterinario. Reprograma la cita a otra franja.
          </Alert>
        ) : null}

        {mode === 'confirm' && atStart.length > 0 && (
          <div className="form-row">
            <Select
              label="Veterinario"
              placeholder="Elige el veterinario"
              options={vetsAtStart}
              value={vetId}
              onChange={(event) => setVetId(event.target.value)}
              error={errors.veterinarian}
              autoFocus
            />
            <Select
              label="Consultorio"
              placeholder="Elige el consultorio"
              options={roomsAtStart.map((room) => ({
                value: String(room.id),
                label: room.room_number_name,
              }))}
              value={roomId}
              onChange={(event) => setRoomId(event.target.value)}
              error={errors.room}
            />
          </div>
        )}

        {mode === 'reschedule' && chosen && (
          <Select
            label="Consultorio en la nueva franja"
            placeholder={
              appointment.room_name && roomsOfChosen.some((room) => room.id === appointment.room)
                ? `Se conserva ${appointment.room_name}`
                : 'Elige el consultorio'
            }
            options={roomsOfChosen.map((room) => ({
              value: String(room.id),
              label: room.room_number_name,
            }))}
            value={roomId}
            onChange={(event) => setRoomId(event.target.value)}
          />
        )}

        {mode === 'assign' && atStart.length > 0 && (
          <div className="form-row">
            <Select
              label="Veterinario"
              placeholder={
                appointment.veterinarian_name
                  ? `Sin cambios (${appointment.veterinarian_name})`
                  : 'Sin asignar'
              }
              options={vetsAtStart}
              value={vetId}
              onChange={(event) => setVetId(event.target.value)}
              error={errors.veterinarian}
              autoFocus
            />
            <Select
              label="Consultorio"
              placeholder={appointment.room_name ? `Sin cambios (${appointment.room_name})` : 'Sin asignar'}
              options={roomsAtStart.map((room) => ({
                value: String(room.id),
                label: room.room_number_name,
              }))}
              value={roomId}
              onChange={(event) => setRoomId(event.target.value)}
            />
          </div>
        )}
      </Form>
    </Modal>
  )
}
