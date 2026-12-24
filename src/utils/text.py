'''Small text helpers.'''


def shorten(text: str, limit: int = 100) -> str:
    '''Cuts long text short with "...". For repeating what someone typed, so the reply always fits in one message.'''

    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def plural(value: int, value_name: str) -> str:
    '''Useful for writing unit names with appropiate plurality.'''

    return f"{value} {value_name}{'s' if value != 1 else ''}"


def duration(total_seconds: float) -> str:
    '''Formats a length of time, like "1 hour and 5 minutes" or "2 days, 3 hours, and 1 second".'''

    total = max(0, int(total_seconds))
    days, rem_hours = total // 86400, total % 86400
    hours, rem_min = rem_hours // 3600, rem_hours % 3600
    minutes, rem_sec = rem_min // 60, rem_min % 60
    duration_parts = []

    if days > 0:
        duration_parts.append(plural(days, 'day'))
    if hours > 0:
        duration_parts.append(plural(hours, 'hour'))
    if minutes > 0:
        duration_parts.append(plural(minutes, 'minute'))
    if rem_sec > 0 or not duration_parts:
        duration_parts.append(plural(rem_sec, 'second'))

    return join(duration_parts)


def join(names: list[str]) -> str:
    '''Joins names the way Showdown does: "A", "A and B", or "A, B, and C".'''

    if len(names) <= 2: return " and ".join(names)
    return f"{', '.join(names[:-1])}, and {names[-1]}"
