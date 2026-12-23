import { art } from '../lib/links'
import { Hem } from './Hem'

const routes = [
  ['/health', 'Whether she’s connected to Discord.'],
  ['/api/status', 'Her ping, uptime, and server and member totals.'],
  ['/api/commands', 'Her command list.'],
]

export function HowItWorks() {
  return (
    <section id="how-it-works" className="relative overflow-x-clip bg-dress-soft">
      {/* The page above hangs over this section, and this section hangs over the footer. */}
      <Hem className="top-0 text-ground" hole="fill-dress-soft" />
      <Hem className="top-full text-dress-soft" />

      <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-28 pb-6 sm:px-8 lg:grid-cols-[1.35fr_1fr] lg:gap-20 lg:py-0">
        <div className="lg:pt-32 lg:pb-16">
          <h2 className="text-5xl leading-[1.05] sm:text-7xl">How this <br />site works</h2>
          <p className="mt-6 max-w-prose text-lg sm:text-xl">This site reads from a Flask API to report Marnie’s current status. These are the endpoints:</p>
          <dl className="mt-8">
            {routes.map(([route, text]) => (
              <div key={route} className="border-t border-ink/20 py-4">
                <dt className="font-mono text-xl font-semibold text-yell-deep">{route}</dt>
                <dd className="mt-1 text-soft">{text}</dd>
              </div>
            ))}
          </dl>
        </div>
        {/* Cut out like a sticker. On wide screens her head overlaps the hem above. */}
        <img src={art.duskBall.src} width={art.duskBall.width} height={art.duskBall.height} loading="lazy" alt="Marnie holding up a Dusk Ball, with Morpeko and Galarian Zigzagoon running beside her" className="cutout relative z-1 mx-auto w-full max-w-xs sm:max-w-sm lg:-mt-16 lg:-mb-8" />
      </div>
    </section>
  )
}
