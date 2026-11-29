import type { User } from '../auth/store'
import { api } from './client'

export interface LoginResponse {
  access: string
  refresh: string
  user: User
}

export async function login(email: string, password: string): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>('/accounts/login/', { email, password })
  return data
}

export async function logout(refresh: string | null): Promise<void> {
  await api.post('/accounts/logout/', refresh ? { refresh } : {})
}

export async function getMe(): Promise<User> {
  const { data } = await api.get<User>('/accounts/me/')
  return data
}

export interface OwnerRegistration {
  first_name: string
  last_name: string
  national_id: string
  email: string
  phone: string
  preferred_contact_channel: 'EMAIL' | 'SMS' | 'WHATSAPP'
  password: string
  accept_terms: boolean
}

/** Autorregistro del propietario. Devuelve la sesión ya iniciada. */
export async function registerOwner(input: OwnerRegistration): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>('/accounts/register/', input)
  return data
}

export interface Invitation {
  first_name: string
  last_name: string
  email: string
}

export async function getInvitation(token: string): Promise<Invitation> {
  const { data } = await api.get<Invitation>(`/accounts/invitations/${encodeURIComponent(token)}/`)
  return data
}

/** Activa la cuenta del propietario invitado. Devuelve la sesión ya iniciada. */
export async function activateInvitation(
  token: string,
  password: string,
  acceptTerms: boolean,
): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>(
    `/accounts/invitations/${encodeURIComponent(token)}/activate/`,
    { password, accept_terms: acceptTerms },
  )
  return data
}
