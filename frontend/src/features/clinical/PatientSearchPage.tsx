import { useDeferredValue, useState } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import type { Owner, Pet } from '../../api/clients'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { useOwnerSearch } from '../clients/hooks'

interface PatientRow {
  pet: Pet
  owner: Owner
}

/** Historias clínicas: buscar al paciente para abrir su historial (FR_24, FR_25). */
export function PatientSearchPage() {
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const deferredSearch = useDeferredValue(search).trim()
  const owners = useOwnerSearch(deferredSearch, 1)

  const rows: PatientRow[] | undefined = owners.data?.results.flatMap((owner) =>
    owner.pets.map((pet) => ({ pet, owner })),
  )

  const columns: Column<PatientRow>[] = [
    {
      key: 'pet',
      header: 'Paciente',
      render: ({ pet }) => (
        <div className="cell-stack">
          <strong>{pet.name}</strong>
          <span className="muted">
            {pet.species.species_name}
            {pet.breed && ` · ${pet.breed}`}
          </span>
        </div>
      ),
    },
    {
      key: 'owner',
      header: 'Propietario',
      render: ({ owner }) => (
        <div className="cell-stack">
          <span>
            {owner.first_name} {owner.last_name}
          </span>
          <span className="muted">C.C. {owner.national_id}</span>
        </div>
      ),
    },
    {
      key: 'allergies',
      header: 'Alergias',
      render: ({ pet }) =>
        pet.allergies ? <Badge tone="warning">{pet.allergies}</Badge> : <span className="muted">Ninguna</span>,
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: ({ pet }) => (
        <Button size="sm" variant="secondary" onClick={() => navigate(`/historias/mascota/${pet.id}`)}>
          Ver historia
        </Button>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title="Historias clínicas"
        subtitle="Busca al paciente por su nombre, o por el nombre o la cédula del propietario."
      />
      <Card>
        <div className="filters">
          <TextField
            label="Buscar paciente"
            placeholder="Ej.: Max, Laura Gómez o 1020304050"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            hint="No importan las mayúsculas ni las tildes."
            autoFocus
          />
        </div>
        {owners.isError ? (
          <Alert tone="error">{apiErrorMessage(owners.error)}</Alert>
        ) : (
          <DataTable
            caption="Pacientes encontrados"
            columns={columns}
            rows={rows}
            rowKey={({ pet }) => pet.id}
            loading={owners.isPending}
            emptyMessage={
              deferredSearch ? `No hay pacientes que coincidan con "${deferredSearch}".` : 'Aún no hay pacientes registrados.'
            }
          />
        )}
        {(owners.data?.count ?? 0) > (owners.data?.results.length ?? 0) && (
          <p className="muted">Se muestran los primeros resultados. Escribe más para afinar la búsqueda.</p>
        )}
      </Card>
    </>
  )
}
