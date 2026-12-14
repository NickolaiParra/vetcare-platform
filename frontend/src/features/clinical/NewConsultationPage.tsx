import { useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useState, type FormEvent } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { openConsultation } from '../../api/clinical'
import { completeAppointment } from '../../api/scheduling'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import {
  consultationApiErrors,
  emptyConsultation,
  toConsultationInput,
  validateConsultation,
  type ConsultationErrors,
} from './consultation'
import { ConsultationFields } from './ConsultationFields'
import { clinicalQueryKeys, useConsultationForm } from './hooks'
import { inventoryQueryKeys, useStockItems } from '../inventory/hooks'
import {
  prescriptionApiErrors,
  toPrescriptionInput,
  validatePrescriptions,
  type PrescriptionDraft,
  type PrescriptionErrors,
} from './prescription'
import { PrescriptionEditor } from './PrescriptionEditor'

/** Nueva consulta: el formulario se arma según la especie del paciente (US_VET_01, FR_19, FR_20),
 * con la receta que descuenta del inventario al guardar (US_VET_04, FR_28, FR_29). */
export function NewConsultationPage() {
  const { petId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  // Si se abrió desde Mi agenda, la cita queda atendida al guardar la consulta.
  const [searchParams] = useSearchParams()
  const appointmentId = searchParams.get('cita')
  const form = useConsultationForm(petId)
  const [draft, setDraft] = useState(emptyConsultation)
  const [errors, setErrors] = useState<ConsultationErrors>({})
  const [speciesErrors, setSpeciesErrors] = useState<Record<string, string>>({})
  const [generalError, setGeneralError] = useState<string | null>(null)
  const medicines = useStockItems('MEDICINE')
  const [lines, setLines] = useState<PrescriptionDraft[]>([])
  const [lineErrors, setLineErrors] = useState<PrescriptionErrors[]>([])
  const [rxError, setRxError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () =>
      openConsultation(
        petId,
        toConsultationInput(draft, form.data?.species_fields ?? []),
        lines.map(toPrescriptionInput),
      ),
    onSuccess: async (saved) => {
      queryClient.invalidateQueries({ queryKey: clinicalQueryKeys.history(petId) })
      queryClient.invalidateQueries({ queryKey: ['inventory'] })
      let notice = 'La consulta quedó guardada.'
      if (appointmentId) {
        try {
          await completeAppointment(appointmentId)
          notice = 'La consulta quedó guardada y la cita, atendida.'
        } catch (error) {
          notice = `La consulta quedó guardada, pero la cita no se pudo marcar como atendida: ${apiErrorMessage(error)}`
        }
        queryClient.invalidateQueries({ queryKey: ['scheduling'] })
      }
      navigate(`/historias/consultas/${saved.id}`, { replace: true, state: { notice } })
    },
    onError: (error) => {
      const parsed = consultationApiErrors(error)
      const rx = prescriptionApiErrors(axios.isAxiosError(error) ? error.response?.data?.prescriptions : undefined)
      delete (parsed.fields as Record<string, string>).prescriptions
      setLineErrors(rx.lines)
      setRxError(rx.general)
      // Sin stock suficiente (otra persona usó el medicamento): se recargan las existencias.
      queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.stock('MEDICINE') })
      setErrors(parsed.fields)
      setSpeciesErrors(parsed.species)
      setGeneralError(parsed.general ?? (Object.keys(parsed.species).length ? 'Revisa los datos del examen.' : null))
    },
  })

  if (form.isPending) return <Spinner />
  if (form.isError) {
    return (
      <>
        <PageHeader title="Nueva consulta" />
        <Alert tone="error">{apiErrorMessage(form.error, 'No se encontró el paciente.')}</Alert>
      </>
    )
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validateConsultation(draft)
    const foundLines = validatePrescriptions(lines, medicines.data ?? [])
    setErrors(found)
    setLineErrors(foundLines)
    setRxError(null)
    setSpeciesErrors({})
    setGeneralError(null)
    const linesOk = foundLines.every((line) => Object.keys(line).length === 0)
    if (Object.keys(found).length === 0 && linesOk) save.mutate()
    else if (!linesOk) setGeneralError('Revisa la receta.')
  }

  const { pet } = form.data
  return (
    <>
      <PageHeader
        title={
          <>
            Consulta de <em>{pet.name}</em>
          </>
        }
        subtitle={`${pet.species} · Propietario: ${pet.owner}`}
      />
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form onSubmit={onSubmit}>
        <ConsultationFields
          form={form.data}
          value={draft}
          onChange={setDraft}
          errors={errors}
          speciesErrors={speciesErrors}
        />
        <PrescriptionEditor
          lines={lines}
          onChange={setLines}
          errors={lineErrors}
          general={rxError}
          stock={medicines.data}
          loading={medicines.isPending}
        />
        <div className="page-actions">
          <Button variant="ghost" onClick={() => navigate(`/historias/mascota/${petId}`)}>
            Cancelar
          </Button>
          <Button type="submit" loading={save.isPending}>
            Guardar consulta
          </Button>
        </div>
      </Form>
    </>
  )
}
