import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import {
  assignAppointment,
  confirmAppointment,
  rescheduleAppointment,
  SERVICE_TYPE_LABELS,
  type Appointment,
  type AvailableSlot,
} from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { formatDateTime } from '../clients/format'
import { groupSlotsByVet, sameInstant, uniqueSlotTimes } from './appointment'
import { toISODate, todayISODate } from './format'
import { schedulingQueryKeys, useAvailableSlots } from './hooks'
import { SlotButtons } from './SlotButtons'

export type ActionMode = 'confirm' | 'reschedule' | 'assign'

interface Props {
  mode: ActionMode
  appointment: Appointment
  onClose: () => void
  onSaved: (appointment: Appointment, mode: ActionMode) => void
}

type Errors = Partial<Record<'slot' | 'veterinarian' | 'room', string>>

const MODE_TITLE: Record<ActionMode, string> = {
  confirm: 'Confirmar solicitud',
  reschedule: 'Reprogramar cita',
  assign: 'Asignar veterinario / consultorio',
}

const SUBMIT_LABEL: Record<ActionMode, string> = {
  confirm: 'Confirmar cita',
  reschedule: 'Reprogramar',
  assign: 'Guardar asignación',
}

/** Errores por campo de la API; `scheduled_start` se muestra en el selector de franja. */
function fieldErrorsOf(error: unknown): Errors {
  const fields = apiFieldErrors(error)
  const found: Errors = {}
  if (fields.scheduled_start) found.slot = fields.scheduled_start
  if (fields.veterinarian) found.veterinarian = fields.veterinarian
  if (fields.room) found.room = fields.room
  return found
}

const roomOptions = (rooms: { id: number; room_number_name: string }[]) =>
  rooms.map((room) => ({ value: String(room.id), label: room.room_number_name }))

/** `current` como valor del selector si sigue entre las opciones libres; si no, vacío. */
const keepIfOffered = (options: { value: string }[], current: string | number | null) =>
  current !== null && options.some((option) => option.value === String(current)) ? String(current) : ''

/**
 * Acciones de recepción sobre una cita (FR_32–FR_36): confirmar asignando veterinario y
 * consultorio, reprogramar a otra franja (y, si hace falta, cambiar veterinario o consultorio en
 * la misma operación) o reasignar sin moverla. Las opciones salen de las franjas disponibles,
 * calculadas con `exclude_appointment` para que la cita no se bloquee a sí misma.
 */
