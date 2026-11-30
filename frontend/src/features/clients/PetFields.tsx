import { Select, TextField } from '../../components/Form'
import { useSpecies } from './hooks'
import { GENDERS, today, type PetDraft, type PetErrors } from './pet'

interface Props {
  value: PetDraft
  onChange: (value: PetDraft) => void
  errors?: PetErrors
}

/** Campos de una mascota (FR_18). Se usan al registrar al propietario y al agregar una mascota. */
export function PetFields({ value, onChange, errors = {} }: Props) {
  const species = useSpecies()
  const set = <K extends keyof PetDraft>(key: K, field: PetDraft[K]) => onChange({ ...value, [key]: field })
  const speciesOptions = (species.data ?? []).map((item) => ({ value: String(item.id), label: item.species_name }))

  return (
    <>
      <div className="form-row">
        <TextField
          label="Nombre"
          value={value.name}
          onChange={(event) => set('name', event.target.value)}
          error={errors.name}
        />
        <Select
          label="Especie"
          placeholder={species.isPending ? 'Cargando…' : 'Elige una'}
          options={speciesOptions}
          value={value.species}
          onChange={(event) => set('species', event.target.value)}
          error={errors.species}
        />
      </div>
      <div className="form-row">
        <TextField
          label="Raza (opcional)"
          value={value.breed}
          onChange={(event) => set('breed', event.target.value)}
          error={errors.breed}
        />
        <Select
          label="Sexo (opcional)"
          placeholder="Sin indicar"
          options={GENDERS}
          value={value.gender}
          onChange={(event) => set('gender', event.target.value)}
        />
      </div>
      <div className="form-row">
        <TextField
          label="Fecha de nacimiento (opcional)"
          type="date"
          max={today()}
          value={value.date_of_birth}
          onChange={(event) => set('date_of_birth', event.target.value)}
          error={errors.date_of_birth}
        />
        <TextField
          label="Peso en kg (opcional)"
          type="number"
          min="0.01"
          step="0.01"
          value={value.current_weight}
          onChange={(event) => set('current_weight', event.target.value)}
          error={errors.current_weight}
        />
      </div>
      <TextField
        label="Alergias (opcional)"
        placeholder="Ej.: pollo, penicilina"
        value={value.allergies}
        onChange={(event) => set('allergies', event.target.value)}
      />
    </>
  )
}
