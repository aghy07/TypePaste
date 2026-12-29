import random
import unittest

from human_typing import (
    CUSTOM_MODE,
    HUMAN_MODE,
    NORMAL_MODE,
    TypingConfig,
    generate_typing_events,
    normalize_text,
)


def replay_events(events):
    result = ""
    for action, value, _delay in events:
        if action == "write":
            result += value
        elif action == "backspace":
            result = result[:-value]
        elif action != "wait":
            raise AssertionError(f"Unknown typing action: {action}")
    return result


class TypingEventAccuracyTests(unittest.TestCase):
    def test_normal_mode_preserves_multiline_text(self):
        text = "SELECT 'café';\r\n\t-- 東京 🌿\r\n"
        config = TypingConfig(mode=NORMAL_MODE, speed_ms=50)

        events = list(generate_typing_events(text, config, random.Random(1)))

        self.assertEqual(replay_events(events), normalize_text(text))

    def test_human_mode_corrects_typos_without_changing_final_text(self):
        text = ("Select unit_kerja from pegawai WHERE aktif = TRUE;\n" * 20)
        config = TypingConfig(
            mode=HUMAN_MODE,
            speed_ms=60,
            typo_rate_pct=15,
            pause_ms=120,
        )

        events = list(generate_typing_events(text, config, random.Random(2026)))

        self.assertTrue(any(action == "backspace" for action, _, _ in events))
        self.assertEqual(replay_events(events), normalize_text(text))

    def test_custom_mode_with_typos_disabled_is_exact(self):
        text = "Tanda baca: !?;:()[]{}\\ & emoji 😀\nbaris kedua"
        config = TypingConfig(
            mode=CUSTOM_MODE,
            speed_ms=140,
            typo_rate_pct=0,
            pause_ms=80,
        )

        events = list(generate_typing_events(text, config, random.Random(99)))

        self.assertFalse(any(action == "backspace" for action, _, _ in events))
        self.assertEqual(replay_events(events), normalize_text(text))

    def test_human_mode_replays_exactly_for_multiple_random_seeds(self):
        text = "aB09 xYz_12!\nCafé 東京 😀\rfinal"
        config = TypingConfig(
            mode=HUMAN_MODE,
            speed_ms=60,
            typo_rate_pct=15,
            pause_ms=120,
        )

        for seed in range(100):
            with self.subTest(seed=seed):
                events = list(
                    generate_typing_events(text, config, random.Random(seed))
                )
                self.assertEqual(replay_events(events), normalize_text(text))


if __name__ == "__main__":
    unittest.main()
