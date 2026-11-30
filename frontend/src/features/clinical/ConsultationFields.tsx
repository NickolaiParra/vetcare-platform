import type { ConsultationForm, SpeciesField, VitalSign } from '../../api/clinical'
import { VITAL_LABELS } from '../../api/clinical'
import { Card } from '../../components/Feedback'
import { Select, TextArea, TextField } from '../../components/Form'
import {
  normalRangeHint,
  rangeFor,
  vitalWarning,
  type ConsultationDraft,
  type ConsultationErrors,
} from './consultation'

const GROUP_LABELS = { DOG: 'perro', CAT: 'gato', EXOTIC: 'especie exótica' } as const

interface Props {
  form: ConsultationForm
  value: ConsultationDraft
  onChange: (value: ConsultationDraft) => void
  errors: ConsultationErrors
  speciesErrors: Record<string, string>
}

/** Campos de la consulta. Los signos vitales y el examen se adaptan a la especie (FR_19, BR_10). */
export function ConsultationFields({ form, value, onChange, errors, speciesErrors }: Props) {
  const set = <K extends keyof ConsultationDraft>(key: K, field: ConsultationDraft[K]) =>
    onChange({ ...value, [key]: field })
  const setDetail = (key: string, field: string) =>
    onChange({ ...value, species_details: { ...value.species_details, [key]: field } })

  const vital = (key: VitalSign, step: string) => {
    const range = rangeFor(form.vital_signs, key)
    return (
      <TextField
        label={`${VITAL_LABELS[key]} (${range?.unit ?? ''})`}
        type="number"
        step={step}
        inputMode="decimal"
        value={value[key]}
        onChange={(event) => set(key, event.target.value)}
        error={errors[key]}
        warning={vitalWarning(range, value[key])}
        hint={normalRangeHint(range)}
      />
    )
  }

  return (
    <>
      <Card title="Motivo de la consulta">
        <div className="form-row">
          <TextField
            label="Fecha y hora"
            type="datetime-local"
            value={value.consultation_date}
            onChange={(event) => set('consultation_date', event.target.value)}
            error={errors.consultation_date}
          />
          <TextField
            label="Peso (kg)"
            type="number"
            min="0.01"
            step="0.01"
            inputMode="decimal"
            value={value.weight}
            onChange={(event) => set('weight', event.target.value)}
            error={errors.weight}
          />
        </div>
        <TextArea
          label="Motivo"
          value={value.reason_for_visit}
          onChange={(event) => set('reason_for_visit', event.target.value)}
          error={errors.reason_for_visit}
          rows={2}
        />
      </Card>

      <Card title={`Signos vitales de ${form.species.toLowerCase()}`}>
        <div className="form-row">
          {vital('temperature', '0.1')}
          {vital('heart_rate', '1')}
          {vital('respiratory_rate', '1')}
        </div>
      </Card>

      {form.species_fields.length > 0 && (
        <Card title={`Examen de ${GROUP_LABELS[form.consultation_group]}`}>
          <div className="form-row">
            {form.species_fields.map((field) => (
              <SpeciesInput
                key={field.key}
                field={field}
                value={value.species_details[field.key] ?? ''}
                onChange={(next) => setDetail(field.key, next)}
                error={speciesErrors[field.key]}
              />
            ))}
          </div>
        </Card>
      )}

      <Card title="Diagnóstico y tratamiento">
        <TextArea
          label="Diagnóstico"
          value={value.diagnosis}
          onChange={(event) => set('diagnosis', event.target.value)}
          error={errors.diagnosis}
        />
        <TextArea
          label="Tratamiento"
          value={value.treatment}
          onChange={(event) => set('treatment', event.target.value)}
          error={errors.treatment}
        />
        <TextArea
          label="Notas de evolución"
          hint="Notas internas: el propietario no las ve."
          value={value.evolution_notes}
          onChange={(event) => set('evolution_notes', event.target.value)}
          error={errors.evolution_notes}
        />
        <TextArea
          label="Antecedentes quirúrgicos"
          value={value.surgical_history}
          onChange={(event) => set('surgical_history', event.target.value)}
          error={errors.surgical_history}
          rows={2}
        />
      </Card>
    </>
  )
}

function SpeciesInput({
  field,
  value,
  onChange,
  error,
}: {
  field: SpeciesField
  value: string
  onChange: (value: string) => void
  error?: string
}) {
  const label = field.unit ? `${field.label} (${field.unit})` : field.label
  if (field.kind === 'choice') {
    return (
      <Select
        label={label}
        placeholder="Sin indicar"
        options={field.choices}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        error={error}
      />
    )
  }
  if (field.kind === 'text') {
    return <TextField label={label} value={value} onChange={(event) => onChange(event.target.value)} error={error} />
  }
  return (
    <TextField
      label={label}
      type="number"
      inputMode="decimal"
      step={field.kind === 'integer' ? '1' : '0.1'}
      min={field.min ?? undefined}
      max={field.max ?? undefined}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      error={error}
      hint={field.min !== null && field.max !== null ? `Entre ${Number(field.min)} y ${Number(field.max)}` : undefined}
    />
  )
}
