import { useEffect, useState } from 'react'
import { getHealth } from './api/client'
import logo from './logo.png'

type Estado = 'cargando' | 'ok' | 'error'

export default function App() {
  const [estado, setEstado] = useState<Estado>('cargando')

  useEffect(() => {
    getHealth()
      .then(() => setEstado('ok'))
      .catch(() => setEstado('error'))
  }, [])

  return (
    <main className="inicio">
      <img src={logo} alt="VetCare" className="logo" />
      <h1>VetCare</h1>
      <p>Sistema de gestión para clínica veterinaria</p>
      <p className={`estado estado-${estado}`}>
        {estado === 'cargando' && 'Conectando con la API…'}
        {estado === 'ok' && 'API conectada'}
        {estado === 'error' && 'No se pudo conectar con la API'}
      </p>
    </main>
  )
}
