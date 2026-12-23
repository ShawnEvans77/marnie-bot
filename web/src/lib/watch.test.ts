import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { unchecked, type Report } from './bots'
import { watchMarnie } from './watch'

const bot = { name: 'a', url: 'https://a.example' }
const online = { state: 'online', guild_count: 1 }

/** A page that can be hidden and shown. */
class FakePage extends EventTarget {
  hidden = false
  show(visible: boolean) {
    this.hidden = !visible
    this.dispatchEvent(new Event('visibilitychange'))
  }
}

let page: FakePage
let report: Report
let stop: () => void
let delay: number
let fetch: ReturnType<typeof vi.fn>

/** Answers after `delay` ms, unless it is called off first. */
const answerSlowly = (_url: string, { signal }: { signal: AbortSignal }) =>
  new Promise<Response>((resolve, reject) => {
    const timer = setTimeout(() => resolve(new Response(JSON.stringify(online))), delay)
    signal.addEventListener('abort', () => { clearTimeout(timer); reject(signal.reason) })
  })

const watch = () => {
  stop = watchMarnie(bot, (change) => { report = change(report) }, page as unknown as Document)
}

beforeEach(() => {
  vi.useFakeTimers()
  page = new FakePage()
  report = unchecked
  delay = 100
  fetch = vi.fn(answerSlowly)
  vi.stubGlobal('fetch', fetch)
})

afterEach(() => {
  stop()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it('says she is waking up when her first answer is slow', async () => {
  delay = 5_000
  watch()
  expect(report.phase).toBe('checking')
  await vi.advanceTimersByTimeAsync(3_000)
  expect(report.phase).toBe('waking')
  await vi.advanceTimersByTimeAsync(2_000)
  expect(report).toMatchObject({ phase: 'answered', status: online })
})

it('keeps saying she is online when a later check is a little slow', async () => {
  watch()
  await vi.advanceTimersByTimeAsync(100)
  delay = 6_000
  const phases = new Set<string>()
  for (let second = 0; second < 30; second++) {
    await vi.advanceTimersByTimeAsync(1_000)
    phases.add(report.phase)
  }
  expect(fetch).toHaveBeenCalledTimes(2)
  expect([...phases]).toEqual(['answered'])
})

it('stops saying she is online when a later check takes too long', async () => {
  watch()
  await vi.advanceTimersByTimeAsync(100)
  delay = 60_000
  await vi.advanceTimersByTimeAsync(20_000 + 15_000)
  expect(report.phase).toBe('waking')
})

it('only checks while the page is visible', async () => {
  watch()
  await vi.advanceTimersByTimeAsync(100)
  page.show(false)
  await vi.advanceTimersByTimeAsync(300_000)
  expect(fetch).toHaveBeenCalledTimes(1)
  expect(report.phase).toBe('answered')
  page.show(true)
  expect(fetch).toHaveBeenCalledTimes(2)
})

it('gives up on a Marnie who never answers, and leaves her alone', async () => {
  fetch.mockRejectedValue(new TypeError('failed'))
  watch()
  await vi.advanceTimersByTimeAsync(90_000)
  expect(report.phase).toBe('failed')
  const calls = fetch.mock.calls.length
  await vi.advanceTimersByTimeAsync(300_000)
  expect(fetch).toHaveBeenCalledTimes(calls)
})

it('stops for good when the page is done with it', async () => {
  watch()
  await vi.advanceTimersByTimeAsync(100)
  stop()
  await vi.advanceTimersByTimeAsync(300_000)
  expect(fetch).toHaveBeenCalledTimes(1)
})
