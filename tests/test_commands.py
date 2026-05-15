from medivoice.commands import CommandContext, apply_next_format, maybe_handle_command


class FakeInjector:
    def __init__(self):
        self.typed: list[str] = []
        self.keys: list[tuple[int, tuple[int, ...]]] = []

    def type_text(self, t: str) -> None:
        self.typed.append(t)

    def press(self, vk: int, modifiers=()) -> None:
        self.keys.append((vk, tuple(modifiers)))


def _ctx(macros=None):
    return CommandContext(injector=FakeInjector(), macros=macros or {})


def test_new_line_consumed():
    ctx = _ctx()
    assert maybe_handle_command("new line", ctx) is True


def test_punctuation_typed():
    ctx = _ctx()
    assert maybe_handle_command("period.", ctx) is True
    assert ctx.injector.typed == ["."]


def test_dictation_passes_through():
    ctx = _ctx()
    assert maybe_handle_command("the patient is alert and oriented", ctx) is False


def test_macro_by_insert_keyword():
    ctx = _ctx({"normal cardiac exam": "RRR no MRG."})
    assert maybe_handle_command("Insert normal cardiac exam.", ctx) is True
    assert ctx.injector.typed == ["RRR no MRG."]


def test_macro_by_exact_phrase():
    ctx = _ctx({"normal cardiac exam": "RRR no MRG."})
    assert maybe_handle_command("normal cardiac exam", ctx) is True


def test_next_format_upper():
    ctx = _ctx()
    maybe_handle_command("all caps", ctx)
    assert apply_next_format("hello", ctx) == "HELLO"
    # one-shot — next call should not reapply
    assert apply_next_format("world", ctx) == "world"
