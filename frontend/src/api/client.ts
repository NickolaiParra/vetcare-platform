import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { useAuthStore } from '../auth/store'

const baseURL = import.meta.env.VITE_API_URL ?? '/api'

/**
 * Cliente HTTP único para hablar con la API de Django.
 * - Agrega el access token (JWT) a cada petición.
 * - Si la API responde 401, renueva el token una sola vez y repite la petición.
 * - Si la renovación falla (logout, inactividad o token vencido), cierra la sesión local.
 */
export const api = axios.create({
  baseURL,
  headers: { 'Content-Type': 'application/json' },
})

/** Endpoints que no deben disparar la renovación automática. */
const AUTH_PATHS = ['/accounts/login/', '/accounts/token/refresh/']

api.interceptors.request.use((config) => {
  const { access } = useAuthStore.getState()
  if (access) config.headers.Authorization = `Bearer ${access}`
  return config
})

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

let refreshing: Promise<string> | null = null

/** Renueva los tokens. Si llegan varias peticiones con 401 a la vez, comparten la misma renovación. */
function refreshAccessToken(): Promise<string> {
  refreshing ??= (async () => {
    const { refresh } = useAuthStore.getState()
    if (!refresh) throw new Error('Sin refresh token')
    const { data } = await axios.post<{ access: string; refresh: string }>(
      `${baseURL}/accounts/token/refresh/`,
      { refresh },
    )
    useAuthStore.getState().setTokens(data)
    return data.access
  })().finally(() => {
    refreshing = null
  })
  return refreshing
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined
    const isAuthCall = AUTH_PATHS.some((path) => config?.url?.includes(path))
    if (error.response?.status !== 401 || !config || config._retried || isAuthCall) {
      throw error
    }
    config._retried = true
    try {
      const access = await refreshAccessToken()
      config.headers.Authorization = `Bearer ${access}`
      return api(config)
    } catch {
      useAuthStore.getState().clear('expired')
      throw error
    }
  },
)

/** Mensaje legible de un error de la API (campo `detail` de DRF) o uno genérico. */
export function apiErrorMessage(error: unknown, fallback = 'Ocurrió un error. Intenta de nuevo.'): string {
  if (axios.isAxiosError<{ detail?: string }>(error)) {
    if (!error.response) return 'No se pudo conectar con el servidor.'
    return error.response.data?.detail ?? fallback
  }
  return fallback
}

export async function getHealth(): Promise<{ status: string }> {
  const { data } = await api.get<{ status: string }>('/health/')
  return data
}

/** Errores por campo que devuelve DRF al validar (p. ej. { email: ["..."] }), ya como texto. */
export function apiFieldErrors(error: unknown): Record<string, string> {
  if (!axios.isAxiosError(error) || error.response?.status !== 400) return {}
  const data = error.response.data as Record<string, unknown>
  const result: Record<string, string> = {}
  for (const [field, messages] of Object.entries(data ?? {})) {
    if (field === 'detail' || field === 'code') continue
    result[field] = flatten(messages).join(' ')
  }
  return result
}

function flatten(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(flatten)
  if (value && typeof value === 'object') return Object.values(value).flatMap(flatten)
  return [String(value)]
}
