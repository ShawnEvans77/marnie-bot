import { useEffect, useRef, type ReactNode } from 'react'
import { Avatar } from './Avatar'

const paths = {
  discord: 'M20.317 4.37a19.79 19.79 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.865-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.6 12.6 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.74 19.74 0 0 0 3.677 4.37a.07.07 0 0 0-.032.028C.533 9.046-.319 13.58.099 18.058a.082.082 0 0 0 .031.056 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028 14.1 14.1 0 0 0 1.226-1.994.076.076 0 0 0-.041-.106 13.1 13.1 0 0 1-1.872-.892.077.077 0 0 1-.008-.128c.126-.094.252-.192.372-.291a.074.074 0 0 1 .078-.011c3.928 1.793 8.18 1.793 12.061 0a.074.074 0 0 1 .079.01c.12.099.246.198.373.292a.077.077 0 0 1-.007.128 12.3 12.3 0 0 1-1.873.891.077.077 0 0 0-.04.107c.36.698.772 1.363 1.225 1.993a.076.076 0 0 0 .084.029 19.84 19.84 0 0 0 6.002-3.03.077.077 0 0 0 .032-.055c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.029zM8.02 15.331c-1.183 0-2.157-1.086-2.157-2.419s.955-2.419 2.157-2.419c1.21 0 2.176 1.095 2.157 2.419 0 1.333-.956 2.419-2.157 2.419zm7.975 0c-1.183 0-2.157-1.086-2.157-2.419s.955-2.419 2.157-2.419c1.21 0 2.176 1.095 2.157 2.419 0 1.333-.946 2.419-2.157 2.419z',
  members: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm0 2c-4 0-7 2.2-7 5.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-1.5C16 15.2 13 13 9 13Zm6.5-2.2a4 4 0 0 0 0-7.6 6 6 0 0 1 0 7.6ZM18 21h3a1 1 0 0 0 1-1v-1.5c0-2.6-1.900-4.500-4.700-5.200A7 7 0 0 1 18 18.500V21Z',
  bell: 'M12 2a7 7 0 0 0-7 7v4.500l-1.700 2.600A1.200 1.200 0 0 0 4.300 18h15.400a1.200 1.200 0 0 0 1-1.900L19 13.500V9a7 7 0 0 0-7-7ZM9 19.500a3 3 0 0 0 6 0H9Z',
  pin: 'M15 2H9a1 1 0 0 0-.700 1.700L9.500 5l-.600 5.200L6 12.500A2 2 0 0 0 5.200 14v.500a1 1 0 0 0 1 1H11V21a1 1 0 1 0 2 0v-5.500h4.800a1 1 0 0 0 1-1V14a2 2 0 0 0-.800-1.500l-2.900-2.300L14.500 5l1.200-1.300A1 1 0 0 0 15 2Z',
  smile: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20ZM8.500 11.500a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3Zm7 0a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3ZM7 14h10a5 5 0 0 1-10 0Z',
  compass: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Zm4.600-14.600-2.800 6.400-6.400 2.800 2.800-6.400 6.400-2.800ZM12 13.200a1.200 1.200 0 1 0 0-2.400 1.200 1.200 0 0 0 0 2.400Z',
}

const lines = {
  hash: 'M10 3 8 21M16 3l-2 18M4 8.500h17M3 15.500h17',
  plus: 'M12 5v14M5 12h14',
}

function Icon({ name, className = 'size-5' }: { name: keyof typeof paths | keyof typeof lines; className?: string }) {
  const line = name in lines
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`shrink-0 ${className}`} fill={line ? 'none' : 'currentColor'} fillRule="evenodd" stroke={line ? 'currentColor' : undefined} strokeWidth={line ? 2 : undefined} strokeLinecap="round" strokeLinejoin="round">
      <path d={line ? lines[name as keyof typeof lines] : paths[name as keyof typeof paths]} />
    </svg>
  )
}

const YourAvatar = () => (
  <span className="flex size-10 items-center justify-center rounded-full bg-discord-blurple text-white"><Icon name="discord" className="size-3/5" /></span>
)

