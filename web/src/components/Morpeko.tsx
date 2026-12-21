import { isWaiting, type Mood } from '../lib/bots'

/** Morpeko is the status light: Full Belly when Marnie is fine, Hangry when she isn't. */
export function Morpeko({ mood, size, className = '' }: { mood: Mood; size: number; className?: string }) {
  const hangry = mood === 'unreachable' || mood === 'failed'
  const form = hangry ? 'morpeko-hangry' : 'morpeko'

  return (
    <img
      key={form}
      src={`/pokemon/${form}.webp`}
      width={size}
      height={size}
      alt={hangry ? 'Morpeko in Hangry Mode, looking furious' : 'Morpeko in Full Belly Mode'}
      data-waiting={isWaiting(mood)}
      className={`mood object-contain ${mood === 'online' || hangry ? '' : 'grayscale'} ${className}`}
    />
  )
}
