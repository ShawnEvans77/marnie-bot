import saved from '../data/commands.json'

export type Command = { name: string; arguments: string; description: string; examples: string[] }
export type Group = { title: string; blurb: string; commands: Command[] }
export type CommandList = { prefix: string; groups: Group[] }

/** The copy the site was built with. It shows until the bot sends her own. */
export const savedCommands: CommandList = saved

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null
const isText = (value: unknown) => typeof value === 'string'

const isCommand = (value: unknown) =>
  isObject(value) && isText(value.name) && isText(value.arguments) && isText(value.description)
  && Array.isArray(value.examples) && value.examples.every(isText)

const isGroup = (value: unknown) =>
  isObject(value) && isText(value.title) && isText(value.blurb) && Array.isArray(value.commands) && value.commands.every(isCommand)

/** Checks every field the page reads, because one missing field would blank the whole site. */
export function isCommandList(body: unknown): body is CommandList {
  return isObject(body) && isText(body.prefix) && Array.isArray(body.groups) && body.groups.length > 0 && body.groups.every(isGroup)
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
