import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { activateInvitation, getInvitation } from '../../api/auth'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { useAuthStore } from '../../auth/store'
import { Button } from '../../components/Button'
import { Alert, Spinner } from '../../components/Feedback'
import { Form, TextField } from '../../components/Form'
import { TermsCheckbox } from '../../components/PrivacyPolicy'
import logo from '../../logo.png'
import { validateNewPassword } from './validation'

/** Activación de la cuenta con el enlace que envía la clínica (FR_17, FR_02). */
export function ActivatePage() {
  const { token = '' } = useParams()
  const navigate = useNavigate()
  const setSession = useAuthStore((state) => state.setSession)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [acceptTerms, setAcceptTerms] = useState(false)
  const [errors, setErrors] = useState<{
    password?: string
    password_confirm?: string
    accept_terms?: string
  }>({})

  const invitation = useQuery({ queryKey: ['invitation', token], queryFn: () => getInvitation(token) })
  const activate = useMutation({
    mutationFn: () => activateInvitation(token, password, acceptTerms),
    onSuccess: (session) => {
      setSession(session)
      navigate('/portal', { replace: true })
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found: typeof errors = validateNewPassword(password, confirm)
    if (!acceptTerms) found.accept_terms = 'Debes aceptar la política para activar tu cuenta.'
    setErrors(found)
    if (Object.keys(found).length === 0) activate.mutate()
  }

  const generalError =
    activate.isError && Object.keys(apiFieldErrors(activate.error)).length === 0
      ? apiErrorMessage(activate.error)
      : null

  return (
    <div className="login-screen">
      <div className="login-blob login-blob-a" aria-hidden="true" />
      <div className="login-blob login-blob-b" aria-hidden="true" />
      <main className="login-card">
        <img src={logo} alt="" className="login-logo" />
        <h1 className="brand brand-lg">Activa tu cuenta</h1>

        {invitation.isPending ? (
          <Spinner label="Revisando tu invitación…" />
        ) : invitation.isError ? (
          <>
            <Alert tone="error">{apiErrorMessage(invitation.error)}</Alert>
            <p className="login-footer">
              <Link to="/login">Ir a iniciar sesión</Link>
            </p>
          </>
        ) : (
          <>
            <p className="login-subtitle">
              Hola, {invitation.data.first_name}. Elige una contraseña para entrar al portal con{' '}
              <strong>{invitation.data.email}</strong>.
            </p>
            {generalError && <Alert tone="error">{generalError}</Alert>}
            <Form onSubmit={onSubmit} className="login-form">
              <TextField
                label="Contraseña"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                error={errors.password}
                hint="Mínimo 8 caracteres, que no sean solo números."
                autoFocus
              />
              <TextField
                label="Repite la contraseña"
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(event) => setConfirm(event.target.value)}
                error={errors.password_confirm}
              />
              <TermsCheckbox checked={acceptTerms} onChange={setAcceptTerms} error={errors.accept_terms} />
              <Button type="submit" fullWidth loading={activate.isPending}>
                Activar cuenta
              </Button>
            </Form>
          </>
        )}
      </main>
    </div>
  )
}
