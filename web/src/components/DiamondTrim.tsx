import { useId } from 'react'

/** The row of steel diamonds sewn along the edge of Marnie's jacket. */
export function DiamondTrim({ className = '' }: { className?: string }) {
  const id = useId()
  return (
    <svg aria-hidden="true" className={`block h-2.5 w-full text-steel ${className}`}>
      <pattern id={id} width="22" height="10" patternUnits="userSpaceOnUse">
        <path d="M0 5 11 0 22 5 11 10Z" fill="currentColor" />
      </pattern>
      <rect width="100%" height="10" fill={`url(#${id})`} />
    </svg>
  )
}
