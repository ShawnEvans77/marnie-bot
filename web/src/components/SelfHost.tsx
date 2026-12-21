import { useState } from 'react'
import { art, links } from '../lib/links'
import { CodeBlock } from './Copy'

const ways = {
  Docker: 'docker build -t marnie .\ndocker run --env-file .env -p 8080:8080 marnie',
  Python: 'pip install -r requirements.txt\npy -m app.main',
}

const outside = { target: '_blank', rel: 'noreferrer' }

export function SelfHost() {
  const [way, setWay] = useState<keyof typeof ways>('Docker')

  return (
    <section id="self-host" className="on-jacket bg-jacket py-20 text-white sm:py-28">
      <div className="mx-auto grid max-w-6xl gap-14 px-5 sm:px-8 lg:grid-cols-[1.35fr_1fr] lg:gap-20">
        <div className="min-w-0">
          <h2 className="text-4xl sm:text-5xl">Host her yourself</h2>

          <ol className="mt-10 space-y-10">
            <li>
              <h3 className="text-2xl">1. Get the code</h3>
              <div className="mt-4"><CodeBlock label="Clone the repository" code={`git clone ${links.github}.git\ncd marnie-bot`} /></div>
            </li>
            <li>
              <h3 className="text-2xl">2. Add your keys</h3>
              <p className="mt-3 max-w-prose text-jacket-soft">
                Make a bot in the <a className="text-link text-white" href={links.developers} {...outside}>Discord Developer Portal</a> and turn on its
                Server Members and Message Content intents. Then put its token in a file named <code className="font-mono text-white">.env</code>.
              </p>
              <div className="mt-4"><CodeBlock label="The .env file" code={'DISCORD_ENV=your-discord-bot-token\nANTHROPIC_API_KEY=your-anthropic-key'} /></div>
              <p className="mt-4 max-w-prose text-jacket-soft">
                The <a className="text-link text-white" href={links.claude} {...outside}>Anthropic key</a> is optional. Only the “Ask Marnie” commands use it.
                Never commit this file.
              </p>
            </li>
            <li>
              <div className="flex flex-wrap items-baseline justify-between gap-x-6">
                <h3 className="text-2xl">3. Run her</h3>
                <div className="flex gap-6" role="group" aria-label="How to run her">
                  {(Object.keys(ways) as (keyof typeof ways)[]).map((name) => (
                    <button
                      key={name}
                      type="button"
                      aria-pressed={way === name}
                      onClick={() => setWay(name)}
                      className={`min-h-11 border-b-3 transition-colors duration-150 ${way === name ? 'border-full font-semibold' : 'border-transparent text-jacket-soft hover:text-white'}`}
                    >
                      {name}
                    </button>
                  ))}
                </div>
              </div>
              <div className="mt-4"><CodeBlock label={`Run with ${way}`} code={ways[way]} /></div>
            </li>
          </ol>
        </div>

        <img src={art.pink.src} width={art.pink.width} height={art.pink.height} loading="lazy" alt="Marnie sitting on a hot pink floor covered in stars, pulling on a boot while Morpeko watches" className="mx-auto w-full max-w-md self-center rounded-2xl" />
      </div>
    </section>
  )
}
