import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchStatus, isStatus, moodOf, parseBots } from './bots'
import { isCommandList, savedCommands, search } from './commands'
import { duration } from './format'
import { links } from './links'

const bot = { name: 'a', url: 'https://a.example' }
const online = { state: 'online', guild_count: 1 }
const json = (body: unknown) => new Response(JSON.stringify(body))

afterEach(() => vi.unstubAllGlobals())

describe('parseBots', () => {
  it('reads pairs and drops broken ones', () => {
    expect(parseBots(' a=https://a.example/ , nope, =https://x.example, b=ftp://b, c=http://localhost:8080')).toEqual([
      bot,
      { name: 'c', url: 'http://localhost:8080' },
    ])
    expect(parseBots(undefined)).toEqual([])
  })
})

describe('fetchStatus', () => {
  it('keeps asking through network errors and Render’s HTML until she answers', async () => {
    const fetch = vi.fn()
      .mockRejectedValueOnce(new TypeError('failed'))
      .mockResolvedValueOnce(new Response('<html>'))
      .mockResolvedValueOnce(new Response('', { status: 502 }))
      .mockResolvedValueOnce(json(online))
    vi.stubGlobal('fetch', fetch)
    expect(await fetchStatus(bot, new AbortController().signal, 1000, 1)).toEqual(online)
    expect(fetch).toHaveBeenCalledTimes(4)
  })

  it('gives up when patience runs out', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
    expect(await fetchStatus(bot, new AbortController().signal, 30, 5)).toBeNull()
  })

  it('stops when it is called off', async () => {
    const controller = new AbortController()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
    const asking = fetchStatus(bot, controller.signal, 60_000, 30_000)
    setTimeout(() => controller.abort(), 5)
    await expect(asking).rejects.toHaveProperty('name', 'AbortError')
  })

  it('works in browsers without AbortSignal.any', async () => {
    vi.stubGlobal('AbortSignal', { any: undefined, timeout: undefined })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json(online)))
    expect(await fetchStatus(bot, new AbortController().signal, 1000, 1)).toEqual(online)
  })

  it('ends a request that hangs, when time runs out or it is called off', async () => {
    const hang = (_: string, { signal }: RequestInit) =>
      new Promise((_, reject) => signal!.addEventListener('abort', () => reject(signal!.reason)))
    vi.stubGlobal('fetch', vi.fn(hang))
    expect(await fetchStatus(bot, new AbortController().signal, 20, 5)).toBeNull()

    const controller = new AbortController()
    const asking = fetchStatus(bot, controller.signal, 60_000, 5)
    setTimeout(() => controller.abort(), 5)
    await expect(asking).rejects.toHaveProperty('name', 'AbortError')
  })
})

it('asks for every permission her commands use', () => {
  const permissions = BigInt(new URL(links.invite).searchParams.get('permissions')!)
  const needed = { viewChannel: 10n, sendMessages: 11n, embedLinks: 14n, attachFiles: 15n, readMessageHistory: 16n }
  expect(permissions).toBe(Object.values(needed).reduce((sum, bit) => sum + (1n << bit), 0n))
})

it('only trusts bodies with a known state', () => {
  expect(isStatus(online)).toBe(true)
  expect(isStatus({ state: 'dancing' })).toBe(false)
  expect(isStatus(null)).toBe(false)
})

it('uses her own state once she has answered', () => {
  expect(moodOf({ phase: 'waking' })).toBe('waking')
  expect(moodOf({ phase: 'answered', status: { ...online, state: 'unreachable' } as never })).toBe('unreachable')
})

it('formats durations with two units', () => {
  expect([0, 59, 60, 3661, 93784, 86400].map(duration)).toEqual(['0s', '59s', '1m', '1h 1m', '1d 2h', '1d'])
})

it('searches names and descriptions', () => {
  const names = (query: string) => search(savedCommands.groups, query).flatMap((group) => group.commands.map((command) => command.name))
  expect(names('!dex')).toContain('dex')
  expect(names('silhouette')).toEqual(['wtp'])
  expect(names('zzz')).toEqual([])
  expect(names('  ')).toHaveLength(25)
})


it('only trusts command lists with every field the page reads', () => {
  const command = { name: 'dt', arguments: '', description: 'x', examples: ['!dt snom'] }
  const list = (group: object) => ({ prefix: '!', groups: [{ title: 'x', blurb: 'y', ...group }] })
  expect(isCommandList(savedCommands)).toBe(true)
  expect(isCommandList(list({ commands: [command] }))).toBe(true)
  expect(isCommandList(list({}))).toBe(false)
  expect(isCommandList(list({ commands: [{ ...command, examples: undefined }] }))).toBe(false)
  expect(isCommandList({ groups: list({ commands: [command] }).groups })).toBe(false)
  expect(isCommandList(null)).toBe(false)
})
