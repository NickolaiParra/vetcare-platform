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
