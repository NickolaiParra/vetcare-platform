import { useParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { PET_STATUS_LABELS } from '../../api/clients'
import type { OwnerPetSummary } from '../../api/clinical'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime, formatDay, petAge } from '../clients/format'
import { DueBadge } from '../clinical/DueBadge'
import { PrescriptionList } from '../clinical/PrescriptionList'
import { useMyPetSummary } from '../clinical/hooks'

type Vaccine = OwnerPetSummary['vaccinations'][number]

const vaccineColumns: Column<Vaccine>[] = [
  {
    key: 'vaccine',
    header: 'Vacuna',
    render: (item) => (
      <div className="cell-stack">
        <strong>{item.vaccine}</strong>
        {item.target_disease && <span className="muted">{item.target_disease}</span>}
      </div>
    ),
  },
  { key: 'applied', header: 'Aplicada', render: (item) => formatDay(item.administered_date) },
  {
    key: 'next',
    header: 'Próxima dosis',
    render: (item) => (
      <div className="cell-stack">
        <span>{item.next_due_date ? formatDay(item.next_due_date) : '—'}</span>
        <DueBadge nextDue={item.next_due_date} />
      </div>
    ),
  },
]

const HEALTH_TONE: Record<string, 'success' | 'warning' | 'error'> = {
  STABLE: 'success',
  UNDER_OBSERVATION: 'warning',
  CRITICAL: 'error',
}

/**
 * Resumen médico de una mascota para su propietario (US_OWNER_02): datos y alergias, si está
 * hospitalizada, sus vacunas con la próxima dosis y sus consultas (motivo, diagnóstico y
 * tratamiento). Los signos vitales y las notas internas quedan solo para el personal clínico.
 */
export function PetSummaryPage() {
  const { petId = '' } = useParams()
  const summary = useMyPetSummary(petId)

  if (summary.isPending) return <Spinner />
  if (summary.isError) return <Alert tone="error">{apiErrorMessage(summary.error)}</Alert>
  const { patient, consultations, vaccinations, hospitalization } = summary.data

  return (
    <>
      <PageHeader
        title={patient.name}
        subtitle={`${patient.species}${patient.breed ? ` · ${patient.breed}` : ''} · ${petAge(patient.date_of_birth)}`}
      />

      {hospitalization && (
        <div className="page-notice">
          <Alert tone="info">
            {patient.name} está hospitalizado desde el {formatDateTime(hospitalization.admission_date)} · Estado actual:{' '}
            <Badge tone={HEALTH_TONE[hospitalization.current_status] ?? 'info'}>
              {hospitalization.current_status_label}
            </Badge>
          </Alert>
        </div>
      )}

      <Card title="Datos">
        <dl className="info-grid">
          <div>
            <dt>Sexo</dt>
            <dd>{patient.gender || '—'}</dd>
          </div>
          <div>
            <dt>Peso</dt>
            <dd>{patient.current_weight ? `${patient.current_weight} kg` : '—'}</dd>
          </div>
          <div>
            <dt>Alergias</dt>
            <dd>{patient.allergies || 'Ninguna registrada'}</dd>
          </div>
          <div>
            <dt>Estado</dt>
            <dd>{PET_STATUS_LABELS[patient.status]}</dd>
          </div>
        </dl>
      </Card>

      <Card title={`Vacunas (${vaccinations.length})`}>
        <DataTable
          caption="Vacunas aplicadas"
          columns={vaccineColumns}
          rows={vaccinations}
          rowKey={(item) => item.id}
          emptyMessage="Aún no hay vacunas registradas."
        />
      </Card>

      <Card title={`Consultas (${consultations.length})`}>
        {consultations.length === 0 ? (
          <p className="muted">Aún no hay consultas registradas.</p>
        ) : (
          <ol className="visit-list">
            {consultations.map((visit) => (
              <li key={visit.id} className="visit">
                <div className="visit-head">
                  <strong>{formatDateTime(visit.consultation_date)}</strong>
                  <span className="muted">{visit.veterinarian}</span>
                </div>
                <dl className="info-grid">
                  <div>
                    <dt>Motivo</dt>
                    <dd>{visit.reason_for_visit}</dd>
                  </div>
                  <div>
                    <dt>Diagnóstico</dt>
                    <dd>{visit.diagnosis || '—'}</dd>
                  </div>
                  <div>
                    <dt>Tratamiento</dt>
                    <dd>{visit.treatment || '—'}</dd>
                  </div>
                  {visit.weight && (
                    <div>
                      <dt>Peso</dt>
                      <dd>{visit.weight} kg</dd>
                    </div>
                  )}
                </dl>
                {visit.prescriptions.length > 0 && (
                  <div className="visit-rx">
                    <span className="field-label">Receta</span>
                    <PrescriptionList prescriptions={visit.prescriptions} />
                  </div>
                )}
              </li>
            ))}
          </ol>
        )}
      </Card>
    </>
  )
}
