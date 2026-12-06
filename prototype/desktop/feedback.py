"""Opt-in feedback with a preview of exactly what can be sent to GitHub."""
import math
import os
from pathlib import Path
import platform
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, ttk
from urllib.parse import urlencode

from . import capabilities, effects, steam_setup, theme as t

REPOSITORY = "AceMedia/ace-os"
ISSUES = f"https://github.com/{REPOSITORY}/issues"
ISSUE_URL = re.compile(re.escape(ISSUES) + r"/[0-9]+")
MAX_BODY = 4000
LOG_BYTES = 1600
GAME_RUNTIMES = ("Steam / Proton", "Steam / Native Linux", "Native Linux", "Other")
PRIVATE_PATH = re.compile(
    r"(?i)[a-z]:[\\/]users[\\/][^\\/\r\n\x22\x27]+(?=[\\/\r\n\x22\x27]|$)"
    r"|/(?:home|Users)/[^/\s\x22\x27]+(?=/|[\s\x22\x27]|$)"
)
SECRET_VALUE = re.compile(
    r"(?i)((?:[a-z0-9_-]*(?:token|password|secret|api[_-]?key)[a-z0-9_-]*)[\"']?\s*[:=]\s*)"
    r"(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;]+)"
)
AUTH_HEADER = re.compile(r"(?i)(\bauthorization\s*:\s*(?:bearer|basic)\s+)\S+")
COOKIE_HEADER = re.compile(r"(?i)(\b(?:set-)?cookie[ \t]*:[ \t]*)[^\r\n]+")
URL_CREDENTIALS = re.compile(r"(?i)(\b(?:https?|ftp)://)[^/\s@]+@")
GITHUB_TOKEN = re.compile(r"\b(?:gh[pousr]_[a-zA-Z0-9]+|github_pat_[a-zA-Z0-9_]+)\b")


def redact_game_log(text):
    home = str(Path.home())
    if home != "/":
        text = re.sub(re.escape(home) + r"(?=/|[\s\"']|$)", "<home>", text)
    text = PRIVATE_PATH.sub("<home>", text)
    text = COOKIE_HEADER.sub(r"\1<redacted>", text)
    text = URL_CREDENTIALS.sub(r"\1<redacted>@", text)
    text = SECRET_VALUE.sub(r"\1<redacted>", text)
    text = AUTH_HEADER.sub(r"\1<redacted>", text)
    return GITHUB_TOKEN.sub("<redacted>", text)


def diagnostics(root, preferences):
    profile_file = Path("/etc/ace-os/install-profile")
    try:
        profile = profile_file.read_text().strip()
    except OSError:
        profile = "live"
    if profile not in {"live", "full", "light", "console"}:
        profile = "unknown"
    return "\n".join((
        f"Profile: {profile}",
        f"Architecture: {platform.machine()}",
        f"Kernel: {platform.release()}",
        f"Display: {root.winfo_screenwidth()} × {root.winfo_screenheight()}",
        f"Theme: {preferences.values['theme']}",
        f"Taskbar edge: {preferences.values['taskbar_edge']}",
    ))


def issue_body(attempt, expected, actual, details="", game_log="", game_context=""):
    body = (f"### What I was trying to do\n{attempt}\n\n"
            f"### What I expected\n{expected or 'Not specified.'}\n\n"
            f"### What happened\n{actual or 'Not specified.'}\n")
    if details:
        body += f"\n### Ace session diagnostics\n```text\n{details}\n```\n"
    if game_context:
        body += "\n### Game context\n" + "\n".join("    " + line for line in game_context.splitlines()) + "\n"
    if game_log:
        body += "\n### Game crash log excerpt\n" + "\n".join("    " + line for line in game_log.splitlines()) + "\n"
    return body


def log_tail(path, limit=LOG_BYTES):
    with path.open("rb") as stream:
        size = stream.seek(0, os.SEEK_END)
        offset = max(0, size - limit)
        if offset:
            stream.seek(offset - 1)
            starts_midline = stream.read(1) != b"\n"
        else:
            starts_midline = False
            stream.seek(0)
        text = stream.read(limit).decode("utf-8", errors="replace")
    if starts_midline:
        text = text.partition("\n")[2]
    return "".join(char for char in text if char.isprintable() or char in "\n\t")


