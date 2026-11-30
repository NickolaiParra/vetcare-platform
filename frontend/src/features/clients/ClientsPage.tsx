import { useDeferredValue, useState } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import type { Owner } from '../../api/clients'
import { hasAnyRole, ROLES } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { useOwnerSearch } from './hooks'
import { OwnerFormModal } from './OwnerFormModal'

const PAGE_SIZE = 20
// Registrar propietarios es de recepción y administración (US_RECEPTIONIST_01, igual que la API).
const REGISTRATION_ROLES = [ROLES.RECEPTIONIST, ROLES.ADMINISTRATOR]

/** Clientes y pacientes: búsqueda de propietarios y sus mascotas (US_RECEPTIONIST_03). */
export function ClientsPage() {
  const navigate = useNavigate()
  const user = useCurrentUser()
  const canRegister = Boolean(user && hasAnyRole(user.roles, REGISTRATION_ROLES))
  const [registering, setRegistering] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const deferredSearch = useDeferredValue(search).trim()
  const owners = useOwnerSearch(deferredSearch, page)

  const columns: Column<Owner>[] = [
    {
      key: 'name',
      header: 'Propietario',
      render: (owner) => (
        <div className="cell-stack">
          <strong>
            {owner.first_name} {owner.last_name}
          </strong>
          <span className="muted">C.C. {owner.national_id}</span>
        </div>
      ),
    },
    {
      key: 'contact',
      header: 'Contacto',
      render: (owner) => (
        <div className="cell-stack">
          <span>{owner.phone || '—'}</span>
          <span className="muted">{owner.email || 'Sin correo'}</span>
        </div>
      ),
    },
    {
      key: 'pets',
      header: 'Mascotas',
      render: (owner) =>
        owner.pets.length === 0 ? (
          <span className="muted">Sin mascotas</span>
        ) : (
          <div className="badge-list">
            {owner.pets.map((pet) => (
              <Badge key={pet.id} tone="info">
                {pet.name} · {pet.species.species_name}
              </Badge>
            ))}
          </div>
        ),
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (owner) => (
        <Button size="sm" variant="secondary" onClick={() => navigate(`/clientes/${owner.id}`)}>
          Ver
        </Button>
      ),
    },
  ]

  const total = owners.data?.count ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <>
      <PageHeader
        title="Clientes y pacientes"
        subtitle="Busca propietarios por nombre, cédula o nombre de su mascota."
        actions={
          canRegister && (
            <Button icon="plus" onClick={() => setRegistering(true)}>
              Registrar propietario
            </Button>
          )
        }
      />

      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}

      <Card>
        <div className="filters">
          <TextField
            label="Buscar"
            placeholder="Ej.: Laura Gómez, 1020304050 o Max"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value)
              setPage(1)
            }}
            hint="No importan las mayúsculas ni las tildes."
            autoFocus
          />
        </div>

        {owners.isError ? (
          <Alert tone="error">{apiErrorMessage(owners.error)}</Alert>
        ) : (
          <DataTable
            caption="Propietarios encontrados"
            columns={columns}
            rows={owners.data?.results}
            rowKey={(owner) => owner.id}
            loading={owners.isPending}
            emptyMessage={
              deferredSearch ? `No hay propietarios que coincidan con "${deferredSearch}".` : 'Aún no hay propietarios registrados.'
            }
          />
        )}

        {total > PAGE_SIZE && (
          <div className="pager">
            <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Anterior
            </Button>
            <span className="muted">
              Página {page} de {pages} · {total} propietarios
            </span>
            <Button size="sm" variant="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>
              Siguiente
            </Button>
          </div>
        )}
      </Card>

      {registering && (
        <OwnerFormModal
          onClose={() => setRegistering(false)}
          onSaved={(owner) => {
            setRegistering(false)
            const pets = owner.pets.length
            setNotice(
              `${owner.first_name} ${owner.last_name} quedó registrado` +
                (pets ? ` con ${pets} mascota${pets === 1 ? '' : 's'}.` : '.'),
            )
            setSearch(owner.national_id)
          }}
        />
      )}
    </>
  )
}
