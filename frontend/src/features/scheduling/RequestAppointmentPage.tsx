import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { createAppointment, SERVICE_TYPE_LABELS, type AvailableSlot, type ServiceType } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Card, Spinner } from '../../components/Feedback'
import { Form, Select, TextArea, TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { useMyOwnerProfile } from '../clients/hooks'
import { formatSlotHour, todayISODate } from './format'
import { useAvailableSlots, schedulingQueryKeys } from './hooks'

type Errors = Partial<Record<'pet' | 'service_type' | 'slot', string>>

const SERVICE_OPTIONS = (Object.keys(SERVICE_TYPE_LABELS) as ServiceType[]).map((value) => ({
  value,
  label: SERVICE_TYPE_LABELS[value],
}))

/**
 * Solicitud de cita en línea del propietario (FR_30, US_OWNER_01): elige su mascota, el tipo de
 * servicio y una franja ofrecida; la cita queda PENDING hasta que la recepción la confirma (BR_16).
 */
export function RequestAppointmentPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const profile = useMyOwnerProfile()
  const [petId, setPetId] = useState('')
  const [serviceType, setServiceType] = useState<ServiceType | ''>('')
  const [date, setDate] = useState(todayISODate())
  const [slot, setSlot] = useState<AvailableSlot | null>(null)
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const activePets = useMemo(
    () => (profile.data?.pets ?? []).filter((pet) => pet.status === 'ACTIVE'),
    [profile.data],
  )

  const slots = useAvailableSlots(
    { date, service_type: serviceType || 'GENERAL_CONSULTATION' },
    Boolean(date && serviceType),
  )

  const byVet = useMemo(() => {
    const grouped = new Map<string, { name: string; slots: AvailableSlot[] }>()
    for (const item of slots.data?.slots ?? []) {
      const entry = grouped.get(item.veterinarian) ?? { name: item.veterinarian_name, slots: [] }
      entry.slots.push(item)
      grouped.set(item.veterinarian, entry)
    }
    return [...grouped.values()]
  }, [slots.data])

  const request = useMutation({
    mutationFn: () =>
      createAppointment({
        pet: petId,
        service_type: serviceType as ServiceType,
        scheduled_start: slot!.start,
        initial_reason: reason.trim(),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      // La nueva solicitud queda PENDING y aparece en el listado de Mis citas.
      navigate('/portal/citas')
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!petId) found.pet = 'Elige la mascota.'
    if (!serviceType) found.service_type = 'Elige el tipo de servicio.'
    if (!slot) found.slot = 'Elige una franja disponible.'
    setErrors(found)
    if (Object.keys(found).length === 0) request.mutate()
  }

  if (profile.isPending) return <Spinner />
  if (profile.isError) return <Alert tone="error">{apiErrorMessage(profile.error)}</Alert>

  const generalError =
    request.isError && Object.keys(apiFieldErrors(request.error)).length === 0
      ? apiErrorMessage(request.error)
      : null

  return (
    <>
      <PageHeader
        title="Solicitar cita"
        subtitle="Elige tu mascota, el tipo de servicio y una franja disponible. La recepción confirma la cita y asigna veterinario y consultorio."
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
                  value={petId}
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
                    setDate(event.target.value)
                    setSlot(null)
                  }}
                />
              </div>

              {serviceType && date && (
                <fieldset className="field">
                  <legend className="field-label">Franjas disponibles</legend>
                  {slots.isPending ? (
                    <Spinner label="Buscando franjas…" />
                  ) : slots.isError ? (
                    <Alert tone="error">{apiErrorMessage(slots.error)}</Alert>
                  ) : byVet.length === 0 ? (
                    <p className="muted">No hay franjas disponibles ese día. Prueba con otro día.</p>
                  ) : (
                    <div className="slot-groups">
                      {byVet.map((group) => (
                        <div key={group.name} className="slot-group">
                          <span className="slot-vet">{group.name}</span>
                          <div className="slot-grid">
                            {group.slots.map((item) => (
                              <button
                                key={item.start}
                                type="button"
                                className={`slot-btn ${slot?.start === item.start && slot?.veterinarian === item.veterinarian ? 'slot-btn-selected' : ''}`}
                                onClick={() => setSlot(item)}
                              >
                                {formatSlotHour(item.start)}
                              </button>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                  {errors.slot && <p className="field-error">{errors.slot}</p>}
                </fieldset>
              )}

              <TextArea
                label="Motivo de la consulta (opcional)"
                placeholder="Ej.: Ginny lleva dos días sin comer bien"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                rows={3}
              />
              <Button type="submit" loading={request.isPending} disabled={!slot}>
                Solicitar cita
              </Button>
            </Form>
          </>
        )}
      </Card>
    </>
  )
}
