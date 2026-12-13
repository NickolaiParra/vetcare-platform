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
import { InventoryPage } from '../features/inventory/InventoryPage'
import { PurchaseReceiptPage } from '../features/inventory/PurchaseReceiptPage'
import { StaffPage } from '../features/staff/StaffPage'
import { HomePage } from '../pages/HomePage'
import { OwnerHomePage } from '../pages/OwnerHomePage'
import { PlaceholderPage } from '../pages/PlaceholderPage'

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
    roles: [RECEPTIONIST, VETERINARIAN],
    element: <PlaceholderPage title="Agenda" description="Citas del día por veterinario y consultorio." />,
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
    path: '/salas',
    label: 'Consultorios',
    icon: 'door',
    roles: [RECEPTIONIST, ADMINISTRATOR],
    element: <PlaceholderPage title="Consultorios" description="Consultorios y horarios de atención." />,
  },
  {
    path: '/inventario',
    label: 'Farmacia e inventario',
    icon: 'pill',
    roles: [ADMINISTRATOR, ASSISTANT],
    element: <InventoryPage />,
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
    path: '/portal/citas',
    label: 'Mis citas',
    icon: 'calendar',
    roles: [OWNER],
    element: <PlaceholderPage title="Mis citas" description="Solicita y consulta las citas de tus mascotas." />,
  },
]
