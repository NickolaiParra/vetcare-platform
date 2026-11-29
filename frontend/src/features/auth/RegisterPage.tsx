import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { registerOwner, type OwnerRegistration } from '../../api/auth'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { useAuthStore } from '../../auth/store'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { Form, Select, TextField } from '../../components/Form'
import { TermsCheckbox } from '../../components/PrivacyPolicy'
import logo from '../../logo.png'
import { EMAIL_PATTERN, validateNewPassword } from './validation'

const CHANNELS = [
  { value: 'EMAIL', label: 'Correo electrónico' },
  { value: 'WHATSAPP', label: 'WhatsApp' },
  { value: 'SMS', label: 'SMS' },
]

type Fields = OwnerRegistration & { password_confirm: string }
type Errors = Partial<Record<keyof Fields, string>>

function validate(input: Fields): Errors {
  const errors: Errors = {}
  if (!input.first_name.trim()) errors.first_name = 'Escribe tu nombre.'
  if (!input.last_name.trim()) errors.last_name = 'Escribe tu apellido.'
  if (!/^[0-9A-Za-z-]{5,20}$/.test(input.national_id.trim())) {
    errors.national_id = 'Escribe tu cédula (solo números y letras).'
  }
  if (!EMAIL_PATTERN.test(input.email.trim())) errors.email = 'Escribe un correo válido.'
  Object.assign(errors, validateNewPassword(input.password, input.password_confirm))
  if (!input.accept_terms) errors.accept_terms = 'Debes aceptar la política para crear tu cuenta.'
  return errors
}

/** Autorregistro del propietario (FR_01, FR_02, US_OWNER_03). Al terminar entra al portal. */
export function RegisterPage() {
  const navigate = useNavigate()
  const setSession = useAuthStore((state) => state.setSession)
  const [input, setInput] = useState<Fields>({
    first_name: '',
    last_name: '',
    national_id: '',
    email: '',
    phone: '',
    preferred_contact_channel: 'EMAIL',
    password: '',
    password_confirm: '',
    accept_terms: false,
  })
  const [errors, setErrors] = useState<Errors>({})

  const register = useMutation({
    mutationFn: registerOwner,
    onSuccess: (session) => {
      setSession(session)
      navigate('/portal', { replace: true })
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validate(input)
    setErrors(found)
    if (Object.keys(found).length > 0) return
    register.mutate({
      first_name: input.first_name.trim(),
      last_name: input.last_name.trim(),
      national_id: input.national_id.trim(),
      email: input.email.trim(),
      phone: input.phone.trim(),
      preferred_contact_channel: input.preferred_contact_channel,
      password: input.password,
      accept_terms: input.accept_terms,
    })
  }

  const generalError =
    register.isError && Object.keys(apiFieldErrors(register.error)).length === 0
      ? apiErrorMessage(register.error)
      : null

  return (
    <div className="login-screen">
      <div className="login-blob login-blob-a" aria-hidden="true" />
      <div className="login-blob login-blob-b" aria-hidden="true" />
      <main className="login-card login-card-wide">
        <img src={logo} alt="" className="login-logo" />
        <h1 className="brand brand-lg">Crea tu cuenta</h1>
        <p className="login-subtitle">
          Con tu cuenta verás la información de tus mascotas y podrás solicitar citas.
        </p>

        {generalError && <Alert tone="error">{generalError}</Alert>}

        <Form onSubmit={onSubmit} className="login-form">
          <div className="form-row">
            <TextField
              label="Nombre"
              autoComplete="given-name"
              value={input.first_name}
              onChange={(event) => set('first_name', event.target.value)}
              error={errors.first_name}
              autoFocus
            />
            <TextField
              label="Apellido"
              autoComplete="family-name"
              value={input.last_name}
              onChange={(event) => set('last_name', event.target.value)}
              error={errors.last_name}
            />
          </div>
          <div className="form-row">
            <TextField
              label="Cédula"
              inputMode="numeric"
              value={input.national_id}
              onChange={(event) => set('national_id', event.target.value)}
              error={errors.national_id}
            />
            <TextField
              label="Teléfono (opcional)"
              type="tel"
              autoComplete="tel"
              value={input.phone}
              onChange={(event) => set('phone', event.target.value)}
              error={errors.phone}
            />
          </div>
          <TextField
            label="Correo electrónico"
            type="email"
            autoComplete="email"
            placeholder="nombre@correo.com"
            value={input.email}
            onChange={(event) => set('email', event.target.value)}
            error={errors.email}
          />
          <Select
            label="¿Por dónde prefieres recibir avisos?"
            options={CHANNELS}
            value={input.preferred_contact_channel}
            onChange={(event) =>
              set('preferred_contact_channel', event.target.value as Fields['preferred_contact_channel'])
            }
            error={errors.preferred_contact_channel}
          />
          <div className="form-row">
            <TextField
              label="Contraseña"
              type="password"
              autoComplete="new-password"
              value={input.password}
              onChange={(event) => set('password', event.target.value)}
              error={errors.password}
              hint="Mínimo 8 caracteres, que no sean solo números."
            />
            <TextField
              label="Repite la contraseña"
              type="password"
              autoComplete="new-password"
              value={input.password_confirm}
              onChange={(event) => set('password_confirm', event.target.value)}
              error={errors.password_confirm}
            />
          </div>
          <TermsCheckbox
            checked={input.accept_terms}
            onChange={(checked) => set('accept_terms', checked)}
            error={errors.accept_terms}
          />
          <Button type="submit" fullWidth loading={register.isPending}>
            Crear cuenta
          </Button>
        </Form>

        <p className="login-footer">
          ¿Ya tienes cuenta? <Link to="/login">Inicia sesión</Link>
        </p>
      </main>
    </div>
  )
}
