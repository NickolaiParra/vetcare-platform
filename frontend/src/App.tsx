import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import axios from 'axios'
import { RouterProvider } from 'react-router'
import { router } from './app/router'
import { useIdleLogout } from './auth/hooks'
import { useAuthStore } from './auth/store'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // No reintenta errores de autenticación, permisos o validación.
      retry: (failureCount, error) => {
        const status = axios.isAxiosError(error) ? error.response?.status : undefined
        if (status && status >= 400 && status < 500) return false
        return failureCount < 2
      },
    },
  },
})

// Privacidad: los datos en caché son de quien inició sesión. Se borran cuando la sesión termina
// por cualquier vía (cierre, inactividad, token vencido) o cuando entra otro usuario, para que
// nunca se vea lo del anterior. Recargar la página con la misma sesión no los borra.
useAuthStore.subscribe((state, previous) => {
  const ended = Boolean(previous.access) && !state.access
  const otherUser = Boolean(state.user) && state.user?.id !== previous.user?.id
  if (ended || otherUser) queryClient.clear()
})

export default function App() {
  useIdleLogout()
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}
