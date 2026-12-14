import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import type { StockConsumption } from '../../api/inventory'
import { registerManualConsumption } from '../../api/inventory'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Card } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { useManualConsumptions, useStockItems } from './hooks'

const TYPE_LABEL = { SUPPLY: 'Insumo', MEDICINE: 'Medicamento', VACCINE: 'Vacuna' } as const

type Errors = Partial<Record<'item' | 'quantity' | 'notes', string>>

const columns: Column<StockConsumption>[] = [
  { key: 'when', header: 'Fecha', render: (row) => formatDateTime(row.consumed_at) },
  {
    key: 'item',
    header: 'Ítem',
    render: (row) => (
      <div className="cell-stack">
        <strong>{row.item_name}</strong>
        <span className="muted">Lote {row.lot_number}</span>
      </div>
    ),
  },
  { key: 'quantity', header: 'Cantidad', align: 'right', render: (row) => row.quantity.toLocaleString('es-CO') },
  { key: 'notes', header: 'Uso', render: (row) => row.notes || <span className="muted">—</span> },
  { key: 'consumed_by', header: 'Registró' },
]

/**
 * Consumo de insumos (veterinario y asistente): lo que se gasta en la atención y no va en una
 * receta, como jeringas, gasas o un medicamento aplicado en la clínica. Se descuenta del lote que
 * vence primero, sin tocar los vencidos (BR_29).
 */
export function SuppliesPage() {
  const queryClient = useQueryClient()
  const stock = useStockItems()
  const recent = useManualConsumptions()
  const [item, setItem] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const [notice, setNotice] = useState<string | null>(null)

  const chosen = stock.data?.find((entry) => entry.id === item)
  const options = (stock.data ?? [])
    .filter((entry) => entry.available > 0)
    .map((entry) => ({
      value: entry.id,
      label: `${entry.name} (${TYPE_LABEL[entry.item_type]}) · ${entry.available} disp.`,
    }))

  const save = useMutation({
    mutationFn: () => registerManualConsumption({ item, quantity: Number(quantity), notes: notes.trim() }),
    onSuccess: (rows) => {
      const total = rows.reduce((sum, row) => sum + row.quantity, 0)
      setNotice(`Se descontaron ${total} de ${rows[0]?.item_name ?? 'el ítem'}.`)
      setItem('')
      setQuantity('1')
      setNotes('')
      queryClient.invalidateQueries({ queryKey: ['inventory'] })
    },
    onError: (error) => {
      setErrors(apiFieldErrors(error) as Errors)
      queryClient.invalidateQueries({ queryKey: ['inventory', 'stock'] })
    },
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: Errors = {}
    const amount = Number(quantity)
    if (!item) found.item = 'Elige el insumo.'
    if (!Number.isInteger(amount) || amount < 1) found.quantity = 'Escribe una cantidad entera mayor que 0.'
    else if (chosen && amount > chosen.available) found.quantity = `Solo hay ${chosen.available} disponibles.`
    setErrors(found)
    setNotice(null)
    save.reset()
    if (Object.keys(found).length === 0) save.mutate()
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null

  return (
    <>
      <PageHeader
        title="Consumo de insumos"
        subtitle="Registra lo que se gasta en la atención y no va en una receta. Las recetas y las vacunas se descuentan solas."
      />
      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}

      <Card title="Registrar consumo">
        {generalError && <Alert tone="error">{generalError}</Alert>}
        {stock.isError && <Alert tone="error">{apiErrorMessage(stock.error)}</Alert>}
        <Form onSubmit={onSubmit}>
          <div className="form-row">
            <Select
              label="Insumo o medicamento"
              placeholder={stock.isPending ? 'Cargando…' : 'Elige…'}
              options={options}
              value={item}
              onChange={(event) => setItem(event.target.value)}
              error={errors.item}
              hint="Solo se cuentan los lotes sin vencer."
            />
            <TextField
              label="Cantidad"
              type="number"
              min={1}
              step={1}
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
              error={errors.quantity}
            />
          </div>
          <TextField
            label="Uso (opcional)"
            placeholder="Curación de Max"
            maxLength={100}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            error={errors.notes}
          />
          <div className="page-actions">
            <Button type="submit" loading={save.isPending}>
              Registrar consumo
            </Button>
          </div>
        </Form>
      </Card>

      <Card title="Últimos consumos">
        {recent.isError ? (
          <Alert tone="error">{apiErrorMessage(recent.error)}</Alert>
        ) : (
          <DataTable
            caption="Últimos consumos de insumos"
            columns={columns}
            rows={recent.data}
            rowKey={(row) => row.id}
            loading={recent.isPending}
            emptyMessage="Aún no hay consumos registrados."
          />
        )}
      </Card>
    </>
  )
}
