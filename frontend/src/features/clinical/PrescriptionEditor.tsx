import type { StockItem } from '../../api/inventory'
import { Button } from '../../components/Button'
import { Alert, Card, Spinner } from '../../components/Feedback'
import { Select, TextField } from '../../components/Form'
import { emptyPrescription, type PrescriptionDraft, type PrescriptionErrors } from './prescription'

interface Props {
  lines: PrescriptionDraft[]
  onChange: (lines: PrescriptionDraft[]) => void
  errors: PrescriptionErrors[]
  general?: string | null
  stock: StockItem[] | undefined
  loading: boolean
}

/**
 * Receta de la consulta (FR_28): cada medicamento sale del inventario al guardar, empezando por
 * el lote que vence primero. Solo se ofrecen medicamentos con unidades sin vencer.
 */
export function PrescriptionEditor({ lines, onChange, errors, general, stock, loading }: Props) {
  const set = (index: number, field: keyof PrescriptionDraft, value: string) =>
    onChange(lines.map((line, i) => (i === index ? { ...line, [field]: value } : line)))
  const available = (stock ?? []).filter((item) => item.available > 0)
  const options = available.map((item) => ({ value: item.id, label: `${item.name} · ${item.available} disp.` }))

  return (
    <Card
      title="Receta"
      actions={
        <Button size="sm" variant="secondary" icon="plus" onClick={() => onChange([...lines, emptyPrescription()])}>
          Agregar medicamento
        </Button>
      }
    >
      {general && <Alert tone="error">{general}</Alert>}
      {loading ? (
        <Spinner label="Cargando medicamentos…" />
      ) : lines.length === 0 ? (
        <p className="muted">
          Sin medicamentos. Lo que recetes se descuenta del inventario al guardar la consulta y no se puede cambiar
          después.
        </p>
      ) : (
        <ol className="rx-list">
          {lines.map((line, index) => {
            const lineErrors = errors[index] ?? {}
            return (
              <li key={line.key} className="rx-line">
                <div className="rx-head">
                  <strong>Medicamento {index + 1}</strong>
                  <Button size="sm" variant="ghost" onClick={() => onChange(lines.filter((_, i) => i !== index))}>
                    Quitar
                  </Button>
                </div>
                <div className="form-row">
                  <Select
                    label="Medicamento"
                    placeholder={options.length ? 'Elige…' : 'No hay medicamentos con stock'}
                    options={options}
                    value={line.item}
                    onChange={(event) => set(index, 'item', event.target.value)}
                    error={lineErrors.item}
                  />
                  <TextField
                    label="Unidades a entregar"
                    type="number"
                    min={1}
                    step={1}
                    value={line.quantity}
                    onChange={(event) => set(index, 'quantity', event.target.value)}
                    error={lineErrors.quantity}
                  />
                </div>
                <div className="form-row">
                  <TextField
                    label="Dosis"
                    placeholder="1 tableta (250 mg)"
                    value={line.dose}
                    onChange={(event) => set(index, 'dose', event.target.value)}
                    error={lineErrors.dose}
                  />
                  <TextField
                    label="Frecuencia"
                    placeholder="Cada 12 horas"
                    value={line.frequency}
                    onChange={(event) => set(index, 'frequency', event.target.value)}
                    error={lineErrors.frequency}
                  />
                  <TextField
                    label="Duración"
                    placeholder="5 días"
                    value={line.duration}
                    onChange={(event) => set(index, 'duration', event.target.value)}
                    error={lineErrors.duration}
                  />
                </div>
                <TextField
                  label="Indicaciones (opcional)"
                  placeholder="Darla con comida"
                  value={line.instructions}
                  onChange={(event) => set(index, 'instructions', event.target.value)}
                  error={lineErrors.instructions}
                />
              </li>
            )
          })}
        </ol>
      )}
    </Card>
  )
}