const AppTag = () => <span className="rounded-[4px] bg-discord-blurple px-[5px] text-[0.625rem] leading-[15px] font-semibold text-white">APP</span>

const clock = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' })

export function Message({ from, at, avatar, children }: { from: 'you' | 'marnie'; at: Date; avatar?: string | null; children: ReactNode }) {
  return (
    <li className="reply mt-[17px] flex gap-4 py-0.5 pr-4 pl-4 hover:bg-discord-hover sm:pr-12">
      <span className="mt-0.5 shrink-0 [&>img]:size-10">{from === 'you' ? <YourAvatar /> : <Avatar url={avatar} />}</span>
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-x-1.5 leading-[1.375rem]">
          <span className="font-medium text-discord-strong">{from === 'you' ? 'you' : 'marnie bot'}</span>
          {from === 'marnie' && <AppTag />}
          <time dateTime={at.toISOString()} className="ml-0.5 text-xs text-discord-muted">{clock.format(at)}</time>
        </p>
        <div className="leading-[1.375rem] whitespace-pre-line wrap-anywhere text-discord-text [&_strong]:font-bold">{children}</div>
      </div>
    </li>
  )
}

/** A small copy of Discord's desktop app. Only the message list is real; the rest is scenery. */
export function DiscordWindow({ count, children }: { count: number; children: ReactNode }) {
  const log = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight
  }, [count])

  return (
    <div className="on-jacket flex h-[30rem] flex-col overflow-hidden rounded-xl bg-discord-frame font-discord text-base text-discord-text shadow-[0_24px_60px_-20px_#21151980]">
      <div aria-hidden="true" className="hidden h-8 shrink-0 items-center justify-center gap-2 text-sm font-medium select-none sm:flex">
        <img src="/art/avatar.webp" alt="" className="size-4 rounded-full" />Team Yell
      </div>

      <div className="flex min-h-0 flex-1">
        <div aria-hidden="true" className="hidden w-16 shrink-0 flex-col items-center gap-2 select-none sm:flex">
          <span className="flex size-10 items-center justify-center rounded-xl bg-discord-panel"><Icon name="discord" className="size-6" /></span>
          <span className="h-px w-8 shrink-0 bg-discord-selected" />
          <span className="relative">
            <span className="absolute top-0 -left-3 h-10 w-1 rounded-r-full bg-discord-strong" />
            <img src="/art/avatar.webp" alt="" className="size-10 rounded-xl" />
          </span>
          {(['plus', 'compass'] as const).map((name) => (
            <span key={name} className="flex size-10 items-center justify-center rounded-xl bg-discord-panel text-discord-subtle"><Icon name={name} /></span>
          ))}
        </div>

        <div className="flex min-w-0 flex-1 flex-col border-discord-line bg-discord-chat sm:rounded-tl-xl sm:border-t sm:border-l">
          <div aria-hidden="true" className="flex h-12 shrink-0 items-center gap-2 border-b border-discord-line px-4 select-none">
            <Icon name="hash" className="size-6 text-discord-muted" />
            <span className="flex-1 font-medium text-discord-strong">marnie</span>
            <span className="flex gap-4 text-discord-subtle"><Icon name="bell" /><Icon name="pin" /><Icon name="members" /></span>
          </div>

          <div ref={log} role="log" aria-label="Chat with Marnie" tabIndex={0} className="min-h-0 flex-1 overflow-y-auto [scrollbar-color:#94949c4d_transparent] [scrollbar-width:thin] focus-visible:-outline-offset-3">
            <ol className="flex min-h-full flex-col justify-end pb-5">{children}</ol>
          </div>

          <div aria-hidden="true" className="mx-2 mb-2 flex h-14 shrink-0 items-center gap-4 rounded-lg border border-discord-line bg-discord-raised px-4 text-discord-subtle select-none">
            <Icon name="plus" /><span className="flex-1 text-discord-muted">Message #marnie</span><Icon name="smile" className="size-6" />
          </div>
        </div>
      </div>
    </div>
  )
}
