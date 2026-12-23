import { useCallback, useEffect, useState } from 'react'
import { fetchStatus, unchecked, type Bot, type Report } from './bots'

const pollEvery = 20_000
const quickAnswer = 3_000

/** Watches Marnie while the tab is visible, because any request keeps her server awake and uses up its free hours. */
export function useMarnie(bot: Bot | undefined) {
  const [report, setReport] = useState<Report>(unchecked)
  const [round, setRound] = useState(0)

  useEffect(() => {
    if (!bot) return
    let controller: AbortController | undefined
    let timer: ReturnType<typeof setTimeout> | undefined

    const check = async ({ signal }: AbortController) => {
      setReport((old) => (old.phase === 'answered' ? old : { ...old, phase: 'checking' }))
      const slow = setTimeout(() => setReport((old) => ({ ...old, phase: 'waking' })), quickAnswer)
      signal.addEventListener('abort', () => clearTimeout(slow), { once: true })

      const status = await fetchStatus(bot, signal).catch(() => null)
      clearTimeout(slow)
      if (signal.aborted) return
      const checkedAt = Date.now()
      setReport(status ? { phase: 'answered', status, checkedAt } : { phase: 'failed', checkedAt })
      // A Marnie who never answered is left alone until someone presses "Try again".
      if (status) timer = setTimeout(start, pollEvery)
    }

    const start = () => {
      controller = new AbortController()
      check(controller)
    }

    const stop = () => {
      clearTimeout(timer)
      controller?.abort()
      // A check that was called off goes back to the last answer she gave.
      setReport((old) => (old.phase === 'failed' ? old : { ...old, phase: old.status ? 'answered' : 'unchecked' }))
    }

    const onVisibility = () => (document.hidden ? stop() : start())
    if (!document.hidden) start()
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      stop()
    }
  }, [bot, round])

  const refresh = useCallback(() => setRound((count) => count + 1), [])

  return { report, refresh }
}
