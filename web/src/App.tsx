import { About, Footer } from './components/About'
import { Avatar } from './components/Avatar'
import { Commands } from './components/Commands'
import { Hem } from './components/Hem'
import { HowItWorks } from './components/HowItWorks'
import { LeagueCard } from './components/LeagueCard'
import { SelfHost } from './components/SelfHost'
import { StatusPanel } from './components/StatusPanel'
import { TryHer } from './components/TryHer'
import { moodOf, parseBots, unchecked } from './lib/bots'
import { links } from './lib/links'
import { useMarnies } from './lib/useMarnies'

const bots = parseBots(import.meta.env.VITE_BOT_APIS)
const menu = [['Status', '#status'], ['Commands', '#commands'], ['Self-host', '#self-host'], ['GitHub', links.github]]

export default function App() {
  const { selected, reports, check, select, refresh } = useMarnies(bots)
  const report = (selected && reports[selected.name]) ?? unchecked
  const avatar = report.status?.avatar_url

  return (
    <>
      <a href="#main" className="absolute top-3 left-3 z-10 -translate-y-20 rounded-lg bg-ink px-4 py-2 text-white focus:translate-y-0">Skip to content</a>

      <header className="bg-dress">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-8 px-5 pt-5 sm:px-8">
          <a href="/" className="flex min-h-11 items-center gap-3 font-display text-xl">
            <Avatar url={avatar} />
            Marnie
          </a>
          <nav aria-label="Main">
            <ul className="flex gap-x-5 sm:gap-x-8">
              {menu.map(([label, href]) => (
                <li key={label}><a href={href} className="nav-link">{label}</a></li>
              ))}
            </ul>
          </nav>
        </div>
      </header>

      <main id="main" className="pb-28 sm:pb-36">
        <section className="relative overflow-x-clip bg-dress">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-10 pb-14 sm:px-8 lg:grid-cols-[1.15fr_1fr] lg:gap-8 lg:pt-6">
            <div>
              <h1 className="text-7xl leading-none sm:text-8xl">Marnie</h1>
              <p className="mt-6 max-w-[26ch] text-2xl leading-snug sm:text-[1.75rem]">
                A Discord bot that brings Pokémon Showdown’s commands to your server.
              </p>
              <div className="mt-9 flex flex-wrap items-center gap-x-7 gap-y-3">
                <a href={links.invite} target="_blank" rel="noreferrer" className="button-solid">Add to Discord</a>
                <a href={links.github} target="_blank" rel="noreferrer" className="text-link inline-flex min-h-11 items-center text-lg font-semibold">See the code on GitHub</a>
              </div>
            </div>
            <LeagueCard report={report} />
          </div>
          <Hem />
        </section>

        <div className="space-y-28 pt-40 sm:space-y-36">
          <StatusPanel bots={bots} selected={selected} reports={reports} check={check} select={select} refresh={refresh} />
          <TryHer avatar={avatar} />
          <Commands bot={selected} awake={moodOf(report) === 'online'} />
          <SelfHost />
          <About />
          <HowItWorks />
        </div>
      </main>
      <Footer />
    </>
  )
}
