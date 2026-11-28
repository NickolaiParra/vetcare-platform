import { Link } from 'react-router'
import { homePathFor } from '../auth/roles'
import { useCurrentUser } from '../auth/store'

function ErrorScreen({ code, title, message }: { code: string; title: string; message: string }) {
  const user = useCurrentUser()
  return (
    <div className="error-screen">
      <p className="error-code">{code}</p>
      <h1 className="page-title">{title}</h1>
      <p className="page-subtitle">{message}</p>
      <Link to={user ? homePathFor(user.roles) : '/login'} className="btn btn-primary">
        Volver al inicio
      </Link>
    </div>
  )
}

export function ForbiddenPage() {
  return (
    <ErrorScreen
      code="403"
      title="Sin acceso"
      message="Tu rol no tiene permiso para ver esta pantalla. Si crees que es un error, habla con el administrador."
    />
  )
}

export function NotFoundPage() {
  return <ErrorScreen code="404" title="Página no encontrada" message="La dirección que buscas no existe." />
}
