import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import {
  updateInventoryItem,
  updateSupplier,
  type InventoryBatch,
  type InventoryAlert,
  type ExpiringBatchAlert,
  type InventoryItem,
  type InventoryItemType,
  type Supplier,
} from '../../api/inventory'
import { useCurrentUser } from '../../auth/store'
import { ROLES } from '../../auth/roles'
import { Button } from '../../components/Button'
import { Alert, Badge, Card } from '../../components/Feedback'
import { DataTable, type Column } from '../../components/DataTable'
import { Select, TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { InventoryItemFormModal } from './InventoryItemFormModal'
import {
  inventoryQueryKeys,
  useInventoryBatches,
  useInventoryDashboard,
  useInventoryItems,
  useInventorySuppliers,
} from './hooks'
import { SupplierFormModal } from './SupplierFormModal'

const ITEM_TYPE_OPTIONS = [
  { value: 'MEDICINE', label: 'Medicamento' },
  { value: 'VACCINE', label: 'Vacuna' },
  { value: 'SUPPLY', label: 'Insumo' },
]

/** El lote venció antes de hoy (vence el día indicado, así que ese día aún se usa). */
function isExpired(expirationDate: string): boolean {
  const today = new Date()
  const local = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
  return expirationDate < local
}

function itemTypeLabel(itemType: InventoryItemType): string {
  return ITEM_TYPE_OPTIONS.find((option) => option.value === itemType)?.label ?? itemType
}

function formatDate(date: string): string {
  const [year, month, day] = date.split('-')
  return `${day}/${month}/${year}`
}

function expirationLabel(batch: ExpiringBatchAlert): string {
  const date = formatDate(batch.expiration_date)
  if (batch.days_until_expiration < 0) {
    return `Vencido hace ${Math.abs(batch.days_until_expiration)} días · ${date}`
  }
  if (batch.days_until_expiration === 0) return `Vence hoy · ${date}`
  return `Vence en ${batch.days_until_expiration} días · ${date}`
}

export function InventoryPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const user = useCurrentUser()
  const canManage = Boolean(user?.roles.includes(ROLES.ADMINISTRATOR))
  const dashboard = useInventoryDashboard(canManage)
  const batches = useInventoryBatches()
  const items = useInventoryItems(canManage)
  const suppliers = useInventorySuppliers(canManage)
  const [search, setSearch] = useState('')
  const [itemType, setItemType] = useState('')
  const [supplierModalOpen, setSupplierModalOpen] = useState(false)
  const [supplierToEdit, setSupplierToEdit] = useState<Supplier | undefined>()
  const [itemModalOpen, setItemModalOpen] = useState(false)
  const [itemToEdit, setItemToEdit] = useState<InventoryItem | undefined>()

  const toggleSupplier = useMutation({
    mutationFn: (supplier: Supplier) =>
      updateSupplier(supplier.id, { is_active: !supplier.is_active }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.suppliers }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.batches }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.dashboard }),
      ])
    },
  })
  const toggleItem = useMutation({
    mutationFn: (item: InventoryItem) =>
      updateInventoryItem(item.id, { is_active: !item.is_active }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.items }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.batches }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.dashboard }),
      ])
    },
  })

  const visibleBatches = useMemo(() => {
    const normalizedSearch = search.trim().toLocaleLowerCase()
    return (batches.data ?? []).filter((batch) => {
      if (batch.quantity_remaining <= 0) return false
      if (itemType && batch.item_type !== itemType) return false
      if (!normalizedSearch) return true
      return [batch.item_name, batch.supplier_name, batch.lot_number]
        .join(' ')
        .toLocaleLowerCase()
        .includes(normalizedSearch)
    })
  }, [batches.data, itemType, search])

  const batchColumns: Column<InventoryBatch>[] = [
    {
      key: 'item_name',
      header: 'Ítem',
      render: (batch) => (
        <div className="cell-stack">
          <span>{batch.item_name}</span>
          <span className="muted">
            {itemTypeLabel(batch.item_type)}
            {!batch.item_is_active && ' · Inactivo'}
          </span>
        </div>
      ),
    },
    { key: 'lot_number', header: 'Lote' },
    { key: 'supplier_name', header: 'Proveedor' },
    {
      key: 'quantity_remaining',
      header: 'Existencias',
      align: 'right',
      render: (batch) => batch.quantity_remaining.toLocaleString('es-CO'),
    },
    {
      key: 'minimum_threshold',
      header: 'Umbral mínimo',
      align: 'right',
      render: (batch) => batch.minimum_threshold.toLocaleString('es-CO'),
    },
    {
      key: 'expiration_date',
      header: 'Vencimiento',
      render: (batch) =>
        isExpired(batch.expiration_date) && batch.quantity_remaining > 0 ? (
          <div className="cell-stack">
            <span>{formatDate(batch.expiration_date)}</span>
            <Badge tone="error">Vencido · no se usa</Badge>
          </div>
        ) : (
          formatDate(batch.expiration_date)
        ),
    },
  ]

  const itemColumns: Column<InventoryItem>[] = [
    { key: 'name', header: 'Ítem' },
    {
      key: 'item_type',
      header: 'Tipo',
      render: (item) =>
        item.item_type === 'VACCINE' ? (
          <div className="cell-stack">
            <span>{itemTypeLabel(item.item_type)}</span>
            <span className="muted">
              {item.revaccination_interval_days ? `Cada ${item.revaccination_interval_days} días` : 'Dosis única'}
              {item.target_disease && ` · ${item.target_disease}`}
            </span>
          </div>
        ) : (
          itemTypeLabel(item.item_type)
        ),
    },
    {
      key: 'supplier',
      header: 'Proveedor',
      render: (item) =>
        suppliers.data?.find((supplier) => supplier.id === item.supplier)?.name ??
        `Proveedor ${item.supplier}`,
    },
    {
      key: 'minimum_threshold',
      header: 'Umbral mínimo',
      align: 'right',
    },
    {
      key: 'is_active',
      header: 'Estado',
      render: (item) => (
        <Badge tone={item.is_active ? 'success' : 'neutral'}>
          {item.is_active ? 'Activo' : 'Inactivo'}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (item) => (
        <div className="page-actions">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setItemToEdit(item)
              setItemModalOpen(true)
            }}
          >
            Editar
          </Button>
          <Button
            variant={item.is_active ? 'secondary' : 'primary'}
            size="sm"
            loading={toggleItem.isPending}
            onClick={() => toggleItem.mutate(item)}
          >
            {item.is_active ? 'Desactivar' : 'Activar'}
          </Button>
        </div>
      ),
    },
  ]

  const supplierColumns: Column<Supplier>[] = [
    { key: 'name', header: 'Proveedor' },
    { key: 'contact_name', header: 'Contacto' },
    { key: 'email', header: 'Correo' },
    { key: 'phone', header: 'Teléfono' },
    {
      key: 'is_active',
      header: 'Estado',
      render: (supplier) => (
        <Badge tone={supplier.is_active ? 'success' : 'neutral'}>
          {supplier.is_active ? 'Activo' : 'Inactivo'}
        </Badge>
      ),
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (supplier) => (
        <div className="page-actions">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setSupplierToEdit(supplier)
              setSupplierModalOpen(true)
            }}
          >
            Editar
          </Button>
          <Button
            variant={supplier.is_active ? 'secondary' : 'primary'}
            size="sm"
            loading={toggleSupplier.isPending}
            onClick={() => toggleSupplier.mutate(supplier)}
          >
            {supplier.is_active ? 'Desactivar' : 'Activar'}
          </Button>
        </div>
      ),
    },
  ]

  const alertColumns: Column<InventoryAlert>[] = [
    {
      key: 'alert_type',
      header: 'Alerta',
      render: (alert) => (
        <Badge tone={alert.alert_type === 'LOW_STOCK' ? 'warning' : 'error'}>
          {alert.alert_type === 'LOW_STOCK'
            ? 'Stock bajo'
            : alert.expiration_batch && alert.expiration_batch.days_until_expiration < 0
              ? 'Lote vencido'
              : 'Vencimiento próximo'}
        </Badge>
      ),
    },
    {
      key: 'item_name',
      header: 'Ítem',
      render: (alert) => (
        <div className="cell-stack">
          <span>{alert.item_name}</span>
          <span className="muted">{itemTypeLabel(alert.item_type)}</span>
        </div>
      ),
    },
    {
      key: 'available_quantity',
      header: 'Existencias / umbral',
      align: 'right',
      render: (alert) =>
        `${alert.available_quantity.toLocaleString('es-CO')} / ${alert.minimum_threshold.toLocaleString('es-CO')}`,
    },
    {
      key: 'expiration_batch',
      header: 'Lote y vencimiento',
      render: (alert) =>
        alert.expiration_batch ? (
          <div className="cell-stack">
            <span>{alert.expiration_batch.lot_number}</span>
            <span className="muted">{expirationLabel(alert.expiration_batch)}</span>
          </div>
        ) : (
          '—'
        ),
    },
    {
      key: 'supplier',
      header: 'Proveedor',
      render: (alert) => (
        <div className="cell-stack">
          <span>{alert.supplier.name}</span>
          {alert.supplier.contact_name && (
            <span className="muted">{alert.supplier.contact_name}</span>
          )}
          {alert.supplier.email && <a href={`mailto:${alert.supplier.email}`}>{alert.supplier.email}</a>}
          {alert.supplier.phone && <a href={`tel:${alert.supplier.phone}`}>{alert.supplier.phone}</a>}
        </div>
      ),
    },
    {
      key: 'generated_at',
      header: 'Generada',
      render: (alert) => new Date(alert.generated_at).toLocaleString('es-CO'),
    },
  ]

  const inventoryError = dashboard.error ?? batches.error ?? suppliers.error ?? items.error
  const actionError = toggleSupplier.error ?? toggleItem.error
  const activeSuppliers = suppliers.data?.filter((supplier) => supplier.is_active) ?? []

  return (
    <>
      <PageHeader
        title="Farmacia e inventario"
        subtitle="Consulta las existencias disponibles por lote, proveedor y vencimiento."
        actions={canManage && (
          <Button onClick={() => navigate('/inventario/recepciones')}>
            Registrar compra
          </Button>
        )}
      />
      {inventoryError && <Alert tone="error">{apiErrorMessage(inventoryError)}</Alert>}
      {actionError && <Alert tone="error">{apiErrorMessage(actionError)}</Alert>}

      {canManage && (
        <Card title="Alertas de farmacia">
          <div className="page-actions">
            <Badge tone={dashboard.data?.low_stock_count ? 'warning' : 'success'}>
              Stock bajo: {dashboard.data?.low_stock_count ?? 0}
            </Badge>
            <Badge tone={dashboard.data?.expired_count ? 'error' : 'success'}>
              Vencidos: {dashboard.data?.expired_count ?? 0}
            </Badge>
            <Badge tone={dashboard.data?.expiration_count ? 'warning' : 'success'}>
              Por vencer (30 días): {dashboard.data?.expiration_count ?? 0}
            </Badge>
          </div>
          <p className="muted">
            Los lotes vencidos no se entregan ni cuentan en las existencias disponibles: retíralos del estante. Las
            alertas por vencimiento se actualizan con el comando <code>generate_expiration_alerts</code>.
          </p>
          <DataTable
            columns={alertColumns}
            rows={dashboard.data?.alerts}
            rowKey={(alert) => alert.id}
            loading={dashboard.isPending}
            emptyMessage="No hay alertas abiertas."
            caption="Alertas de stock y vencimiento"
          />
        </Card>
      )}

      <Card title="Existencias por lote y vencimiento">
        <div className="form-row">
          <TextField
            label="Buscar ítem, proveedor o lote"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <Select
            label="Tipo de ítem"
            options={[{ value: '', label: 'Todos los tipos' }, ...ITEM_TYPE_OPTIONS]}
            value={itemType}
            onChange={(event) => setItemType(event.target.value)}
          />
        </div>
        <DataTable
          columns={batchColumns}
          rows={visibleBatches}
          rowKey={(batch) => batch.id}
          loading={batches.isPending}
          emptyMessage="No hay existencias disponibles que coincidan con la búsqueda."
          caption="Existencias disponibles por lote y fecha de vencimiento"
        />
      </Card>

      {canManage && (
        <div className="form-row">
          <Card
            title="Ítems de inventario"
            actions={
              <Button
                size="sm"
                disabled={suppliers.isPending || activeSuppliers.length === 0}
                onClick={() => {
                  setItemToEdit(undefined)
                  setItemModalOpen(true)
                }}
              >
                Nuevo ítem
              </Button>
            }
          >
            {suppliers.data && activeSuppliers.length === 0 && (
              <Alert tone="info">Registra un proveedor activo antes de crear ítems.</Alert>
            )}
            <DataTable
              columns={itemColumns}
              rows={items.data}
              rowKey={(item) => item.id}
              loading={items.isPending}
              emptyMessage="No hay ítems registrados."
            />
          </Card>
          <Card
            title="Proveedores"
            actions={
              <Button
                size="sm"
                onClick={() => {
                  setSupplierToEdit(undefined)
                  setSupplierModalOpen(true)
                }}
              >
                Nuevo proveedor
              </Button>
            }
          >
            <DataTable
              columns={supplierColumns}
              rows={suppliers.data}
              rowKey={(supplier) => supplier.id}
              loading={suppliers.isPending}
              emptyMessage="No hay proveedores registrados."
            />
          </Card>
        </div>
      )}

      {supplierModalOpen && (
        <SupplierFormModal
          key={supplierToEdit?.id ?? 'new'}
          supplier={supplierToEdit}
          onClose={() => setSupplierModalOpen(false)}
        />
      )}
      {itemModalOpen && suppliers.data && (
        <InventoryItemFormModal
          key={itemToEdit?.id ?? 'new'}
          item={itemToEdit}
          suppliers={suppliers.data}
          onClose={() => setItemModalOpen(false)}
        />
      )}
    </>
  )
}
