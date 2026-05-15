"""Voice commands.

A small grammar of phrases that, when spoken in isolation, are interpreted
as editor actions instead of dictated text. Anything not matched here is
passed through to the formatter and injector verbatim.

Recognized commands (case-insensitive):
    new line / new paragraph
    period / comma / question mark / exclamation point / colon / semicolon
    open quote / close quote
    open parenthesis / close parenthesis
    scratch that / undo that         -> undo last utterance
    delete last word
    select last sentence / select all
    cap that / all caps / no caps    -> formatting one-shots (applied to next utt)
    stop listening / mic off         -> pause dictation
    insert <macro phrase>            -> expand a macro from settings
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Callable

from .injector import (
    Injector,
    VK_A, VK_BACK, VK_CONTROL, VK_DELETE, VK_END, VK_HOME, VK_LEFT, VK_RETURN, VK_SHIFT,
)

log = logging.getLogger(__name__)


@dataclass
class CommandContext:
    injector: Injector
    macros: dict[str, str]
    next_format: str = ""   # "upper" | "lower" | "title" | ""
    set_listening: Callable[[bool], None] | None = None
    on_undo_last: Callable[[], None] | None = None


# Each handler returns True if the utterance was consumed as a command.
Handler = Callable[[re.Match[str], CommandContext], bool]


def _normalize(s: str) -> str:
    # Strip surrounding whitespace and trailing terminator that Whisper
    # often appends ("new line.").
    return re.sub(r"[.!?,\s]+$", "", s.strip()).lower()


# --- handlers ----------------------------------------------------------------

def _new_line(_m, ctx: CommandContext) -> bool:
    ctx.injector.press(VK_RETURN)
    return True


def _new_paragraph(_m, ctx: CommandContext) -> bool:
    ctx.injector.press(VK_RETURN)
    ctx.injector.press(VK_RETURN)
    return True


def _punct(ch: str) -> Handler:
    def h(_m, ctx: CommandContext) -> bool:
        ctx.injector.type_text(ch)
        return True
    return h


def _scratch_that(_m, ctx: CommandContext) -> bool:
    if ctx.on_undo_last:
        ctx.on_undo_last()
    return True


def _delete_last_word(_m, ctx: CommandContext) -> bool:
    # Ctrl+Backspace deletes the previous word in nearly every Windows control.
    ctx.injector.press(VK_BACK, modifiers=(VK_CONTROL,))
    return True


def _select_last_sentence(_m, ctx: CommandContext) -> bool:
    # Approximation: shift+home selects to start of line. Good enough for
    # short single-sentence utterances; users can also say "select all".
    ctx.injector.press(VK_HOME, modifiers=(VK_SHIFT,))
    return True


def _select_all(_m, ctx: CommandContext) -> bool:
    ctx.injector.press(VK_A, modifiers=(VK_CONTROL,))
    return True


def _mic_off(_m, ctx: CommandContext) -> bool:
    if ctx.set_listening:
        ctx.set_listening(False)
    return True


def _format_next(mode: str) -> Handler:
    def h(_m, ctx: CommandContext) -> bool:
        ctx.next_format = mode
        return True
    return h


# Compiled in evaluation order — first match wins.
_COMMANDS: list[tuple[re.Pattern[str], Handler]] = [
    (re.compile(r"^new paragraph$"), _new_paragraph),
    (re.compile(r"^new line$"), _new_line),
    (re.compile(r"^period$"), _punct(".")),
    (re.compile(r"^full stop$"), _punct(".")),
    (re.compile(r"^comma$"), _punct(",")),
    (re.compile(r"^colon$"), _punct(":")),
    (re.compile(r"^semicolon$"), _punct(";")),
    (re.compile(r"^question mark$"), _punct("?")),
    (re.compile(r"^exclamation (?:point|mark)$"), _punct("!")),
    (re.compile(r"^open (?:quote|quotes|quotation)$"), _punct('"')),
    (re.compile(r"^close (?:quote|quotes|quotation)$"), _punct('"')),
    (re.compile(r"^open paren(?:thesis)?$"), _punct("(")),
    (re.compile(r"^close paren(?:thesis)?$"), _punct(")")),
    (re.compile(r"^(?:scratch|undo) that$"), _scratch_that),
    (re.compile(r"^delete last word$"), _delete_last_word),
    (re.compile(r"^select last sentence$"), _select_last_sentence),
    (re.compile(r"^select all$"), _select_all),
    (re.compile(r"^(?:stop listening|mic off|pause dictation)$"), _mic_off),
    (re.compile(r"^all caps$"), _format_next("upper")),
    (re.compile(r"^no caps$"), _format_next("lower")),
    (re.compile(r"^cap (?:that|next)$"), _format_next("title")),
]


def maybe_handle_command(raw_text: str, ctx: CommandContext) -> bool:
    """Try to interpret `raw_text` as a command. Returns True if handled."""
    key = _normalize(raw_text)
    if not key:
        return False

    # Macro expansion: "insert <name>" or just "<name>" if it exactly matches.
    if key.startswith("insert "):
        name = key[len("insert "):].strip()
        if name in ctx.macros:
            ctx.injector.type_text(ctx.macros[name])
            return True
    if key in ctx.macros:
        ctx.injector.type_text(ctx.macros[key])
        return True

    for pat, handler in _COMMANDS:
        m = pat.match(key)
        if m:
            try:
                return handler(m, ctx)
            except Exception:
                log.exception("Command handler failed: %s", pat.pattern)
                return True   # swallow — better to no-op than dictate the cmd
    return False


def apply_next_format(text: str, ctx: CommandContext) -> str:
    if not ctx.next_format:
        return text
    mode = ctx.next_format
    ctx.next_format = ""
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    return text
