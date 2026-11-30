import type { PetInput } from '../../api/clients'

/** Datos de una mascota mientras se llenan en un formulario. */
export interface PetDraft {
  species: string
  name: string
  breed: string
  date_of_birth: string
  gender: string
  current_weight: string
  allergies: string
}

export type PetErrors = Partial<Record<keyof PetDraft, string>>

export const emptyPet = (): PetDraft => ({
  species: '',
  name: '',
  breed: '',
  date_of_birth: '',
  gender: '',
  current_weight: '',
  allergies: '',
})

export const GENDERS = [
  { value: 'Macho', label: 'Macho' },
  { value: 'Hembra', label: 'Hembra' },
]

export const today = () => new Date().toISOString().slice(0, 10)

/** Las mismas reglas que valida la API (T18), para avisar antes de enviar. */
export function validatePet(pet: PetDraft): PetErrors {
  const errors: PetErrors = {}
  if (!pet.name.trim()) errors.name = 'Escribe el nombre.'
  if (!pet.species) errors.species = 'Elige la especie.'
  if (pet.date_of_birth && pet.date_of_birth > today()) {
    errors.date_of_birth = 'La fecha de nacimiento no puede ser futura.'
  }
  if (pet.current_weight && !(Number(pet.current_weight) > 0)) {
    errors.current_weight = 'El peso debe ser mayor que cero.'
  }
  return errors
}

export function toPetInput(pet: PetDraft): PetInput {
  return {
    species: Number(pet.species),
    name: pet.name.trim(),
    breed: pet.breed.trim(),
    date_of_birth: pet.date_of_birth || null,
    gender: pet.gender,
    current_weight: pet.current_weight || null,
    allergies: pet.allergies.trim(),
  }
}
