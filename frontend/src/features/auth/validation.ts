export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** Revisión rápida en el navegador. La API aplica además los validadores de Django. */
export function validateNewPassword(
  password: string,
  confirm: string,
): { password?: string; password_confirm?: string } {
  const errors: { password?: string; password_confirm?: string } = {}
  if (password.length < 8) errors.password = 'Mínimo 8 caracteres.'
  else if (/^\d+$/.test(password)) errors.password = 'No puede tener solo números.'
  if (confirm !== password) errors.password_confirm = 'Las contraseñas no coinciden.'
  return errors
}
