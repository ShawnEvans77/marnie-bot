import { useState } from 'react'
import replies from '../data/replies.json'
import { Avatar } from './Avatar'
import { Markup } from './Markup'

const commands = ['dt', 'weak', 'shiny'] as const
type CommandName = (typeof commands)[number]

const title = (name: string) => name[0].toUpperCase() + name.slice(1)

/** Marnie's real replies about her own team, written by scripts/build_web_data.py. */
export function TryHer({ avatar }: { avatar: string | null | undefined }) {
  const [chosen, setChosen] = useState(replies[1])
  const [command, setCommand] = useState<CommandName>('dt')

  return (
    <section className="mx-auto max-w-6xl px-5 sm:px-8">
      <h2 className="text-4xl leading-tight sm:text-5xl">Ask about Marnie’s own team</h2>

      <div className="mt-10 grid gap-8 lg:grid-cols-[1fr_1.15fr] lg:gap-12">
        <div className="grid grid-cols-3 content-start gap-2" role="group" aria-label="Pokémon">
          {replies.map((mon) => {
            const active = mon.name === chosen.name
            return (
              <button
                key={mon.name}
                type="button"
                aria-pressed={active}
                onClick={() => setChosen(mon)}
                className={`group rounded-2xl border-2 px-1 pt-3 pb-3 text-base sm:px-3 transition-colors duration-150 ${active ? 'border-yell bg-dress-soft' : 'border-transparent hover:bg-dress-soft'}`}
              >
                <img
                  src={`/pokemon/${mon.name}.webp`}
                  width={360}
                  height={360}
                  loading="lazy"
                  alt=""
                  className="mx-auto mb-2 w-4/5 max-w-32 transition-transform duration-300 ease-settle group-hover:-translate-y-1"
                />
                <span className={active ? 'font-semibold underline decoration-2 underline-offset-4' : ''}>{title(mon.name)}</span>
              </button>
            )
          })}
        </div>

        <div className="rounded-3xl border border-line bg-surface p-5 sm:p-7">
          <div className="flex gap-x-7 border-b border-line" role="group" aria-label="Command">
            {commands.map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={command === name}
                onClick={() => setCommand(name)}
                className={`-mb-px min-h-12 border-b-3 font-mono text-lg transition-colors duration-150 ${command === name ? 'border-yell font-semibold text-yell' : 'border-transparent text-soft hover:text-ink'}`}
              >
                !{name}
              </button>
            ))}
          </div>

          <div className="mt-6 pl-15">
            <p className="font-semibold">You</p>
            <p>!{command} {chosen.name}</p>
          </div>
          <div className="mt-5 flex gap-4" aria-live="polite">
            <Avatar url={avatar} />
            <div key={`${command}-${chosen.name}`} className="reply min-h-60 min-w-0 flex-1">
              <p className="font-semibold text-yell">Marnie</p>
              {command === 'shiny' ? (
                <img src={`/pokemon/${chosen.name}-shiny.webp`} width={208} height={208} alt={`Shiny ${title(chosen.name)}`} className="mt-1 w-52" />
              ) : (
                <div className="space-y-2">
                  {chosen[command].split('\n').filter((line) => !/^-+$/.test(line)).map((line) => (
                    <p key={line}><Markup text={line} /></p>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
