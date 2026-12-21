import type { PointerEvent } from 'react'
import { moodOf, type Report } from '../lib/bots'
import { duration, number } from '../lib/format'
import { art } from '../lib/links'
import { shortState } from '../lib/words'
import { DiamondTrim } from './DiamondTrim'
import { Morpeko } from './Morpeko'

const maxTilt = 9

function tilt(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse') return
  const box = event.currentTarget.getBoundingClientRect()
  const x = (event.clientX - box.left) / box.width - 0.5
  const y = (event.clientY - box.top) / box.height - 0.5
  event.currentTarget.style.setProperty('--tilt-x', `${-y * maxTilt}deg`)
  event.currentTarget.style.setProperty('--tilt-y', `${x * maxTilt}deg`)
}

function settle(event: PointerEvent<HTMLElement>) {
  event.currentTarget.style.setProperty('--tilt-x', '0deg')
  event.currentTarget.style.setProperty('--tilt-y', '0deg')
}

/** Marnie's League Card from Sword and Shield, filled in with live numbers. 960 is her uniform number. */
export function LeagueCard({ report }: { report: Report }) {
  const mood = moodOf(report)
  const status = report.status
  const online = status?.state === 'online'
  const facts = [
    ['Servers', online ? number.format(status.guild_count) : '—'],
    ['Ping', status?.latency_ms != null ? `${status.latency_ms} ms` : '—'],
    ['Uptime', status?.uptime_seconds != null ? duration(status.uptime_seconds) : '—'],
  ]

  return (
    <div onPointerMove={tilt} onPointerLeave={settle} className="mx-auto w-full max-w-[23.5rem] pt-16">
      <div className="league-card relative h-[33rem] rounded-3xl bg-jacket shadow-[0_24px_48px_-16px_rgb(74_20_38/0.45)]">
        <div className="absolute inset-0 overflow-hidden rounded-3xl">
          <div className="absolute inset-0 bg-yell [clip-path:polygon(0_22%,100%_0,100%_64%,0_86%)]" />
          <p aria-hidden="true" className="absolute top-28 left-2 font-display text-6xl leading-none tracking-wide text-white [writing-mode:vertical-rl]">960</p>
        </div>
        <img
          src={art.card.src}
          width={art.card.width}
          height={art.card.height}
          fetchPriority="high"
          alt="Marnie smirking with a happy Morpeko in her arms"
          className="league-card-art absolute -top-16 left-[57%] h-[40rem] w-auto max-w-none"
        />
        <div className="absolute inset-x-0 bottom-0 overflow-hidden rounded-b-3xl bg-jacket text-white">
          <DiamondTrim />
          <div className="flex items-center gap-3 px-5 pt-3">
            <Morpeko mood={mood} size={60} className="shrink-0" />
            <div className="min-w-0">
              <p className="truncate font-display text-2xl leading-tight">{status?.name ?? 'Marnie'}</p>
              <p className="text-jacket-soft">{shortState[mood]}</p>
            </div>
          </div>
          <dl className="grid grid-cols-3 gap-3 px-6 pt-3 pb-5">
            {facts.map(([label, value]) => (
              <div key={label}>
                <dt className="text-sm text-jacket-soft">{label}</dt>
                <dd className="text-lg font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  )
}
