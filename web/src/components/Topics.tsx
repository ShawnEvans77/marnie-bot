import { Markup } from './Markup'

/** Short titled paragraphs, as [title, text] pairs. The text can use Marnie's markdown. */
export function Topics({ topics }: { topics: string[][] }) {
  return (
    <div className="mt-8 space-y-7">
      {topics.map(([title, text]) => (
        <div key={title}>
          <h3 className="text-2xl">{title}</h3>
          <p className="mt-2 max-w-prose text-soft"><Markup text={text} /></p>
        </div>
      ))}
    </div>
  )
}
