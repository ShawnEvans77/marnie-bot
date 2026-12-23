'''The one Fetcher and the one Weak that every command shares.'''

from .fetcher import Fetcher
from .weak_finder import Weak

fetcher = Fetcher()
weaker = Weak(fetcher)
