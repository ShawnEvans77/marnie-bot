export type Bot = { name: string; url: string }

export type BotState = 'online' | 'starting' | 'unreachable'

export type Status = {
  state: BotState
  name: string | null
  avatar_url: string | null
  latency_ms: number | null
  guild_count: number
  member_count: number
  started_at: string | null
  uptime_seconds: number | null
  command_count: number
  commands_run: number
  version: string | null
}

/**
 * What the page knows about one Marnie.
 * - unchecked: nobody has asked yet
 * - checking: a first request is out
 * - waking: no answer yet, which usually means Render is starting the server
 * - answered: `status` holds her latest answer
 * - failed: she never answered
 */
export type Phase = 'unchecked' | 'checking' | 'waking' | 'answered' | 'failed'

export type Report = { phase: Phase; status?: Status; checkedAt?: number }

export type Mood = Exclude<Phase, 'answered'> | BotState

export const unchecked: Report = { phase: 'unchecked' }

/** Reads "marnie-bot-1=https://a.example,marnie-bot-2=https://b.example". */
export function parseBots(value: string | undefined): Bot[] {
  return (value ?? '').split(',').flatMap((pair) => {
    const split = pair.indexOf('=')
    const name = pair.slice(0, split).trim()
    const url = pair.slice(split + 1).trim().replace(/\/+$/, '')
    return split > 0 && name && /^https?:\/\//.test(url) ? [{ name, url }] : []
  })
}

export function moodOf(report: Report): Mood {
  if (report.phase !== 'answered') return report.phase
  return report.status?.state ?? 'unchecked'
}

export const isWaiting = (mood: Mood) => mood === 'checking' || mood === 'waking' || mood === 'starting'

const states: readonly unknown[] = ['online', 'starting', 'unreachable']

/** Render answers with its own HTML while a service wakes up, so the body has to be checked. */
export function isStatus(body: unknown): body is Status {
  return typeof body === 'object' && body !== null && 'state' in body && states.includes(body.state)
}

const wait = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal.addEventListener('abort', () => { clearTimeout(timer); reject(signal.reason) }, { once: true })
  })

/**
 * Gets some JSON, or null if the server answers with an error. Gives up after `ms`, or when `signal` aborts.
 * AbortSignal.any would do this too, but Safari only has it since 17.4.
 */
async function fetchJson(url: string, ms: number, signal: AbortSignal): Promise<unknown> {
  const controller = new AbortController()
  const stop = () => controller.abort()
  const timer = setTimeout(stop, ms)
  signal.addEventListener('abort', stop)

  try {
    signal.throwIfAborted()
    const response = await fetch(url, { signal: controller.signal })
    return response.ok ? await response.json() : null
  } finally {
    clearTimeout(timer)
    signal.removeEventListener('abort', stop)
  }
}

/** Asks until Marnie answers or `patience` runs out. Resolves to null if she never does. */
export async function fetchStatus(bot: Bot, signal: AbortSignal, patience = 90_000, pause = 4_000): Promise<Status | null> {
  const deadline = Date.now() + patience

  while (Date.now() < deadline) {
    try {
      const body = await fetchJson(`${bot.url}/api/status`, Math.max(1, deadline - Date.now()), signal)
      if (isStatus(body)) return body
    } catch {
      signal.throwIfAborted()
    }

    if (Date.now() + pause >= deadline) break
    await wait(pause, signal)
  }

  return null
}
