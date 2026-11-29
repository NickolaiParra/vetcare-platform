import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useDeferredValue, useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import { listStaff, setStaffActive, type StaffFilters, type StaffMember } from '../../api/staff'
import { ROLE_LABELS, ROLES, STAFF_ROLES, type Role } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card } from '../../components/Feedback'
import { Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { PageHeader } from '../../components/PageHeader'
import { StaffFormModal } from './StaffFormModal'

const PAGE_SIZE = 20
const ROLE_FILTER = [...STAFF_ROLES, ROLES.OWNER].map((role) => ({ value: role, label: ROLE_LABELS[role] }))
const STATUS_FILTER = [
  { value: 'true', label: 'Activas' },
  { value: 'false', label: 'Desactivadas' },
]

const formatDate = (value: string | null) =>
  value
    ? new Intl.DateTimeFormat('es-CO', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(value))
    : 'Nunca'

type Dialog = { kind: 'form'; member?: StaffMember } | { kind: 'toggle'; member: StaffMember } | null

/** Gestión del personal: crear, editar, desactivar y reactivar cuentas y asignar roles (US_ADMIN_02). */
export function StaffPage() {
  const currentUser = useCurrentUser()
  const queryClient = useQueryClient()
  const [search, setSearch] = useState('')
  const [role, setRole] = useState<Role | ''>('')
  const [status, setStatus] = useState<'true' | 'false' | ''>('')
  const [page, setPage] = useState(1)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const filters: StaffFilters = { search: useDeferredValue(search).trim(), role, is_active: status, page }
  const staff = useQuery({
    queryKey: ['staff', filters],
    queryFn: () => listStaff(filters),
    placeholderData: keepPreviousData,
  })

  const toggle = useMutation({
    mutationFn: (member: StaffMember) => setStaffActive(member.id, !member.is_active),
    onSuccess: (member) => {
      queryClient.invalidateQueries({ queryKey: ['staff'] })
      setDialog(null)
      setNotice(`La cuenta de ${member.first_name} ${member.last_name} quedó ${member.is_active ? 'activa' : 'desactivada'}.`)
    },
  })

  const changeFilter = (apply: () => void) => {
    apply()
    setPage(1)
  }

  const columns: Column<StaffMember>[] = [
    {
      key: 'name',
      header: 'Nombre',
      render: (member) => (
        <div className="cell-stack">
          <strong>
            {member.first_name} {member.last_name}
          </strong>
          <span className="muted">{member.email}</span>
        </div>
      ),
    },
    {
      key: 'roles',
      header: 'Roles',
      render: (member) => (
        <div className="badge-list">
          {member.roles.map((item) => (
            <Badge key={item} tone="info">
              {ROLE_LABELS[item]}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Estado',
      render: (member) =>
        !member.is_active ? (
          <Badge tone="neutral">Desactivada</Badge>
        ) : member.is_locked ? (
          <Badge tone="warning">Bloqueada</Badge>
        ) : (
          <Badge tone="success">Activa</Badge>
        ),
    },
    { key: 'last_login', header: 'Último acceso', render: (member) => formatDate(member.last_login) },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (member) => (
        <div className="row-actions">
          <Button size="sm" variant="secondary" onClick={() => setDialog({ kind: 'form', member })}>
            Editar
          </Button>
          {member.id !== currentUser?.id && (
            <Button
              size="sm"
              variant={member.is_active ? 'danger' : 'secondary'}
              onClick={() => setDialog({ kind: 'toggle', member })}
            >
              {member.is_active ? 'Desactivar' : 'Activar'}
            </Button>
          )}
        </div>
      ),
    },
  ]

  const total = staff.data?.count ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <>
      <PageHeader
        title="Personal y roles"
        subtitle="Crea las cuentas del equipo, asigna sus roles y desactiva las que ya no se usan."
        actions={
          <Button icon="plus" onClick={() => setDialog({ kind: 'form' })}>
            Nueva cuenta
          </Button>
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
            placeholder="Nombre o correo"
            value={search}
            onChange={(event) => changeFilter(() => setSearch(event.target.value))}
          />
          <Select
            label="Rol"
            placeholder="Todos"
            options={ROLE_FILTER}
            value={role}
            onChange={(event) => changeFilter(() => setRole(event.target.value as Role | ''))}
          />
          <Select
            label="Estado"
            placeholder="Todas"
            options={STATUS_FILTER}
            value={status}
            onChange={(event) => changeFilter(() => setStatus(event.target.value as 'true' | 'false' | ''))}
          />
        </div>

        {staff.isError ? (
          <Alert tone="error">{apiErrorMessage(staff.error)}</Alert>
        ) : (
          <DataTable
            caption="Cuentas del personal"
            columns={columns}
            rows={staff.data?.results}
            rowKey={(member) => member.id}
            loading={staff.isPending}
            emptyMessage="No hay cuentas que coincidan con los filtros."
          />
        )}

        {total > PAGE_SIZE && (
          <div className="pager">
            <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Anterior
            </Button>
            <span className="muted">
              Página {page} de {pages}
            </span>
            <Button size="sm" variant="ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>
              Siguiente
            </Button>
          </div>
        )}
      </Card>

      {dialog?.kind === 'form' && (
        <StaffFormModal
          member={dialog.member}
          onClose={() => setDialog(null)}
          onSaved={(member, created) => {
            setDialog(null)
            setNotice(
              created
                ? `Cuenta creada para ${member.first_name} ${member.last_name}.`
                : `Cambios guardados para ${member.first_name} ${member.last_name}.`,
            )
          }}
        />
      )}

      {dialog?.kind === 'toggle' && (
        <Modal
          title={dialog.member.is_active ? '¿Desactivar esta cuenta?' : '¿Activar esta cuenta?'}
          onClose={() => setDialog(null)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setDialog(null)}>
                Cancelar
              </Button>
              <Button
                variant={dialog.member.is_active ? 'danger' : 'primary'}
                loading={toggle.isPending}
                onClick={() => toggle.mutate(dialog.member)}
              >
                {dialog.member.is_active ? 'Desactivar' : 'Activar'}
              </Button>
            </>
          }
        >
          {toggle.isError && <Alert tone="error">{apiErrorMessage(toggle.error)}</Alert>}
          <p>
            {dialog.member.is_active
              ? `${dialog.member.first_name} ${dialog.member.last_name} no podrá iniciar sesión y se cerrarán sus sesiones abiertas. Su historial se conserva y puedes reactivarla cuando quieras.`
              : `${dialog.member.first_name} ${dialog.member.last_name} podrá volver a iniciar sesión con sus roles actuales.`}
          </p>
        </Modal>
      )}
    </>
  )
}
