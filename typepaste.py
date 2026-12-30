import ctypes
import json
import os
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from tkinter import messagebox

import keyboard
import pyperclip

from human_typing import (
    CUSTOM_MODE,
    DEFAULT_HUMAN_PAUSE_MS,
    DEFAULT_HUMAN_SPEED_MS,
    DEFAULT_HUMAN_TYPO_RATE,
    DEFAULT_NORMAL_SPEED_MS,
    HUMAN_MODE,
    MAX_PAUSE_MS,
    MAX_SPEED_MS,
    MAX_TYPO_RATE,
    MIN_PAUSE_MS,
    MIN_SPEED_MS,
    MIN_TYPO_RATE,
    NORMAL_MODE,
    TypingConfig,
    generate_typing_events,
)
from sound_effects import KeyboardSoundPlayer

APP_DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "TypePaste"
SETTINGS_PATH = APP_DATA_DIR / "settings.json"

COLORS = {
    "background": "#0b1220",
    "card": "#111c2e",
    "surface": "#1a2940",
    "border": "#26364d",
    "text": "#e6edf7",
    "muted": "#95a3b8",
    "accent": "#8ba7ff",
    "accent_surface": "#202f4d",
    "success_bg": "#153729",
    "success_fg": "#72e0a2",
    "typing_bg": "#3c301b",
    "typing_fg": "#f2c66d",
    "off_bg": "#3b1d24",
    "off_fg": "#f08a96",
}

app_enabled = True
typing_now = False
typing_lock = threading.Lock()
speed_ms = DEFAULT_NORMAL_SPEED_MS
typo_rate_pct = DEFAULT_HUMAN_TYPO_RATE
pause_ms = DEFAULT_HUMAN_PAUSE_MS
typing_mode = NORMAL_MODE
sound_volume_pct = 25
stop_typing = threading.Event()
quit_app = threading.Event()
paste_hotkey_handle = None
exact_paste_hotkey_handle = None
preview_hotkey_handle = None
root = None
status_badge = None
toggle_button = None
speed_value_label = None
speed_slider = None
typo_value_label = None
typo_slider = None
pause_value_label = None
pause_slider = None
mode_var = None
preview_window = None
settings_save_job = None
main_canvas = None
main_canvas_window = None
footer_label = None
sound_button = None
sound_volume_label = None
sound_volume_slider = None
sound_enabled = False
sound_player = KeyboardSoundPlayer(
    Path(__file__).resolve().parent / "sounds"
)


