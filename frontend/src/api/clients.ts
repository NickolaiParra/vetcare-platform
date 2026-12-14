import { api } from './client'
import type { Page } from './staff'

export type ContactChannel = 'EMAIL' | 'SMS' | 'WHATSAPP'
export type SpeciesGroup = 'DOG' | 'CAT' | 'EXOTIC'
export type PetStatus = 'ACTIVE' | 'INACTIVE' | 'DECEASED'

export const CONTACT_CHANNEL_LABELS: Record<ContactChannel, string> = {
  EMAIL: 'Correo electrónico',
  SMS: 'SMS',
  WHATSAPP: 'WhatsApp',
}

export const PET_STATUS_LABELS: Record<PetStatus, string> = {
  ACTIVE: 'Activa',
  INACTIVE: 'Inactiva',
  DECEASED: 'Fallecida',
}

export interface Species {
  id: number
  species_name: string
  consultation_group: SpeciesGroup
}

export interface Pet {
  id: string
  name: string
  species: Species
  breed: string
  date_of_birth: string | null
  gender: string
  current_weight: string | null
  allergies: string
  status: PetStatus
}

export interface Owner {
  id: string
  national_id: string
  first_name: string
  last_name: string
  email: string
  phone: string
  address: string
  preferred_contact_channel: ContactChannel
  has_portal_account: boolean
  /** Si la cuenta del portal está activa; null si todavía no tiene cuenta. */
  portal_account_active: boolean | null
  created_at: string
  pets: Pet[]
}

export interface PetInput {
  species: number
  name: string
  breed?: string
  date_of_birth?: string | null
  gender?: string
  current_weight?: string | null
  allergies?: string
}

export interface OwnerInput {
  national_id: string
  first_name: string
  last_name: string
  email?: string
  phone?: string
  address?: string
  preferred_contact_channel: ContactChannel
  pets?: PetInput[]
}

const OWNERS = '/clients/owners/'

/** Busca por nombre, apellido, cédula o nombre de mascota, sin importar tildes (FR_25). */
export async function searchOwners(search: string, page = 1): Promise<Page<Owner>> {
  const params = { page, ...(search.trim() ? { search: search.trim() } : {}) }
  const { data } = await api.get<Page<Owner>>(OWNERS, { params })
  return data
}

export async function getOwner(id: string): Promise<Owner> {
  const { data } = await api.get<Owner>(`${OWNERS}${id}/`)
  return data
}

/** Registra un propietario y, si vienen, sus mascotas (FR_16, FR_18). */
export async function registerOwner(input: OwnerInput): Promise<Owner> {
  const { data } = await api.post<Owner>(OWNERS, input)
  return data
}

/** Vincula una mascota nueva a un propietario registrado (FR_18). */
export async function addPet(ownerId: string, input: PetInput): Promise<Pet> {
  const { data } = await api.post<Pet>(`${OWNERS}${ownerId}/pets/`, input)
  return data
}

/** Envía al propietario el enlace para activar su cuenta del portal (FR_17, endpoint de T15). */
export async function inviteOwner(ownerId: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(`/accounts/owners/${ownerId}/invite/`)
  return data
}

export async function listSpecies(): Promise<Species[]> {
  const { data } = await api.get<Species[]>('/clients/species/')
  return data
}

/** Ficha del propietario dueño de la cuenta del portal, con sus mascotas (FR_30, US_OWNER_01). */
export async function getMyOwnerProfile(): Promise<Owner> {
  const { data } = await api.get<Owner>(`${OWNERS}me/`)
  return data
}

/** Desactiva o reactiva el acceso del propietario al portal. Su ficha y mascotas se conservan. */
export async function setOwnerPortalAccess(ownerId: string, active: boolean): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(
    `/accounts/owners/${ownerId}/${active ? 'activate' : 'deactivate'}/`,
  )
  return data
}
