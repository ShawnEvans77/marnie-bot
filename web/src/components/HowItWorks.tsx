import { art } from '../lib/links'

const routes = [
  ['/health', 'Whether she’s connected to Discord.'],
  ['/api/status', 'Her ping, uptime, and server and member totals.'],
  ['/api/commands', 'Her command list.'],
]

export function HowItWorks() {
  return (
    <section id="how-it-works" className="mx-auto grid max-w-6xl items-center gap-12 px-5 sm:px-8 lg:grid-cols-[1.35fr_1fr] lg:gap-20">
      <div>
        <h2 className="text-4xl leading-tight sm:text-5xl">How this site works</h2>
        <p className="mt-6 max-w-prose text-lg">This site reads from a Flask API to report Marnie’s current status. These are the endpoints:</p>
        <dl className="mt-8">
          {routes.map(([route, text]) => (
            <div key={route} className="border-t border-line py-4">
              <dt className="font-mono text-lg font-semibold">{route}</dt>
              <dd className="mt-1 text-soft">{text}</dd>
            </div>
          ))}
        </dl>
      </div>
      <img src={art.duskBall.src} width={art.duskBall.width} height={art.duskBall.height} loading="lazy" alt="Marnie holding up a Dusk Ball, with Morpeko and Galarian Zigzagoon running beside her" className="mx-auto w-full max-w-sm rounded-2xl" />
    </section>
  )
}
