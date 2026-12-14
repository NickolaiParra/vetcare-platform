import type { AvailableSlot } from '../../api/scheduling'
import { formatSlotHour } from './format'

interface Props {
  slots: AvailableSlot[]
  isSelected: (slot: AvailableSlot) => boolean
  onSelect: (slot: AvailableSlot) => void
}

/** Botones de franjas horarias (solicitud del propietario y acciones de la recepción). */
export function SlotButtons({ slots, isSelected, onSelect }: Props) {
  return (
    <div className="slot-grid">
      {slots.map((slot) => {
        const selected = isSelected(slot)
        return (
          <button
            key={`${slot.veterinarian}-${slot.start}`}
            type="button"
            className={`slot-btn${selected ? ' slot-btn-selected' : ''}`}
            aria-pressed={selected}
            onClick={() => onSelect(slot)}
          >
            {formatSlotHour(slot.start)}
          </button>
        )
      })}
    </div>
  )
}
