import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import {
  createInventoryItem,
  updateInventoryItem,
  type InventoryItem,
  type InventoryItemInput,
  type InventoryItemType,
  type Supplier,
} from '../../api/inventory'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'
import { inventoryQueryKeys } from './hooks'

interface Props {
  item?: InventoryItem
  suppliers: Supplier[]
  onClose: () => void
}

interface Draft {
  name: string
  item_type: InventoryItemType
  sku: string
  minimum_threshold: string
  supplier: string
  revaccination_interval_days: string
  target_disease: string
}

const ITEM_TYPE_OPTIONS = [
  { value: 'MEDICINE', label: 'Medicamento' },
  { value: 'VACCINE', label: 'Vacuna' },
  { value: 'SUPPLY', label: 'Insumo' },
]

export function InventoryItemFormModal({ item, suppliers, onClose }: Props) {
  const queryClient = useQueryClient()
  const [input, setInput] = useState<Draft>({
    name: item?.name ?? '',
    item_type: item?.item_type ?? 'MEDICINE',
    sku: item?.sku ?? '',
    minimum_threshold: String(item?.minimum_threshold ?? 0),
    supplier: item ? String(item.supplier) : '',
    revaccination_interval_days: item?.revaccination_interval_days ? String(item.revaccination_interval_days) : '',
    target_disease: item?.target_disease ?? '',
  })
  const isVaccine = input.item_type === 'VACCINE'
  const [errors, setErrors] = useState<Record<string, string>>({})
  const creating = !item
  const supplierOptions = suppliers
    .filter((supplier) => supplier.is_active || supplier.id === item?.supplier)
    .map((supplier) => ({
      value: String(supplier.id),
      label: supplier.is_active ? supplier.name : `${supplier.name} (inactivo)`,
    }))

  const save = useMutation({
    mutationFn: (data: InventoryItemInput) =>
      item ? updateInventoryItem(item.id, data) : createInventoryItem(data),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.items }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.batches }),
        queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.dashboard }),
      ])
      onClose()
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setErrors({})
    const threshold = Number(input.minimum_threshold)
    const validationErrors: Record<string, string> = {}
    if (!input.name.trim()) validationErrors.name = 'Escribe el nombre del ítem.'
    if (!input.supplier) validationErrors.supplier = 'Selecciona un proveedor.'
    if (!Number.isInteger(threshold) || threshold < 0) {
      validationErrors.minimum_threshold = 'Escribe un umbral igual o mayor que cero.'
    }
    const interval = input.revaccination_interval_days.trim()
    if (isVaccine && interval && !(Number.isInteger(Number(interval)) && Number(interval) >= 1)) {
      validationErrors.revaccination_interval_days = 'Escribe un número de días mayor que cero, o déjalo vacío.'
    }
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors)
      return
    }

    save.mutate({
      name: input.name.trim(),
      item_type: input.item_type,
      sku: input.sku.trim(),
      minimum_threshold: threshold,
      supplier: Number(input.supplier),
      // Datos de la vacuna (T39): con ellos se calcula la próxima dosis al aplicarla.
      ...(isVaccine && {
        revaccination_interval_days: interval ? Number(interval) : null,
        target_disease: input.target_disease.trim(),
      }),
    })
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0
      ? apiErrorMessage(save.error)
      : null

  return (
    <Modal
      title={creating ? 'Nuevo ítem de inventario' : 'Editar ítem de inventario'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="inventory-item-form" loading={save.isPending}>
            {creating ? 'Crear ítem' : 'Guardar cambios'}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="inventory-item-form" onSubmit={submit}>
        <TextField
          label="Nombre"
          value={input.name}
          onChange={(event) => set('name', event.target.value)}
          error={errors.name}
          maxLength={150}
          autoFocus
        />
        <div className="form-row">
          <Select
            label="Tipo"
            options={ITEM_TYPE_OPTIONS}
            value={input.item_type}
            onChange={(event) => set('item_type', event.target.value as InventoryItemType)}
          />
          <TextField
            label="Código SKU (opcional)"
            value={input.sku}
            onChange={(event) => set('sku', event.target.value)}
            error={errors.sku}
            maxLength={50}
          />
        </div>
        <div className="form-row">
          <TextField
            label="Umbral mínimo"
            type="number"
            min={0}
            step={1}
            value={input.minimum_threshold}
            onChange={(event) => set('minimum_threshold', event.target.value)}
            error={errors.minimum_threshold}
          />
          <Select
            label="Proveedor"
            options={supplierOptions}
            placeholder={
              supplierOptions.length > 0
                ? 'Selecciona un proveedor'
                : 'No hay proveedores activos'
            }
            value={input.supplier}
            onChange={(event) => set('supplier', event.target.value)}
            error={errors.supplier}
            disabled={supplierOptions.length === 0}
          />
        </div>
        {isVaccine && (
          <div className="form-row">
            <TextField
              label="Repetir cada (días)"
              type="number"
              min={1}
              step={1}
              value={input.revaccination_interval_days}
              onChange={(event) => set('revaccination_interval_days', event.target.value)}
              error={errors.revaccination_interval_days}
              hint="Ej.: 365 para una vacuna anual. Vacío si es de dosis única."
            />
            <TextField
              label="Enfermedad que previene (opcional)"
              placeholder="Ej.: Rabia"
              value={input.target_disease}
              onChange={(event) => set('target_disease', event.target.value)}
              error={errors.target_disease}
              maxLength={100}
            />
          </div>
        )}
      </Form>
    </Modal>
  )
}
