import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useDeferredValue, useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import {
  admitPatient,
  HEALTH_STATUS_LABELS,
  type CageOnMap,
  type HealthStatus,
  type Hospitalization,
} from '../../api/hospitalization'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form, Select, TextArea, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { useOwnerSearch } from '../clients/hooks'
import { hospitalizationQueryKeys } from './hooks'

interface Errors {
  pet?: string
  cage?: string
  initial_status?: string
  admission_reason?: string
}

interface Props {
  /** Jaulas libres donde se puede internar. */
  freeCages: CageOnMap[]
  /** Jaula escogida al hacer clic en el mapa, si la hay. */
  initialCageId?: number
  /** Mascotas que ya están internadas: no se ofrecen. */
  hospitalizedPetIds: Set<string>
  onClose: () => void
  onSaved: (hospitalization: Hospitalization) => void
}

const STATUS_OPTIONS = (Object.keys(HEALTH_STATUS_LABELS) as HealthStatus[]).map((value) => ({
  value,
  label: HEALTH_STATUS_LABELS[value],
}))

/** Internar un paciente en una jaula libre con su estado inicial (FR_44, FR_45, US_VET_05). */
export function AdmissionModal({ freeCages, initialCageId, hospitalizedPetIds, onClose, onSaved }: Props) {
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const deferredSearch = useDeferredValue(search).trim()
  const owners = useOwnerSearch(deferredSearch, 1)
  const [petId, setPetId] = useState('')
  const [cageId, setCageId] = useState(initialCageId ? String(initialCageId) : '')
  const [status, setStatus] = useState<HealthStatus | ''>('')
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const candidates =
    owners.data?.results.flatMap((owner) =>
      owner.pets
        .filter((pet) => pet.status === 'ACTIVE' && !hospitalizedPetIds.has(pet.id))
        .map((pet) => ({
          value: pet.id,
          label: `${pet.name} (${pet.species.species_name}) · ${owner.first_name} ${owner.last_name}, C.C. ${owner.national_id}`,
        })),
    ) ?? []

  const save = useMutation({
    mutationFn: () =>
      admitPatient({
        pet: petId,
        cage: Number(cageId),
        initial_status: status as HealthStatus,
        admission_reason: reason.trim(),
      }),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: hospitalizationQueryKeys.all })
      onSaved(saved)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    if (!petId) found.pet = 'Busca y elige el paciente.'
    if (!cageId) found.cage = 'Elige una jaula libre.'
    if (!status) found.initial_status = 'Indica el estado con el que ingresa.'
    if (!reason.trim()) found.admission_reason = 'Escribe el motivo del ingreso.'
    setErrors(found)
    if (Object.keys(found).length === 0) save.mutate()
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <Modal
      title="Internar paciente"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="admission-form" loading={save.isPending} disabled={freeCages.length === 0}>
            Internar
          </Button>
        </>
      }
    >
      {freeCages.length === 0 ? (
        <Alert tone="warning">No hay jaulas libres. Da de alta a un paciente para liberar una.</Alert>
      ) : (
        <>
          {generalError && <Alert tone="error">{generalError}</Alert>}
          <Form id="admission-form" onSubmit={onSubmit}>
            <TextField
              label="Buscar paciente"
              placeholder="Nombre de la mascota, o nombre o cédula del propietario"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value)
                setPetId('')
              }}
              autoFocus
            />
            {owners.isPending && deferredSearch ? (
              <Spinner label="Buscando…" />
            ) : (
              <Select
                label="Paciente"
                placeholder={
                  !deferredSearch
                    ? 'Escribe arriba para buscar'
                    : candidates.length
                      ? 'Elige el paciente'
                      : 'Sin pacientes disponibles con esa búsqueda'
                }
                options={deferredSearch ? candidates : []}
                value={petId}
                onChange={(event) => setPetId(event.target.value)}
                error={errors.pet}
                disabled={!deferredSearch || candidates.length === 0}
                hint="No aparecen las mascotas inactivas ni las que ya están internadas."
              />
            )}
            <div className="form-row">
              <Select
                label="Jaula"
                placeholder="Elige una libre"
                options={freeCages.map((cage) => ({
                  value: String(cage.id),
                  label: cage.ward_location ? `${cage.cage_code} · ${cage.ward_location}` : cage.cage_code,
                }))}
                value={cageId}
                onChange={(event) => setCageId(event.target.value)}
                error={errors.cage}
              />
              <Select
                label="Estado inicial"
                placeholder="Elige uno"
                options={STATUS_OPTIONS}
                value={status}
                onChange={(event) => setStatus(event.target.value as HealthStatus)}
                error={errors.initial_status}
              />
            </div>
            <TextArea
              label="Motivo del ingreso"
              placeholder="Ej.: gastroenteritis con deshidratación moderada"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              error={errors.admission_reason}
              rows={3}
            />
          </Form>
        </>
      )}
    </Modal>
  )
}
