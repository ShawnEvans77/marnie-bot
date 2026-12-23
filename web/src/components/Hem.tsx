import { useId } from 'react'

/** The scalloped hem of Marnie's dress, with its cut-out triangles. The holes show the colour it hangs over. */
export function Hem({ className = 'top-full text-dress', hole = 'fill-ground' }: { className?: string; hole?: string }) {
  const id = useId()
  return (
    <svg aria-hidden="true" className={`absolute inset-x-0 -mt-px block h-16 w-full ${className}`}>
      <pattern id={id} width="128" height="64" patternUnits="userSpaceOnUse">
        <path d="M0 0H128V24C124 50 98 62 64 62S4 50 0 24Z" fill="currentColor" />
        <path d="M64 12 82 40H46Z" className={hole} />
      </pattern>
      <rect width="100%" height="64" fill={`url(#${id})`} />
    </svg>
  )
}
