import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { openConsultation } from '../../api/clinical'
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

/** Nueva consulta: el formulario se arma según la especie del paciente (US_VET_01, FR_19, FR_20). */
export function NewConsultationPage() {
  const { petId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const form = useConsultationForm(petId)
  const [draft, setDraft] = useState(emptyConsultation)
  const [errors, setErrors] = useState<ConsultationErrors>({})
  const [speciesErrors, setSpeciesErrors] = useState<Record<string, string>>({})
  const [generalError, setGeneralError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () => openConsultation(petId, toConsultationInput(draft, form.data?.species_fields ?? [])),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: clinicalQueryKeys.history(petId) })
      navigate(`/historias/consultas/${saved.id}`, { replace: true, state: { notice: 'La consulta quedó guardada.' } })
    },
    onError: (error) => {
      const parsed = consultationApiErrors(error)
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
    setErrors(found)
    setSpeciesErrors({})
    setGeneralError(null)
    if (Object.keys(found).length === 0) save.mutate()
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
