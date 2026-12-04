import type { ReactNode } from 'react'
import type { Vaccination } from '../../api/clinical'
import { DataTable, type Column } from '../../components/DataTable'
import { Badge, Card } from '../../components/Feedback'
import { formatDay } from '../clients/format'

const SOON_DAYS = 30

/** Estado de la próxima dosis frente a hoy: vencida, pronto o al día. */
function dueBadge(nextDue: string | null) {
  if (!nextDue) return <Badge tone="neutral">Dosis única</Badge>
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((new Date(`${nextDue}T00:00:00`).getTime() - today.getTime()) / 86_400_000)
  if (days < 0) return <Badge tone="error">Vencida</Badge>
  if (days <= SOON_DAYS) return <Badge tone="warning">{days === 0 ? 'Hoy' : `En ${days} días`}</Badge>
  return <Badge tone="success">Al día</Badge>
}

const columns: Column<Vaccination>[] = [
  {
    key: 'vaccine',
    header: 'Vacuna',
    render: (item) => (
      <div className="cell-stack">
        <strong>{item.vaccine}</strong>
        <span className="muted">{item.target_disease || 'Sin enfermedad indicada'}</span>
      </div>
    ),
  },
  { key: 'lot', header: 'Lote', render: (item) => item.lot_number },
  {
    key: 'applied',
    header: 'Aplicada',
    render: (item) => (
      <div className="cell-stack">
        <span>{formatDay(item.administered_date)}</span>
        <span className="muted">
          {item.administered_by.first_name} {item.administered_by.last_name}
        </span>
      </div>
    ),
  },
  {
    key: 'next',
    header: 'Próxima dosis',
    render: (item) => (
      <div className="cell-stack">
        <span>{item.next_due_date ? formatDay(item.next_due_date) : '—'}</span>
        {dueBadge(item.next_due_date)}
      </div>
    ),
  },
]

/** Vacunas aplicadas al paciente con su lote y próxima dosis (FR_24, FR_27). */
export function VaccinationsCard({ vaccinations, actions }: { vaccinations: Vaccination[]; actions?: ReactNode }) {
  return (
    <Card title={`Vacunas (${vaccinations.length})`} actions={actions}>
      <DataTable
        caption="Vacunas aplicadas"
        columns={columns}
        rows={vaccinations}
        rowKey={(item) => item.id}
        emptyMessage="Este paciente aún no tiene vacunas registradas."
      />
    </Card>
  )
}
