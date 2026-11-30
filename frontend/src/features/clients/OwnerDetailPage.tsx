import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import {
  CONTACT_CHANNEL_LABELS,
  inviteOwner,
  PET_STATUS_LABELS,
  setOwnerPortalAccess,
  type Pet,
} from '../../api/clients'
import { hasAnyRole, ROLES } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { formatDate, petAge } from './format'
import { clientsQueryKeys, useOwner } from './hooks'
import { PetFormModal } from './PetFormModal'

const REGISTRATION_ROLES = [ROLES.RECEPTIONIST, ROLES.ADMINISTRATOR]
// Solo el veterinario y el asistente ven datos clínicos (FR_21).
const CLINICAL_ROLES = [ROLES.VETERINARIAN, ROLES.ASSISTANT]

/** Detalle de un propietario con sus mascotas (US_RECEPTIONIST_01, US_RECEPTIONIST_03). */
export function OwnerDetailPage() {
  const { ownerId = '' } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const user = useCurrentUser()
  const owner = useOwner(ownerId)
  const [addingPet, setAddingPet] = useState(false)
  const invite = useMutation({ mutationFn: () => inviteOwner(ownerId), onSuccess: (data) => setNotice(data.detail) })
  const [notice, setNotice] = useState<string | null>((location.state as { notice?: string } | null)?.notice ?? null)
  const queryClient = useQueryClient()
  const [confirmingAccess, setConfirmingAccess] = useState(false)
  const access = useMutation({
    mutationFn: (active: boolean) => setOwnerPortalAccess(ownerId, active),
    onSuccess: (result) => {
      setNotice(result.detail)
      setConfirmingAccess(false)
      queryClient.invalidateQueries({ queryKey: clientsQueryKeys.owner(ownerId) })
    },
  })

  if (owner.isPending) return <Spinner />
  if (owner.isError) {
    return (
      <>
        <PageHeader title="Propietario" />
        <Alert tone="error">{apiErrorMessage(owner.error, 'No se encontró el propietario.')}</Alert>
      </>
    )
  }

  const data = owner.data
  const canRegister = Boolean(user && hasAnyRole(user.roles, REGISTRATION_ROLES))
  const canSeeHistory = Boolean(user && hasAnyRole(user.roles, CLINICAL_ROLES))

  const columns: Column<Pet>[] = [
    {
      key: 'name',
      header: 'Mascota',
      render: (pet) => (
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
      key: 'age',
      header: 'Edad y sexo',
      render: (pet) => (
        <div className="cell-stack">
          <span>{petAge(pet.date_of_birth)}</span>
          <span className="muted">{pet.gender || 'Sexo sin indicar'}</span>
        </div>
      ),
    },
    { key: 'weight', header: 'Peso', render: (pet) => (pet.current_weight ? `${pet.current_weight} kg` : '—') },
    {
      key: 'allergies',
      header: 'Alergias',
      render: (pet) =>
        pet.allergies ? <Badge tone="warning">{pet.allergies}</Badge> : <span className="muted">Ninguna</span>,
    },
    {
      key: 'status',
      header: 'Estado',
      render: (pet) => (
        <Badge tone={pet.status === 'ACTIVE' ? 'success' : 'neutral'}>{PET_STATUS_LABELS[pet.status]}</Badge>
      ),
    },
    ...(canSeeHistory
      ? [
          {
            key: 'actions',
            header: 'Acciones',
            align: 'right' as const,
            render: (pet: Pet) => (
              <Button size="sm" variant="secondary" onClick={() => navigate(`/historias/mascota/${pet.id}`)}>
                Historia clínica
              </Button>
            ),
          },
        ]
      : []),
  ]

  return (
    <>
      <PageHeader
        title={
          <>
            {data.first_name} <em>{data.last_name}</em>
          </>
        }
        subtitle={`C.C. ${data.national_id} · Cliente desde el ${formatDate(data.created_at)}`}
        actions={
          <Button variant="ghost" onClick={() => navigate('/clientes')}>
            Volver a la búsqueda
          </Button>
        }
      />

      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}

      <Card title="Datos de contacto">
        <dl className="info-grid">
          <div>
            <dt>Teléfono</dt>
            <dd>{data.phone || '—'}</dd>
          </div>
          <div>
            <dt>Correo</dt>
            <dd>{data.email || '—'}</dd>
          </div>
          <div>
            <dt>Dirección</dt>
            <dd>{data.address || '—'}</dd>
          </div>
          <div>
            <dt>Canal preferido</dt>
            <dd>{CONTACT_CHANNEL_LABELS[data.preferred_contact_channel]}</dd>
          </div>
          <div>
            <dt>Portal del propietario</dt>
            <dd>
              {data.has_portal_account ? (
                <span className="badge-list">
                  {data.portal_account_active ? (
                    <Badge tone="success">Cuenta activa</Badge>
                  ) : (
                    <Badge tone="neutral">Acceso desactivado</Badge>
                  )}
                  {canRegister && (
                    <Button
                      size="sm"
                      variant={data.portal_account_active ? 'danger' : 'secondary'}
                      loading={access.isPending && !confirmingAccess}
                      onClick={() =>
                        data.portal_account_active ? setConfirmingAccess(true) : access.mutate(true)
                      }
                    >
                      {data.portal_account_active ? 'Desactivar acceso' : 'Reactivar acceso'}
                    </Button>
                  )}
                </span>
              ) : (
                <span className="badge-list">
                  <Badge tone="neutral">Sin cuenta</Badge>
                  {canRegister && data.email && (
                    <Button size="sm" variant="secondary" loading={invite.isPending} onClick={() => invite.mutate()}>
                      {invite.isSuccess ? 'Reenviar invitación' : 'Enviar invitación'}
                    </Button>
                  )}
                </span>
              )}
            </dd>
          </div>
        </dl>
        {canRegister && !data.has_portal_account && !data.email && (
          <p className="muted">Para invitarlo al portal, el propietario necesita un correo registrado.</p>
        )}
        {invite.isError && <Alert tone="error">{apiErrorMessage(invite.error)}</Alert>}
        {access.isError && !confirmingAccess && <Alert tone="error">{apiErrorMessage(access.error)}</Alert>}
      </Card>

      {confirmingAccess && (
        <Modal
          title="¿Desactivar el acceso al portal?"
          onClose={() => setConfirmingAccess(false)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setConfirmingAccess(false)}>
                Cancelar
              </Button>
              <Button variant="danger" loading={access.isPending} onClick={() => access.mutate(false)}>
                Desactivar acceso
              </Button>
            </>
          }
        >
          {access.isError && <Alert tone="error">{apiErrorMessage(access.error)}</Alert>}
          <p>
            {data.first_name} {data.last_name} no podrá iniciar sesión en el portal y se cerrarán sus sesiones
            abiertas. Su ficha, sus mascotas y su historia clínica se conservan, y puedes reactivar el acceso
            cuando quieras.
          </p>
        </Modal>
      )}

      <Card
        title={`Mascotas (${data.pets.length})`}
        actions={
          canRegister && (
            <Button size="sm" icon="plus" onClick={() => setAddingPet(true)}>
              Agregar mascota
            </Button>
          )
        }
      >
        <DataTable
          caption={`Mascotas de ${data.first_name} ${data.last_name}`}
          columns={columns}
          rows={data.pets}
          rowKey={(pet) => pet.id}
          emptyMessage="Este propietario aún no tiene mascotas registradas."
        />
      </Card>

      {addingPet && (
        <PetFormModal
          owner={data}
          onClose={() => setAddingPet(false)}
          onSaved={(pet) => {
            setAddingPet(false)
            setNotice(`${pet.name} quedó registrada a nombre de ${data.first_name} ${data.last_name}.`)
          }}
        />
      )}
    </>
  )
}
