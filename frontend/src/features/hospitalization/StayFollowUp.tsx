import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage } from '../../api/client'
import {
  changeStatus,
  HEALTH_STATUS_LABELS,
  recordRound,
  type HealthStatus,
  type Hospitalization,
} from '../../api/hospitalization'
import { Button } from '../../components/Button'
import { Alert, Badge, Spinner } from '../../components/Feedback'
import { Select, TextArea } from '../../components/Form'
import { formatDateTime } from '../clients/format'
import { hospitalizationQueryKeys, useTimeline } from './hooks'

interface Props {
  stay: Hospitalization
  isVet: boolean
  onStatusChanged: (saved: Hospitalization) => void
}

/** "hace 5 min", "hace 3 h", "hace 2 días": para ver de un vistazo qué tan reciente es cada evento. */
function timeAgo(iso: string): string {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000))
  if (minutes < 1) return 'ahora'
  if (minutes < 60) return `hace ${minutes} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `hace ${hours} h`
  const days = Math.round(hours / 24)
  return days === 1 ? 'hace 1 día' : `hace ${days} días`
}

const STATUS_OPTIONS = (Object.keys(HEALTH_STATUS_LABELS) as HealthStatus[]).map((value) => ({
  value,
  label: HEALTH_STATUS_LABELS[value],
}))

/**
 * Seguimiento del paciente internado: rondas (veterinario y asistente), cambio de estado (solo
 * el veterinario) y la línea de tiempo desde el ingreso (FR_45, FR_46, BR_24).
 */
export function StayFollowUp({ stay, isVet, onStatusChanged }: Props) {
  const queryClient = useQueryClient()
  const timeline = useTimeline(stay.id)
  const [notes, setNotes] = useState('')
  const [notesError, setNotesError] = useState<string>()
  const [nextStatus, setNextStatus] = useState<HealthStatus | ''>('')

  const refresh = () => queryClient.invalidateQueries({ queryKey: hospitalizationQueryKeys.all })

  const round = useMutation({
    mutationFn: () => recordRound(stay.id, notes.trim()),
    onSuccess: () => {
      setNotes('')
      refresh()
    },
  })
  const status = useMutation({
    mutationFn: (value: HealthStatus) => changeStatus(stay.id, value),
    onSuccess: (saved) => {
      setNextStatus('')
      refresh()
      onStatusChanged(saved)
    },
  })

  const onRound = (event: FormEvent) => {
    event.preventDefault()
    if (!notes.trim()) {
      setNotesError('Escribe lo que observaste.')
      return
    }
    setNotesError(undefined)
    round.mutate()
  }

  const statusChoices = STATUS_OPTIONS.filter((option) => option.value !== stay.current_status)

  return (
    <div className="stay-follow-up">
      {isVet && (
        <div className="stay-status-row">
          <Select
            label="Cambiar estado"
            placeholder="Elige el nuevo estado…"
            options={statusChoices}
            value={nextStatus}
            onChange={(event) => setNextStatus(event.target.value as HealthStatus | '')}
          />
          <Button
            size="sm"
            disabled={!nextStatus}
            loading={status.isPending}
            onClick={() => nextStatus && status.mutate(nextStatus)}
          >
            Guardar estado
          </Button>
        </div>
      )}
      {status.isError && <Alert tone="error">{apiErrorMessage(status.error)}</Alert>}

      <form className="stay-round-form" onSubmit={onRound} noValidate>
        <TextArea
          label="Ronda"
          placeholder="Comió bien, temperatura 38.6 °C, sin vómito."
          rows={2}
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          error={notesError}
        />
        <Button type="submit" size="sm" variant="secondary" loading={round.isPending}>
          Anotar ronda
        </Button>
      </form>
      {round.isError && <Alert tone="error">{apiErrorMessage(round.error)}</Alert>}

      <div>
        <span className="field-label">Línea de tiempo</span>
        <span className="muted stay-timeline-hint">Lo más reciente arriba · el ingreso, al final.</span>
        {timeline.isPending ? (
          <Spinner />
        ) : timeline.isError ? (
          <Alert tone="error">{apiErrorMessage(timeline.error)}</Alert>
        ) : (
          <ol className="stay-timeline">
            {timeline.data.map((event, index) => (
              <li
                key={index}
                className={`stay-event stay-event-${event.kind.toLowerCase()} ${index === 0 ? 'stay-event-latest' : ''}`}
              >
                <span className="stay-event-meta">
                  {index === 0 && <Badge tone="info">Más reciente</Badge>}
                  <span className="stay-event-kind">{event.kind === 'ROUND' ? 'Ronda' : 'Estado'}</span>
                  <span className="muted">
                    {timeAgo(event.at)} · {formatDateTime(event.at)} · {event.by}
                  </span>
                </span>
                {event.kind === 'ROUND' ? (
                  <span>{event.notes}</span>
                ) : event.previous_status ? (
                  <span>
                    Estado: {HEALTH_STATUS_LABELS[event.previous_status]} → <strong>{HEALTH_STATUS_LABELS[event.new_status!]}</strong>
                  </span>
                ) : (
                  <span>
                    Ingresa como <strong>{HEALTH_STATUS_LABELS[event.new_status!]}</strong>
                  </span>
                )}
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  )
}
