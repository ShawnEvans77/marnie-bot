import { moodOf, unchecked, type Bot, type Mood, type Report } from '../lib/bots'
import { shortState } from '../lib/words'
import { DiamondTrim } from './DiamondTrim'
import { Morpeko } from './Morpeko'

type Props = {
  bots: Bot[]
  selected: Bot
  reports: Record<string, Report>
  check: (bot: Bot) => void
  select: (bot: Bot) => void
}

const isFaceDown = (mood: Mood) => mood === 'unchecked' || mood === 'checking' || mood === 'waking'

/** One card per copy of the bot. A card stays face down until that Marnie has been checked. */
export function Deck({ bots, selected, reports, check, select }: Props) {
  return (
    <div className="mt-20 grid gap-8 md:grid-cols-[14rem_1fr] md:gap-14">
      <div>
        <h3 className="text-2xl">Pick a Marnie</h3>
        <p className="mt-2 text-soft">Only one is needed at a time. Checking a sleeping one wakes her up.</p>
      </div>
      <ul className="grid grid-cols-3 gap-x-3 gap-y-10 sm:grid-cols-[repeat(auto-fill,11rem)] sm:gap-x-10">
        {bots.map((bot) => {
          const mood = moodOf(reports[bot.name] ?? unchecked)
          const isSelected = bot.name === selected.name
          return (
            <li key={bot.name}>
              <Card mood={mood} raised={isSelected} />
              <p className="mt-4 font-semibold break-words">{bot.name}</p>
              <p className="text-soft">{shortState[mood]}</p>
              <div className="mt-3">
                {isSelected ? (
                  <p className="flex min-h-11 items-center font-semibold text-yell">Watching</p>
                ) : isFaceDown(mood) ? (
                  <button type="button" className="button-quiet" disabled={mood !== 'unchecked'} onClick={() => check(bot)} aria-label={`Check ${bot.name}`}>Check</button>
                ) : (
                  <button type="button" className="button-quiet" onClick={() => select(bot)} aria-label={`Watch ${bot.name}`}>Watch</button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Card({ mood, raised }: { mood: Mood; raised: boolean }) {
  const bad = mood === 'unreachable' || mood === 'failed'

  return (
    <div aria-hidden="true" className={`transition-transform duration-300 ease-settle [perspective:900px] ${raised ? '-translate-y-2 -rotate-3' : ''}`}>
      <div className="flip relative aspect-[5/7]" data-face={isFaceDown(mood) ? 'down' : 'up'}>
        <div className={`absolute inset-0 flex flex-col overflow-hidden rounded-2xl ${bad ? 'bg-hangry' : 'bg-full'}`}>
          <div className="grid flex-1 place-items-center p-3">
            <Morpeko mood={mood} size={128} className="w-full max-w-32" />
          </div>
          <DiamondTrim className="bg-jacket" />
          <div className="h-[12%] bg-jacket" />
        </div>
        <div className="flip-back absolute inset-0 rounded-2xl bg-yell p-2">
          <div className="grid h-full place-items-center rounded-lg bg-jacket">
            <StarPatch />
          </div>
        </div>
      </div>
    </div>
  )
}

/** The steel patch on Marnie's jacket: two crowns of spikes facing away from each other. */
function StarPatch() {
  const crown = 'M50 36H24L10 8 32 20 50 0 68 20 90 8 76 36Z'
  return (
    <svg viewBox="0 0 100 100" className="w-20 text-steel" fill="currentColor">
      <path d={crown} />
      <path d={crown} transform="rotate(180 50 50)" />
      <path d="M50 42 64 50 50 58 36 50Z" className="fill-yell" />
    </svg>
  )
}
