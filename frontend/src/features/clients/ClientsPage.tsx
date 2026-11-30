import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useDeferredValue, useState } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { setOwnerPortalAccess, type Owner } from '../../api/clients'
import { hasAnyRole, ROLES } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card } from '../../components/Feedback'
import { TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { clientsQueryKeys, useOwnerSearch } from './hooks'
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
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const deferredSearch = useDeferredValue(search).trim()
  const owners = useOwnerSearch(deferredSearch, page)
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState<Owner | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const access = useMutation({
    mutationFn: ({ owner, active }: { owner: Owner; active: boolean }) => setOwnerPortalAccess(owner.id, active),
    onSuccess: (result) => {
      setNotice(result.detail)
      setConfirming(null)
      queryClient.invalidateQueries({ queryKey: clientsQueryKeys.all })
    },
  })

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
      key: 'portal',
      header: 'Portal',
      render: (owner) =>
        !owner.has_portal_account ? (
          <Badge tone="neutral">Sin cuenta</Badge>
        ) : owner.portal_account_active ? (
          <Badge tone="success">Activa</Badge>
        ) : (
          <Badge tone="neutral">Desactivada</Badge>
        ),
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (owner) => (
        <div className="row-actions">
          <Button size="sm" variant="secondary" onClick={() => navigate(`/clientes/${owner.id}`)}>
            Ver
          </Button>
          {canRegister && owner.has_portal_account && (
            <Button
              size="sm"
              variant={owner.portal_account_active ? 'danger' : 'secondary'}
              loading={access.isPending && access.variables?.owner.id === owner.id && !confirming}
              onClick={() =>
                owner.portal_account_active ? setConfirming(owner) : access.mutate({ owner, active: true })
              }
            >
              {owner.portal_account_active ? 'Desactivar' : 'Activar'}
            </Button>
          )}
        </div>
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
      {access.isError && !confirming && <Alert tone="error">{apiErrorMessage(access.error)}</Alert>}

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

      {confirming && (
        <Modal
          title="¿Desactivar esta cuenta?"
          onClose={() => setConfirming(null)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setConfirming(null)}>
                Cancelar
              </Button>
              <Button
                variant="danger"
                loading={access.isPending}
                onClick={() => access.mutate({ owner: confirming, active: false })}
              >
                Desactivar
              </Button>
            </>
          }
        >
          {access.isError && <Alert tone="error">{apiErrorMessage(access.error)}</Alert>}
          <p>
            {confirming.first_name} {confirming.last_name} no podrá iniciar sesión en el portal y se cerrarán sus
            sesiones abiertas. Su ficha, sus mascotas y su historia clínica se conservan, y puedes reactivar la
            cuenta cuando quieras.
          </p>
        </Modal>
      )}

      {registering && (
        <OwnerFormModal
          onClose={() => setRegistering(false)}
          onSaved={(owner) => {
            const pets = owner.pets.length
            const notice =
              `${owner.first_name} ${owner.last_name} quedó registrado` +
              (pets ? ` con ${pets} mascota${pets === 1 ? '' : 's'}.` : '.')
            navigate(`/clientes/${owner.id}`, { state: { notice } })
          }}
        />
      )}
    </>
  )
}
