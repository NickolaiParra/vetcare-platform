/** Edad legible a partir de la fecha de nacimiento: "3 años", "8 meses", "2 semanas" o "Menos de una semana". */
export function petAge(dateOfBirth: string | null): string {
  if (!dateOfBirth) return 'Sin fecha de nacimiento'
  const born = new Date(`${dateOfBirth}T00:00:00`)
  const now = new Date()
  let months = (now.getFullYear() - born.getFullYear()) * 12 + now.getMonth() - born.getMonth()
  if (now.getDate() < born.getDate()) months -= 1
  if (months >= 12) {
    const years = Math.floor(months / 12)
    return `${years} año${years === 1 ? '' : 's'}`
  }
  if (months >= 1) return `${months} mes${months === 1 ? '' : 'es'}`
  const weeks = Math.max(0, Math.floor((now.getTime() - born.getTime()) / (7 * 24 * 3600 * 1000)))
  if (weeks === 0) return 'Menos de una semana'
  return `${weeks} semana${weeks === 1 ? '' : 's'}`
}

/** Fecha sin hora ("2026-12-04") en hora local: con new Date(value) se correría un día. */
export const formatDay = (value: string) =>
  new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`))

export const formatDate = (value: string) =>
  new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium' }).format(new Date(value))

export const formatDateTime = (value: string) =>
  new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
