import { useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { PET_STATUS_LABELS } from '../../api/clients'
import type { Consultation } from '../../api/clinical'
import { hasAnyRole, ROLES } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { DataTable, type Column } from '../../components/DataTable'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime, formatDay, petAge } from '../clients/format'
import { usePatientHistory } from './hooks'
import { VaccinationFormModal } from './VaccinationFormModal'
import { VaccinationsCard } from './VaccinationsCard'

/** Historial del paciente: datos, alergias y consultas anteriores (FR_21, FR_24). */
export function PatientHistoryPage() {
  const { petId = '' } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const user = useCurrentUser()
  const isVet = Boolean(user && hasAnyRole(user.roles, [ROLES.VETERINARIAN]))
  const [notice, setNotice] = useState((location.state as { notice?: string } | null)?.notice)
  const [vaccinating, setVaccinating] = useState(false)
  const history = usePatientHistory(petId)

  if (history.isPending) return <Spinner />
  if (history.isError) {
    return (
      <>
        <PageHeader title="Historia clínica" />
        <Alert tone="error">{apiErrorMessage(history.error, 'No se encontró el paciente.')}</Alert>
      </>
    )
  }

  const { patient, consultations, vaccinations } = history.data

  const columns: Column<Consultation>[] = [
    {
      key: 'date',
      header: 'Fecha',
      render: (record) => (
        <div className="cell-stack">
          <span>{formatDateTime(record.consultation_date)}</span>
          <span className="muted">
            Dr(a). {record.veterinarian.first_name} {record.veterinarian.last_name}
          </span>
        </div>
      ),
    },
    {
      key: 'reason',
      header: 'Motivo y diagnóstico',
      render: (record) => (
        <div className="cell-stack">
          <strong>{record.reason_for_visit}</strong>
          <span className="muted">{record.diagnosis || 'Sin diagnóstico registrado'}</span>
        </div>
      ),
    },
    {
      key: 'flags',
      header: 'Notas',
      render: (record) => (
        <div className="badge-list">
          {record.version > 1 && <Badge tone="info">Corregida · v{record.version}</Badge>}
          {record.prescriptions.length > 0 && (
            <Badge tone="neutral">
              Receta · {record.prescriptions.length} medicamento{record.prescriptions.length === 1 ? '' : 's'}
            </Badge>
          )}
          {Object.keys(record.out_of_range).length > 0 && <Badge tone="warning">Signos fuera de rango</Badge>}
        </div>
      ),
    },
    {
      key: 'actions',
      header: 'Acciones',
      align: 'right',
      render: (record) => (
        <Button size="sm" variant="secondary" onClick={() => navigate(`/historias/consultas/${record.id}`)}>
          Ver
        </Button>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title={
          <>
            Historia de <em>{patient.name}</em>
          </>
        }
        subtitle={`${patient.species}${patient.breed ? ` · ${patient.breed}` : ''} · Propietario: ${patient.owner.first_name} ${patient.owner.last_name}`}
        actions={
          <>
            <Button variant="ghost" onClick={() => navigate('/historias')}>
              Buscar otro paciente
            </Button>
            {isVet && (
              <Button icon="plus" onClick={() => navigate(`/historias/mascota/${petId}/nueva`)}>
                Nueva consulta
              </Button>
            )}
          </>
        }
      />

      {notice && (
        <div className="page-notice">
          <Alert tone="success">{notice}</Alert>
        </div>
      )}

      {patient.allergies && (
        <div className="page-notice">
          <Alert tone="warning">
            <strong>Alergias:</strong> {patient.allergies}
          </Alert>
        </div>
      )}

      <Card title="Paciente">
        <dl className="info-grid">
          <div>
            <dt>Edad</dt>
            <dd>{petAge(patient.date_of_birth)}</dd>
          </div>
          <div>
            <dt>Sexo</dt>
            <dd>{patient.gender || '—'}</dd>
          </div>
          <div>
            <dt>Peso registrado</dt>
            <dd>{patient.current_weight ? `${patient.current_weight} kg` : '—'}</dd>
          </div>
          <div>
            <dt>Estado</dt>
            <dd>{PET_STATUS_LABELS[patient.status]}</dd>
          </div>
          <div>
            <dt>Contacto del propietario</dt>
            <dd>{patient.owner.phone || '—'}</dd>
          </div>
        </dl>
      </Card>

      <Card title={`Consultas (${consultations.length})`}>
        <DataTable
          caption={`Consultas de ${patient.name}`}
          columns={columns}
          rows={consultations}
          rowKey={(record) => record.id}
          emptyMessage="Este paciente aún no tiene consultas registradas."
        />
      </Card>

      {/* La pantalla ya es solo para veterinario y asistente, que pueden registrar vacunas (FR_26). */}
      <VaccinationsCard
        vaccinations={vaccinations}
        actions={
          <Button size="sm" icon="plus" onClick={() => setVaccinating(true)}>
            Registrar vacuna
          </Button>
        }
      />

      {vaccinating && (
        <VaccinationFormModal
          petId={petId}
          petName={patient.name}
          onClose={() => setVaccinating(false)}
          onSaved={(saved) => {
            setVaccinating(false)
            setNotice(
              `Vacuna ${saved.vaccine} registrada` +
                (saved.next_due_date ? `. Próxima dosis: ${formatDay(saved.next_due_date)}.` : '.'),
            )
          }}
        />
      )}
    </>
  )
}
