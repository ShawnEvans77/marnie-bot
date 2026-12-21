export const number = new Intl.NumberFormat('en')

/** 93784 seconds becomes "1d 2h". Only the two largest units are shown. */
export function duration(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const units: [number, string][] = [
    [Math.floor(total / 86400), 'd'],
    [Math.floor(total / 3600) % 24, 'h'],
    [Math.floor(total / 60) % 60, 'm'],
    [total % 60, 's'],
  ]
  const first = units.findIndex(([amount]) => amount > 0)
  if (first === -1) return '0s'
  return units.slice(first, first + 2).filter(([amount]) => amount > 0).map(([amount, unit]) => `${amount}${unit}`).join(' ')
}
