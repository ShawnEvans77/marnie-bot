'''The box you type in: a line above and below, suggestions, past commands, and a hint underneath.

prompt_toolkit has its own framed prompt, but on Windows that frame stretches to the bottom of the window.'''

from .look import DIM, PINK, SOFT, TEXT
from prompt_toolkit.application import Application, get_app
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.filters import Condition, is_done
from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings
from prompt_toolkit.key_binding.bindings.auto_suggest import load_auto_suggest_bindings
from prompt_toolkit.layout import (
    BufferControl, CompletionsMenu, ConditionalContainer, Dimension, Float, FloatContainer, FormattedTextControl, HSplit, Layout, Window,
)
from prompt_toolkit.layout.processors import AppendAutoSuggestion, ConditionalProcessor
from prompt_toolkit.styles import Style

MENU_ROWS = 8

STYLE = Style.from_dict({
    "mark": f"{PINK} bold",
    "": TEXT,
    "edge": "#7d4a61",
    "auto-suggestion": "#7d6b74",
    "hint": DIM,
    "completion-menu.completion": f"bg:#3a2a32 {SOFT}",
    "completion-menu.completion.current": f"noreverse bg:{PINK} #1d1519 bold",
    "completion-menu.meta.completion": f"bg:#2b1f25 {DIM}",
    "completion-menu.meta.completion.current": f"noreverse bg:{SOFT} #1d1519",
    "scrollbar.background": "bg:#2b1f25",
    "scrollbar.button": f"bg:{PINK}",
})


def key_bindings(ctrl_c_clears: bool) -> KeyBindings:
    keys = KeyBindings()
    menu_open = Condition(lambda: get_app().current_buffer.complete_state is not None)
    nothing_picked = Condition(lambda: get_app().current_buffer.complete_state.complete_index is None)

    @keys.add("c-c")
    def _(event):
        if ctrl_c_clears and event.current_buffer.text: event.current_buffer.reset()
        else: event.app.exit(exception=KeyboardInterrupt)

    # eager, because Esc also starts other shortcuts, and it would wait a second for those.
    @keys.add("escape", filter=menu_open, eager=True)
    def _(event):
        event.current_buffer.cancel_completion()

    # The up arrow means past commands, until a suggestion has been picked.
    @keys.add("up", filter=menu_open & nothing_picked)
    def _(event):
        event.current_buffer.cancel_completion()
        event.current_buffer.history_backward()

    @keys.add("c-d", filter=Condition(lambda: not get_app().current_buffer.text))
    def _(event):
        event.app.exit(exception=EOFError)

    return merge_key_bindings([load_auto_suggest_bindings(), keys])


def build(hint, mark: str = "> ", completer=None, history=None, refresh_interval: float | None = None,
          ctrl_c_clears: bool = True, input=None, output=None) -> Application:
    '''Makes one input box. hint is a function that returns the line shown under it. Running it returns
    what was typed, or raises KeyboardInterrupt for Ctrl+C and EOFError for Ctrl+D on an empty line.
    Ctrl+C clears a line that has something on it first, unless ctrl_c_clears is off.'''

    def accept(buffer: Buffer) -> bool:
        app.exit(result=buffer.text)
        return True  # keeps the text on screen

    buffer = Buffer(
        completer=completer, complete_while_typing=completer is not None, history=history,
        auto_suggest=AutoSuggestFromHistory() if history else None, multiline=False, accept_handler=accept,
    )
    line = Window(
        BufferControl(buffer, input_processors=[ConditionalProcessor(AppendAutoSuggestion(), ~is_done)]),
        wrap_lines=True, dont_extend_height=True,
        get_line_prefix=lambda number, wrapped: [("class:mark", " " * len(mark) if wrapped else mark)],
    )
    menu_open = Condition(lambda: buffer.complete_state is not None)

    def edge() -> ConditionalContainer:
        return ConditionalContainer(Window(char="─", height=1, style="class:edge"), filter=~is_done)

    # Once a line is entered, only the line itself stays on screen.
    layout = HSplit([
        edge(),
        line,
        edge(),
        ConditionalContainer(Window(FormattedTextControl(lambda: [("class:hint", hint())]), height=1), filter=~is_done),
        # Room for the suggestions when the box is at the bottom of the window.
        ConditionalContainer(Window(height=Dimension(min=MENU_ROWS, preferred=MENU_ROWS)), filter=menu_open & ~is_done),
        ConditionalContainer(Window(), filter=~is_done),
    ])
    menu = Float(CompletionsMenu(max_height=MENU_ROWS, scroll_offset=1), xcursor=True, ycursor=True, transparent=True)

    app = Application(
        layout=Layout(FloatContainer(layout, [menu]), focused_element=line),
        key_bindings=key_bindings(ctrl_c_clears), style=STYLE, refresh_interval=refresh_interval, input=input, output=output,
    )
    return app
