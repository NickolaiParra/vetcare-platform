/** Utilidades de la grilla de tiempo (`TimeGrid`): minutos desde la medianoche y carriles. */

/** "08:30:00" o "08:30" → minutos desde la medianoche. */
export const timeToMinutes = (value: string) => {
  const [hours, minutes] = value.split(':').map(Number)
  return hours * 60 + minutes
}

/** Minutos desde la medianoche → "08:30". */
export const minutesToTime = (value: number) =>
  `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`

/** Minutos desde la medianoche de un instante, en la hora local del navegador. */
export const instantToMinutes = (value: string | Date) => {
  const date = new Date(value)
  return date.getHours() * 60 + date.getMinutes()
}

/**
 * Reparte en carriles los bloques de una misma columna que se cruzan en el tiempo, para
 * dibujarlos lado a lado. Devuelve los bloques con `lane` y `lanes` (carriles del grupo).
 */
export function assignLanes<T extends { start: number; end: number }>(items: T[]): (T & { lane: number; lanes: number })[] {
  const sorted = [...items].sort((a, b) => a.start - b.start || b.end - a.end)
  const result: (T & { lane: number; lanes: number })[] = []
  let group: (T & { lane: number; lanes: number })[] = []
  let groupEnd = -1
  const closeGroup = () => {
    const lanes = Math.max(1, ...group.map((item) => item.lane + 1))
    for (const item of group) item.lanes = lanes
    result.push(...group)
    group = []
  }
  for (const item of sorted) {
    if (group.length > 0 && item.start >= groupEnd) closeGroup()
    const busy = new Set(group.filter((other) => other.end > item.start).map((other) => other.lane))
    let lane = 0
    while (busy.has(lane)) lane += 1
    group.push({ ...item, lane, lanes: 1 })
    groupEnd = Math.max(groupEnd, item.end)
  }
  if (group.length > 0) closeGroup()
  return result
}
