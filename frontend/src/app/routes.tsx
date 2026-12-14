import type { ReactNode } from 'react'
import { matchPath } from 'react-router'
import type { IconName } from '../components/Icon'
import { ROLES, STAFF_ROLES, type Role } from '../auth/roles'
import { ClientsPage } from '../features/clients/ClientsPage'
import { OwnerDetailPage } from '../features/clients/OwnerDetailPage'
import { ConsultationDetailPage } from '../features/clinical/ConsultationDetailPage'
import { CorrectConsultationPage } from '../features/clinical/CorrectConsultationPage'
import { NewConsultationPage } from '../features/clinical/NewConsultationPage'
import { PatientHistoryPage } from '../features/clinical/PatientHistoryPage'
import { PatientSearchPage } from '../features/clinical/PatientSearchPage'
import { HospitalizationPage } from '../features/hospitalization/HospitalizationPage'
import { PetSummaryPage } from '../features/portal/PetSummaryPage'
import { InventoryPage } from '../features/inventory/InventoryPage'
import { PurchaseReceiptPage } from '../features/inventory/PurchaseReceiptPage'
import { SuppliesPage } from '../features/inventory/SuppliesPage'
import { AgendaPage } from '../features/scheduling/AgendaPage'
import { MyAgendaPage } from '../features/scheduling/MyAgendaPage'
import { MyAppointmentsPage } from '../features/scheduling/MyAppointmentsPage'
import { RequestAppointmentPage } from '../features/scheduling/RequestAppointmentPage'
import { SchedulesPage } from '../features/scheduling/SchedulesPage'
import { StaffPage } from '../features/staff/StaffPage'
import { HomePage } from '../pages/HomePage'
import { OwnerHomePage } from '../pages/OwnerHomePage'

export interface AppRoute {
  path: string
  /** Texto del menú y título de la página. */
  label: string
  icon: IconName
  /** Roles que pueden entrar. Basta con tener uno (misma regla que el backend). */
  roles: Role[]
  element: ReactNode
  /**
   * Pantalla de detalle (p. ej. un propietario): no sale en el menú y marca como activa
   * la entrada del menú con esta ruta.
   */
  parent?: string
}

/** Entradas del menú: las rutas que no son pantallas de detalle. */
export const menuRoutes = (routes: AppRoute[]) => routes.filter((route) => !route.parent)

/** Ruta del menú que debe verse activa en `pathname`, si es una pantalla de detalle. */
export function activeParent(routes: AppRoute[], pathname: string): string | undefined {
  return routes.find((route) => route.parent && matchPath(route.path, pathname))?.parent
}

const { ADMINISTRATOR, VETERINARIAN, RECEPTIONIST, ASSISTANT, OWNER } = ROLES
const CLINICAL_ROLES = [VETERINARIAN, ASSISTANT]

/**
 * Pantallas del personal (menú lateral). Para agregar una pantalla:
 * 1. Crea el componente en src/features/<modulo>/ o src/pages/.
 * 2. Agrega aquí su ruta con los roles que pueden verla.
 * El menú y la protección por rol se generan solos a partir de esta lista. Las pantallas de
 * detalle llevan `parent` y no salen en el menú.
 */
