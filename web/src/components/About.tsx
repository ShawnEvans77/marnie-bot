import { art, links } from '../lib/links'

const outside = { target: '_blank', rel: 'noreferrer' }

const routes = [
  ['/health', 'Says whether the bot is really connected to Discord, for uptime monitors.'],
  ['/api/status', 'The numbers in the status panel. Totals only, never names.'],
  ['/api/commands', 'The command list, read from the bot’s own help menu.'],
]

export function About() {
  return (
    <section id="about" className="mx-auto grid max-w-6xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-[1fr_1.35fr] lg:gap-20">
      <img src={art.teamYell.src} width={art.teamYell.width} height={art.teamYell.height} loading="lazy" alt="Marnie holding Morpeko, with Zigzagoon and Impidimp leaning over her shoulders" className="mx-auto w-full max-w-md rounded-2xl" />
      <div>
        <h2 className="text-4xl leading-tight sm:text-5xl">Built with Flask and React</h2>
        <p className="mt-6 max-w-prose text-lg">
          Marnie is a Python bot made with discord.py. A small Flask server runs in a second thread beside her and reads her state from memory.
          This page is a React site that asks that server how she’s doing.
        </p>
        <p className="mt-4 max-w-prose text-lg">
          When you look something up, she checks it against her own lists of Pokémon, moves, items and abilities first, and forgives typos.
          Then she gets fresh data from <a className="text-link" href={links.pokeapi} {...outside}>PokéAPI</a>.
        </p>
      <dl className="mt-10">
        {routes.map(([route, text]) => (
          <div key={route} className="border-t border-line py-4">
            <dt className="font-mono text-lg font-semibold">{route}</dt>
            <dd className="mt-1 text-soft">{text}</dd>
          </div>
        ))}
      </dl>
      </div>
    </section>
  )
}

export function Footer() {
  return (
    <footer>
      <p className="mx-auto max-w-6xl px-5 pb-12 text-soft sm:px-8">
        <span className="block max-w-prose">
          Marnie is a free fan project by <a className="text-link" href={links.github} {...outside}>Shawn Evans</a>. Pokémon belongs to Nintendo, Creatures and GAME FREAK, who aren’t involved.
        </span>
      </p>
      <picture>
        <source media="(max-width: 700px)" srcSet={art.skySmall.src} width={art.skySmall.width} height={art.skySmall.height} />
        <img src={art.sky.src} width={art.sky.width} height={art.sky.height} loading="lazy" alt="Marnie and Morpeko smiling at each other under a bright blue sky" className="block h-[clamp(19rem,48vw,46rem)] w-full object-cover object-[48%_30%]" />
      </picture>
    </footer>
  )
}
