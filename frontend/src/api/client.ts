import axios from 'axios'

/**
 * Cliente HTTP único para hablar con la API de Django.
 * T10 (Gabriel) le agrega el token JWT y el refresh con interceptores.
 */
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '/api',
  headers: { 'Content-Type': 'application/json' },
})

export async function getHealth(): Promise<{ status: string }> {
  const { data } = await api.get<{ status: string }>('/health/')
  return data
}
