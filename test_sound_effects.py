import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sound_effects import KeyboardSoundPlayer


class FakePygameError(Exception):
    pass


class FakeSound:
    def __init__(self, path, mixer):
        self.path = Path(path)
        self.mixer = mixer
        self.volume = None

    def set_volume(self, volume):
        self.volume = volume

    def play(self):
        self.mixer.played.append(self.path.name)


class FakeMixer:
    def __init__(self):
        self.channels = 0
        self.played = []
        self.stopped = False
        self.closed = False

    def init(self, **_options):
        return None

    def set_num_channels(self, channels):
        self.channels = channels

    def Sound(self, path):
        return FakeSound(path, self)

    def stop(self):
        self.stopped = True

    def quit(self):
        self.closed = True


class KeyboardSoundPlayerTests(unittest.TestCase):
    def test_plays_key_space_enter_and_backspace_samples(self):
        mixer = FakeMixer()
        fake_pygame = SimpleNamespace(mixer=mixer, error=FakePygameError)
        player = KeyboardSoundPlayer(Path(tempfile.gettempdir()))

        with patch.dict("sys.modules", {"pygame": fake_pygame}):
            self.assertIsNone(player.start())
            self.assertIsNone(player.play_character("x"))
            self.assertIsNone(player.play_character(" "))
            self.assertIsNone(player.play_character("\n"))
            self.assertIsNone(player.play_backspace())

        self.assertEqual(mixer.channels, 8)
        self.assertEqual(
            mixer.played,
            ["key.wav", "space.wav", "enter.wav", "backspace.wav"],
        )
        self.assertIsNone(player.stop())
        self.assertTrue(mixer.stopped)
        self.assertTrue(mixer.closed)

    def test_volume_is_applied_before_and_after_loading_samples(self):
        mixer = FakeMixer()
        fake_pygame = SimpleNamespace(mixer=mixer, error=FakePygameError)
        player = KeyboardSoundPlayer(Path(tempfile.gettempdir()))

        player.set_volume(0.4)
        with patch.dict("sys.modules", {"pygame": fake_pygame}):
            self.assertIsNone(player.start())
            self.assertTrue(
                all(sound.volume == 0.4 for sound in player._sounds.values())
            )

            player.set_volume(0.72)

        self.assertTrue(
            all(sound.volume == 0.72 for sound in player._sounds.values())
        )

    def test_volume_is_clamped_to_supported_range(self):
        player = KeyboardSoundPlayer(Path(tempfile.gettempdir()))

        player.set_volume(1.5)
        self.assertEqual(player._volume, 1.0)
        player.set_volume(-0.2)
        self.assertEqual(player._volume, 0.0)

    def test_missing_pygame_returns_install_instructions(self):
        player = KeyboardSoundPlayer(Path(tempfile.gettempdir()))

        with patch.dict("sys.modules", {"pygame": None}):
            error = player.start()

        self.assertIn("requirements-audio.txt", error)
