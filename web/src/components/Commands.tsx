import { Fragment, useEffect, useMemo, useState } from 'react'
import type { Bot } from '../lib/bots'
import { extraExamples, isCommandList, savedCommands, search } from '../lib/commands'
import { art } from '../lib/links'
import { CopyExample } from './Copy'
import { Markup } from './Markup'

/** Swaps the saved list for the bot's own once she is awake. */
function useCommands(bot: Bot | undefined, awake: boolean) {
  const [list, setList] = useState(savedCommands)

  useEffect(() => {
    if (!bot || !awake) return
    const controller = new AbortController()
    fetch(`${bot.url}/api/commands`, { signal: controller.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: unknown) => { if (isCommandList(body)) setList(body) })
      .catch(() => { /* The saved list stays. */ })
    return () => controller.abort()
  }, [bot, awake])

  return list
}

const slug = (title: string) => `commands-${title.replace(/[^a-z]+/gi, '-').toLowerCase()}`
const heading = (title: string) => (title[0].toUpperCase() + title.slice(1)).replace(/pokemon/i, 'Pokémon').replace('marnie', 'Marnie')

export function Commands({ bot, awake }: { bot: Bot | undefined; awake: boolean }) {
  const { prefix, groups } = useCommands(bot, awake)
  const [query, setQuery] = useState('')
  const found = useMemo(() => search(groups, query), [groups, query])
  const count = found.reduce((sum, group) => sum + group.commands.length, 0)

  return (
    <section id="commands" className="mx-auto max-w-6xl px-5 sm:px-8">
      <h2 className="text-4xl sm:text-5xl">Every command</h2>

      <div className="mt-10 grid gap-10 lg:grid-cols-[15rem_1fr] lg:gap-16">
        <div className="self-start lg:sticky lg:top-8">
          <label htmlFor="command-search" className="font-semibold">Search commands</label>
          <input
            id="command-search"
            type="search"
            name="command-search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            autoComplete="off"
            spellCheck={false}
            className="mt-2 block h-12 w-full rounded-xl border-2 border-soft bg-surface px-4 text-lg"
          />
          <p aria-live="polite" className="mt-2 min-h-[1.6em] text-soft">{query.trim() && count > 0 && `${count} found`}</p>
          <nav aria-label="Command groups">
            <ul className="flex flex-wrap gap-x-6 lg:block">
              {found.map((group) => (
                <li key={group.title}>
                  <a href={`#${slug(group.title)}`} className="text-link inline-flex min-h-11 items-center">{heading(group.title)}</a>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="min-w-0 space-y-16">
          {found.map((group) => (
            <div key={group.title} id={slug(group.title)} className="scroll-mt-8">
              <h3 className="text-2xl sm:text-3xl">{heading(group.title)}</h3>
              <ul className="mt-5">
                {group.commands.map((command) => (
                  <li key={command.name} className="border-t border-line py-5">
                    <h4 className="font-mono text-xl font-semibold">
                      {prefix}{command.name} <span className="font-normal text-soft">{command.arguments}</span>
                    </h4>
                    <p className="mt-2 max-w-[68ch] text-soft">
                      <Markup text={command.description} code={(text, after) => (command.examples.includes(text) ? <CopyExample text={text} after={after} /> : null)} />
                      {extraExamples(command, prefix).map((example) => <Fragment key={example}>{' '}<CopyExample text={example} /></Fragment>)}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ))}

          {found.length === 0 && (
            <div className="flex flex-col items-center gap-6 rounded-3xl bg-white px-6 pt-10 text-center">
              <div>
                <h3 className="text-2xl break-words">No command matches “{query.trim()}”</h3>
                <button type="button" onClick={() => setQuery('')} className="button-quiet mt-5">Clear search</button>
              </div>
              <img src={art.smile.src} width={art.smile.width} height={art.smile.height} alt="Marnie pushing up the corners of her mouth to smile, next to a laughing Morpeko" className="h-72 w-auto" />
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
