import saved from '../data/commands.json'

export type Command = { name: string; arguments: string; description: string; examples: string[] }
export type Group = { title: string; blurb: string; commands: Command[] }
export type CommandList = { prefix: string; groups: Group[] }

/** The copy the site was built with. It shows until the bot sends her own. */
export const savedCommands: CommandList = saved

export function isCommandList(body: unknown): body is CommandList {
  return typeof body === 'object' && body !== null && 'groups' in body && Array.isArray(body.groups) && body.groups.length > 0
}

/** Examples the description doesn't already show. "!muted" on its own says nothing the heading doesn't. */
export const extraExamples = (command: Command, prefix: string) =>
  command.examples.filter((text) => !command.description.includes(`\`\`${text}\`\``) && text !== prefix + command.name)

/** Keeps commands whose name, arguments or description contain every word typed. */
export function search(groups: Group[], query: string): Group[] {
  const words = query.toLowerCase().replaceAll('!', '').split(/\s+/).filter(Boolean)
  if (words.length === 0) return groups

  return groups
    .map((group) => ({
      ...group,
      commands: group.commands.filter((command) => {
        const text = `${command.name} ${command.arguments} ${command.description}`.toLowerCase()
        return words.every((word) => text.includes(word))
      }),
    }))
    .filter((group) => group.commands.length > 0)
}
