import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { apiErrorMessage, apiFieldErrors } from '../../api/client'
import { createStaff, updateStaff, type StaffInput, type StaffMember } from '../../api/staff'
import { ROLE_LABELS, STAFF_ROLES, ROLES, type Role } from '../../auth/roles'
import { Button } from '../../components/Button'
import { Alert } from '../../components/Feedback'
import { CheckboxGroup, Form, TextField } from '../../components/Form'
import { Modal } from '../../components/Modal'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const ROLE_OPTIONS = [...STAFF_ROLES, ROLES.OWNER].map((role) => ({ value: role, label: ROLE_LABELS[role] }))

type Errors = Partial<Record<keyof StaffInput, string>>

function validate(input: StaffInput, creating: boolean): Errors {
  const errors: Errors = {}
  if (!input.first_name.trim()) errors.first_name = 'Escribe el nombre.'
  if (!input.last_name.trim()) errors.last_name = 'Escribe el apellido.'
  if (!EMAIL_PATTERN.test(input.email.trim())) errors.email = 'Escribe un correo válido.'
  if (!input.roles.some((role) => STAFF_ROLES.includes(role))) {
    errors.roles = 'Elige al menos un rol de la clínica.'
  }
  if (creating && input.password.length < 8) errors.password = 'Mínimo 8 caracteres.'
  if (!creating && input.password && input.password.length < 8) errors.password = 'Mínimo 8 caracteres.'
  return errors
}

interface Props {
  /** Si viene, se edita esa cuenta; si no, se crea una nueva. */
  member?: StaffMember
  onClose: () => void
  onSaved: (member: StaffMember, created: boolean) => void
}

/** Formulario para crear o editar una cuenta del personal y sus roles (FR_12, FR_13). */
export function StaffFormModal({ member, onClose, onSaved }: Props) {
  const creating = !member
  const queryClient = useQueryClient()
  const [input, setInput] = useState<StaffInput>({
    first_name: member?.first_name ?? '',
    last_name: member?.last_name ?? '',
    email: member?.email ?? '',
    phone: member?.phone ?? '',
    roles: member?.roles ?? [],
    password: '',
  })
  const [errors, setErrors] = useState<Errors>({})

  const save = useMutation({
    mutationFn: (data: StaffInput) => (member ? updateStaff(member.id, data) : createStaff(data)),
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ['staff'] })
      onSaved(saved, creating)
    },
    onError: (error) => setErrors(apiFieldErrors(error)),
  })

  const set = <K extends keyof StaffInput>(key: K, value: StaffInput[K]) =>
    setInput((current) => ({ ...current, [key]: value }))

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validate(input, creating)
    setErrors(found)
    if (Object.keys(found).length === 0) save.mutate({ ...input, email: input.email.trim() })
  }

  const generalError =
    save.isError && Object.keys(apiFieldErrors(save.error)).length === 0 ? apiErrorMessage(save.error) : null
  const rolesChanged =
    member && [...member.roles].sort().join() !== [...input.roles].sort().join()

  return (
    <Modal
      title={creating ? 'Nueva cuenta del personal' : 'Editar cuenta'}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" form="staff-form" loading={save.isPending}>
            {creating ? 'Crear cuenta' : 'Guardar cambios'}
          </Button>
        </>
      }
    >
      {generalError && <Alert tone="error">{generalError}</Alert>}
      <Form id="staff-form" onSubmit={onSubmit}>
        <div className="form-row">
          <TextField
            label="Nombre"
            value={input.first_name}
            onChange={(event) => set('first_name', event.target.value)}
            error={errors.first_name}
            autoFocus
          />
          <TextField
            label="Apellido"
            value={input.last_name}
            onChange={(event) => set('last_name', event.target.value)}
            error={errors.last_name}
          />
        </div>
        <div className="form-row">
          <TextField
            label="Correo electrónico"
            type="email"
            value={input.email}
            onChange={(event) => set('email', event.target.value)}
            error={errors.email}
          />
          <TextField
            label="Teléfono (opcional)"
            type="tel"
            value={input.phone}
            onChange={(event) => set('phone', event.target.value)}
            error={errors.phone}
          />
        </div>
        <CheckboxGroup
          label="Roles"
          options={ROLE_OPTIONS}
          value={input.roles}
          onChange={(roles) => set('roles', roles as Role[])}
          error={errors.roles}
          hint="Puede tener varios. Los permisos son la suma de sus roles."
        />
        {rolesChanged && (
          <Alert tone="info">Los roles nuevos aplican desde el próximo inicio de sesión de este usuario.</Alert>
        )}
        <TextField
          label={creating ? 'Contraseña inicial' : 'Nueva contraseña (opcional)'}
          type="password"
          autoComplete="new-password"
          value={input.password}
          onChange={(event) => set('password', event.target.value)}
          error={errors.password}
          hint={creating ? 'Compártela con la persona; podrá cambiarla después.' : 'Déjala vacía para no cambiarla.'}
        />
      </Form>
    </Modal>
  )
}
