import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { registerVaccination, type Vaccination } from '../../api/clinical'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form, Select, TextArea, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { formatDay } from '../clients/format'
import { today } from '../clients/pet'
import { clinicalQueryKeys, useAvailableVaccines } from './hooks'

interface Errors {
  vaccine?: string
  batch?: string
  administered_date?: string
}

/** Suma días a una fecha "AAAA-MM-DD" sin pasar por UTC. */
function addDays(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00`)
  date.setDate(date.getDate() + days)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

interface Props {
  petId: string
  petName: string
  onClose: () => void
  onSaved: (vaccination: Vaccination) => void
}

/** Registrar una vacuna aplicada con su lote y fecha (FR_26, BR_14, US_VET_03). */
export function VaccinationFormModal({ petId, petName, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const vaccines = useAvailableVaccines()
  const [vaccineId, setVaccineId] = useState('')
  const [batchId, setBatchId] = useState('')
  const [date, setDate] = useState(today())
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const vaccine = vaccines.data?.find((item) => item.id === vaccineId)
  const nextDue =
    vaccine && date && vaccine.revaccination_interval_days !== null
      ? addDays(date, vaccine.revaccination_interval_days)
      : null

  const save = useMutation({
    mutationFn: () => registerVaccination(petId, { batch: batchId, administered_date: date, notes: notes.trim() }),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: clinicalQueryKeys.history(petId) })
      queryClient.invalidateQueries({ queryKey: clinicalQueryKeys.vaccines })
      onSaved(saved)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!vaccineId) found.vaccine = 'Elige la vacuna.'
    if (!batchId) found.batch = 'Elige el lote que aplicaste.'
    if (!date) found.administered_date = 'Indica la fecha.'
    else if (date > today()) found.administered_date = 'La fecha de aplicación no puede ser futura.'
    setErrors(found)
    if (Object.keys(found).length === 0) save.mutate()
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title={`Registrar vacuna de ${petName}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="vaccination-form" loading={save.isPending} disabled={!vaccines.data?.length}>
            Registrar vacuna
          </Button>
        </>
      }
    >
      {vaccines.isPending ? (
        <Spinner />
      ) : vaccines.isError ? (
        <Alert tone="error">{apiErrorMessage(vaccines.error)}</Alert>
      ) : vaccines.data.length === 0 ? (
        <Alert tone="warning">
          Aún no hay vacunas en el inventario. Pide al administrador que cree la vacuna en Farmacia e inventario
          (tipo Vacuna) y registre su compra en Recepción de compras.
        </Alert>
      ) : (
        <>
          {generalError && <Alert tone="error">{generalError}</Alert>}
          <Form id="vaccination-form" onSubmit={onSubmit}>
            <Select
              label="Vacuna"
              placeholder="Elige una"
              options={vaccines.data.map((item) => ({
                value: item.id,
                label: item.target_disease ? `${item.name} (${item.target_disease})` : item.name,
              }))}
              value={vaccineId}
              onChange={(event) => {
                setVaccineId(event.target.value)
                setBatchId('')
              }}
              error={errors.vaccine}
            />
            <div className="form-row">
              <Select
                label="Lote aplicado"
                placeholder={vaccine ? 'Elige el lote' : 'Primero elige la vacuna'}
                options={(vaccine?.batches ?? []).map((batch) => ({
                  value: batch.id,
                  label: `${batch.lot_number} · vence ${formatDay(batch.expiration_date)} · ${batch.quantity_remaining} dosis`,
                }))}
                value={batchId}
                onChange={(event) => setBatchId(event.target.value)}
                error={errors.batch}
                disabled={!vaccine || vaccine.batches.length === 0}
                hint={
                  vaccine && vaccine.batches.length === 0
                    ? 'Sin lotes con dosis y sin vencer. Pide al administrador que registre una compra en Recepción de compras.'
                    : undefined
                }
              />
              <TextField
                label="Fecha de aplicación"
                type="date"
                max={today()}
                value={date}
                onChange={(event) => setDate(event.target.value)}
                error={errors.administered_date}
              />
            </div>
            {vaccine && (
              <Alert tone="info">
                {nextDue
                  ? `Próxima dosis: ${formatDay(nextDue)} (cada ${vaccine.revaccination_interval_days} días).`
                  : 'Esta vacuna es de dosis única: no tiene próxima dosis.'}{' '}
                Al registrarla se descuenta una dosis del lote.
              </Alert>
            )}
            <TextArea
              label="Notas (opcional)"
              placeholder="Ej.: sin reacciones, aplicada en el miembro posterior derecho"
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              rows={2}
            />
          </Form>
        </>
      )}
    </Modal>
  )
}
