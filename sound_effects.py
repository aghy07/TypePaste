import os
from pathlib import Path
from threading import Lock


SOUND_FILES = {
    "key": "key.wav",
    "space": "space.wav",
    "enter": "enter.wav",
    "backspace": "backspace.wav",
}


class KeyboardSoundPlayer:
    def __init__(self, sound_directory, volume=0.25, channel_limit=8):
        self._sound_directory = Path(sound_directory)
        self._volume = max(0.0, min(1.0, float(volume)))
        self._channel_limit = channel_limit
        self._lock = Lock()
        self._pygame = None
        self._sounds = {}

    def start(self):
        with self._lock:
            if self._pygame is not None:
                return None

            try:
                os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
                import pygame
            except ModuleNotFoundError:
                return (
                    "Modul audio belum terpasang. Jalankan "
                    "'py -m pip install -r requirements-audio.txt'."
                )

            try:
                pygame.mixer.init(
                    frequency=44100,
                    size=-16,
                    channels=1,
                    buffer=512,
                )
                pygame.mixer.set_num_channels(self._channel_limit)
                sounds = {
                    name: pygame.mixer.Sound(str(self._sound_directory / filename))
                    for name, filename in SOUND_FILES.items()
                }
                for sound in sounds.values():
                    sound.set_volume(self._volume)
            except (OSError, pygame.error) as error:
                pygame.mixer.quit()
                return f"Efek suara tidak dapat dijalankan: {error}"

            self._pygame = pygame
            self._sounds = sounds
            return None

    def set_volume(self, volume):
        normalized_volume = max(0.0, min(1.0, float(volume)))
        with self._lock:
            self._volume = normalized_volume
            for sound in self._sounds.values():
                sound.set_volume(normalized_volume)

    def play_character(self, character):
        if character == "\n":
            sound_name = "enter"
        elif character == " ":
            sound_name = "space"
        else:
            sound_name = "key"
        return self._play(sound_name)

    def play_backspace(self):
        return self._play("backspace")

    def _play(self, sound_name):
        with self._lock:
            if self._pygame is None:
                return None

            try:
                self._sounds[sound_name].play()
            except self._pygame.error as error:
                return f"Efek suara dihentikan: {error}"
        return None

    def stop(self):
        with self._lock:
            if self._pygame is None:
                return None

            error_message = None
            try:
                self._pygame.mixer.stop()
            except self._pygame.error as error:
                error_message = f"Efek suara gagal dihentikan: {error}"
            try:
                self._pygame.mixer.quit()
            except self._pygame.error as error:
                if error_message is None:
                    error_message = f"Efek suara gagal dihentikan: {error}"
            finally:
                self._pygame = None
                self._sounds = {}
        return error_message
