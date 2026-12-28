import random
from dataclasses import dataclass

NORMAL_MODE = "Normal"
HUMAN_MODE = "Human"
CUSTOM_MODE = "Custom"

DEFAULT_NORMAL_SPEED_MS = 50
DEFAULT_HUMAN_SPEED_MS = 60
DEFAULT_HUMAN_TYPO_RATE = 3
DEFAULT_HUMAN_PAUSE_MS = 120

MIN_SPEED_MS = 10
MAX_SPEED_MS = 500
MIN_TYPO_RATE = 0
MAX_TYPO_RATE = 15
MIN_PAUSE_MS = 0
MAX_PAUSE_MS = 400

NEIGHBOR_KEYS = {
    "a": "qwsz",
    "b": "vghn",
    "c": "xdfv",
    "d": "serfcx",
    "e": "wsdr",
    "f": "drtgvc",
    "g": "ftyhbv",
    "h": "gyujnb",
    "i": "ujko",
    "j": "huikmn",
    "k": "jiolm",
    "l": "kop",
    "m": "njk",
    "n": "bhjm",
    "o": "iklp",
    "p": "ol",
    "q": "wa",
    "r": "edft",
    "s": "awedxz",
    "t": "rfgy",
    "u": "yhji",
    "v": "cfgb",
    "w": "qase",
    "x": "zsdc",
    "y": "tghu",
    "z": "asx",
}

PUNCTUATION_PAUSE_CHARS = set(".,!?;:")


@dataclass(frozen=True)
class TypingConfig:
    mode: str = NORMAL_MODE
    speed_ms: int = DEFAULT_NORMAL_SPEED_MS
    typo_rate_pct: int = 0
    pause_ms: int = 0


def normalize_text(text):
    """Normalize CRLF/CR line endings to LF for cross-app multiline safety."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _is_safe_typo_char(ch):
    """Allow typos only on basic ASCII alphanumeric chars to avoid editor auto-pair issues."""
    return ch.isascii() and ch.isalnum()


def _pick_wrong_char(ch, rng):
    lower = ch.lower()
    candidates = NEIGHBOR_KEYS.get(lower)
    if candidates:
        picked = rng.choice(candidates)
        return picked.upper() if ch.isupper() else picked
    fallback = "abcdefghijklmnopqrstuvwxyz"
    picked = rng.choice([c for c in fallback if c != lower])
    return picked.upper() if ch.isupper() else picked


def _char_delay_seconds(ch, config, rng):
    if config.mode == NORMAL_MODE:
        return max(0.005, config.speed_ms / 1000.0)

    base_s = max(0.008, config.speed_ms / 1000.0)
    # Asymmetric human rhythm: mostly near base speed, occasionally faster bursts or slower hesitations
    factor = rng.triangular(0.55, 1.75, 0.95)
    if rng.random() < 0.08:
        factor *= rng.uniform(1.25, 1.65)
    delay = base_s * factor

    pause_base_s = max(0.0, config.pause_ms / 1000.0)
    if pause_base_s > 0:
        if ch == " ":
            delay += pause_base_s * rng.uniform(0.35, 1.15)
        elif ch in PUNCTUATION_PAUSE_CHARS:
            delay += pause_base_s * rng.uniform(0.8, 2.0)
        elif ch == "\n":
            delay += pause_base_s * rng.uniform(1.0, 2.4)
        elif rng.random() < 0.025:
            delay += pause_base_s * rng.uniform(0.4, 1.1)

    return max(0.005, delay)


def _reaction_delay_seconds(config, rng):
    base_s = max(0.04, config.speed_ms / 1000.0)
    return rng.uniform(max(0.10, base_s * 1.8), max(0.24, base_s * 4.2))


def _backspace_delay_seconds(config, rng):
    base_s = max(0.02, config.speed_ms / 1000.0)
    return rng.uniform(max(0.03, base_s * 0.55), max(0.08, base_s * 1.15))


def generate_typing_events(text, config, rng=None):
    """
    Generate a sequence of (action, value, delay_seconds) events.

    Actions:
      - ("write", char_or_str, delay_seconds)
      - ("backspace", count, delay_seconds)

    Guarantees that applying all events to a buffer yields normalize_text(text).
    """
    if rng is None:
        rng = random.Random()

    normalized = normalize_text(text)
    if not normalized:
        return []

    if config.mode == NORMAL_MODE:
        delay = max(0.005, config.speed_ms / 1000.0)
        return [("write", ch, delay) for ch in normalized]

    typo_prob = max(0.0, min(0.25, config.typo_rate_pct / 100.0))
    events = []
    i = 0
    cooldown = 0
    n = len(normalized)

    while i < n:
        ch = normalized[i]
        can_typo = (
            typo_prob > 0
            and cooldown <= 0
            and _is_safe_typo_char(ch)
            and rng.random() < typo_prob
        )

        if can_typo:
            has_next_safe = (i + 1 < n) and _is_safe_typo_char(normalized[i + 1])
            typo_choices = ["extra", "wrong"]
            if has_next_safe:
                typo_choices.extend(["swap", "omit"])
            typo_kind = rng.choice(typo_choices)

            if typo_kind == "swap":
                nxt = normalized[i + 1]
                events.append(("write", nxt, _char_delay_seconds(nxt, config, rng)))
                events.append(("write", ch, _char_delay_seconds(ch, config, rng)))
                events.append(("wait", None, _reaction_delay_seconds(config, rng)))
                events.append(("backspace", 1, _backspace_delay_seconds(config, rng)))
                events.append(("backspace", 1, _backspace_delay_seconds(config, rng)))
                events.append(("write", ch, _char_delay_seconds(ch, config, rng)))
                events.append(("write", nxt, _char_delay_seconds(nxt, config, rng)))
                i += 2
                cooldown = rng.randint(3, 7)
                continue

            if typo_kind == "omit":
                nxt = normalized[i + 1]
                events.append(("write", nxt, _char_delay_seconds(nxt, config, rng)))
                events.append(("wait", None, _reaction_delay_seconds(config, rng)))
                events.append(("backspace", 1, _backspace_delay_seconds(config, rng)))
                events.append(("write", ch, _char_delay_seconds(ch, config, rng)))
                events.append(("write", nxt, _char_delay_seconds(nxt, config, rng)))
                i += 2
                cooldown = rng.randint(3, 7)
                continue

            if typo_kind == "extra":
                extra = ch if rng.random() < 0.5 else _pick_wrong_char(ch, rng)
                events.append(("write", ch, _char_delay_seconds(ch, config, rng)))
                events.append(("write", extra, _char_delay_seconds(extra, config, rng) * 0.75))
                events.append(("wait", None, _reaction_delay_seconds(config, rng)))
                events.append(("backspace", 1, _backspace_delay_seconds(config, rng)))
                i += 1
                cooldown = rng.randint(3, 7)
                continue

            # typo_kind == "wrong"
            wrong = _pick_wrong_char(ch, rng)
            events.append(("write", wrong, _char_delay_seconds(wrong, config, rng)))
            events.append(("wait", None, _reaction_delay_seconds(config, rng)))
            events.append(("backspace", 1, _backspace_delay_seconds(config, rng)))
            events.append(("write", ch, _char_delay_seconds(ch, config, rng)))
            i += 1
            cooldown = rng.randint(3, 7)
            continue

        events.append(("write", ch, _char_delay_seconds(ch, config, rng)))
        i += 1
        if cooldown > 0:
            cooldown -= 1

    return events
