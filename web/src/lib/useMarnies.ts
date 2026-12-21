import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchStatus, unchecked, type Bot, type Report } from './bots'

const storageKey = 'marnie:selected'
const pollEvery = 20_000
const quickAnswer = 3_000

function savedChoice(bots: Bot[]): Bot | undefined {
  try {
    const saved = localStorage.getItem(storageKey)
    return bots.find((bot) => bot.name === saved) ?? bots[0]
  } catch {
    return bots[0]
  }
}

/**
 * Watches one Marnie while the tab is visible. The others are only asked when `check` is called,
 * because any request wakes a sleeping server and uses up its free hours.
 */
export function useMarnies(bots: Bot[]) {
  const [selected, setSelected] = useState(() => savedChoice(bots))
  const [reports, setReports] = useState<Record<string, Report>>({})
  const running = useRef(new Map<string, { controller: AbortController; answer: Promise<boolean> }>())

  /** Asks one Marnie for her status. Resolves to whether she answered. */
  const check = useCallback((bot: Bot): Promise<boolean> => {
    const current = running.current.get(bot.name)
    if (current && !current.controller.signal.aborted) return current.answer

    const controller = new AbortController()
    // A newer check for the same bot takes over, and this one stops writing.
    const isLatest = () => running.current.get(bot.name)?.controller === controller
    const update = (change: (old: Report) => Report) => {
      if (isLatest()) setReports((all) => ({ ...all, [bot.name]: change(all[bot.name] ?? unchecked) }))
    }

    const ask = async () => {
      const slow = setTimeout(() => update((old) => ({ ...old, phase: 'waking' })), quickAnswer)
      try {
        const status = await fetchStatus(bot, controller.signal)
        const checkedAt = Date.now()
        update(() => (status ? { phase: 'answered', status, checkedAt } : { phase: 'failed', checkedAt }))
        return status !== null
      } catch {
        // The check was called off, so go back to the last answer she gave.
        update((old) => ({ ...old, phase: old.status ? 'answered' : 'unchecked' }))
        return false
      } finally {
        clearTimeout(slow)
        if (isLatest()) running.current.delete(bot.name)
      }
    }

    const answer = ask()
    running.current.set(bot.name, { controller, answer })
    update((old) => (old.phase === 'answered' ? old : { ...old, phase: 'checking' }))
    return answer
  }, [])

  const [round, setRound] = useState(0)

  useEffect(() => {
    if (!selected) return
    let timer: ReturnType<typeof setTimeout> | undefined
    let watching = false
    let run = 0

    const loop = async (id: number) => {
      const answered = await check(selected)
      // A Marnie who never answered is left alone until someone presses "Try again".
      if (watching && id === run && answered) timer = setTimeout(loop, pollEvery, id)
    }

    const start = () => {
      if (watching) return
      watching = true
      loop(++run)
    }

    const stop = () => {
      watching = false
      clearTimeout(timer)
      running.current.get(selected.name)?.controller.abort()
    }

    const onVisibility = () => (document.hidden ? stop() : start())
    if (!document.hidden) start()
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      stop()
    }
  }, [selected, check, round])

  const select = useCallback((bot: Bot) => {
    setSelected(bot)
    try {
      localStorage.setItem(storageKey, bot.name)
    } catch {
      // Private windows can refuse storage. The choice then lasts until the page closes.
    }
  }, [])

  const refresh = useCallback(() => setRound((count) => count + 1), [])

  return { selected, reports, check, select, refresh }
}