export const STAFF_ROUTES: AppRoute[] = [
  { path: '/inicio', label: 'Inicio', icon: 'home', roles: STAFF_ROLES, element: <HomePage /> },
  {
    path: '/agenda',
    label: 'Agenda',
    icon: 'calendar',
    // La gestión de citas es de la recepción (FR_32–FR_36, US_RECEPTIONIST_02): la API de citas
    // solo le permite a ella listarlas y gestionarlas, así que el veterinario no entra aquí.
    roles: [RECEPTIONIST],
    element: <AgendaPage />,
  },
  {
    path: '/mi-agenda',
    label: 'Mi agenda',
    icon: 'calendar',
    // Las citas que la recepción le confirmó al veterinario: las atiende o marca inasistencia.
    roles: [VETERINARIAN],
    element: <MyAgendaPage />,
  },
  {
    path: '/clientes',
    label: 'Clientes y pacientes',
    icon: 'users',
    // Todo el personal busca propietarios (FR_25); registrar lo controla la pantalla y la API.
    roles: STAFF_ROLES,
    element: <ClientsPage />,
  },
  {
    path: '/clientes/:ownerId',
    label: 'Propietario',
    icon: 'users',
    roles: STAFF_ROLES,
    element: <OwnerDetailPage />,
    parent: '/clientes',
  },
  {
    path: '/historias',
    label: 'Historias clínicas',
    icon: 'clipboard',
    // El veterinario escribe la historia y el asistente la consulta (FR_21).
    roles: CLINICAL_ROLES,
    element: <PatientSearchPage />,
  },
  {
    path: '/historias/mascota/:petId',
    label: 'Historia del paciente',
    icon: 'clipboard',
    roles: CLINICAL_ROLES,
    element: <PatientHistoryPage />,
    parent: '/historias',
  },
  {
    path: '/historias/mascota/:petId/nueva',
    label: 'Nueva consulta',
    icon: 'clipboard',
    // Solo el veterinario abre consultas (FR_20).
    roles: [VETERINARIAN],
    element: <NewConsultationPage />,
    parent: '/historias',
  },
  {
    path: '/historias/consultas/:consultationId',
    label: 'Consulta',
    icon: 'clipboard',
    roles: CLINICAL_ROLES,
    element: <ConsultationDetailPage />,
    parent: '/historias',
  },
  {
    path: '/historias/consultas/:consultationId/corregir',
    label: 'Corregir consulta',
    icon: 'clipboard',
    // Corregir crea una versión nueva (BR_11); solo el veterinario.
    roles: [VETERINARIAN],
    element: <CorrectConsultationPage />,
    parent: '/historias',
  },
  {
    path: '/hospitalizacion',
    label: 'Hospitalización',
    icon: 'bed',
    roles: [VETERINARIAN, ASSISTANT],
    element: <HospitalizationPage />,
  },
  {
    path: '/horarios',
    label: 'Horarios',
    icon: 'clock',
    // Solo el administrador define horarios y ausencias (FR_37); la API también lo exige.
    roles: [ADMINISTRATOR],
    element: <SchedulesPage />,
  },
  {
    path: '/inventario',
    label: 'Farmacia e inventario',
    icon: 'pill',
    roles: [ADMINISTRATOR, ASSISTANT],
    element: <InventoryPage />,
  },
  {
    path: '/insumos',
    label: 'Consumo de insumos',
    icon: 'clipboard',
    // Quienes atienden registran lo que gastan y no va en una receta (BR_29).
    roles: [VETERINARIAN, ASSISTANT],
    element: <SuppliesPage />,
  },
  {
    path: '/inventario/recepciones',
    label: 'Recepción de compras',
    icon: 'bag',
    roles: [ADMINISTRATOR],
    element: <PurchaseReceiptPage />,
  },
  {
    path: '/personal',
    label: 'Personal y roles',
    icon: 'shield',
    roles: [ADMINISTRATOR],
    element: <StaffPage />,
  },
]

/** Pantallas del portal del propietario (menú superior). */
export const OWNER_ROUTES: AppRoute[] = [
  { path: '/portal', label: 'Mis mascotas', icon: 'paw', roles: [OWNER], element: <OwnerHomePage /> },
  {
    path: '/portal/mascotas/:petId',
    label: 'Resumen de la mascota',
    icon: 'paw',
    roles: [OWNER],
    element: <PetSummaryPage />,
    parent: '/portal',
  },
  {
    path: '/portal/citas',
    label: 'Mis citas',
    icon: 'calendar',
    roles: [OWNER],
    element: <MyAppointmentsPage />,
  },
  {
    path: '/portal/citas/nueva',
    label: 'Solicitar cita',
    icon: 'calendar',
    // T27: solicitud de cita en línea (FR_30, US_OWNER_01). Cancelar y reprogramar (T43) están en Mis citas.
    roles: [OWNER],
    element: <RequestAppointmentPage />,
    parent: '/portal/citas',
  },
]
