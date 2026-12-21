import { useEffect, useState } from 'react'

function useCopy() {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!copied) return
    const timer = setTimeout(() => setCopied(false), 1600)
    return () => clearTimeout(timer)
  }, [copied])

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      // The browser refused. The text is on the page and can still be selected.
    }
  }

  return { copied, copy }
}

/** Two sheets that turn into a check mark. */
function CopyIcon({ copied }: { copied: boolean }) {
  const layer = 'absolute inset-0 transition-[opacity,scale] duration-200 ease-settle'
  return (
    <span aria-hidden="true" className="relative inline-block size-[1em] shrink-0 align-[-0.125em]">
      <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={`${layer} ${copied ? 'scale-75 opacity-0' : ''}`}>
        <rect x="6" y="6" width="9.5" height="9.5" rx="2" />
        <path d="M3.5 12A1.5 1.5 0 0 1 2.5 10.500V4A1.500 1.500 0 0 1 4 2.500h6.500A1.500 1.500 0 0 1 12 3.500" />
      </svg>
      <svg viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={`${layer} ${copied ? '' : 'scale-75 opacity-0'}`}>
        <path d="m3.500 9.500 3.500 3.500 7.500-8" />
      </svg>
    </span>
  )
}

/** A command you can copy with one press. */
export function CopyExample({ text, after = '' }: { text: string; after?: string }) {
  const { copied, copy } = useCopy()
  return (
    <button
      type="button"
      onClick={() => copy(text)}
      aria-label={copied ? 'Copied' : `Copy ${text}`}
      className="group -my-1 inline py-1 text-left font-mono text-[0.94em] text-yell transition-colors duration-150 hover:text-yell-deep"
    >
      <span className="underline decoration-dress decoration-2 underline-offset-4 transition-colors duration-150 group-hover:decoration-current">{text}</span>
      {/* Joined to the last word so the icon never wraps onto a line of its own. */}
      <span className="whitespace-nowrap">{"\u2060\u00a0"}<CopyIcon copied={copied} /><span className="font-sans text-soft">{after}</span></span>
    </button>
  )
}

export function CodeBlock({ code, label }: { code: string; label: string }) {
  const { copied, copy } = useCopy()
  return (
    <div className="flex items-start gap-2 rounded-xl bg-jacket-raised py-2 pr-2 pl-4">
      <pre tabIndex={0} aria-label={label} className="min-w-0 flex-1 overflow-x-auto py-2.5 font-mono text-[0.95rem] leading-relaxed text-white"><code>{code}</code></pre>
      <button
        type="button"
        onClick={() => copy(code)}
        aria-label={copied ? 'Copied' : `Copy: ${label}`}
        className="grid size-11 shrink-0 place-items-center rounded-lg text-jacket-soft transition-colors duration-150 hover:bg-jacket-line hover:text-white"
      >
        <CopyIcon copied={copied} />
      </button>
    </div>
  )
}
