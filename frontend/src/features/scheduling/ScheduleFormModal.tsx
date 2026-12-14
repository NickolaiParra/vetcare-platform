import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import {
  createSchedule,
  DAY_NAMES,
  updateSchedule,
  type ScheduleInput,
  type VeterinarianSchedule,
} from '../../api/scheduling'
import type { StaffMember } from '../../api/staff'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { veterinarianOptions } from './format'
import { schedulingQueryKeys } from './hooks'

type Errors = Partial<Record<keyof ScheduleInput, string>>

interface Props {
  vets: StaffMember[]
  /** Si viene, se edita ese bloque; si no, se crea uno nuevo. */
  schedule?: VeterinarianSchedule
  onClose: () => void
  onSaved: (schedule: VeterinarianSchedule, created: boolean) => void
}

const DAY_OPTIONS = DAY_NAMES.map((label, value) => ({ value: String(value), label }))

/** Crea o edita un bloque de horario semanal de un veterinario (FR_37, US_ADMIN_03). */
export function ScheduleFormModal({ vets, schedule, onClose, onSaved }: Props) {
  const creating = !schedule
  const queryClient = useQueryClient()
  const [input, setInput] = useState<ScheduleInput>({
    veterinarian: schedule?.veterinarian ?? '',
    day_of_week: schedule?.day_of_week ?? 0,
    start_time: schedule?.start_time.slice(0, 5) ?? '08:00',
    end_time: schedule?.end_time.slice(0, 5) ?? '12:00',
  })
  const [errors, setErrors] = useState<Errors>({})

  const save = useMutation({
    mutationFn: (data: ScheduleInput) =>
      schedule ? updateSchedule(schedule.id, data) : createSchedule(data),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved, creating)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof ScheduleInput>(key: K, value: ScheduleInput[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!input.veterinarian) found.veterinarian = 'Elige el veterinario.'
    if (!input.start_time) found.start_time = 'Indica la hora de inicio.'
    if (!input.end_time) found.end_time = 'Indica la hora de fin.'
    if (input.start_time && input.end_time && input.end_time <= input.start_time) {
      found.end_time = 'La hora de fin debe ser posterior a la de inicio.'
    }
    setErrors(found)
    if (Object.keys(found).length === 0) save.mutate(input)
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title={creating ? 'Nuevo bloque de horario' : 'Editar bloque de horario'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="schedule-form" loading={save.isPending}>
            {creating ? 'Crear horario' : 'Guardar cambios'}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="schedule-form" onSubmit={onSubmit}>
        <Select
          label="Veterinario"
          placeholder="Elige un veterinario"
          options={veterinarianOptions(
            vets,
            schedule && { id: schedule.veterinarian, name: schedule.veterinarian_name },
          )}
          value={input.veterinarian}
          onChange={(event) => set('veterinarian', event.target.value)}
          error={errors.veterinarian}
          autoFocus
        />
        <div className="form-row">
          <Select
            label="Día de la semana"
            options={DAY_OPTIONS}
            value={String(input.day_of_week)}
            onChange={(event) => set('day_of_week', Number(event.target.value))}
            error={errors.day_of_week}
          />
          <TextField
            label="Desde"
            type="time"
            value={input.start_time}
            onChange={(event) => set('start_time', event.target.value)}
            error={errors.start_time}
          />
          <TextField
            label="Hasta"
            type="time"
            value={input.end_time}
            onChange={(event) => set('end_time', event.target.value)}
            error={errors.end_time}
          />
        </div>
        <p className="field-hint">
          Fuera de estos bloques no se ofrecen horas para citas. Un veterinario puede tener varios
          bloques por día.
        </p>
      </Form>
    </Modal>
  )
}
