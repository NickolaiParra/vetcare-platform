import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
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
import { Alert } from '../../components/Feedback'
import { Select } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { formatDateTime } from '../clients/format'
import { sameInstant } from './appointment'
import { schedulingQueryKeys } from './hooks'

interface Props {
  appointment: Appointment
  slot: AvailableSlot
  onClose: () => void
  onSaved: (appointment: Appointment) => void
}

/**
 * Ubica una cita en la franja elegida en el diagrama del día (FR_32, FR_33, FR_36): solo falta
 * escoger el consultorio entre los libres. Una solicitud pendiente queda confirmada (si cambia de
 * hora, primero se mueve y luego se confirma); una cita confirmada se reprograma o, si la hora no
 * cambia, se reasigna al otro veterinario.
 */
export function PlaceSlotModal({ appointment, slot, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const rooms = slot.rooms ?? []
  const keepsRoom = rooms.some((room) => room.id === appointment.room)
  const [roomId, setRoomId] = useState(() =>
    keepsRoom ? String(appointment.room) : rooms[0] ? String(rooms[0].id) : '',
  )
  const sameTime = sameInstant(slot.start, appointment.scheduled_start)
  const pending = appointment.status === 'PENDING'

  const place = useMutation({
    mutationFn: async () => {
      const room = Number(roomId)
      const veterinarian = slot.veterinarian
      if (pending) {
        if (!sameTime) {
          await rescheduleAppointment(appointment.id, { scheduled_start: slot.start, veterinarian, room })
        }
        return confirmAppointment(appointment.id, { veterinarian, room })
      }
      const changes: { veterinarian?: string; room?: number } = {}
      if (veterinarian !== appointment.veterinarian) changes.veterinarian = veterinarian
      if (room !== appointment.room) changes.room = room
      if (sameTime) return assignAppointment(appointment.id, changes)
      return rescheduleAppointment(appointment.id, { scheduled_start: slot.start, ...changes })
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved)
    },
    // Otra recepción pudo tomar la franja: se recalculan franjas y agenda.
    onError: () => queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all }),
  })

  const error = place.isError
    ? (Object.values(apiFieldErrors(place.error))[0] ?? apiErrorMessage(place.error))
    : null

  return (
    <Modal
      title={pending ? 'Confirmar en esta franja' : 'Mover a esta franja'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Volver
          </Button>
          <Button loading={place.isPending} disabled={!roomId} onClick={() => place.mutate()}>
            {pending ? 'Confirmar cita' : sameTime ? 'Reasignar' : 'Reprogramar'}
          </Button>
        </>
      }
    >
      {error && <Alert tone="error">{error}</Alert>}
      <p className="muted">
        {appointment.pet_name} · {appointment.owner_name} · {SERVICE_TYPE_LABELS[appointment.service_type]}
      </p>
      <dl className="info-grid">
        <div>
          <dt>Franja</dt>
          <dd>{formatDateTime(slot.start)}</dd>
        </div>
        <div>
          <dt>Veterinario</dt>
          <dd>{slot.veterinarian_name}</dd>
        </div>
        {!sameTime && (
          <div>
            <dt>Antes</dt>
            <dd>{formatDateTime(appointment.scheduled_start)}</dd>
          </div>
        )}
      </dl>
      {rooms.length === 0 ? (
        <Alert tone="warning">No queda ningún consultorio libre en esta franja. Elige otra.</Alert>
      ) : (
        <Select
          label="Consultorio"
          options={rooms.map((room) => ({ value: String(room.id), label: room.room_number_name }))}
          value={roomId}
          onChange={(event) => setRoomId(event.target.value)}
          hint={
            appointment.room_name && !keepsRoom ? `${appointment.room_name} está ocupado a esa hora.` : undefined
          }
        />
      )}
    </Modal>
  )
}
