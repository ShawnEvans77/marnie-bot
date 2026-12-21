import { Fragment, type ReactNode } from 'react'

const pattern = /(``.+?``[.,]?|\*\*.+?\*\*|_[^_]+_)/g

/** Renders the bits of Discord markdown Marnie uses: ``code``, **bold** and _italics_.
 *  `code` can draw a piece of code its own way, or return null for the usual look. */
export function Markup({ text, code }: { text: string; code?: (text: string, after: string) => ReactNode }): ReactNode {
  return text.split(pattern).map((part, index) => {
    if (part.startsWith('``')) {
      // The full stop or comma stays with the code so it can't wrap onto a line of its own.
      const [inside, after] = part.slice(2).split('``')
      return <Fragment key={index}>{code?.(inside, after) ?? <><code className="font-mono text-[0.94em] text-ink">{inside}</code>{after}</>}</Fragment>
    }
    if (part.startsWith('**')) return <strong key={index} className="font-semibold">{part.slice(2, -2)}</strong>
    if (/^_[^_]+_$/.test(part)) return <em key={index}>{part.slice(1, -1)}</em>
    return <Fragment key={index}>{part}</Fragment>
  })
}
