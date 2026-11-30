import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import {
  updateInventoryItem,
  updateSupplier,
  type InventoryBatch,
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
  useInventoryItems,
  useInventorySuppliers,
} from './hooks'
import { SupplierFormModal } from './SupplierFormModal'

const ITEM_TYPE_OPTIONS = [
  { value: 'MEDICINE', label: 'Medicamento' },
  { value: 'VACCINE', label: 'Vacuna' },
  { value: 'SUPPLY', label: 'Insumo' },
]

function itemTypeLabel(itemType: InventoryItemType): string {
  return ITEM_TYPE_OPTIONS.find((option) => option.value === itemType)?.label ?? itemType
}

function formatDate(date: string): string {
  const [year, month, day] = date.split('-')
  return `${day}/${month}/${year}`
}

export function InventoryPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const user = useCurrentUser()
  const canManage = Boolean(user?.roles.includes(ROLES.ADMINISTRATOR))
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
      render: (batch) => formatDate(batch.expiration_date),
    },
  ]

  const itemColumns: Column<InventoryItem>[] = [
    { key: 'name', header: 'Ítem' },
    {
      key: 'item_type',
      header: 'Tipo',
      render: (item) => itemTypeLabel(item.item_type),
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

  const inventoryError = batches.error ?? suppliers.error ?? items.error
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
