import { useEffect, useState } from 'react'
import { moodOf, unchecked, type Bot, type Report } from '../lib/bots'
import { duration, number } from '../lib/format'
import { explanation, headline } from '../lib/words'
import { Deck } from './Deck'
import { Morpeko } from './Morpeko'

function useNow(every: number) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), every)
    return () => clearInterval(timer)
  }, [every])
  return now
}

function Facts({ report }: { report: Report }) {
  const now = useNow(1000)
  const { status, checkedAt } = report
  // Without a connection the bot counts zero servers, which isn't true, so leave the totals blank.
  const online = status?.state === 'online'
  const age = checkedAt ? Math.max(0, Math.floor((now - checkedAt) / 1000)) : null
  const uptime = status?.uptime_seconds != null && age !== null ? status.uptime_seconds + age : null

  const rows: [string, string][] = [
    ['Servers', online ? number.format(status.guild_count) : '—'],
    ['Members', online ? number.format(status.member_count) : '—'],
    ['Ping', status?.latency_ms != null ? `${number.format(status.latency_ms)} ms` : '—'],
    ['Uptime', uptime !== null ? duration(uptime) : '—'],
    ['Commands run', status ? number.format(status.commands_run) : '—'],
    ['Version', status?.version ?? '—'],
  ]

  return (
    <>
      <dl className="mt-8 grid gap-x-12 sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-baseline justify-between gap-4 border-t border-line py-3">
            <dt className="text-soft">{label}</dt>
            <dd className="text-right text-xl font-semibold whitespace-nowrap tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 min-h-[1.6em] text-soft tabular-nums">
        {age !== null && `Last checked ${age < 2 ? 'just now' : `${duration(age)} ago`}`}
      </p>
    </>
  )
}

type Props = {
  bots: Bot[]
  selected: Bot | undefined
  reports: Record<string, Report>
  check: (bot: Bot) => void
  select: (bot: Bot) => void
  refresh: () => void
}

export function StatusPanel({ bots, selected, reports, check, select, refresh }: Props) {
  const report = (selected && reports[selected.name]) ?? unchecked
  const mood = moodOf(report)

  if (!selected) {
    return (
      <section id="status" className="mx-auto max-w-6xl px-5 sm:px-8">
        <h2 className="text-4xl sm:text-5xl">No Marnie to check</h2>
        <p className="mt-4 max-w-prose text-lg text-soft">
          This copy of the site wasn’t told where the bot lives. Set <code className="font-mono">VITE_BOT_APIS</code> and build it again.
        </p>
      </section>
    )
  }

  return (
    <section id="status" className="mx-auto max-w-6xl px-5 sm:px-8">
      <div className="grid items-start gap-6 md:grid-cols-[14rem_1fr] md:gap-14">
        <Morpeko mood={mood} size={224} className="w-36 md:w-56" />
        <div>
          <div aria-live="polite">
            <h2 className="text-4xl leading-tight sm:text-5xl">{headline[mood]}</h2>
            <p className="mt-4 min-h-[1.6em] max-w-prose text-lg text-soft">{explanation[mood]}</p>
          </div>
          <Facts report={report} />
          {mood === 'failed' && <button type="button" onClick={refresh} className="button-quiet mt-5">Try again</button>}
        </div>
      </div>
      {bots.length > 1 && <Deck bots={bots} selected={selected} reports={reports} check={check} select={select} />}
    </section>
  )
}
