import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import {
  apiErrorMessage,
  apiFieldErrors,
} from '../../api/client'
import {
  createPurchaseReceipt,
  listPurchaseReceipts,
  type InventoryItem,
  type PurchaseReceipt,
  type Supplier,
} from '../../api/inventory'
import { Button } from '../../components/Button'
import { Alert, Card, Spinner } from '../../components/Feedback'
import { DataTable, type Column } from '../../components/DataTable'
import { Form, Select, TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import {
  inventoryQueryKeys,
  useInventoryItems,
  useInventorySuppliers,
} from './hooks'

interface ReceiptLineDraft {
  item: string
  lot_number: string
  expiration_date: string
  quantity_received: string
}

function emptyLine(): ReceiptLineDraft {
  return { item: '', lot_number: '', expiration_date: '', quantity_received: '1' }
}

function itemTypeLabel(itemType: InventoryItem['item_type']): string {
  if (itemType === 'MEDICINE') return 'Medicamento'
  if (itemType === 'VACCINE') return 'Vacuna'
  return 'Insumo'
}

export function PurchaseReceiptPage() {
  const queryClient = useQueryClient()
  const suppliers = useInventorySuppliers()
  const items = useInventoryItems()
  const receipts = useQuery({
    queryKey: ['inventory', 'receipts'],
    queryFn: listPurchaseReceipts,
  })
  const [supplierId, setSupplierId] = useState('')
  const [receiptNumber, setReceiptNumber] = useState('')
  const [notes, setNotes] = useState('')
  const [lines, setLines] = useState<ReceiptLineDraft[]>([emptyLine()])
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [success, setSuccess] = useState('')

  const save = useMutation({
    mutationFn: createPurchaseReceipt,
    onSuccess: async (receipt) => {
      await queryClient.invalidateQueries({ queryKey: ['inventory', 'receipts'] })
      await queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.items })
      await queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.batches })
      await queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.dashboard })
      setSuccess(
        `Recepción ${receipt.receipt_number} registrada con ${receipt.batches.length} lotes.`,
      )
      setSupplierId('')
      setReceiptNumber('')
      setNotes('')
      setLines([emptyLine()])
      setErrors({})
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const supplierOptions =
    suppliers.data?.filter((supplier: Supplier) => supplier.is_active).map((supplier: Supplier) => ({
      value: String(supplier.id),
      label: supplier.name,
    })) ?? []
  const itemOptions =
    items.data
      ?.filter((item) => item.is_active && item.supplier === Number(supplierId))
      .map((item) => ({
        value: item.id,
        label: `${item.name} · ${itemTypeLabel(item.item_type)}`,
      })) ?? []

  const updateLine = (index: number, field: keyof ReceiptLineDraft, value: string) => {
    setLines((current) =>
      current.map((line, lineIndex) =>
        lineIndex === index ? { ...line, [field]: value } : line,
      ),
    )
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSuccess('')
    setErrors({})

    const found: Record<string, string> = {}
    if (!supplierId) found.supplier = 'Seleccione un proveedor.'
    if (!receiptNumber.trim()) found.receipt_number = 'Ingrese el número de la factura o recepción.'
    if (
      lines.some(
        (line) =>
          !line.item ||
          !line.lot_number.trim() ||
          !line.expiration_date ||
          Number(line.quantity_received) < 1,
      )
    ) {
      found.items = 'Complete el ítem, lote, vencimiento y cantidad de cada línea.'
    }

    if (Object.keys(found).length > 0) {
      setErrors(found)
      return
    }

    save.mutate({
      supplier: Number(supplierId),
      receipt_number: receiptNumber.trim(),
      notes: notes.trim(),
      items: lines.map((line) => ({
        item: line.item,
        lot_number: line.lot_number.trim(),
        expiration_date: line.expiration_date,
        quantity_received: Number(line.quantity_received),
      })),
    })
  }

  const generalError = save.isError ? apiErrorMessage(save.error) : null
  const receiptColumns: Column<PurchaseReceipt>[] = [
    { key: 'receipt_number', header: 'Número' },
    {
      key: 'supplier',
      header: 'Proveedor',
      render: (receipt) =>
        suppliers.data?.find((supplier) => supplier.id === receipt.supplier)?.name ??
        `Proveedor ${receipt.supplier}`,
    },
    {
      key: 'received_at',
      header: 'Fecha',
      render: (receipt) => new Date(receipt.received_at).toLocaleString('es-CO'),
    },
    {
      key: 'batches',
      header: 'Lotes recibidos',
      render: (receipt) => (
        <ul>
          {receipt.batches.map((batch) => (
            <li key={batch.id}>
              {batch.item_name} · lote {batch.lot_number} · {batch.quantity_received} unidades ·
              vence {batch.expiration_date}
            </li>
          ))}
        </ul>
      ),
    },
  ]

  const catalogError = suppliers.error ?? items.error
  return (
    <>
      <PageHeader
        title="Recepción de compras"
        subtitle="Registra las entradas de inventario por proveedor, producto y lote."
      />
      {success && <Alert tone="success">{success}</Alert>}
      {catalogError && <Alert tone="error">{apiErrorMessage(catalogError)}</Alert>}
      {generalError && <Alert tone="error">{generalError}</Alert>}

      <Form onSubmit={submit}>
        <Card title="Datos de la recepción">
          <div className="form-row">
            <Select
              label="Proveedor"
              options={supplierOptions}
              placeholder={
                suppliers.data && supplierOptions.length === 0
                  ? 'No hay proveedores registrados'
                  : 'Selecciona un proveedor'
              }
              value={supplierId}
              onChange={(event) => {
                setSupplierId(event.target.value)
                setLines((current) => current.map((line) => ({ ...line, item: '' })))
              }}
              error={errors.supplier}
              disabled={suppliers.isPending}
            />
            <TextField
              label="Número de factura o recepción"
              value={receiptNumber}
              onChange={(event) => setReceiptNumber(event.target.value)}
              error={errors.receipt_number}
              maxLength={100}
            />
          </div>
          <TextField
            label="Observaciones (opcional)"
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </Card>

        <Card
          title="Ítems recibidos"
          actions={
            <Button
              type="button"
              variant="secondary"
              onClick={() => setLines((current) => [...current, emptyLine()])}
            >
              Agregar ítem
            </Button>
          }
        >
          {errors.items && <Alert tone="error">{errors.items}</Alert>}
          {supplierId && items.data && itemOptions.length === 0 && (
            <Alert tone="info">
              Este proveedor no tiene ítems activos. Créalos primero y vincúlalos a este proveedor.
            </Alert>
          )}
          {lines.map((line, index) => (
            <div className="form-row" key={index}>
              <Select
                label="Ítem"
                options={itemOptions}
                placeholder={
                  !supplierId
                    ? 'Selecciona primero un proveedor'
                    : itemOptions.length === 0
                      ? 'Sin ítems para este proveedor'
                      : 'Selecciona un ítem'
                }
                value={line.item}
                onChange={(event) => updateLine(index, 'item', event.target.value)}
                disabled={!supplierId || items.isPending}
              />
              <TextField
                label="Número de lote"
                value={line.lot_number}
                onChange={(event) => updateLine(index, 'lot_number', event.target.value)}
                maxLength={100}
              />
              <TextField
                label="Fecha de vencimiento"
                type="date"
                value={line.expiration_date}
                onChange={(event) => updateLine(index, 'expiration_date', event.target.value)}
              />
              <TextField
                label="Cantidad"
                type="number"
                min={1}
                value={line.quantity_received}
                onChange={(event) => updateLine(index, 'quantity_received', event.target.value)}
              />
              {lines.length > 1 && (
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() =>
                    setLines((current) => current.filter((_, lineIndex) => lineIndex !== index))
                  }
                >
                  Quitar
                </Button>
              )}
            </div>
          ))}
        </Card>

        <div className="page-actions">
          <Button type="submit" loading={save.isPending} disabled={!suppliers.data || !items.data}>
            Registrar recepción
          </Button>
        </div>
      </Form>

      <Card title="Recepciones recientes">
        {receipts.error && <Alert tone="error">{apiErrorMessage(receipts.error)}</Alert>}
        <DataTable
          columns={receiptColumns}
          rows={receipts.data?.results}
          rowKey={(receipt) => receipt.id}
          loading={receipts.isPending}
          emptyMessage="Aún no hay recepciones registradas."
        />
      </Card>
      {(suppliers.isPending || items.isPending) && <Spinner label="Cargando catálogos…" />}
    </>
  )
}
