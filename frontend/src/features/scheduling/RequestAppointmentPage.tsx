import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { createAppointment, SERVICE_TYPE_LABELS, type AvailableSlot, type ServiceType } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Card, Spinner } from '../../components/Feedback'
import { Form, Select, TextArea, TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { useMyOwnerProfile } from '../clients/hooks'
import { sameInstant, uniqueSlotTimes } from './appointment'
import { todayISODate } from './format'
import { schedulingQueryKeys, useAvailableSlots } from './hooks'
import { SlotButtons } from './SlotButtons'

type Errors = Partial<Record<'pet' | 'service_type' | 'slot' | 'initial_reason', string>>

const SERVICE_OPTIONS = (Object.keys(SERVICE_TYPE_LABELS) as ServiceType[]).map((value) => ({
  value,
  label: SERVICE_TYPE_LABELS[value],
}))

/** Errores por campo de la API; `scheduled_start` se muestra en el selector de franja. */
function fieldErrorsOf(error: unknown): Errors {
  const fields = apiFieldErrors(error)
  const found: Errors = {}
  if (fields.pet) found.pet = fields.pet
  if (fields.service_type) found.service_type = fields.service_type
  if (fields.scheduled_start) found.slot = fields.scheduled_start
  if (fields.initial_reason) found.initial_reason = fields.initial_reason
  return found
}

/**
 * Solicitud de cita en línea del propietario (FR_30, US_OWNER_01): elige su mascota, el tipo de
 * servicio y una hora con algún veterinario libre; la cita queda PENDING hasta que la recepción
 * la confirma y le asigna veterinario y consultorio (BR_16), así que aquí no se escoge
 * veterinario.
 */
export function RequestAppointmentPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const profile = useMyOwnerProfile()
  const [petId, setPetId] = useState('')
  const [serviceType, setServiceType] = useState<ServiceType | ''>('')
  const [date, setDate] = useState(todayISODate)
  const [slot, setSlot] = useState<AvailableSlot | null>(null)
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const activePets = useMemo(
    () => (profile.data?.pets ?? []).filter((pet) => pet.status === 'ACTIVE'),
    [profile.data],
  )
  // Con una sola mascota activa no hay nada que escoger: se propone esa.
  const chosenPet = petId || (activePets.length === 1 ? activePets[0].id : '')

  const slots = useAvailableSlots(
    { date, service_type: serviceType || 'GENERAL_CONSULTATION' },
    Boolean(serviceType),
  )
  const times = useMemo(() => uniqueSlotTimes(slots.data?.slots), [slots.data])

  const request = useMutation({
    mutationFn: (chosen: AvailableSlot) =>
      createAppointment({
        pet: chosenPet,
        service_type: serviceType as ServiceType,
        scheduled_start: chosen.start,
        initial_reason: reason.trim(),
      }),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      // La nueva solicitud queda PENDING y aparece en Mis citas. `replace` para que «atrás» no
      // vuelva al formulario ya enviado.
      const when = formatDateTime(saved.scheduled_start)
      const notice = `Solicitud enviada para ${saved.pet_name} (${when}). Queda pendiente hasta que la recepción la confirme.`
      navigate('/portal/citas', { replace: true, state: { notice } })
    },
    onError: (error) => {
      const found = fieldErrorsOf(error)
      setErrors(found)
      // Si otra persona acaba de tomar la franja, se recalculan y hay que escoger otra.
      if (Object.keys(found).length === 0) {
        setSlot(null)
        queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      }
    },
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!chosenPet) found.pet = 'Elige la mascota.'
    if (!serviceType) found.service_type = 'Elige el tipo de servicio.'
    if (!slot) found.slot = 'Elige una hora disponible.'
    setErrors(found)
    if (slot && Object.keys(found).length === 0) request.mutate(slot)
  }

  if (profile.isPending) return <Spinner />
  if (profile.isError) return <Alert tone="error">{apiErrorMessage(profile.error)}</Alert>

  const generalError =
    request.isError && Object.keys(fieldErrorsOf(request.error)).length === 0
      ? apiErrorMessage(request.error)
      : null

  return (
    <>
      <PageHeader
        title="Solicitar cita"
        subtitle="Elige tu mascota, el tipo de servicio y una hora disponible. La recepción confirma la cita y te asigna veterinario y consultorio."
      />

      <Card title="Nueva solicitud de cita">
        {activePets.length === 0 ? (
          <div className="empty-state">
            <p>No tienes mascotas activas registradas.</p>
            <p className="muted">La recepción registra tus mascotas en tu primera visita.</p>
          </div>
        ) : (
          <>
            {generalError && <Alert tone="error">{generalError}</Alert>}
            <Form id="request-form" onSubmit={onSubmit}>
              <div className="form-row">
                <Select
                  label="Mascota"
                  placeholder="Elige tu mascota"
                  options={activePets.map((pet) => ({
                    value: pet.id,
                    label: `${pet.name} (${pet.species.species_name})`,
                  }))}
                  value={chosenPet}
                  onChange={(event) => setPetId(event.target.value)}
                  error={errors.pet}
                  autoFocus
                />
                <Select
                  label="Tipo de servicio"
                  placeholder="Elige el servicio"
                  options={SERVICE_OPTIONS}
                  value={serviceType}
                  onChange={(event) => {
                    setServiceType(event.target.value as ServiceType | '')
                    setSlot(null)
                  }}
                  error={errors.service_type}
                />
                <TextField
                  label="Día"
                  type="date"
                  min={todayISODate()}
                  value={date}
                  onChange={(event) => {
                    // El campo queda vacío mientras se escribe una fecha incompleta: se ignora.
                    if (!event.target.value) return
                    setDate(event.target.value)
                    setSlot(null)
                  }}
                />
              </div>

              <fieldset className="field slot-fieldset">
                <legend className="field-label">Horas disponibles</legend>
                {!serviceType ? (
                  <p className="muted">Elige el tipo de servicio para ver las horas disponibles.</p>
                ) : slots.isPending ? (
                  <Spinner label="Buscando horas disponibles…" />
                ) : slots.isError ? (
                  <Alert tone="error">{apiErrorMessage(slots.error)}</Alert>
                ) : times.length === 0 ? (
                  <p className="muted">No hay horas disponibles ese día. Prueba con otro día.</p>
                ) : (
                  <div className="slot-groups">
                    <SlotButtons
                      slots={times}
                      isSelected={(item) => slot !== null && sameInstant(slot.start, item.start)}
                      onSelect={setSlot}
                    />
                  </div>
                )}
                {errors.slot && <p className="field-error">{errors.slot}</p>}
              </fieldset>

              <TextArea
                label="Motivo de la consulta (opcional)"
                placeholder="Ej.: lleva dos días sin comer bien"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                error={errors.initial_reason}
                rows={3}
              />
              <Button type="submit" loading={request.isPending}>
                Solicitar cita
              </Button>
            </Form>
          </>
        )}
      </Card>
    </>
  )
}
