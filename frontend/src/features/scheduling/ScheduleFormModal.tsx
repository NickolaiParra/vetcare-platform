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
import { CheckboxGroup, Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { veterinarianOptions } from './format'
import { schedulingQueryKeys } from './hooks'

type Errors = Partial<Record<keyof ScheduleInput | 'days', string>>

/** Valores iniciales al crear (p. ej. el rango arrastrado en el calendario semanal). */
export interface ScheduleDraft {
  veterinarian?: string
  day_of_week?: number
  start_time?: string
  end_time?: string
}

interface Props {
  vets: StaffMember[]
  /** Si viene, se edita ese bloque; si no, se crea uno nuevo (uno por cada día marcado). */
  schedule?: VeterinarianSchedule
  draft?: ScheduleDraft
  onClose: () => void
  /** `saved` son los bloques guardados; `failed`, los días que no se pudieron crear. */
  onSaved: (saved: VeterinarianSchedule[], created: boolean, failed: string[]) => void
  /** Desde el formulario de edición se puede pasar a eliminar el bloque. */
  onDelete?: (schedule: VeterinarianSchedule) => void
}

const DAY_OPTIONS = DAY_NAMES.map((label, value) => ({ value: String(value), label }))

/**
 * Crea o edita un bloque de horario semanal de un veterinario (FR_37, US_ADMIN_03). Al crear se
 * pueden marcar varios días: se crea un bloque igual en cada uno.
 */
export function ScheduleFormModal({ vets, schedule, draft, onClose, onSaved, onDelete }: Props) {
  const creating = !schedule
  const queryClient = useQueryClient()
  const [input, setInput] = useState<ScheduleInput>({
    veterinarian: schedule?.veterinarian ?? draft?.veterinarian ?? '',
    day_of_week: schedule?.day_of_week ?? draft?.day_of_week ?? 0,
    start_time: schedule?.start_time.slice(0, 5) ?? draft?.start_time ?? '08:00',
    end_time: schedule?.end_time.slice(0, 5) ?? draft?.end_time ?? '12:00',
  })
  const [days, setDays] = useState<string[]>([String(draft?.day_of_week ?? 0)])
  const [errors, setErrors] = useState<Errors>({})

  const save = useMutation({
    mutationFn: async (data: ScheduleInput) => {
      if (schedule) return { saved: [await updateSchedule(schedule.id, data)], failed: [] as string[] }
      // Un bloque por día, en orden; si alguno choca con otro horario, se crean los demás.
      const saved: VeterinarianSchedule[] = []
      const failed: string[] = []
      let lastError: unknown = null
      for (const day of [...days].map(Number).sort((a, b) => a - b)) {
        try {
          saved.push(await createSchedule({ ...data, day_of_week: day }))
        } catch (error) {
          failed.push(DAY_NAMES[day])
          lastError = error
        }
      }
      if (saved.length === 0) throw lastError
      return { saved, failed }
    },
    onSuccess: ({ saved, failed }) => {
      queryClient.invalidateQueries({ queryKey: schedulingQueryKeys.all })
      onSaved(saved, creating, failed)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof ScheduleInput>(key: K, value: ScheduleInput[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!input.veterinarian) found.veterinarian = 'Elige el veterinario.'
    if (creating && days.length === 0) found.days = 'Marca al menos un día.'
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
          {schedule && onDelete && (
            <Button variant="danger" onClick={() => onDelete(schedule)}>
              Eliminar
            </Button>
          )}
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="schedule-form" loading={save.isPending}>
            {creating ? (days.length > 1 ? `Crear ${days.length} bloques` : 'Crear horario') : 'Guardar cambios'}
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
        {creating ? (
          <CheckboxGroup
            label="Días de la semana"
            options={DAY_OPTIONS}
            value={days}
            onChange={setDays}
            error={errors.days ?? errors.day_of_week}
            hint="Se crea un bloque igual en cada día marcado."
          />
        ) : (
          <Select
            label="Día de la semana"
            options={DAY_OPTIONS}
            value={String(input.day_of_week)}
            onChange={(event) => set('day_of_week', Number(event.target.value))}
            error={errors.day_of_week}
          />
        )}
        <div className="form-row">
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
          bloques por día, siempre que no se solapen.
        </p>
      </Form>
    </Modal>
  )
}
