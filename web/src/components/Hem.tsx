import { useId } from 'react'

/** The scalloped hem of Marnie's dress, with its cut-out triangles. */
export function Hem() {
  const id = useId()
  return (
    <svg aria-hidden="true" className="absolute inset-x-0 top-full -mt-px block h-16 w-full text-dress">
      <pattern id={id} width="128" height="64" patternUnits="userSpaceOnUse">
        <path d="M0 0H128V24C124 50 98 62 64 62S4 50 0 24Z" fill="currentColor" />
        <path d="M64 12 82 40H46Z" className="fill-ground" />
      </pattern>
      <rect width="100%" height="64" fill={`url(#${id})`} />
    </svg>
  )
}
