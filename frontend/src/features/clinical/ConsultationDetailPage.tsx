import { useState, type ReactNode } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { VITAL_LABELS, type ConsultationDetail, type ConsultationForm, type VitalSign } from '../../api/clinical'
import { hasAnyRole, ROLES } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { PrescriptionList } from './PrescriptionList'
import { useConsultation, useConsultationForm } from './hooks'

const VITALS: VitalSign[] = ['temperature', 'heart_rate', 'respiratory_rate']
const DEFAULT_UNITS: Record<VitalSign, string> = { temperature: '°C', heart_rate: 'lpm', respiratory_rate: 'rpm' }

/** Una versión de la consulta con todos sus datos y sus versiones (FR_21, BR_11). */
export function ConsultationDetailPage() {
  const { consultationId = '' } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const user = useCurrentUser()
  const isVet = Boolean(user && hasAnyRole(user.roles, [ROLES.VETERINARIAN]))
  const [notice] = useState((location.state as { notice?: string } | null)?.notice)
  const consultation = useConsultation(consultationId)
  const form = useConsultationForm(consultation.data?.pet.id ?? '')

  if (consultation.isPending) return <Spinner />
  if (consultation.isError) {
    return (
      <>
        <PageHeader title="Consulta" />
        <Alert tone="error">{apiErrorMessage(consultation.error, 'No se encontró la consulta.')}</Alert>
      </>
    )
  }

  const record = consultation.data
  const latest = record.versions[record.versions.length - 1]

  return (
    <>
      <PageHeader
        title={
          <>
            Consulta de <em>{record.pet.name}</em>
          </>
        }
        subtitle={`${formatDateTime(record.consultation_date)} · ${record.pet.species} · Propietario: ${record.pet.owner}`}
        actions={
          <>
            <Button variant="ghost" onClick={() => navigate(`/historias/mascota/${record.pet.id}`)}>
              Volver al historial
            </Button>
            {isVet && record.is_latest && (
              <Button onClick={() => navigate(`/historias/consultas/${record.id}/corregir`)}>Corregir</Button>
            )}
          </>
        }
      />

      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}
      {!record.is_latest && (
        <div className="page-notice">
          <Alert tone="info">
            <span className="badge-list">
              Estás viendo la versión {record.version}, que fue corregida.
              <Button size="sm" variant="secondary" onClick={() => navigate(`/historias/consultas/${latest.id}`)}>
                Ver la versión {latest.version}
              </Button>
            </span>
          </Alert>
        </div>
      )}

      <Card title="Motivo de la consulta">
        <dl className="info-grid">
          <Item label="Motivo" value={record.reason_for_visit} />
          <Item label="Peso" value={record.weight && `${record.weight} kg`} />
          <Item
            label="Firmada por"
            value={`Dr(a). ${record.veterinarian.first_name} ${record.veterinarian.last_name}`}
          />
          <Item label="Versión" value={<Badge tone="info">v{record.version}</Badge>} />
        </dl>
      </Card>

      <Card title="Signos vitales">
        <dl className="info-grid">
          {VITALS.map((key) => {
            const value = record[key]
            const flag = record.out_of_range[key]
            const unit = form.data?.vital_signs.find((range) => range.key === key)?.unit ?? DEFAULT_UNITS[key]
            return (
              <Item
                key={key}
                label={VITAL_LABELS[key]}
                value={
                  value === null ? null : (
                    <span className="badge-list">
                      <span>
                        {value} {unit}
                      </span>
                      {flag && <Badge tone="warning">{flag === 'HIGH' ? 'Por encima de lo normal' : 'Por debajo de lo normal'}</Badge>}
                    </span>
                  )
                }
              />
            )
          })}
        </dl>
      </Card>

      {Object.keys(record.species_details).length > 0 && (
        <Card title="Examen por especie">
          <dl className="info-grid">
            {Object.entries(record.species_details).map(([key, value]) => (
              <Item key={key} {...speciesDetail(form.data, key, value)} />
            ))}
          </dl>
        </Card>
      )}

      <Card title="Diagnóstico y tratamiento">
        <dl className="info-grid info-grid-wide">
          <Item label="Diagnóstico" value={record.diagnosis} />
          <Item label="Tratamiento" value={record.treatment} />
          <Item label="Notas de evolución (internas)" value={record.evolution_notes} />
          <Item label="Antecedentes quirúrgicos" value={record.surgical_history} />
        </dl>
      </Card>

      <Card title={`Receta (${record.prescriptions.length})`}>
        <PrescriptionList prescriptions={record.prescriptions} />
        {record.prescriptions.length > 0 && record.version > 1 && (
          <p className="field-hint">La receta es la de la consulta original: una corrección no la cambia.</p>
        )}
      </Card>

      {record.versions.length > 1 && <Versions record={record} onOpen={(id) => navigate(`/historias/consultas/${id}`)} />}
    </>
  )
}

function Item({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value === null || value === '' ? <span className="muted">—</span> : value}</dd>
    </div>
  )
}

/** Etiqueta y valor legibles de un campo de la especie, con el nombre de la opción elegida. */
function speciesDetail(form: ConsultationForm | undefined, key: string, value: string | number) {
  const field = form?.species_fields.find((item) => item.key === key)
  if (!field) return { label: key, value: String(value) }
  const choice = field.choices.find((option) => option.value === value)
  const shown = choice ? choice.label : `${value}${field.unit ? ` ${field.unit}` : ''}`
  return { label: field.label, value: shown }
}

function Versions({ record, onOpen }: { record: ConsultationDetail; onOpen: (id: string) => void }) {
  return (
    <Card title="Versiones de esta consulta">
      <p className="muted">Cada corrección crea una versión nueva; las anteriores se conservan sin cambios.</p>
      <div className="badge-list">
        {record.versions.map((version) => (
          <Button
            key={version.id}
            size="sm"
            variant={version.id === record.id ? 'primary' : 'secondary'}
            onClick={() => onOpen(version.id)}
            disabled={version.id === record.id}
          >
            v{version.version} · Dr(a). {version.veterinarian.last_name}
          </Button>
        ))}
      </div>
    </Card>
  )
}
