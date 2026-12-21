const localAvatar = '/art/avatar.webp'

/** The bot's own Discord avatar, or the local one while she's asleep or if hers won't load. */
export function Avatar({ url }: { url: string | null | undefined }) {
  return (
    <img
      key={url}
      src={url ?? localAvatar}
      width={44}
      height={44}
      alt=""
      className="size-11 shrink-0 rounded-full object-cover"
      onError={(event) => { if (!event.currentTarget.src.endsWith(localAvatar)) event.currentTarget.src = localAvatar }}
    />
  )
}