def steam_log_excerpt(home, steam):
    """Collect small excerpts from known Steam logs for local review."""
    proton = []
    for path in home.glob("steam-*.log"):
        if not re.fullmatch(r"steam-[0-9]+\.log", path.name):
            continue
        try:
            if path.is_file():
                proton.append((path.stat().st_mtime, path))
        except OSError:
            continue
    paths = [max(proton)[1]] if proton else []
    paths.extend(steam / "logs" / name for name in ("console-linux.txt", "cef_log.txt", "gameprocess_log.txt"))
    sections = []
    for path in paths:
        try:
            if path.is_file():
                excerpt = redact_game_log(log_tail(path, 340))
                if excerpt.strip():
                    sections.append(f"[{path.name}]\n{excerpt.rstrip()}")
        except OSError:
            continue
    return "\n\n".join(sections)


def issue_command(executable, title, path, screenshot=None):
    command = [executable, "issue", "create", "--repo", REPOSITORY,
               "--title", title, "--body-file", str(path)]
    if screenshot:
        command.extend(("--attach", f"{screenshot}#Ace AIO OS desktop screenshot"))
    return command


def open_feedback(root, preferences):
    existing = getattr(root, "ace_feedback", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_force()
        return
    screenshot = effects.screenshot(root)
    detail = diagnostics(root, preferences)
    window = t.app_window(root)
    root.ace_feedback = window
    window.title("Ace feedback")
    frame = tk.Frame(window, padx=12, pady=8)
    frame.pack(fill="both", expand=True)
    width = min(640, max(380, root.winfo_screenwidth() - 30))
    tk.Label(frame, text="Send an issue to the Ace OS repository. A GitHub account with access is needed.",
             wraplength=width - 30, justify="left").pack(anchor="w", pady=(4, 8))

    def field(label, multiline=False):
        tk.Label(frame, text=label).pack(anchor="w")
        widget = tk.Text(frame, height=2, wrap="word", width=40) if multiline else tk.Entry(frame, width=40)
        widget.pack(fill="x", pady=(1, 4))
        return widget

    title = field("Short summary")
    attempt = field("What were you trying to do?", True)
    expected = field("What did you expect?", True)
    actual = field("What happened?", True)
    include_detail = tk.BooleanVar(value=False)
    include_screenshot = tk.BooleanVar(value=False)
    status = tk.StringVar()
    game_log = ""
    game_context = ""

    def preview(name, image=None):
        view = t.app_window(window)
        view.title(name)
        if image is None:
            tk.Label(view, text=detail, justify="left", padx=12, pady=12).pack()
        else:
            scale = max(1, math.ceil(image.width() / (root.winfo_screenwidth() * .72)),
                        math.ceil(image.height() / (root.winfo_screenheight() * .72)))
            photo = image.subsample(scale)
            label = tk.Label(view, image=photo, borderwidth=0)
            label.photo = photo
            label.pack()
        view.bind("<Escape>", lambda _: view.destroy())

    evidence = tk.Frame(frame)
    evidence.pack(fill="x", pady=4)
    tk.Checkbutton(evidence, variable=include_detail, text="Include diagnostics").grid(row=0, column=0, sticky="w")
    t.secondary_button(evidence, text="Preview", command=lambda: preview("Diagnostics to include")).grid(row=0, column=1)
    toggle = tk.Checkbutton(evidence, variable=include_screenshot, text="Include screenshot")
    toggle.grid(row=1, column=0, sticky="w")
    show = t.secondary_button(evidence, text="Preview", command=lambda: preview("Screenshot to include", screenshot))
    show.grid(row=1, column=1)
    if screenshot is None:
        toggle.configure(state="disabled")
        show.configure(state="disabled")
        tk.Label(evidence, text="Screen capture unavailable").grid(row=1, column=2, sticky="w", padx=8)
    else:
        tk.Label(evidence, text="Check the image for private information").grid(row=1, column=2, sticky="w", padx=8)

    def add_game_log(steam_logs=False):
        if steam_logs:
            tail = steam_log_excerpt(Path.home(), steam_setup.client_root())
            if not tail:
                status.set("No Steam or Proton log excerpts were found.")
                return
        else:
            selected = filedialog.askopenfilename(parent=window, title="Choose a game or Proton log",
                                                  filetypes=[("Logs", "*.log *.txt"), ("All files", "*")])
            if not selected:
                return
            path = Path(selected)
            try:
                if not path.is_file():
                    raise OSError()
                tail = redact_game_log(log_tail(path))
            except OSError:
                status.set("Could not read that game log.")
                return
        editor = t.app_window(window)
        editor.title("Review game crash excerpt")
        fields = tk.Frame(editor, padx=8, pady=6)
        fields.pack(fill="x")
        tk.Label(fields, text="Game").grid(row=0, column=0, sticky="w")
        name = tk.Entry(fields, width=36)
        name.grid(row=0, column=1, sticky="ew")
        tk.Label(fields, text="Runtime").grid(row=1, column=0, sticky="w")
        runtime = ttk.Combobox(fields, values=GAME_RUNTIMES, state="readonly")
        runtime.grid(row=1, column=1, sticky="ew")
        drivers = ", ".join(capabilities.render_devices()) or "Unavailable"
        tk.Label(fields, text=f"Detected graphics drivers: {drivers}", wraplength=440,
                 justify="left").grid(row=2, column=0, columnspan=2, sticky="w")
        tk.Label(editor, text="Review the end of the log. Remove any private details before attaching it.",
                 padx=8, pady=6, wraplength=440, justify="left").pack(anchor="w")
        excerpt = tk.Text(editor, width=56, height=10, wrap="word")
        excerpt.pack(fill="both", expand=True)
        excerpt.insert("1.0", tail)

        def use_excerpt():
            nonlocal game_log, game_context
            game_log = redact_game_log(excerpt.get("1.0", "end-1c").strip())[-LOG_BYTES:]
            game = redact_game_log(name.get().strip())[:120]
            game_context = (f"Game: {game or 'Unspecified'}\n"
                            f"Runtime: {runtime.get() or 'Unspecified'}\n"
                            f"Detected drivers: {drivers}") if game_log else ""
            status.set("Game crash excerpt attached." if game_log else "Game crash excerpt removed.")
            editor.destroy()

        t.secondary_button(editor, text="Use this excerpt", command=use_excerpt).pack(anchor="e", padx=8, pady=6)
        editor.bind("<Escape>", lambda _: editor.destroy())

    def clear_game_log():
        nonlocal game_log, game_context
        game_log = game_context = ""
        status.set("Game crash excerpt removed.")

    t.secondary_button(evidence, text="Add game crash log…", command=add_game_log).grid(row=2, column=0, sticky="w")
    t.secondary_button(evidence, text="Clear log", command=clear_game_log).grid(row=2, column=1)
    t.secondary_button(evidence, text="Find Steam logs", command=lambda: add_game_log(True)).grid(
        row=3, column=0, sticky="w", pady=(5, 0))

    def draft():
        heading = title.get().strip()
        text = [widget.get("1.0", "end-1c").strip() for widget in (attempt, expected, actual)]
        if not heading or len(heading) > 120 or not text[0] or not any(text[1:]):
            status.set("Add a summary, what you tried, and what you expected or saw.")
            return None
        body = issue_body(*text, detail if include_detail.get() else "", game_log, game_context)
        if len(body) > MAX_BODY:
            status.set("Keep the report under 4,000 characters.")
            return None
        return heading, body

    def review_report():
        report = draft()
        if report is None:
            return
        heading, body = report
        review = t.app_window(window)
        review.title("Review feedback")
        review.geometry(f"{width}x{min(520, root.winfo_screenheight() - 70)}")
        tk.Label(review, text=heading, wraplength=width - 30, justify="left",
                 font=(t.BODY, 17)).pack(anchor="w", padx=12, pady=(8, 4))
        attachment = include_screenshot.get() and screenshot is not None
        if attachment:
            t.secondary_button(review, text="Review attached screenshot",
                               command=lambda: preview("Screenshot to include", screenshot)).pack(anchor="w", padx=12)
        content = tk.Frame(review)
        content.pack(fill="both", expand=True, padx=12, pady=8)
        text = tk.Text(content, wrap="word", padx=8, pady=8, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(content, orient="vertical", command=text.yview)
        scrollbar.pack(side="right", fill="y")
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", body)
        text.configure(state="disabled")
        review.bind("<Escape>", lambda _: review.destroy())

    def browser():
        report = draft()
        if report is None:
            return
        heading, body = report
        opener = shutil.which("xdg-open")
        if opener is None:
            status.set(f"Open {ISSUES}/new in a browser and paste the report.")
        else:
            status.set("Complete the report in GitHub. Your draft is also copied to the clipboard.")
        if screenshot is not None and include_screenshot.get():
            path = filedialog.asksaveasfilename(parent=window, title="Save screenshot to attach in GitHub",
                                                initialfile="ace-feedback.png", defaultextension=".png",
                                                filetypes=[("PNG image", "*.png")])
            if not path:
                status.set("Screenshot export cancelled. The report is still here.")
                return
            try:
                screenshot.write(path, format="png")
            except tk.TclError:
                status.set("Could not save the screenshot. Choose a writable folder.")
                return
            status.set("Attach your saved PNG in GitHub. The report is also copied to the clipboard.")
        window.clipboard_clear()
        window.clipboard_append(f"{heading}\n\n{body}")
        if opener:
            link = f"{ISSUES}/new?{urlencode({'title': heading, 'body': body})}"
            try:
                subprocess.Popen([opener, link if len(link) < 7800 else f"{ISSUES}/new"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                status.set(f"Open {ISSUES}/new in a browser and paste the copied report.")

    cli = shutil.which("gh")
    submitting = False
    posted = False

    def submit():
        nonlocal submitting
        report = draft()
        if report is None or submitting or posted:
            return
        heading, body = report
        responses = queue.SimpleQueue()
        attachment = include_screenshot.get() and screenshot is not None
        staging = tempfile.TemporaryDirectory(prefix="ace-feedback-")
        path = Path(staging.name) / "report.md"
        image = path.with_name("screenshot.png") if attachment else None
        try:
            path.write_text(body)
            if image is not None:
                screenshot.write(str(image), format="png")
        except (OSError, tk.TclError):
            staging.cleanup()
            status.set("Could not prepare the issue. The draft is still open.")
            return
        submitting = True
        send.configure(state="disabled")
        open_draft.configure(state="disabled")
        status.set("Submitting using your GitHub CLI account…")

        def worker():
            message, created = "GitHub CLI could not submit the report. Check your sign-in or open a draft.", False
            try:
                environment = {**os.environ, "GH_PROMPT_DISABLED": "1"}
                if image is not None:
                    help_result = subprocess.run([cli, "issue", "create", "--help"], capture_output=True,
                                                 text=True, timeout=5, env=environment)
                    if "--attach" not in help_result.stdout:
                        responses.put(("This GitHub CLI does not support screenshots. Open a draft to attach the PNG.", False))
                        return
                result = subprocess.run(issue_command(cli, heading, path, image), capture_output=True,
                                        text=True, timeout=60, env=environment)
                match = ISSUE_URL.search(result.stdout)
                if match:
                    created = True
                    message = ("Issue filed. " if result.returncode == 0 else
                               "Issue filed. Check the attachment in GitHub. ") + match[0]
            except subprocess.TimeoutExpired:
                message = "The request timed out. Check recent GitHub issues before retrying."
            except OSError:
                pass
            finally:
                staging.cleanup()
            responses.put((message, created))

        def poll():
            nonlocal submitting, posted
            try:
                message, posted = responses.get_nowait()
            except queue.Empty:
                window.after(120, poll)
                return
            submitting = False
            if not posted:
                send.configure(state="normal")
                open_draft.configure(state="normal")
            status.set(message)

        threading.Thread(target=worker, daemon=True).start()
        window.after(120, poll)

    actions = tk.Frame(frame)
    actions.pack(fill="x", pady=(4, 0))
    t.secondary_button(evidence, text="Review report", command=review_report, padx=12).grid(
        row=4, column=0, sticky="w", pady=(5, 0))
    open_draft = t.secondary_button(actions, text="Open GitHub draft", command=browser, padx=12)
    open_draft.pack(side="right")
    if cli is not None:
        send = t.primary_button(actions, text="Submit via GitHub CLI", command=submit, padx=12)
        send.pack(side="right", padx=6)
    tk.Label(frame, textvariable=status, fg=t.CYAN, wraplength=width - 30, justify="left").pack(anchor="w", pady=(6, 0))
    title.focus_set()
    window.bind("<Escape>", lambda _: window.destroy() if not submitting else None)
    window.protocol("WM_DELETE_WINDOW", lambda: window.destroy() if not submitting else None)
