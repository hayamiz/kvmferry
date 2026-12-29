"""PC/AT set 1 scan codes for the KeyboardEvent.code names used by the layouts."""


def _run(first: int, codes: str) -> dict[str, int]:
    return {code: first + offset for offset, code in enumerate(codes.split())}


SCANCODES: dict[str, int] = {
    **_run(0x02, "Digit1 Digit2 Digit3 Digit4 Digit5 Digit6 Digit7 Digit8 Digit9 Digit0"),
    **_run(0x0C, "Minus Equal"),
    **_run(0x0F, "Tab KeyQ KeyW KeyE KeyR KeyT KeyY KeyU KeyI KeyO KeyP"),
    **_run(0x1A, "BracketLeft BracketRight Enter"),
    **_run(0x1E, "KeyA KeyS KeyD KeyF KeyG KeyH KeyJ KeyK KeyL Semicolon Quote Backquote"),
    **_run(0x2A, "ShiftLeft Backslash KeyZ KeyX KeyC KeyV KeyB KeyN KeyM Comma Period Slash"),
    "Space": 0x39,
    "IntlRo": 0x73,
    "IntlYen": 0x7D,
}
