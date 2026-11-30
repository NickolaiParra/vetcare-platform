import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { CONTACT_CHANNEL_LABELS, registerOwner, type ContactChannel, type Owner } from '../../api/clients'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { clientsQueryKeys } from './hooks'
import { emptyPet, toPetInput, validatePet, type PetDraft, type PetErrors } from './pet'
import { PetFields } from './PetFields'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const CHANNEL_OPTIONS = (Object.keys(CONTACT_CHANNEL_LABELS) as ContactChannel[]).map((value) => ({
  value,
  label: CONTACT_CHANNEL_LABELS[value],
}))

interface OwnerDraft {
  national_id: string
  first_name: string
  last_name: string
  email: string
  phone: string
  address: string
  preferred_contact_channel: ContactChannel
}

type OwnerErrors = Partial<Record<keyof OwnerDraft, string>>

/** Las mismas reglas que valida la API (BR_09: el canal preferido necesita su dato de contacto). */
function validateOwner(owner: OwnerDraft): OwnerErrors {
  const errors: OwnerErrors = {}
  if (!owner.national_id.trim()) errors.national_id = 'Escribe la cédula.'
  if (!owner.first_name.trim()) errors.first_name = 'Escribe el nombre.'
  if (!owner.last_name.trim()) errors.last_name = 'Escribe el apellido.'
  if (owner.email.trim() && !EMAIL_PATTERN.test(owner.email.trim())) errors.email = 'Escribe un correo válido.'
  if (owner.preferred_contact_channel === 'EMAIL' && !owner.email.trim()) {
    errors.email = 'Para avisar por correo hace falta el correo.'
  }
  if (owner.preferred_contact_channel !== 'EMAIL' && !owner.phone.trim()) {
    errors.phone = 'Para avisar por SMS o WhatsApp hace falta el teléfono.'
  }
  return errors
}

interface Props {
  onClose: () => void
  onSaved: (owner: Owner) => void
}

/** Registro de un propietario con su canal preferido y una o varias mascotas (US_RECEPTIONIST_01). */
export function OwnerFormModal({ onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const [owner, setOwner] = useState<OwnerDraft>({
    national_id: '',
    first_name: '',
    last_name: '',
    email: '',
    phone: '',
    address: '',
    preferred_contact_channel: 'EMAIL',
  })
  const [pets, setPets] = useState<PetDraft[]>([])
  const [ownerErrors, setOwnerErrors] = useState<OwnerErrors>({})
  const [petErrors, setPetErrors] = useState<PetErrors[]>([])

  const save = useMutation({
    mutationFn: () =>
      registerOwner({
        ...owner,
        national_id: owner.national_id.trim(),
        email: owner.email.trim(),
        phone: owner.phone.trim(),
        pets: pets.map(toPetInput),
      }),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: clientsQueryKeys.all })
      onSaved(saved)
    },
    onError: (error) => setOwnerErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof OwnerDraft>(key: K, value: OwnerDraft[K]) =>
    setOwner((current) => ({ ...current, [key]: value }))

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const foundOwner = validateOwner(owner)
    const foundPets = pets.map(validatePet)
    setOwnerErrors(foundOwner)
    setPetErrors(foundPets)
    const valid = Object.keys(foundOwner).length === 0 && foundPets.every((e) => Object.keys(e).length === 0)
    if (valid) save.mutate()
  }

  // Errores de la API que no son de un campo del propietario (p. ej. cédula repetida o una mascota).
  const fieldErrors = save.isError ? apiFieldErrors(save.error) : {}
  const generalError =
    save.isError && !Object.keys(fieldErrors).some((key) => key in owner) ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title="Registrar propietario"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="owner-form" loading={save.isPending}>
            Registrar
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{fieldErrors.pets ?? generalError}</Alert>}
      <Form id="owner-form" onSubmit={onSubmit}>
        <div className="form-row">
          <TextField
            label="Nombre"
            value={owner.first_name}
            onChange={(event) => set('first_name', event.target.value)}
            error={ownerErrors.first_name}
            autoFocus
          />
          <TextField
            label="Apellido"
            value={owner.last_name}
            onChange={(event) => set('last_name', event.target.value)}
            error={ownerErrors.last_name}
          />
        </div>
        <div className="form-row">
          <TextField
            label="Cédula"
            inputMode="numeric"
            value={owner.national_id}
            onChange={(event) => set('national_id', event.target.value)}
            error={ownerErrors.national_id}
          />
          <Select
            label="Canal preferido para avisos"
            options={CHANNEL_OPTIONS}
            value={owner.preferred_contact_channel}
            onChange={(event) => set('preferred_contact_channel', event.target.value as ContactChannel)}
            hint="Por aquí le llegan confirmaciones y recordatorios."
          />
        </div>
        <div className="form-row">
          <TextField
            label={owner.preferred_contact_channel === 'EMAIL' ? 'Correo electrónico' : 'Correo electrónico (opcional)'}
            type="email"
            value={owner.email}
            onChange={(event) => set('email', event.target.value)}
            error={ownerErrors.email}
          />
          <TextField
            label={owner.preferred_contact_channel === 'EMAIL' ? 'Teléfono (opcional)' : 'Teléfono'}
            type="tel"
            value={owner.phone}
            onChange={(event) => set('phone', event.target.value)}
            error={ownerErrors.phone}
          />
        </div>
        <TextField
          label="Dirección (opcional)"
          value={owner.address}
          onChange={(event) => set('address', event.target.value)}
          error={ownerErrors.address}
        />

        {pets.map((pet, index) => (
          <section key={index} className="subform" aria-label={`Mascota ${index + 1}`}>
            <div className="subform-head">
              <strong>Mascota {index + 1}</strong>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setPets(pets.filter((_, i) => i !== index))
                  setPetErrors(petErrors.filter((_, i) => i !== index))
                }}
              >
                Quitar
              </Button>
            </div>
            <PetFields
              value={pet}
              onChange={(value) => setPets(pets.map((item, i) => (i === index ? value : item)))}
              errors={petErrors[index]}
            />
          </section>
        ))}
        <div>
          <Button variant="secondary" icon="plus" onClick={() => setPets([...pets, emptyPet()])}>
            {pets.length === 0 ? 'Agregar mascota' : 'Agregar otra mascota'}
          </Button>
        </div>
      </Form>
    </Modal>
  )
}
