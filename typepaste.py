import threading
import tkinter as tk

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
speed_ms = DEFAULT_NORMAL_SPEED_MS
typo_rate_pct = DEFAULT_HUMAN_TYPO_RATE
pause_ms = DEFAULT_HUMAN_PAUSE_MS
typing_mode = NORMAL_MODE
stop_typing = threading.Event()
quit_app = threading.Event()
paste_hotkey_handle = None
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


def set_status(status):
    if status == "Active":
        background, foreground = COLORS["success_bg"], COLORS["success_fg"]
    elif status == "Off":
        background, foreground = COLORS["off_bg"], COLORS["off_fg"]
    else:
        background, foreground = COLORS["typing_bg"], COLORS["typing_fg"]
    root.after(
        0,
        lambda: status_badge.configure(
            text=status,
            bg=background,
            fg=foreground,
        ),
    )


def register_paste_hotkey():
    global paste_hotkey_handle

    if paste_hotkey_handle is None:
        paste_hotkey_handle = keyboard.add_hotkey(
            "ctrl+alt+v",
            start_typing,
            suppress=True,
            trigger_on_release=True,
        )


def unregister_paste_hotkey():
    global paste_hotkey_handle

    if paste_hotkey_handle is not None:
        try:
            keyboard.remove_hotkey(paste_hotkey_handle)
        except (KeyError, ValueError):
            pass
        paste_hotkey_handle = None


def toggle_app():
    global app_enabled

    app_enabled = not app_enabled
    if app_enabled:
        register_paste_hotkey()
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


def animated_paste():
    global typing_now

    if not app_enabled or typing_now:
        return

    text = pyperclip.paste()

    if not text:
        print("Clipboard kosong.")
        return

    typing_now = True
    stop_typing.clear()
    events = generate_typing_events(text, get_active_config())
    set_status("Typing")

    try:
        for action, value, delay in events:
            if stop_typing.is_set() or quit_app.is_set():
                break

            if action == "write":
                keyboard.write(value)
            elif action == "backspace":
                for _ in range(value):
                    if stop_typing.is_set() or quit_app.is_set():
                        break
                    keyboard.send("backspace")

            if stop_typing.wait(delay) or quit_app.is_set():
                break
    finally:
        typing_now = False
        if not quit_app.is_set():
            set_status("Active" if app_enabled else "Off")


def start_typing():
    if not app_enabled:
        return
    threading.Thread(
        target=animated_paste,
        daemon=True
    ).start()


def stop_current():
    stop_typing.set()


def quit_program():
    stop_typing.set()
    quit_app.set()
    root.after(0, root.destroy)


def update_speed(value):
    global speed_ms

    speed_ms = int(float(value))
    if typing_mode == CUSTOM_MODE:
        speed_value_label.configure(text=f"{speed_ms} ms")


def update_typo_rate(value):
    global typo_rate_pct

    typo_rate_pct = int(float(value))
    if typing_mode == CUSTOM_MODE:
        typo_value_label.configure(text=f"{typo_rate_pct}%")


def update_pause(value):
    global pause_ms

    pause_ms = int(float(value))
    if typing_mode == CUSTOM_MODE:
        pause_value_label.configure(text=f"{pause_ms} ms")


def update_mode(mode):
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


def build_ui():
    global root, status_badge, toggle_button, speed_value_label, speed_slider
    global typo_value_label, typo_slider, pause_value_label, pause_slider, mode_var

    root = tk.Tk()
    root.title("TypePaste byAGHY")
    root.configure(bg=COLORS["background"])
    root.resizable(False, False)

    card = tk.Frame(
        root,
        bg=COLORS["card"],
        padx=24,
        pady=22,
        highlightbackground=COLORS["border"],
        highlightthickness=1,
    )
    card.pack(padx=20, pady=20, fill="both", expand=True)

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
    mode_var = tk.StringVar(root, value=NORMAL_MODE)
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
    add_shortcut_row(card, "Shortcut animated paste", "Ctrl + Alt + V")
    add_shortcut_row(card, "Shortcut normal paste", "Ctrl + V")
    add_setting_row(card, "Startup Windows", "Disabled")
    add_setting_row(card, "Clipboard history", "Off")
    tk.Label(
        card,
        text="Normal: kecepatan tetap • Human: ritme & koreksi typo alami • Custom: atur kecepatan, typo, dan jeda.",
        bg=COLORS["card"],
        fg=COLORS["muted"],
        wraplength=340,
        justify="left",
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(12, 0))

    root.protocol("WM_DELETE_WINDOW", quit_program)
    return root


app = build_ui()
register_paste_hotkey()
keyboard.add_hotkey("ctrl+alt+s", stop_current)
keyboard.add_hotkey("ctrl+alt+q", quit_program)

try:
    app.mainloop()
finally:
    keyboard.unhook_all()
    print("TypePaste berhasil dimatikan.")
