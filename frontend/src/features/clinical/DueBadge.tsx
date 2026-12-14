import { Badge } from '../../components/Feedback'

const SOON_DAYS = 30

/** Estado de la próxima dosis frente a hoy: vencida, pronto o al día (FR_27). */
export function DueBadge({ nextDue }: { nextDue: string | null }) {
  if (!nextDue) return <Badge tone="neutral">Dosis única</Badge>
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((new Date(`${nextDue}T00:00:00`).getTime() - today.getTime()) / 86_400_000)
  if (days < 0) return <Badge tone="error">Vencida</Badge>
  if (days <= SOON_DAYS) return <Badge tone="warning">{days === 0 ? 'Hoy' : `En ${days} días`}</Badge>
  return <Badge tone="success">Al día</Badge>
}