export function AppointmentActionModal({ mode, appointment, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const ownDay = toISODate(appointment.scheduled_start)
  const hasVet = appointment.veterinarian !== null
  const hasRoom = appointment.room !== null
  // Se reprograma desde el día de la cita, o desde hoy si ya pasó: su día ya no tiene franjas.
  const [date, setDate] = useState(() => (ownDay < todayISODate() ? todayISODate() : ownDay))
  const [chosen, setChosen] = useState<AvailableSlot | null>(null)
  const [vetId, setVetId] = useState('')
  const [roomId, setRoomId] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const slots = useAvailableSlots(
    {
      date: mode === 'reschedule' ? date : ownDay,
      service_type: appointment.service_type,
      exclude_appointment: appointment.id,
    },
    true,
  )

  // Confirmar y asignar no mueven la cita: solo cuentan las franjas a su hora actual, una por
  // veterinario libre. Los consultorios libres a esa hora son los mismos para todos.
  const atStart = useMemo(
    () => (slots.data?.slots ?? []).filter((slot) => sameInstant(slot.start, appointment.scheduled_start)),
    [slots.data, appointment.scheduled_start],
  )
  const freeRooms = atStart[0]?.rooms ?? []
  const vetOptions = atStart
    .filter((slot) => mode !== 'assign' || slot.veterinarian !== appointment.veterinarian)
    .map((slot) => ({ value: slot.veterinarian, label: slot.veterinarian_name }))
  const assignRoomOptions = roomOptions(freeRooms.filter((room) => room.id !== appointment.room))
  // Al confirmar se proponen el veterinario y el consultorio que ya se le asignaron a la
  // solicitud (con «Asignar»), mientras sigan libres a su hora.
  const confirmRoomOptions = roomOptions(freeRooms)
  const vetToConfirm = vetId || keepIfOffered(vetOptions, appointment.veterinarian)
  const roomToConfirm = roomId || keepIfOffered(confirmRoomOptions, appointment.room)

  // Reprogramar: con veterinario asignado, las franjas por veterinario (la del suyo primero y
  // sin la franja actual, que no cambiaría nada). Sin veterinario solo importa la hora: lo
  // asigna la recepción al confirmar.
  const vetGroups = useMemo(() => {
    if (!hasVet) return []
    const isCurrent = (slot: AvailableSlot) =>
      slot.veterinarian === appointment.veterinarian && sameInstant(slot.start, appointment.scheduled_start)
    const own = (veterinarian: string) => Number(veterinarian === appointment.veterinarian)
    return groupSlotsByVet(slots.data?.slots.filter((slot) => !isCurrent(slot))).sort(
      (a, b) => own(b.veterinarian) - own(a.veterinarian),
    )
  }, [hasVet, slots.data, appointment.veterinarian, appointment.scheduled_start])
  const times = useMemo(() => (hasVet ? [] : uniqueSlotTimes(slots.data?.slots)), [hasVet, slots.data])
  const roomsOfChosen = chosen?.rooms ?? []
  const currentRoomFree = roomsOfChosen.some((room) => room.id === appointment.room)

  const run = useMutation({
    mutationFn: (send: () => Promise<Appointment>) => send(),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved, mode)
    },
    onError: (error) => {
      const found = fieldErrorsOf(error)
      setErrors(found)
      // Otra recepción pudo tomar la franja o mover la cita: se recalculan franjas y agenda.
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      if (Object.keys(found).length === 0) setChosen(null)
    },
  })

  const isChosenTime = (slot: AvailableSlot) => chosen !== null && sameInstant(chosen.start, slot.start)

  const chooseSlot = (slot: AvailableSlot) => {
    setChosen(slot)
    // Se conserva el consultorio si sigue libre en la nueva franja; si no, hay que elegir otro.
    setRoomId(slot.rooms?.some((room) => room.id === appointment.room) ? String(appointment.room) : '')
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (mode === 'confirm') {
      if (!vetToConfirm) found.veterinarian = 'Elige el veterinario.'
      if (!roomToConfirm) found.room = 'Elige el consultorio.'
    } else if (mode === 'reschedule') {
      if (!chosen) found.slot = 'Elige la nueva franja.'
      else if (hasRoom && !roomId) found.room = `${appointment.room_name} está ocupado a esa hora: elige otro consultorio.`
    } else if (!vetId && !roomId) {
      found.veterinarian = 'Elige al menos un cambio: veterinario o consultorio.'
    }
    setErrors(found)
    if (Object.keys(found).length > 0) return

    if (mode === 'confirm') {
      run.mutate(() => confirmAppointment(appointment.id, { veterinarian: vetToConfirm, room: Number(roomToConfirm) }))
    } else if (mode === 'reschedule') {
      if (!chosen) return
      const input: { scheduled_start: string; veterinarian?: string; room?: number } = {
        scheduled_start: chosen.start,
      }
      // Una solicitud sin veterinario se mueve solo de hora: el veterinario se asigna al confirmar.
      if (hasVet && chosen.veterinarian !== appointment.veterinarian) input.veterinarian = chosen.veterinarian
      if (roomId && Number(roomId) !== appointment.room) input.room = Number(roomId)
      run.mutate(() => rescheduleAppointment(appointment.id, input))
    } else {
      const input: { veterinarian?: string; room?: number } = {}
      if (vetId) input.veterinarian = vetId
      if (roomId) input.room = Number(roomId)
      run.mutate(() => assignAppointment(appointment.id, input))
    }
  }

  const generalError =
    run.isError && Object.keys(fieldErrorsOf(run.error)).length === 0
      ? (apiFieldErrors(run.error).non_field_errors ?? apiErrorMessage(run.error))
      : null
  // Sin veterinarios libres a la hora actual no hay nada que confirmar ni reasignar.
  const nothingAtStart = mode !== 'reschedule' && slots.isSuccess && atStart.length === 0

  return (
    <Modal
      title={MODE_TITLE[mode]}
      onClose={onClose}
      footer={
        <>
          {/* «Volver» y no «Cancelar»: aquí cancelar se leería como cancelar la cita. */}
          <Button variant="ghost" onClick={onClose}>
            Volver
          </Button>
          <Button type="submit" form="appointment-action-form" loading={run.isPending} disabled={nothingAtStart}>
            {SUBMIT_LABEL[mode]}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="appointment-action-form" onSubmit={onSubmit}>
        <p className="muted">
          {appointment.pet_name} · {appointment.owner_name} · {SERVICE_TYPE_LABELS[appointment.service_type]} ·{' '}
          {formatDateTime(appointment.scheduled_start)}
          {appointment.veterinarian_name && ` · ${appointment.veterinarian_name}`}
          {appointment.room_name && ` · ${appointment.room_name}`}
        </p>

        {mode === 'reschedule' && (
          <TextField
            label="Nuevo día"
            type="date"
            min={todayISODate()}
            value={date}
            onChange={(event) => {
              // El campo queda vacío mientras se escribe una fecha incompleta: se ignora.
              if (!event.target.value) return
              setDate(event.target.value)
              setChosen(null)
              setRoomId('')
            }}
          />
        )}

        {slots.isPending ? (
          <Spinner label="Calculando franjas…" />
        ) : slots.isError ? (
          <Alert tone="error">{apiErrorMessage(slots.error)}</Alert>
        ) : mode === 'reschedule' ? (
          <fieldset className="field slot-fieldset">
            <legend className="field-label">Nueva franja</legend>
            {vetGroups.length === 0 && times.length === 0 ? (
              <p className="muted">No hay franjas disponibles ese día. Prueba con otro día.</p>
            ) : hasVet ? (
              <div className="slot-groups">
                {vetGroups.map((group) => (
                  <div key={group.veterinarian} className="slot-group" role="group" aria-label={group.name}>
                    <span className="slot-vet">
                      {group.name}
                      {group.veterinarian === appointment.veterinarian && ' (actual)'}
                    </span>
                    <SlotButtons
                      slots={group.slots}
                      isSelected={(slot) => isChosenTime(slot) && chosen?.veterinarian === slot.veterinarian}
                      onSelect={chooseSlot}
                    />
                  </div>
                ))}
              </div>
            ) : (
              <div className="slot-groups">
                <SlotButtons slots={times} isSelected={isChosenTime} onSelect={chooseSlot} />
              </div>
            )}
            {errors.slot && <p className="field-error">{errors.slot}</p>}
          </fieldset>
        ) : nothingAtStart ? (
          <Alert tone="warning">
            A esa hora ya no hay veterinarios disponibles o la franja ya pasó. Reprograma la cita a otra franja.
          </Alert>
        ) : mode === 'confirm' ? (
          <div className="form-row">
            <Select
              label="Veterinario"
              placeholder="Elige el veterinario"
              options={vetOptions}
              value={vetToConfirm}
              onChange={(event) => setVetId(event.target.value)}
              error={errors.veterinarian}
              autoFocus
            />
            <Select
              label="Consultorio"
              placeholder="Elige el consultorio"
              options={confirmRoomOptions}
              value={roomToConfirm}
              onChange={(event) => setRoomId(event.target.value)}
              error={errors.room}
            />
          </div>
        ) : (
          <div className="form-row">
            <Select
              label="Veterinario"
              placeholder={appointment.veterinarian_name ? `Sin cambios (${appointment.veterinarian_name})` : 'Sin asignar'}
              options={vetOptions}
              value={vetId}
              onChange={(event) => setVetId(event.target.value)}
              error={errors.veterinarian}
              hint={vetOptions.length === 0 ? 'Ningún otro veterinario está libre a esa hora.' : undefined}
              autoFocus
            />
            <Select
              label="Consultorio"
              placeholder={appointment.room_name ? `Sin cambios (${appointment.room_name})` : 'Sin asignar'}
              options={assignRoomOptions}
              value={roomId}
              onChange={(event) => setRoomId(event.target.value)}
              error={errors.room}
              hint={assignRoomOptions.length === 0 ? 'Ningún otro consultorio está libre a esa hora.' : undefined}
            />
          </div>
        )}

        {mode === 'reschedule' && chosen && hasRoom && (
          <Select
            label="Consultorio en la nueva franja"
            placeholder={currentRoomFree ? undefined : 'Elige otro consultorio'}
            options={roomOptions(roomsOfChosen)}
            value={roomId}
            onChange={(event) => setRoomId(event.target.value)}
            error={errors.room}
            hint={currentRoomFree ? undefined : `${appointment.room_name} está ocupado a esa hora.`}
          />
        )}
      </Form>
    </Modal>
  )
}
