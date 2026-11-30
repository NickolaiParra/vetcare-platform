import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { addPet, type Owner, type Pet } from '../../api/clients'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { clientsQueryKeys } from './hooks'
import { emptyPet, toPetInput, validatePet, type PetErrors } from './pet'
import { PetFields } from './PetFields'

interface Props {
  owner: Owner
  onClose: () => void
  onSaved: (pet: Pet) => void
}

/** Vincula una mascota nueva a un propietario ya registrado (FR_18, BR_08). */
export function PetFormModal({ owner, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const [pet, setPet] = useState(emptyPet())
  const [errors, setErrors] = useState<PetErrors>({})

  const save = useMutation({
    mutationFn: () => addPet(owner.id, toPetInput(pet)),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: clientsQueryKeys.all })
      onSaved(saved)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validatePet(pet)
    setErrors(found)
    if (Object.keys(found).length === 0) save.mutate()
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title={`Nueva mascota de ${owner.first_name} ${owner.last_name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="pet-form" loading={save.isPending}>
            Agregar mascota
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="pet-form" onSubmit={onSubmit}>
        <PetFields value={pet} onChange={setPet} errors={errors} />
      </Form>
    </Modal>
  )
}
