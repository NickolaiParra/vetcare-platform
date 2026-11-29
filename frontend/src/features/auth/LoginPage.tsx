import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { apiErrorMessage } from '../../api/client'
import { useLogin } from '../../auth/hooks'
import { homePathFor } from '../../auth/roles'
import { useAuthStore } from '../../auth/store'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, TextField } from '../../components/Form'
import { PrivacyLink } from '../../components/PrivacyPolicy'
import logo from '../../logo.png'
import { EMAIL_PATTERN } from './validation'


interface Errors {
  email?: string
  password?: string
}

function validate(email: string, password: string): Errors {
  const errors: Errors = {}
  if (!email.trim()) errors.email = 'Escribe tu correo.'
  else if (!EMAIL_PATTERN.test(email.trim())) errors.email = 'Escribe un correo válido.'
  if (!password) errors.password = 'Escribe tu contraseña.'
  return errors
}

/** Inicio de sesión (FR_03, FR_04, FR_05). */
export function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const endedReason = useAuthStore((state) => state.endedReason)
  const login = useLogin()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validate(email, password)
    setErrors(found)
    if (found.email || found.password) return
    login.mutate(
      { email: email.trim(), password },
      { onSuccess: ({ user }) => navigate(from ?? homePathFor(user.roles), { replace: true }) },
    )
  }

  return (
    <div className="login-screen">
      <div className="login-blob login-blob-a" aria-hidden="true" />
      <div className="login-blob login-blob-b" aria-hidden="true" />
      <main className="login-card">
        <img src={logo} alt="" className="login-logo" />
        <p className="login-welcome">Bienvenido a</p>
        <h1 className="brand brand-xl">VetCare</h1>
        <p className="login-subtitle">Sistema de gestión para clínicas veterinarias</p>

        {login.isError && <Alert tone="error">{apiErrorMessage(login.error)}</Alert>}
        {!login.isError && endedReason === 'expired' && (
          <Alert tone="warning">Tu sesión terminó por inactividad. Inicia sesión de nuevo.</Alert>
        )}

        <Form onSubmit={onSubmit} className="login-form">
          <TextField
            label="Correo electrónico"
            type="email"
            autoComplete="username"
            placeholder="nombre@correo.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            error={errors.email}
            autoFocus
          />
          <TextField
            label="Contraseña"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            error={errors.password}
          />
          <Button type="submit" fullWidth loading={login.isPending}>
            Iniciar sesión
          </Button>
        </Form>

        <p className="login-footer">
          ¿No tienes cuenta? <Link to="/registro">Regístrate</Link>
        </p>
        <p className="login-footer login-legal">
          <PrivacyLink />
        </p>
      </main>
    </div>
  )
}
