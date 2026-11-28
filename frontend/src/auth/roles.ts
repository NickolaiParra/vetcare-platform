/** Roles del sistema. Deben coincidir con RoleName del backend (apps/accounts/models.py). */
export const ROLES = {
  ADMINISTRATOR: 'ADMINISTRATOR',
  VETERINARIAN: 'VETERINARIAN',
  RECEPTIONIST: 'RECEPTIONIST',
  ASSISTANT: 'ASSISTANT',
  OWNER: 'OWNER',
} as const

export type Role = (typeof ROLES)[keyof typeof ROLES]

export const ROLE_LABELS: Record<Role, string> = {
  ADMINISTRATOR: 'Administrador',
  VETERINARIAN: 'Veterinario',
  RECEPTIONIST: 'Recepcionista',
  ASSISTANT: 'Asistente veterinario',
  OWNER: 'Propietario',
}

/** Los roles del personal de la clínica (todos menos el propietario). */
export const STAFF_ROLES: Role[] = [
  ROLES.ADMINISTRATOR,
  ROLES.VETERINARIAN,
  ROLES.RECEPTIONIST,
  ROLES.ASSISTANT,
]

/** Misma regla que el backend: basta con que uno de los roles del usuario esté permitido. */
export function hasAnyRole(userRoles: readonly Role[], allowed: readonly Role[]): boolean {
  return userRoles.some((role) => allowed.includes(role))
}

/** Un usuario que solo es propietario usa el portal; con cualquier rol de personal, la vista interna. */
export function isOwnerOnly(userRoles: readonly Role[]): boolean {
  return !hasAnyRole(userRoles, STAFF_ROLES)
}

/** Pantalla de inicio según los roles: portal para propietarios, inicio interno para el personal. */
export function homePathFor(userRoles: readonly Role[]): string {
  return isOwnerOnly(userRoles) ? '/portal' : '/inicio'
}
