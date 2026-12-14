import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import {
  createTimeOff,
  updateTimeOff,
  type TimeOffInput,
  type VeterinarianTimeOff,
} from '../../api/scheduling'
import type { StaffMember } from '../../api/staff'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { toLocalInputValue, veterinarianOptions } from './format'
import { schedulingQueryKeys } from './hooks'

type Errors = Partial<Record<keyof TimeOffInput, string>>

interface Props {
  vets: StaffMember[]
  /** Si viene, se edita esa ausencia; si no, se crea una nueva. */
  timeOff?: VeterinarianTimeOff
  onClose: () => void
  onSaved: (timeOff: VeterinarianTimeOff, created: boolean) => void
}

/** Crea o edita una ausencia de un veterinario (FR_37, BR_18). Fuera de ella no hay franjas. */
export function TimeOffFormModal({ vets, timeOff, onClose, onSaved }: Props) {
  const creating = !timeOff
  const queryClient = useQueryClient()
  const [input, setInput] = useState<TimeOffInput>({
    veterinarian: timeOff?.veterinarian ?? '',
    start_at: timeOff ? toLocalInputValue(timeOff.start_at) : '',
    end_at: timeOff ? toLocalInputValue(timeOff.end_at) : '',
    reason: timeOff?.reason ?? '',
  })
  const [errors, setErrors] = useState<Errors>({})

  const save = useMutation({
    mutationFn: (data: TimeOffInput) =>
      timeOff ? updateTimeOff(timeOff.id, data) : createTimeOff(data),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved, creating)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof TimeOffInput>(key: K, value: TimeOffInput[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!input.veterinarian) found.veterinarian = 'Elige el veterinario.'
    if (!input.start_at) found.start_at = 'Indica el inicio de la ausencia.'
    if (!input.end_at) found.end_at = 'Indica el fin de la ausencia.'
    if (input.start_at && input.end_at && input.end_at <= input.start_at) {
      found.end_at = 'El fin debe ser posterior al inicio.'
    }
    setErrors(found)
    if (Object.keys(found).length === 0) save.mutate(input)
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title={creating ? 'Nueva ausencia' : 'Editar ausencia'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="time-off-form" loading={save.isPending}>
            {creating ? 'Registrar ausencia' : 'Guardar cambios'}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="time-off-form" onSubmit={onSubmit}>
        <Select
          label="Veterinario"
          placeholder="Elige un veterinario"
          options={veterinarianOptions(
            vets,
            timeOff && { id: timeOff.veterinarian, name: timeOff.veterinarian_name },
          )}
          value={input.veterinarian}
          onChange={(event) => set('veterinarian', event.target.value)}
          error={errors.veterinarian}
          autoFocus
        />
        <div className="form-row">
          <TextField
            label="Desde"
            type="datetime-local"
            value={input.start_at}
            onChange={(event) => set('start_at', event.target.value)}
            error={errors.start_at}
          />
          <TextField
            label="Hasta"
            type="datetime-local"
            value={input.end_at}
            onChange={(event) => set('end_at', event.target.value)}
            error={errors.end_at}
          />
        </div>
        <TextField
          label="Motivo (opcional)"
          placeholder="Ej.: cirugía programada, capacitación"
          maxLength={255}
          value={input.reason ?? ''}
          onChange={(event) => set('reason', event.target.value)}
          error={errors.reason}
        />
      </Form>
    </Modal>
  )
}
