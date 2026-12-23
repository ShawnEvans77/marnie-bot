import { useCallback, useEffect, useState } from 'react'
import { unchecked, type Bot, type Report } from './bots'
import { watchMarnie } from './watch'

/** Watches Marnie while the tab is visible, because any request keeps her server awake and uses up its free hours. */
export function useMarnie(bot: Bot | undefined) {
  const [report, setReport] = useState<Report>(unchecked)
  const [round, setRound] = useState(0)

  useEffect(() => (bot ? watchMarnie(bot, setReport) : undefined), [bot, round])

  const refresh = useCallback(() => setRound((count) => count + 1), [])

  return { report, refresh }
}
