import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { correctConsultation, type ConsultationDetail, type ConsultationForm } from '../../api/clinical'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import {
  changedFields,
  consultationApiErrors,
  fromConsultation,
  validateConsultation,
  type ConsultationDraft,
  type ConsultationErrors,
} from './consultation'
import { ConsultationFields } from './ConsultationFields'
import { clinicalQueryKeys, useConsultation, useConsultationForm } from './hooks'

/** Corregir una consulta: crea una versión nueva y la anterior queda intacta (BR_11). */
export function CorrectConsultationPage() {
  const { consultationId = '' } = useParams()
  const consultation = useConsultation(consultationId)
  const form = useConsultationForm(consultation.data?.pet.id ?? '')

  if (consultation.isError || form.isError) {
    return (
      <>
        <PageHeader title="Corregir consulta" />
        <Alert tone="error">{apiErrorMessage(consultation.error ?? form.error, 'No se encontró la consulta.')}</Alert>
      </>
    )
  }
  if (!consultation.data || !form.data) return <Spinner />
  // Se monta cuando ya hay datos, así el borrador arranca con los valores de la versión.
  return <CorrectionForm record={consultation.data} form={form.data} />
}

function CorrectionForm({ record, form }: { record: ConsultationDetail; form: ConsultationForm }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [original] = useState(() => fromConsultation(record))
  const [draft, setDraft] = useState<ConsultationDraft>(original)
  const [errors, setErrors] = useState<ConsultationErrors>({})
  const [speciesErrors, setSpeciesErrors] = useState<Record<string, string>>({})
  const [generalError, setGeneralError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () => correctConsultation(record.id, changedFields(original, draft, form.species_fields)),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: clinicalQueryKeys.all })
      navigate(`/historias/consultas/${saved.id}`, {
        replace: true,
        state: { notice: `Se guardó la versión ${saved.version}. La versión ${record.version} se conserva sin cambios.` },
      })
    },
    onError: (error) => {
      const parsed = consultationApiErrors(error)
      setErrors(parsed.fields)
      setSpeciesErrors(parsed.species)
      setGeneralError(parsed.general ?? (Object.keys(parsed.species).length ? 'Revisa los datos del examen.' : null))
    },
  })

  if (!record.is_latest) {
    return (
      <>
        <PageHeader title="Corregir consulta" />
        <Alert tone="warning">
          Esta versión ya fue corregida. Abre la última versión de la consulta para corregirla.
        </Alert>
      </>
    )
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validateConsultation(draft)
    setErrors(found)
    setSpeciesErrors({})
    setGeneralError(null)
    if (Object.keys(found).length > 0) return
    if (Object.keys(changedFields(original, draft, form.species_fields)).length === 0) {
      setGeneralError('No cambiaste ningún dato. Modifica lo que quieras corregir.')
      return
    }
    save.mutate()
  }

  return (
    <>
      <PageHeader
        title={
          <>
            Corregir consulta de <em>{record.pet.name}</em>
          </>
        }
        subtitle={`Versión ${record.version} · Al guardar se crea la versión ${record.version + 1} y esta se conserva.`}
      />
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form onSubmit={onSubmit}>
        <ConsultationFields
          form={form}
          value={draft}
          onChange={setDraft}
          errors={errors}
          speciesErrors={speciesErrors}
        />
        <div className="page-actions">
          <Button variant="ghost" onClick={() => navigate(`/historias/consultas/${record.id}`)}>
            Cancelar
          </Button>
          <Button type="submit" loading={save.isPending}>
            Guardar corrección
          </Button>
        </div>
      </Form>
    </>
  )
}
