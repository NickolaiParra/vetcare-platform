import { useState } from 'react'
import { apiErrorMessage } from '../../api/client'
import {
  CAGE_STATUS_LABELS,
  HEALTH_STATUS_LABELS,
  type CageOnMap,
  type HealthStatus,
} from '../../api/hospitalization'
import { hasAnyRole, ROLES } from '../../auth/roles'
import { useCurrentUser } from '../../auth/store'
import { Button } from '../../components/Button'
import { Alert, Badge, Card, Spinner } from '../../components/Feedback'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../clients/format'
import { AdmissionModal } from './AdmissionModal'
import { DischargeModal } from './DischargeModal'
import { StayFollowUp } from './StayFollowUp'
import { useOccupancyMap } from './hooks'

const HEALTH_TONE: Record<HealthStatus, 'error' | 'success' | 'warning'> = {
  CRITICAL: 'error',
  STABLE: 'success',
  UNDER_OBSERVATION: 'warning',
}

/** Clase de color de la jaula en el mapa: libre, fuera de servicio o el estado del paciente. */
function tileTone(cage: CageOnMap): string {
  if (cage.hospitalization) return `cage-${cage.hospitalization.current_status.toLowerCase()}`
  return cage.occupancy_status === 'OUT_OF_SERVICE' ? 'cage-out' : 'cage-free'
}

function groupByWard(cages: CageOnMap[]): [string, CageOnMap[]][] {
  const wards = new Map<string, CageOnMap[]>()
  for (const cage of cages) {
    const ward = cage.ward_location || 'Sin sala'
    wards.set(ward, [...(wards.get(ward) ?? []), cage])
  }
  return [...wards.entries()]
}