def _bounded_setting(value, default, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(minimum, min(maximum, value))


def load_settings():
    global typing_mode, speed_ms, typo_rate_pct, pause_ms
    global sound_enabled, sound_volume_pct

    try:
        with SETTINGS_PATH.open("r", encoding="utf-8") as settings_file:
            settings = json.load(settings_file)
    except FileNotFoundError:
        return
    except (OSError, json.JSONDecodeError) as error:
        print(f"Gagal membaca pengaturan TypePaste: {error}")
        return

    if not isinstance(settings, dict):
        print("Pengaturan TypePaste tidak valid; menggunakan nilai bawaan.")
        return

    mode = settings.get("mode")
    if mode in (NORMAL_MODE, HUMAN_MODE, CUSTOM_MODE):
        typing_mode = mode

    speed_ms = _bounded_setting(
        settings.get("speed_ms"),
        DEFAULT_NORMAL_SPEED_MS,
        MIN_SPEED_MS,
        MAX_SPEED_MS,
    )
    typo_rate_pct = _bounded_setting(
        settings.get("typo_rate_pct"),
        DEFAULT_HUMAN_TYPO_RATE,
        MIN_TYPO_RATE,
        MAX_TYPO_RATE,
    )
    pause_ms = _bounded_setting(
        settings.get("pause_ms"),
        DEFAULT_HUMAN_PAUSE_MS,
        MIN_PAUSE_MS,
        MAX_PAUSE_MS,
    )
    saved_sound_enabled = settings.get("sound_enabled")
    if isinstance(saved_sound_enabled, bool):
        sound_enabled = saved_sound_enabled
    saved_volume = settings.get("sound_volume_pct")
    if isinstance(saved_volume, (int, float)) and not isinstance(saved_volume, bool):
        sound_volume_pct = max(0, min(100, round(saved_volume)))
    sound_player.set_volume(sound_volume_pct / 100)


def save_settings():
    global settings_save_job

    if settings_save_job is not None and root is not None:
        try:
            root.after_cancel(settings_save_job)
        except tk.TclError:
            pass
        settings_save_job = None

    settings = {
        "mode": typing_mode,
        "speed_ms": speed_ms,
        "typo_rate_pct": typo_rate_pct,
        "pause_ms": pause_ms,
        "sound_enabled": sound_enabled,
        "sound_volume_pct": sound_volume_pct,
    }
    temporary_path = SETTINGS_PATH.with_suffix(".tmp")

    try:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with temporary_path.open("w", encoding="utf-8") as settings_file:
            json.dump(settings, settings_file, indent=2)
        temporary_path.replace(SETTINGS_PATH)
    except OSError as error:
        print(f"Gagal menyimpan pengaturan TypePaste: {error}")


def schedule_save_settings():
    global settings_save_job

    if root is None:
        return
    if settings_save_job is not None:
        try:
            root.after_cancel(settings_save_job)
        except tk.TclError:
            pass
    settings_save_job = root.after(400, save_settings)


def get_foreground_window():
    if os.name != "nt":
        return None

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow()


def restore_foreground_window(window_handle):
    if os.name != "nt" or not window_handle:
        return False

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    foreground_hwnd = user32.GetForegroundWindow()
    if foreground_hwnd == window_handle:
        return True

    current_tid = kernel32.GetCurrentThreadId()
    target_tid = user32.GetWindowThreadProcessId(window_handle, None)
    fg_tid = user32.GetWindowThreadProcessId(foreground_hwnd, None) if foreground_hwnd else 0

    attached_fg = False
    attached_target = False
    try:
        if fg_tid and fg_tid != current_tid:
            attached_fg = bool(user32.AttachThreadInput(current_tid, fg_tid, True))
        if target_tid and target_tid != current_tid:
            attached_target = bool(user32.AttachThreadInput(current_tid, target_tid, True))

        user32.BringWindowToTop(window_handle)
        if not user32.SetForegroundWindow(window_handle):
            return False
    finally:
        if attached_target:
            user32.AttachThreadInput(current_tid, target_tid, False)
        if attached_fg:
            user32.AttachThreadInput(current_tid, fg_tid, False)

    return user32.GetForegroundWindow() == window_handle


def safe_root_after(callback):
    if root is None or quit_app.is_set():
        return
    try:
        root.after(0, callback)
    except (tk.TclError, RuntimeError):
        pass


def wait_for_modifiers_release(timeout_s=0.6):
    deadline = time.monotonic() + timeout_s
    is_pressed = getattr(keyboard, "is_pressed", None)
    if callable(is_pressed):
        while time.monotonic() < deadline:
            if stop_typing.is_set() or quit_app.is_set():
                return False
            try:
                if not (is_pressed("ctrl") or is_pressed("alt")):
                    break
            except Exception:
                break
            if stop_typing.wait(0.015):
                return False
    return not (stop_typing.is_set() or quit_app.is_set())


def set_status(status):
    if status == "Active":
        background, foreground = COLORS["success_bg"], COLORS["success_fg"]
    elif status == "Off":
        background, foreground = COLORS["off_bg"], COLORS["off_fg"]
    else:
        background, foreground = COLORS["typing_bg"], COLORS["typing_fg"]

    def _apply():
        if status_badge is not None and not quit_app.is_set():
            try:
                status_badge.configure(text=status, bg=background, fg=foreground)
            except tk.TclError:
                pass

    safe_root_after(_apply)


def update_sound_button():
    if sound_button is None:
        return

    if sound_enabled:
        sound_button.configure(
            text="ON",
            bg=COLORS["success_bg"],
            fg=COLORS["success_fg"],
            activebackground=COLORS["success_bg"],
            activeforeground=COLORS["success_fg"],
        )
    else:
        sound_button.configure(
            text="OFF",
            bg=COLORS["surface"],
            fg=COLORS["muted"],
            activebackground=COLORS["accent_surface"],
            activeforeground=COLORS["text"],
        )


def update_sound_volume(value):
    global sound_volume_pct

    sound_volume_pct = max(0, min(100, round(float(value))))
    sound_player.set_volume(sound_volume_pct / 100)
    if sound_volume_label is not None:
        sound_volume_label.configure(text=f"{sound_volume_pct}%")
    schedule_save_settings()


def toggle_typing_sound():
    global sound_enabled

    if sound_enabled:
        sound_enabled = False
        error = sound_player.stop()
        if error:
            messagebox.showwarning(
                "Efek suara",
                error,
                parent=root,
            )
    else:
        error = sound_player.start()
        if error:
            messagebox.showerror(
                "Efek suara tidak tersedia",
                error,
                parent=root,
            )
            return
        sound_enabled = True

    update_sound_button()
    schedule_save_settings()


def initialize_saved_sound():
    global sound_enabled

    if not sound_enabled:
        return

    error = sound_player.start()
    if error:
        sound_enabled = False
        update_sound_button()
        schedule_save_settings()
        messagebox.showwarning(
            "Efek suara dinonaktifkan",
            error,
            parent=root,
        )


def _disable_sound_after_error(error):
    global sound_enabled

    if not sound_enabled:
        return

    sound_enabled = False
    stop_error = sound_player.stop()
    if stop_error:
        print(stop_error)

    def _notify():
        update_sound_button()
        schedule_save_settings()
        messagebox.showwarning(
            "Efek suara dinonaktifkan",
            error,
            parent=root,
        )

    safe_root_after(_notify)


def play_character_sound(character):
    if sound_enabled:
        error = sound_player.play_character(character)
        if error:
            _disable_sound_after_error(error)


def play_backspace_sound():
    if sound_enabled:
        error = sound_player.play_backspace()
        if error:
            _disable_sound_after_error(error)


def register_paste_hotkey():
    global paste_hotkey_handle

    if paste_hotkey_handle is None:
        paste_hotkey_handle = keyboard.add_hotkey(
            "ctrl+alt+v",
            start_typing,
            suppress=True,
            trigger_on_release=True,
        )


def register_exact_paste_hotkey():
    global exact_paste_hotkey_handle

    if exact_paste_hotkey_handle is None:
        exact_paste_hotkey_handle = keyboard.add_hotkey(
            "ctrl+alt+e",
            exact_paste,
            suppress=True,
            trigger_on_release=True,
        )


def register_preview_hotkey():
    global preview_hotkey_handle

    if preview_hotkey_handle is None:
        preview_hotkey_handle = keyboard.add_hotkey(
            "ctrl+alt+p",
            preview_typing,
            suppress=True,
            trigger_on_release=True,
        )


def unregister_paste_hotkey():
    global paste_hotkey_handle, exact_paste_hotkey_handle, preview_hotkey_handle

    if paste_hotkey_handle is not None:
        try:
            keyboard.remove_hotkey(paste_hotkey_handle)
        except (KeyError, ValueError):
            pass
        paste_hotkey_handle = None

    if exact_paste_hotkey_handle is not None:
        try:
            keyboard.remove_hotkey(exact_paste_hotkey_handle)
        except (KeyError, ValueError):
            pass
        exact_paste_hotkey_handle = None

    if preview_hotkey_handle is not None:
        try:
            keyboard.remove_hotkey(preview_hotkey_handle)
        except (KeyError, ValueError):
            pass
        preview_hotkey_handle = None


def exact_paste():
    if not app_enabled or typing_now:
        return

    def _worker():
        if wait_for_modifiers_release():
            keyboard.send("ctrl+v")

    threading.Thread(target=_worker, daemon=True).start()


def toggle_app():
    global app_enabled

    app_enabled = not app_enabled
    if app_enabled:
        register_paste_hotkey()
        register_exact_paste_hotkey()
        register_preview_hotkey()
        if not typing_now:
            set_status("Active")
        toggle_button.configure(
            text="ON",
            bg=COLORS["success_bg"],
            fg=COLORS["success_fg"],
            activebackground=COLORS["success_bg"],
            activeforeground=COLORS["success_fg"],
        )
    else:
        stop_typing.set()
        unregister_paste_hotkey()
        close_preview()
        set_status("Off")
        toggle_button.configure(
            text="OFF",
            bg=COLORS["off_bg"],
            fg=COLORS["off_fg"],
            activebackground=COLORS["off_bg"],
            activeforeground=COLORS["off_fg"],
        )


def get_active_config():
    if typing_mode == NORMAL_MODE:
        return TypingConfig(
            mode=NORMAL_MODE,
            speed_ms=DEFAULT_NORMAL_SPEED_MS,
            typo_rate_pct=0,
            pause_ms=0,
        )
    if typing_mode == HUMAN_MODE:
        return TypingConfig(
            mode=HUMAN_MODE,
            speed_ms=DEFAULT_HUMAN_SPEED_MS,
            typo_rate_pct=DEFAULT_HUMAN_TYPO_RATE,
            pause_ms=DEFAULT_HUMAN_PAUSE_MS,
        )
    return TypingConfig(
        mode=CUSTOM_MODE,
        speed_ms=speed_ms,
        typo_rate_pct=typo_rate_pct,
        pause_ms=pause_ms,
    )


def animated_paste(text=None):
    global typing_now

    try:
        if text is None:
            try:
                text = pyperclip.paste()
            except pyperclip.PyperclipException as error:
                safe_root_after(
                    lambda error=error: messagebox.showerror(
                        "Clipboard tidak tersedia",
                        f"TypePaste tidak dapat membaca clipboard:\n{error}",
                        parent=root,
                    )
                )
                return

        if not text:
            print("Clipboard kosong.")
            return

        if not wait_for_modifiers_release():
            return

        set_status("Typing")
        events = generate_typing_events(text, get_active_config())
        for action, value, delay in events:
            if stop_typing.is_set() or quit_app.is_set():
                break

            if action == "write":
                keyboard.write(value)
                play_character_sound(value)
            elif action == "backspace":
                for _ in range(value):
                    if stop_typing.is_set() or quit_app.is_set():
                        break
                    keyboard.send("backspace")
                    play_backspace_sound()

            if stop_typing.wait(delay) or quit_app.is_set():
                break
    finally:
        with typing_lock:
            typing_now = False
        if not quit_app.is_set():
            set_status("Active" if app_enabled else "Off")


def start_typing():
    global typing_now

    with typing_lock:
        if not app_enabled or typing_now:
            return
        typing_now = True
        stop_typing.clear()

    threading.Thread(
        target=animated_paste,
        daemon=True,
    ).start()


def preview_typing():
    if not app_enabled or typing_now:
        return
    target_window = get_foreground_window()
    safe_root_after(lambda: show_clipboard_preview(target_window))


def show_clipboard_preview(target_window):
    global preview_window

    if not app_enabled or typing_now:
        return
    if preview_window is not None and preview_window.winfo_exists():
        preview_window.lift()
        return

    try:
        text = pyperclip.paste()
    except pyperclip.PyperclipException as error:
        messagebox.showerror(
            "Clipboard tidak tersedia",
            f"TypePaste tidak dapat membaca clipboard:\n{error}",
            parent=root,
        )
        return

    if not text:
        messagebox.showinfo(
            "Clipboard kosong",
            "Salin teks terlebih dahulu, lalu coba lagi.",
            parent=root,
        )
        return

    preview_window = tk.Toplevel(root)
    preview_window.title("Pratinjau clipboard")
    preview_window.configure(bg=COLORS["card"])
    preview_window.transient(root)
    preview_window.grab_set()
    preview_window.geometry("620x430")

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    line_count = normalized.count("\n") + 1
    tk.Label(
        preview_window,
        text=f"Pratinjau clipboard  •  {len(text)} karakter  •  {line_count} baris",
        bg=COLORS["card"],
        fg=COLORS["text"],
        font=("Segoe UI", 10, "bold"),
        padx=14,
        pady=12,
    ).pack(fill="x")

    if typing_mode == HUMAN_MODE:
        tk.Label(
            preview_window,
            text=(
                "Peringatan Human Mode: karakter sementara dapat salah "
                "sebelum dikoreksi. Hindari terminal, SQL, dan prompt "
                "yang langsung menjalankan perintah."
            ),
            bg=COLORS["typing_bg"],
            fg=COLORS["typing_fg"],
            wraplength=570,
            justify="left",
            padx=12,
            pady=8,
            font=("Segoe UI", 9),
        ).pack(fill="x", padx=14, pady=(0, 10))

    preview_frame = tk.Frame(preview_window, bg=COLORS["card"])
    preview_frame.pack(fill="both", expand=True, padx=14, pady=(0, 12))
    preview_text = tk.Text(
        preview_frame,
        wrap=tk.NONE,
        bg=COLORS["background"],
        fg=COLORS["text"],
        insertbackground=COLORS["text"],
        selectbackground=COLORS["accent_surface"],
        relief=tk.FLAT,
        padx=10,
        pady=10,
        font=("Consolas", 10),
    )
    vertical_scroll = tk.Scrollbar(
        preview_frame,
        orient=tk.VERTICAL,
        command=preview_text.yview,
    )
    horizontal_scroll = tk.Scrollbar(
        preview_frame,
        orient=tk.HORIZONTAL,
        command=preview_text.xview,
    )
    preview_text.configure(
        yscrollcommand=vertical_scroll.set,
        xscrollcommand=horizontal_scroll.set,
    )
    preview_text.grid(row=0, column=0, sticky="nsew")
    vertical_scroll.grid(row=0, column=1, sticky="ns")
    horizontal_scroll.grid(row=1, column=0, sticky="ew")
    preview_frame.grid_rowconfigure(0, weight=1)
    preview_frame.grid_columnconfigure(0, weight=1)
    preview_text.insert("1.0", text)
    preview_text.configure(state=tk.DISABLED)

    buttons = tk.Frame(preview_window, bg=COLORS["card"])
    buttons.pack(fill="x", padx=14, pady=(0, 14))
    tk.Button(
        buttons,
        text="Batal",
        command=close_preview,
        bg=COLORS["surface"],
        fg=COLORS["text"],
        activebackground=COLORS["accent_surface"],
        activeforeground=COLORS["text"],
        bd=0,
        padx=16,
        pady=8,
        cursor="hand2",
    ).pack(side="right")
    tk.Button(
        buttons,
        text="Mulai mengetik",
        command=lambda: begin_previewed_typing(text, target_window),
        bg=COLORS["accent_surface"],
        fg=COLORS["accent"],
        activebackground=COLORS["accent_surface"],
        activeforeground=COLORS["text"],
        bd=0,
        padx=16,
        pady=8,
        cursor="hand2",
    ).pack(side="right", padx=(0, 8))
    preview_window.protocol("WM_DELETE_WINDOW", close_preview)


def close_preview():
    global preview_window

    if preview_window is not None:
        try:
            if preview_window.winfo_exists():
                preview_window.grab_release()
                preview_window.destroy()
        except tk.TclError:
            pass
        preview_window = None


def begin_previewed_typing(text, target_window):
    global typing_now

    close_preview()

    if not restore_foreground_window(target_window):
        messagebox.showerror(
            "Jendela tujuan tidak aktif",
            "TypePaste tidak dapat mengembalikan fokus ke aplikasi tujuan "
            "(pastikan jendela target tidak berjalan sebagai Administrator). "
            "Teks clipboard tidak berubah. Fokuskan aplikasi tujuan lalu "
            "gunakan Exact Paste (Ctrl + Alt + E).",
            parent=root,
        )
        return

    with typing_lock:
        if not app_enabled or typing_now:
            return
        typing_now = True
        stop_typing.clear()

    threading.Thread(
        target=animated_paste,
        args=(text,),
        daemon=True,
    ).start()


def stop_current():
    stop_typing.set()


def quit_program():
    if quit_app.is_set():
        return
    stop_typing.set()
    quit_app.set()

    def finish_quit():
        save_settings()
        try:
            if root is not None and root.winfo_exists():
                root.destroy()
        except tk.TclError:
            pass

    if root is not None:
        try:
            root.after(0, finish_quit)
        except (tk.TclError, RuntimeError):
            save_settings()


def update_speed(value):
    global speed_ms

    speed_ms = int(float(value))
    if typing_mode == CUSTOM_MODE:
        speed_value_label.configure(text=f"{speed_ms} ms")
    schedule_save_settings()


def update_typo_rate(value):
    global typo_rate_pct

    typo_rate_pct = int(float(value))
    if typing_mode == CUSTOM_MODE:
        typo_value_label.configure(text=f"{typo_rate_pct}%")
    schedule_save_settings()


def update_pause(value):
    global pause_ms

    pause_ms = int(float(value))
    if typing_mode == CUSTOM_MODE:
        pause_value_label.configure(text=f"{pause_ms} ms")
    schedule_save_settings()


def update_mode(mode, save=True):
    global typing_mode

    typing_mode = mode
    slider_state = tk.NORMAL if mode == CUSTOM_MODE else tk.DISABLED
    speed_slider.configure(state=slider_state)
    typo_slider.configure(state=slider_state)
    pause_slider.configure(state=slider_state)

    config = get_active_config()
    speed_value_label.configure(text=f"{config.speed_ms} ms")
    typo_value_label.configure(text=f"{config.typo_rate_pct}%")
    pause_value_label.configure(text=f"{config.pause_ms} ms")
    if save:
        schedule_save_settings()


def add_shortcut_row(parent, label, shortcut):
    row = tk.Frame(parent, bg=COLORS["card"])
    row.pack(fill="x", pady=8)
    tk.Label(
        row,
        text=label,
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10),
    ).pack(side="left")
    tk.Label(
        row,
        text=shortcut,
        bg=COLORS["card"],
        fg=COLORS["text"],
        font=("Segoe UI", 10, "bold"),
    ).pack(side="right")


