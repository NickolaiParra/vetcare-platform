import type { ReactNode } from 'react'
import type { IconName } from '../components/Icon'
import { ROLES, STAFF_ROLES, type Role } from '../auth/roles'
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
}

const { ADMINISTRATOR, VETERINARIAN, RECEPTIONIST, ASSISTANT, OWNER } = ROLES

/**
 * Pantallas del personal (menú lateral). Para agregar una pantalla:
 * 1. Crea el componente en src/features/<modulo>/ o src/pages/.
 * 2. Agrega aquí su ruta con los roles que pueden verla.
 * El menú y la protección por rol se generan solos a partir de esta lista.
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
    roles: [RECEPTIONIST, VETERINARIAN],
    element: <PlaceholderPage title="Clientes y pacientes" description="Registro de propietarios y mascotas." />,
  },
  {
    path: '/historias',
    label: 'Historias clínicas',
    icon: 'clipboard',
    roles: [VETERINARIAN],
    element: <PlaceholderPage title="Historias clínicas" description="Consultas, vacunas y prescripciones." />,
  },
  {
    path: '/hospitalizacion',
    label: 'Hospitalización',
    icon: 'bed',
    roles: [VETERINARIAN, ASSISTANT],
    element: <PlaceholderPage title="Hospitalización" description="Mapa de ocupación y registro de rondas." />,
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
    element: <PlaceholderPage title="Farmacia e inventario" description="Stock por lote, alertas y proveedores." />,
  },
  {
    path: '/inventario/recepciones',
    label: 'Recepción de compras',
    icon: 'pill',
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
