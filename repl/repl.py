'''Starts Marnie's REPL: py -m repl.repl

The REPL itself is in app.py and runs as its own process. When it exits with RELOAD, this file starts
it again, which is how /reload picks up code changes. So this file has to stay tiny.'''

import importlib.util, signal, subprocess, sys

RELOAD = 75
RELOAD_TIMING = 76  # the same, with the timer on
PACKAGES = ("rich", "prompt_toolkit")


def missing_packages() -> list[str]:
    return [package for package in PACKAGES if importlib.util.find_spec(package) is None]


def main() -> int:
    if missing := missing_packages():
        print(f"the repl needs {' and '.join(missing)} <3 install what's missing with:\n\n    pip install -r requirements-dev.txt\n")
        return 1

    # Ctrl+C is for the REPL to deal with. Without this it would end this process too.
    signal.signal(signal.SIGINT, lambda *_: None)

    arguments = sys.argv[1:]
    extra = []

    while True:
        code = subprocess.call([sys.executable, "-m", "repl.app", *arguments, *extra])

        if code in (RELOAD, RELOAD_TIMING):
            extra = ["--reloaded"] + (["--timing"] if code == RELOAD_TIMING else [])
        elif code == 1 and extra and sys.stdin.isatty():
            # Most likely the new code has a mistake in it, so there's a chance to fix it.
            try:
                input("\nthat reload didn't work... fix the error above, then press enter to try again: ")
            except (EOFError, KeyboardInterrupt):
                return code
        else:
            return code


if __name__ == "__main__":
    sys.exit(main())
