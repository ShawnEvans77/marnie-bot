import { art, links, outside } from '../lib/links'
import { Topics } from './Topics'

const features = [
  ['Pokémon lookups', 'Marnie understands nicknames, Pokédex numbers and typos. Ask her about a Pokémon, move, item or ability with ``!dt``, or use ``!dex`` for the full entry with artwork. ``!compare`` puts two Pokémon side by side.'],
  ['Team building', '``!learn`` says whether a Pokémon can legally know a set of moves together, including moves from events, breeding and older games. ``!ds`` finds Pokémon by type, stats, moves and more, and ``!ms`` does the same for moves.'],
  ['AI-powered commands', '``!ask`` answers questions in Marnie’s own voice. ``!settle`` reads the recent chat and decides who is right in an argument. ``!review`` scores the chat out of 10.'],
  ['Games and chat', '``!wtp`` shows a silhouette, and the first person to name the Pokémon wins. ``!wc`` turns a channel’s messages into a word cloud. Marnie also announces when someone gets muted and when they’re back.'],
]

export function About() {
  return (
    <section id="about" className="mx-auto grid max-w-6xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-[1fr_1.35fr] lg:gap-20">
      <img src={art.teamYell.src} width={art.teamYell.width} height={art.teamYell.height} loading="lazy" alt="Marnie holding Morpeko, with Zigzagoon and Impidimp leaning over her shoulders" className="mx-auto w-full max-w-md rounded-2xl" />
      <div>
        <h2 className="text-4xl leading-tight sm:text-5xl">Built with love</h2>
        <p className="mt-6 max-w-prose text-lg">Marnie is a Discord bot for Pokémon fans.</p>
        <Topics topics={features} />
      </div>
    </section>
  )
}

export function Footer() {
  return (
    <footer>
      <p className="mx-auto max-w-6xl px-5 pb-12 text-soft sm:px-8">
        <span className="block max-w-prose">
          Marnie is a free fan project by <a className="text-link" href={links.github} {...outside}>Shawn Evans</a>. Her Pokémon data comes from <a className="text-link" href={links.pokeapi} {...outside}>PokéAPI</a> and Pokémon Showdown. Pokémon belongs to Nintendo, Creatures and GAME FREAK, who aren’t involved.
        </span>
      </p>
      <picture>
        <source media="(max-width: 700px)" srcSet={art.skySmall.src} width={art.skySmall.width} height={art.skySmall.height} />
        <img src={art.sky.src} width={art.sky.width} height={art.sky.height} loading="lazy" alt="Marnie and Morpeko smiling at each other under a bright blue sky" className="block h-[clamp(19rem,48vw,46rem)] w-full object-cover object-[48%_30%]" />
      </picture>
    </footer>
  )
}
