import type { Mood } from './bots'

export const shortState: Record<Mood, string> = {
  unchecked: 'Not checked',
  checking: 'Checking…',
  waking: 'Waking up…',
  failed: 'No answer',
  online: 'Online',
  starting: 'Starting…',
  unreachable: 'Can’t reach Discord',
}

export const headline: Record<Mood, string> = {
  unchecked: 'Is Marnie online?',
  checking: 'Checking on Marnie…',
  waking: 'Waking Marnie up…',
  failed: 'This Marnie didn’t answer',
  online: 'Marnie is online',
  starting: 'Marnie is logging in…',
  unreachable: 'This Marnie can’t reach Discord',
}

export const explanation: Record<Mood, string> = {
  unchecked: '',
  checking: '',
  waking: 'Her server sleeps when nobody needs it. Waking it takes about a minute.',
  failed: 'Her server may be switched off, or your connection may be down. Try again, or check another Marnie.',
  online: 'She’s connected to Discord and answering commands.',
  starting: 'This takes a few seconds. If it goes on for minutes, Discord may be limiting this server, so try another Marnie.',
  unreachable: 'Her server is running, but Discord isn’t letting it connect. Usually that means the server’s shared address is rate limited. Try another Marnie.',
}
