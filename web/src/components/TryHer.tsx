import { useState } from 'react'
import replies from '../data/replies.json'
import { DiscordWindow, Message } from './DiscordWindow'
import { Markup } from './Markup'

const commands = ['dt', 'weak', 'shiny'] as const
type CommandName = (typeof commands)[number]
type Mon = (typeof replies)[number]

const title = (name: string) => name[0].toUpperCase() + name.slice(1)

/** Marnie's real replies about her own team, written by scripts/build_web_data.py. */
export function TryHer({ avatar }: { avatar: string | null | undefined }) {
  const [chat, setChat] = useState(() => [{ id: 0, at: new Date(), command: 'dt' as CommandName, mon: replies[1] }])
  const latest = chat[chat.length - 1]

  function send(command: CommandName, mon: Mon) {
    setChat((sent) => [...sent, { id: sent[sent.length - 1].id + 1, at: new Date(), command, mon }].slice(-30))
  }

  return (
    <section className="mx-auto max-w-6xl px-5 sm:px-8">
      <h2 className="text-4xl leading-tight sm:text-5xl">Ask about Marnie’s own team</h2>

      <div className="mt-10 grid gap-8 lg:grid-cols-[1fr_1.35fr] lg:gap-12">
        {/* On phones the chat comes first, so her reply shows up right above the buttons. */}
        <div className="max-lg:order-last">
          <div className="flex gap-x-7 border-b border-line" role="group" aria-label="Command">
            {commands.map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={latest.command === name}
                onClick={() => send(name, latest.mon)}
                className={`-mb-px min-h-12 border-b-3 font-mono text-lg transition-colors duration-150 ${latest.command === name ? 'border-yell font-semibold text-yell' : 'border-transparent text-soft hover:text-ink'}`}
              >
                !{name}
              </button>
            ))}
          </div>
          <div className="mt-5 grid grid-cols-3 gap-2" role="group" aria-label="Pokémon">
            {replies.map((mon) => {
              const active = mon.name === latest.mon.name
              return (
                <button
                  key={mon.name}
                  type="button"
                  aria-pressed={active}
                  onClick={() => send(latest.command, mon)}
                  className={`group rounded-2xl border-2 px-1 py-3 text-base transition-colors duration-150 ${active ? 'border-yell bg-dress-soft' : 'border-transparent hover:bg-dress-soft'}`}
                >
                  <img
                    src={`/pokemon/${mon.name}.webp`}
                    width={360}
                    height={360}
                    loading="lazy"
                    alt=""
                    className="mx-auto mb-2 size-20 object-contain transition-transform duration-300 ease-settle group-hover:-translate-y-1 lg:size-28"
                  />
                  <span className={active ? 'font-semibold underline decoration-2 underline-offset-4' : ''}>{title(mon.name)}</span>
                </button>
              )
            })}
          </div>
        </div>

        <DiscordWindow count={latest.id}>
          {chat.flatMap(({ id, at, command, mon }) => [
            <Message key={`${id}-you`} from="you" at={at}>!{command} {mon.name}</Message>,
            <Message key={`${id}-marnie`} from="marnie" at={at} avatar={avatar}>
              {command === 'shiny'
                ? <img src={mon.shiny} width={96} height={96} alt={`Shiny ${title(mon.name)}`} className="mt-1 size-24" />
                : <Markup text={mon[command]} />}
            </Message>,
          ])}
        </DiscordWindow>
      </div>
    </section>
  )
}