def add_setting_row(parent, label, value):
    row = tk.Frame(parent, bg=COLORS["card"])
    row.pack(fill="x", pady=8)
    tk.Label(
        row,
        text=label,
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10),
    ).pack(side="left")
    tk.Label(
        row,
        text=value,
        bg=COLORS["surface"],
        fg=COLORS["text"],
        padx=10,
        pady=4,
        font=("Segoe UI", 9),
    ).pack(side="right")


def resize_ui(event):
    if main_canvas_window is None:
        return

    content_width = max(1, event.width - 24)
    main_canvas.itemconfigure(main_canvas_window, width=content_width)

    slider_width = max(180, event.width - 96)
    for slider in (
        speed_slider,
        typo_slider,
        pause_slider,
        sound_volume_slider,
    ):
        if slider is not None:
            slider.configure(length=slider_width)

    if footer_label is not None:
        footer_label.configure(wraplength=max(220, event.width - 90))


def update_scroll_region(_event):
    main_canvas.configure(scrollregion=main_canvas.bbox("all"))


def build_ui():
    global root, status_badge, toggle_button, speed_value_label, speed_slider
    global typo_value_label, typo_slider, pause_value_label, pause_slider, mode_var
    global main_canvas, main_canvas_window, footer_label, sound_button
    global sound_volume_label, sound_volume_slider

    root = tk.Tk()
    root.title("TypePaste byAGHY")
    root.configure(bg=COLORS["background"])
    root.resizable(True, True)

    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    window_width = max(280, min(560, screen_width - 80))
    window_height = max(320, min(820, screen_height - 100))
    minimum_width = min(420, window_width)
    minimum_height = min(480, window_height)
    window_x = max(0, (screen_width - window_width) // 2)
    window_y = max(0, (screen_height - window_height) // 2)
    root.geometry(
        f"{window_width}x{window_height}+{window_x}+{window_y}"
    )
    root.minsize(minimum_width, minimum_height)

    container = tk.Frame(root, bg=COLORS["background"])
    container.pack(fill="both", expand=True)
    main_canvas = tk.Canvas(
        container,
        bg=COLORS["background"],
        highlightthickness=0,
    )
    scrollbar = tk.Scrollbar(
        container,
        orient="vertical",
        command=main_canvas.yview,
        bg=COLORS["surface"],
        troughcolor=COLORS["background"],
        activebackground=COLORS["accent"],
    )
    main_canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    main_canvas.pack(side="left", fill="both", expand=True)

    card = tk.Frame(
        main_canvas,
        bg=COLORS["card"],
        padx=24,
        pady=22,
        highlightbackground=COLORS["border"],
        highlightthickness=1,
    )
    main_canvas_window = main_canvas.create_window(
        (12, 12),
        window=card,
        anchor="nw",
        width=window_width - 40,
    )
    main_canvas.bind("<Configure>", resize_ui)
    card.bind("<Configure>", update_scroll_region)

    def _on_mousewheel(event):
        if preview_window is None and main_canvas is not None and event.delta:
            main_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    root.bind("<MouseWheel>", _on_mousewheel)

    header = tk.Frame(card, bg=COLORS["card"])
    header.pack(fill="x", pady=(0, 20))
    tk.Label(
        header,
        text="TypePaste",
        bg=COLORS["card"],
        fg=COLORS["text"],
        font=("Segoe UI", 16, "bold"),
    ).pack(side="left")
    tk.Label(
        header,
        text="byAGHY",
        bg=COLORS["accent_surface"],
        fg=COLORS["accent"],
        padx=10,
        pady=4,
        font=("Segoe UI", 9, "bold"),
    ).pack(side="right")

    status_row = tk.Frame(card, bg=COLORS["card"])
    status_row.pack(fill="x", pady=(0, 18))
    tk.Label(
        status_row,
        text="Status aplikasi",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10),
    ).pack(side="left")
    status_badge = tk.Label(
        status_row,
        text="Active",
        bg=COLORS["success_bg"],
        fg=COLORS["success_fg"],
        padx=10,
        pady=4,
        font=("Segoe UI", 9, "bold"),
    )
    status_badge.pack(side="right")
    toggle_button = tk.Button(
        status_row,
        text="ON",
        command=toggle_app,
        bg=COLORS["success_bg"],
        fg=COLORS["success_fg"],
        activebackground=COLORS["success_bg"],
        activeforeground=COLORS["success_fg"],
        bd=0,
        padx=12,
        pady=3,
        cursor="hand2",
        font=("Segoe UI", 9, "bold"),
    )
    toggle_button.pack(side="right", padx=(0, 8))

    tk.Frame(card, bg=COLORS["border"], height=1).pack(fill="x", pady=(0, 18))
    mode_section = tk.Frame(card, bg=COLORS["card"])
    mode_section.pack(fill="x", pady=(0, 14))
    tk.Label(
        mode_section,
        text="Typing mode",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10, "bold"),
    ).pack(side="left")
    mode_var = tk.StringVar(root, value=typing_mode)
    mode_selector = tk.OptionMenu(
        mode_section,
        mode_var,
        NORMAL_MODE,
        HUMAN_MODE,
        CUSTOM_MODE,
        command=update_mode,
    )
    mode_selector.configure(
        bg=COLORS["surface"],
        fg=COLORS["text"],
        activebackground=COLORS["accent_surface"],
        activeforeground=COLORS["text"],
        highlightthickness=0,
        bd=0,
        padx=10,
    )
    mode_selector["menu"].configure(
        bg=COLORS["surface"],
        fg=COLORS["text"],
        activebackground=COLORS["accent_surface"],
        activeforeground=COLORS["text"],
    )
    mode_selector.pack(side="right")

    speed_section = tk.Frame(card, bg=COLORS["card"])
    speed_section.pack(fill="x", pady=(0, 18))
    speed_heading = tk.Frame(speed_section, bg=COLORS["card"])
    speed_heading.pack(fill="x")
    tk.Label(
        speed_heading,
        text="Typing speed",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10, "bold"),
    ).pack(side="left")
    speed_value_label = tk.Label(
        speed_heading,
        text=f"{speed_ms} ms",
        bg=COLORS["card"],
        fg=COLORS["accent"],
        font=("Segoe UI", 14, "bold"),
    )
    speed_value_label.pack(side="right")
    speed_slider = tk.Scale(
        speed_section,
        from_=MIN_SPEED_MS,
        to=MAX_SPEED_MS,
        resolution=10,
        orient="horizontal",
        showvalue=False,
        command=update_speed,
        bg=COLORS["card"],
        fg=COLORS["text"],
        troughcolor=COLORS["surface"],
        activebackground=COLORS["accent"],
        highlightthickness=0,
        highlightbackground=COLORS["card"],
        bd=0,
        length=320,
        state=tk.DISABLED,
    )
    speed_slider.set(speed_ms)
    speed_slider.pack(fill="x", pady=(4, 0))
    tk.Label(
        speed_section,
        text="Normal: 50 ms  •  Human: ~60 ms  •  Custom: 10–500 ms",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 9),
    ).pack(anchor="w")

    typo_section = tk.Frame(card, bg=COLORS["card"])
    typo_section.pack(fill="x", pady=(0, 14))
    typo_heading = tk.Frame(typo_section, bg=COLORS["card"])
    typo_heading.pack(fill="x")
    tk.Label(
        typo_heading,
        text="Typo frequency",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10, "bold"),
    ).pack(side="left")
    typo_value_label = tk.Label(
        typo_heading,
        text="0%",
        bg=COLORS["card"],
        fg=COLORS["accent"],
        font=("Segoe UI", 12, "bold"),
    )
    typo_value_label.pack(side="right")
    typo_slider = tk.Scale(
        typo_section,
        from_=MIN_TYPO_RATE,
        to=MAX_TYPO_RATE,
        resolution=1,
        orient="horizontal",
        showvalue=False,
        command=update_typo_rate,
        bg=COLORS["card"],
        fg=COLORS["text"],
        troughcolor=COLORS["surface"],
        activebackground=COLORS["accent"],
        highlightthickness=0,
        highlightbackground=COLORS["card"],
        bd=0,
        length=320,
        state=tk.DISABLED,
    )
    typo_slider.set(typo_rate_pct)
    typo_slider.pack(fill="x", pady=(4, 0))

    pause_section = tk.Frame(card, bg=COLORS["card"])
    pause_section.pack(fill="x", pady=(0, 18))
    pause_heading = tk.Frame(pause_section, bg=COLORS["card"])
    pause_heading.pack(fill="x")
    tk.Label(
        pause_heading,
        text="Natural pause",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10, "bold"),
    ).pack(side="left")
    pause_value_label = tk.Label(
        pause_heading,
        text="0 ms",
        bg=COLORS["card"],
        fg=COLORS["accent"],
        font=("Segoe UI", 12, "bold"),
    )
    pause_value_label.pack(side="right")
    pause_slider = tk.Scale(
        pause_section,
        from_=MIN_PAUSE_MS,
        to=MAX_PAUSE_MS,
        resolution=10,
        orient="horizontal",
        showvalue=False,
        command=update_pause,
        bg=COLORS["card"],
        fg=COLORS["text"],
        troughcolor=COLORS["surface"],
        activebackground=COLORS["accent"],
        highlightthickness=0,
        highlightbackground=COLORS["card"],
        bd=0,
        length=320,
        state=tk.DISABLED,
    )
    pause_slider.set(pause_ms)
    pause_slider.pack(fill="x", pady=(4, 0))

    tk.Frame(card, bg=COLORS["border"], height=1).pack(fill="x", pady=(0, 10))
    add_shortcut_row(card, "Exact Paste (Ctrl + V tujuan)", "Ctrl + Alt + E")
    add_shortcut_row(card, "Animated typing (langsung)", "Ctrl + Alt + V")
    add_shortcut_row(card, "Pratinjau opsional", "Ctrl + Alt + P")
    add_shortcut_row(card, "Shortcut normal paste", "Ctrl + V")
    add_setting_row(card, "Startup Windows", "Disabled")
    add_setting_row(card, "Clipboard history", "Off")
    sound_row = tk.Frame(card, bg=COLORS["card"])
    sound_row.pack(fill="x", pady=8)
    tk.Label(
        sound_row,
        text="Typing sound",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10),
    ).pack(side="left")
    sound_button = tk.Button(
        sound_row,
        text="OFF",
        command=toggle_typing_sound,
        bg=COLORS["surface"],
        fg=COLORS["muted"],
        activebackground=COLORS["accent_surface"],
        activeforeground=COLORS["text"],
        bd=0,
        padx=12,
        pady=4,
        cursor="hand2",
        font=("Segoe UI", 9, "bold"),
    )
    sound_button.pack(side="right")
    update_sound_button()
    volume_heading = tk.Frame(card, bg=COLORS["card"])
    volume_heading.pack(fill="x", pady=(8, 0))
    tk.Label(
        volume_heading,
        text="Sound volume",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        font=("Segoe UI", 10),
    ).pack(side="left")
    sound_volume_label = tk.Label(
        volume_heading,
        text=f"{sound_volume_pct}%",
        bg=COLORS["card"],
        fg=COLORS["accent"],
        font=("Segoe UI", 10, "bold"),
    )
    sound_volume_label.pack(side="right")
    sound_volume_slider = tk.Scale(
        card,
        from_=0,
        to=100,
        resolution=1,
        orient="horizontal",
        showvalue=False,
        command=update_sound_volume,
        bg=COLORS["card"],
        fg=COLORS["text"],
        troughcolor=COLORS["surface"],
        activebackground=COLORS["accent"],
        highlightthickness=0,
        highlightbackground=COLORS["card"],
        bd=0,
        length=320,
    )
    sound_volume_slider.set(sound_volume_pct)
    sound_volume_slider.pack(fill="x", pady=(0, 4))
    footer_label = tk.Label(
        card,
        text=(
            "Ctrl + Alt + V langsung mengetik isi clipboard. "
            "Ctrl + Alt + E langsung mengirim Ctrl + V ke aplikasi aktif. "
            "Pratinjau opsional tersedia dengan Ctrl + Alt + P. "
            "Efek suara opsional hanya aktif saat animated typing. "
            "Human Mode dapat menampilkan typo sementara; hindari terminal "
            "dan prompt yang langsung menjalankan perintah."
        ),
        bg=COLORS["card"],
        fg=COLORS["muted"],
        wraplength=340,
        justify="left",
        font=("Segoe UI", 9),
    )
    footer_label.pack(anchor="w", pady=(12, 0))

    update_mode(typing_mode, save=False)
    root.protocol("WM_DELETE_WINDOW", quit_program)
    return root


load_settings()
app = build_ui()
root.after(100, initialize_saved_sound)
register_paste_hotkey()
register_exact_paste_hotkey()
register_preview_hotkey()
keyboard.add_hotkey("ctrl+alt+s", stop_current)
keyboard.add_hotkey("ctrl+alt+q", quit_program)

try:
    app.mainloop()
finally:
    sound_error = sound_player.stop()
    if sound_error:
        print(sound_error)
    keyboard.unhook_all()
    print("TypePaste berhasil dimatikan.")
