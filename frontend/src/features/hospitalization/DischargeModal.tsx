import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { dischargePatient, type Hospitalization } from '../../api/hospitalization'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, TextArea } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { formatDateTime } from '../clients/format'
import { hospitalizationQueryKeys } from './hooks'

interface Props {
  hospitalization: Hospitalization
  onClose: () => void
  onSaved: (hospitalization: Hospitalization) => void
}

/** Dar de alta: guarda la fecha y el resumen y libera la jaula (FR_46, FR_47, BR_26). */
export function DischargeModal({ hospitalization, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const [summary, setSummary] = useState('')
  const [error, setError] = useState<string>()

  const save = useMutation({
    mutationFn: () => dischargePatient(hospitalization.id, { discharge_summary: summary.trim() }),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: hospitalizationQueryKeys.all })
      onSaved(saved)
    },
    onError: (failure) => setError(apiFieldErrors(failure).discharge_summary),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!summary.trim()) {
      setError('Escribe el resumen del alta.')
      return
    }
    setError(undefined)
    save.mutate()
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title={`Dar de alta a ${hospitalization.pet.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="discharge-form" loading={save.isPending}>
            Dar de alta
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Alert tone="info">
        Internado en la jaula {hospitalization.cage} desde el {formatDateTime(hospitalization.admission_date)}. El alta
        queda con la fecha y hora actuales y la jaula se libera.
      </Alert>
      <Form id="discharge-form" onSubmit={onSubmit}>
        <TextArea
          label="Resumen del alta"
          placeholder="Evolución, tratamiento indicado en casa y controles pendientes"
          value={summary}
          onChange={(event) => setSummary(event.target.value)}
          error={error}
          rows={5}
          autoFocus
        />
      </Form>
    </Modal>
  )
}
