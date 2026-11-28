import type { Role } from '../auth/roles'
import { api } from './client'

export interface StaffMember {
  id: string
  email: string
  first_name: string
  last_name: string
  phone: string
  is_active: boolean
  is_locked: boolean
  roles: Role[]
  created_at: string
  last_login: string | null
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface StaffFilters {
  search?: string
  role?: Role | ''
  is_active?: 'true' | 'false' | ''
  page?: number
}

export interface StaffInput {
  first_name: string
  last_name: string
  email: string
  phone: string
  roles: Role[]
  /** Obligatoria al crear; al editar, vacía significa "no cambiar". */
  password: string
}

const URL = '/accounts/staff/'

export async function listStaff(filters: StaffFilters): Promise<Page<StaffMember>> {
  const params = Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== '' && value != null))
  const { data } = await api.get<Page<StaffMember>>(URL, { params })
  return data
}

export async function createStaff(input: StaffInput): Promise<StaffMember> {
  const { data } = await api.post<StaffMember>(URL, input)
  return data
}

export async function updateStaff(id: string, input: Partial<StaffInput>): Promise<StaffMember> {
  const body = { ...input }
  if (!body.password) delete body.password
  const { data } = await api.patch<StaffMember>(`${URL}${id}/`, body)
  return data
}

export async function setStaffActive(id: string, active: boolean): Promise<StaffMember> {
  const { data } = await api.post<StaffMember>(`${URL}${id}/${active ? 'activate' : 'deactivate'}/`)
  return data
}
