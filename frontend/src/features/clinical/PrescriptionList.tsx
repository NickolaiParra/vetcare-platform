import type { Prescription } from '../../api/clinical'

/** Receta de una consulta: medicamento, cuánto se entregó y cómo darlo (FR_28). */
export function PrescriptionList({ prescriptions }: { prescriptions: Prescription[] }) {
  if (prescriptions.length === 0) return <p className="muted">Sin medicamentos recetados.</p>
  return (
    <ul className="rx-summary">
      {prescriptions.map((item) => (
        <li key={item.id}>
          <strong>{item.medicine}</strong>
          <span className="muted"> · {item.quantity} {item.quantity === 1 ? 'unidad' : 'unidades'}</span>
          <div>
            {item.dose} · {item.frequency} · {item.duration}
          </div>
          {item.instructions && <div className="muted">{item.instructions}</div>}
        </li>
      ))}
    </ul>
  )
}
