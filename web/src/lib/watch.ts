import { fetchStatus, type Bot, type Report } from './bots'

const pollEvery = 20_000
/** How long a check may take before the page says she's waking up. */
const quickAnswer = 3_000
/** Longer once she has answered, because one slow check doesn't mean her server went to sleep. */
const slowAnswer = 15_000

type Page = Pick<Document, 'hidden' | 'addEventListener' | 'removeEventListener'>
type SetReport = (change: (old: Report) => Report) => void

/** Checks on Marnie every 20 seconds while the page is visible. Returns a function that stops it. */
export function watchMarnie(bot: Bot, setReport: SetReport, page: Page = document) {
  let controller: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let answered = false

  const check = async ({ signal }: AbortController) => {
    setReport((old) => (old.phase === 'answered' ? old : { ...old, phase: 'checking' }))
    const slow = setTimeout(() => setReport((old) => ({ ...old, phase: 'waking' })), answered ? slowAnswer : quickAnswer)
    signal.addEventListener('abort', () => clearTimeout(slow), { once: true })

    const status = await fetchStatus(bot, signal).catch(() => null)
    clearTimeout(slow)
    if (signal.aborted) return
    const checkedAt = Date.now()
    answered = status !== null
    setReport(() => (status ? { phase: 'answered', status, checkedAt } : { phase: 'failed', checkedAt }))
    // A Marnie who never answered is left alone until someone presses "Try again" or comes back to the tab.
    if (status) timer = setTimeout(start, pollEvery)
  }

  const start = () => {
    controller = new AbortController()
    check(controller)
  }

  const stop = () => {
    clearTimeout(timer)
    controller?.abort()
    // Her server may fall asleep before the next check, so that one counts as a first check again.
    answered = false
    // A check that was called off goes back to the last answer she gave.
    setReport((old) => (old.phase === 'failed' ? old : { ...old, phase: old.status ? 'answered' : 'unchecked' }))
  }

  const onVisibility = () => (page.hidden ? stop() : start())
  if (!page.hidden) start()
  page.addEventListener('visibilitychange', onVisibility)

  return () => {
    page.removeEventListener('visibilitychange', onVisibility)
    stop()
  }
}