/** Mapa de ocupación de jaulas con ingreso, rondas, cambios de estado y alta (FR_42–FR_47, US_VET_05). */
export function HospitalizationPage() {
  const user = useCurrentUser()
  const isVet = Boolean(user && hasAnyRole(user.roles, [ROLES.VETERINARIAN]))
  const map = useOccupancyMap()
  const [selectedId, setSelectedId] = useState<number>()
  const [admittingTo, setAdmittingTo] = useState<number | 'any'>()
  const [discharging, setDischarging] = useState(false)
  const [notice, setNotice] = useState<string>()

  if (map.isPending) return <Spinner />
  if (map.isError) return <Alert tone="error">{apiErrorMessage(map.error)}</Alert>

  const cages = map.data
  const freeCages = cages.filter((cage) => cage.occupancy_status === 'FREE')
  const occupied = cages.filter((cage) => cage.hospitalization)
  const selected = cages.find((cage) => cage.id === selectedId)
  const stay = selected?.hospitalization ?? null
  const hospitalizedPetIds = new Set(occupied.map((cage) => cage.hospitalization!.pet.id))
  const countBy = (status: HealthStatus) =>
    occupied.filter((cage) => cage.hospitalization!.current_status === status).length

  const onTileClick = (cage: CageOnMap) => {
    setNotice(undefined)
    if (cage.occupancy_status === 'FREE' && isVet) setAdmittingTo(cage.id)
    else setSelectedId(cage.id)
  }

  return (
    <>
      <PageHeader
        title="Hospitalización"
        subtitle="Mapa de ocupación de jaulas. Haz clic en una jaula ocupada para ver al paciente, anotar rondas o cambiar su estado."
        actions={
          isVet && (
            <Button icon="plus" onClick={() => setAdmittingTo('any')} disabled={freeCages.length === 0}>
              Internar paciente
            </Button>
          )
        }
      />
      {notice && <Alert tone="success">{notice}</Alert>}

      <div className="hospital-summary">
        <div className="hospital-stat">
          <strong>{freeCages.length}</strong>
          <span>Libres</span>
        </div>
        <div className="hospital-stat">
          <strong>{occupied.length}</strong>
          <span>Ocupadas</span>
        </div>
        {(Object.keys(HEALTH_STATUS_LABELS) as HealthStatus[]).map((status) => (
          <div key={status} className={`hospital-stat cage-${status.toLowerCase()}`}>
            <strong>{countBy(status)}</strong>
            <span>{HEALTH_STATUS_LABELS[status]}</span>
          </div>
        ))}
      </div>

      <div className="hospital-layout">
        <div className="hospital-wards">
          {cages.length === 0 ? (
            <Card>
              <p className="muted">No hay jaulas registradas. El administrador puede crearlas en el panel de Django.</p>
            </Card>
          ) : (
            groupByWard(cages).map(([ward, wardCages]) => (
              <Card key={ward} title={ward}>
                <div className="cage-grid">
                  {wardCages.map((cage) => {
                    const patient = cage.hospitalization
                    const label = patient
                      ? `Jaula ${cage.cage_code}: ${patient.pet.name}, ${HEALTH_STATUS_LABELS[patient.current_status]}`
                      : `Jaula ${cage.cage_code}: ${CAGE_STATUS_LABELS[cage.occupancy_status]}`
                    return (
                      <button
                        key={cage.id}
                        type="button"
                        className={`cage-tile ${tileTone(cage)} ${cage.id === selectedId ? 'cage-selected' : ''}`}
                        onClick={() => onTileClick(cage)}
                        aria-label={label}
                        title={label}
                      >
                        <span className="cage-code">{cage.cage_code}</span>
                        {patient ? (
                          <>
                            <span className="cage-pet">{patient.pet.name}</span>
                            <span className="cage-status">{HEALTH_STATUS_LABELS[patient.current_status]}</span>
                          </>
                        ) : (
                          <span className="cage-status">{CAGE_STATUS_LABELS[cage.occupancy_status]}</span>
                        )}
                      </button>
                    )
                  })}
                </div>
              </Card>
            ))
          )}
        </div>

        <aside className="hospital-panel">
          <Card title={selected ? `Jaula ${selected.cage_code}` : 'Detalle'}>
            {!selected ? (
              <p className="muted">
                Escoge una jaula del mapa.{isVet && ' Al hacer clic en una libre puedes internar ahí a un paciente.'}
              </p>
            ) : !stay ? (
              <p className="muted">
                {selected.occupancy_status === 'OUT_OF_SERVICE'
                  ? 'Esta jaula está fuera de servicio.'
                  : 'Esta jaula está libre.'}
              </p>
            ) : (
              <>
                <div className="cell-stack">
                  <strong className="hospital-pet-name">{stay.pet.name}</strong>
                  <span className="muted">
                    {stay.pet.species}
                    {stay.pet.breed && ` · ${stay.pet.breed}`}
                  </span>
                </div>
                <Badge tone={HEALTH_TONE[stay.current_status]}>{HEALTH_STATUS_LABELS[stay.current_status]}</Badge>
                {stay.pet.allergies && <Alert tone="warning">Alergias: {stay.pet.allergies}</Alert>}
                <dl className="hospital-facts">
                  <dt>Propietario</dt>
                  <dd>
                    {stay.pet.owner}
                    {stay.pet.owner_phone && ` · ${stay.pet.owner_phone}`}
                  </dd>
                  <dt>Ingreso</dt>
                  <dd>{formatDateTime(stay.admission_date)}</dd>
                  <dt>Internado por</dt>
                  <dd>
                    {stay.admitted_by.first_name} {stay.admitted_by.last_name}
                  </dd>
                  <dt>Motivo</dt>
                  <dd>{stay.admission_reason || '—'}</dd>
                </dl>
                <StayFollowUp
                  key={stay.id}
                  stay={stay}
                  isVet={isVet}
                  onStatusChanged={(saved) =>
                    setNotice(`${saved.pet.name} ahora está ${HEALTH_STATUS_LABELS[saved.current_status].toLowerCase()}.`)
                  }
                />
                {isVet && (
                  <Button variant="secondary" onClick={() => setDischarging(true)}>
                    Dar de alta
                  </Button>
                )}
              </>
            )}
          </Card>
        </aside>
      </div>

      {admittingTo !== undefined && (
        <AdmissionModal
          freeCages={freeCages}
          initialCageId={admittingTo === 'any' ? undefined : admittingTo}
          hospitalizedPetIds={hospitalizedPetIds}
          onClose={() => setAdmittingTo(undefined)}
          onSaved={(saved) => {
            setAdmittingTo(undefined)
            setSelectedId(saved.cage_id)
            setNotice(`${saved.pet.name} quedó internado en la jaula ${saved.cage}.`)
          }}
        />
      )}
      {discharging && stay && (
        <DischargeModal
          hospitalization={stay}
          onClose={() => setDischarging(false)}
          onSaved={(saved) => {
            setDischarging(false)
            setNotice(`${saved.pet.name} fue dado de alta y la jaula ${saved.cage} quedó libre.`)
          }}
        />
      )}
    </>
  )
}
