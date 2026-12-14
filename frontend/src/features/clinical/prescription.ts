import type { PrescriptionInput } from '../../api/clinical'
import type { StockItem } from '../../api/inventory'

/** Un medicamento de la receta mientras se escribe. */
export interface PrescriptionDraft {
  key: number
  item: string
  quantity: string
  dose: string
  frequency: string
  duration: string
  instructions: string
}

export type PrescriptionErrors = Partial<Record<keyof PrescriptionDraft, string>>

let nextKey = 1
export const emptyPrescription = (): PrescriptionDraft => ({
  key: nextKey++,
  item: '',
  quantity: '1',
  dose: '',
  frequency: '',
  duration: '',
  instructions: '',
})

/** Las mismas reglas que valida la API, para avisar antes de enviar. La cantidad no puede
 * pasar de lo disponible: la API descuenta del inventario al guardar (BR_15). */
export function validatePrescriptions(lines: PrescriptionDraft[], stock: StockItem[]): PrescriptionErrors[] {
  const seen = new Set<string>()
  return lines.map((line) => {
    const errors: PrescriptionErrors = {}
    const medicine = stock.find((item) => item.id === line.item)
    if (!line.item) errors.item = 'Elige el medicamento.'
    else if (seen.has(line.item)) errors.item = 'Ya está en la receta: suma la cantidad en una sola línea.'
    seen.add(line.item)
    const quantity = Number(line.quantity)
    if (!Number.isInteger(quantity) || quantity < 1) errors.quantity = 'Escribe una cantidad entera mayor que 0.'
    else if (medicine && quantity > medicine.available) errors.quantity = `Solo hay ${medicine.available} disponibles.`
    if (!line.dose.trim()) errors.dose = 'Escribe la dosis.'
    if (!line.frequency.trim()) errors.frequency = 'Escribe la frecuencia.'
    if (!line.duration.trim()) errors.duration = 'Escribe la duración.'
    return errors
  })
}

export const toPrescriptionInput = (line: PrescriptionDraft): PrescriptionInput => ({
  item: line.item,
  quantity: Number(line.quantity),
  dose: line.dose.trim(),
  frequency: line.frequency.trim(),
  duration: line.duration.trim(),
  instructions: line.instructions.trim(),
})

/** Errores de la API para la receta: por línea o uno general (p. ej. un medicamento repetido). */
export function prescriptionApiErrors(value: unknown): { lines: PrescriptionErrors[]; general: string | null } {
  if (!Array.isArray(value)) return { lines: [], general: null }
  if (value.every((entry) => typeof entry === 'string')) return { lines: [], general: value.join(' ') }
  const lines = value.map((entry) => {
    const errors: PrescriptionErrors = {}
    if (entry && typeof entry === 'object') {
      for (const [key, message] of Object.entries(entry)) {
        errors[key as keyof PrescriptionDraft] = Array.isArray(message) ? message.join(' ') : String(message)
      }
    }
    return errors
  })
  return { lines, general: null }
}
