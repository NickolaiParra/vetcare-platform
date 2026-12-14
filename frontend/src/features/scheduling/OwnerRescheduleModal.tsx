import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { rescheduleAppointment, SERVICE_TYPE_LABELS, type Appointment, type AvailableSlot } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { formatDateTime } from '../clients/format'
import { sameInstant, uniqueSlotTimes } from './appointment'
import { toISODate, todayISODate } from './format'
import { schedulingQueryKeys, useAvailableSlots } from './hooks'
import { SlotButtons } from './SlotButtons'

interface Props {
  appointment: Appointment
  onClose: () => void
  onSaved: (appointment: Appointment) => void
}

/**
 * El propietario mueve su cita a otra hora (FR_40, BR_19). Como al solicitarla, solo escoge la
 * hora: la cita vuelve a quedar pendiente y la recepción le asigna de nuevo veterinario y
 * consultorio al confirmarla.
 */
export function OwnerRescheduleModal({ appointment, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const ownDay = toISODate(appointment.scheduled_start)
  const [date, setDate] = useState(() => (ownDay < todayISODate() ? todayISODate() : ownDay))
  const [slot, setSlot] = useState<AvailableSlot | null>(null)

  const slots = useAvailableSlots(
    { date, service_type: appointment.service_type, exclude_appointment: appointment.id },
    true,
  )
  // La hora actual no cambiaría nada: no se ofrece.
  const times = useMemo(
    () => uniqueSlotTimes(slots.data?.slots).filter((s) => !sameInstant(s.start, appointment.scheduled_start)),
    [slots.data, appointment.scheduled_start],
  )

  const save = useMutation({
    mutationFn: (chosen: AvailableSlot) => rescheduleAppointment(appointment.id, { scheduled_start: chosen.start }),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved)
    },
    onError: () => {
      // Otra persona pudo tomar la hora: se recalculan y hay que escoger otra.
      setSlot(null)
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
    },
  })

  const error = save.isError
    ? (Object.values(apiFieldErrors(save.error))[0] ?? apiErrorMessage(save.error))
    : null

  return (
    <Modal
      title="Reprogramar cita"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Volver
          </Button>
          <Button loading={save.isPending} disabled={!slot} onClick={() => slot && save.mutate(slot)}>
            Reprogramar
          </Button>
        </>
      }
    >
      {error && <Alert tone="error">{error}</Alert>}
      <p className="muted">
        {appointment.pet_name} · {SERVICE_TYPE_LABELS[appointment.service_type]} · ahora: {formatDateTime(appointment.scheduled_start)}
      </p>
      <TextField
        label="Nuevo día"
        type="date"
        min={todayISODate()}
        value={date}
        onChange={(event) => {
          if (!event.target.value) return
          setDate(event.target.value)
          setSlot(null)
        }}
      />
      {slots.isPending ? (
        <Spinner label="Buscando horas disponibles…" />
      ) : slots.isError ? (
        <Alert tone="error">{apiErrorMessage(slots.error)}</Alert>
      ) : times.length === 0 ? (
        <p className="muted">No hay horas disponibles ese día. Prueba con otro.</p>
      ) : (
        <fieldset className="field slot-fieldset">
          <legend className="field-label">Nueva hora</legend>
          <div className="slot-groups">
            <SlotButtons
              slots={times}
              isSelected={(s) => slot !== null && sameInstant(s.start, slot.start)}
              onSelect={setSlot}
            />
          </div>
        </fieldset>
      )}
      <p className="field-hint">
        La cita vuelve a quedar pendiente: la recepción la confirma y te asigna veterinario y consultorio.
      </p>
    </Modal>
  )
}
