"""Force Virtual Controller on the Mac: the log and the problem report.

Every start writes a log. When something fails, it is checked against the known causes and put into one text file that
can be sent: what failed, the likely cause, what to do, the checks, and the log. Addresses, the user's name and the
Remote Screen password are taken out before anything is written.
"""
import datetime
import faulthandler
import getpass
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback

LOG_DIR = os.environ.get("FVC_LOG_DIR") or os.path.join(os.path.expanduser("~"), "Library", "Logs",
                                                         "Force Virtual Controller")
REPORT = "Force Virtual Controller report.txt"
KEEP = 10                                                 # logs kept
SSH = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=6"]

_lock = threading.RLock()
_file = None
_path = None
_t0 = time.monotonic()
_secrets = {}                                             # text -> what is written in its place
_lines = []
_checks = []                                              # (name, True / False / None, detail)
_errors = []                                              # (when, where, text)
_version = "?"
_unclean = None                                           # the log of a run that never finished
_state = lambda: []                                       # the open panel's own state, set by watch_panel

_IP4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IP6 = re.compile(r"(?<![\w:.])(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}|(?:[0-9A-Fa-f]{1,4}:){1,6}"
                  r"(?::[0-9A-Fa-f]{1,4}){1,6}|(?:[0-9A-Fa-f]{1,4}:){1,7}:|::1)(?:%\w+)?(?![\w:])")
_MAC = re.compile(r"\b(?:[0-9A-Fa-f]{1,2}:){5}[0-9A-Fa-f]{1,2}\b")
_KEY = re.compile(r"SHA256:[A-Za-z0-9+/=]{20,}")

# (what the error says, the likely cause, what to do). The first match counts.
CAUSES = [
    (r"Akai Remote Screen: .*(refused|timed out|No route|unreachable|closed)",
     "The Force's Remote Screen didn't answer, so there is no fast picture and no sound.",
     "On the Force: Preferences > Remote Screen, switch it on (and Share Audio for the sound)."),
    (r"UNPROTECTED PRIVATE KEY|bad permissions",
     "macOS refuses this Mac's SSH key because other users can read it.",
     "Open Terminal and run: chmod 600 ~/.ssh/id_*   Then start the app again."),
    (r"Permission denied|Too many authentication failures",
     "The Force answered, but it doesn't accept this Mac's SSH key (or this Mac has none).",
     "The Force needs this Mac's public key for root. A key that works on a PC has to be copied to this Mac's .ssh "
     "folder too. A key with a passphrase must be loaded first (ssh-add)."),
    (r"Could not resolve|nodename nor servname|Name or service not known|address was not found",
     "The Force's address isn't known on this network. It may be mistyped.",
     "Look up the address in the Force's network settings and enter it again with Change address."),
    (r"no matching (host key|key exchange|cipher)|no mutual signature|Unable to negotiate",
     "This Mac's SSH and the Force's SSH don't share a method.",
     "Send this report: it has the details needed to fix it."),
    (r"No route to host|Network is unreachable|Host is down",
     "This Mac couldn't get to the Force. On macOS 15 and later this is what happens when the app has no permission "
     "for the local network.",
     "Open System Settings > Privacy & Security > Local Network and switch on Force Virtual Controller. Then check "
     "that the Force is on and on the same network."),
    (r"Connection refused.*\b22\b|port 22.*refused|SSH port: refused",
     "Something answers at this address, but SSH is off there, or it isn't the Force.",
     "Check the address in the Force's network settings and that SSH is switched on."),
    (r"Operation timed out|Connection timed out|SSH port: no answer|timed out during banner|TimeoutExpired|"
     r"timed out after",
     "No answer from the Force.",
     "Check that the Force is on, on the same network as this Mac, and that the address is right. A VPN can also "
     "block it."),
    (r"is missing next to the program|is missing beside",
     "The app isn't complete.",
     "Download the zip again and unpack it with Finder."),
    (r"Could not install the controller",
     "The one-time setup on the Force didn't finish.",
     "Restart the Force and start the app again. If it stops at the same point, send this report."),
    (r"did not load it after the restart",
     "The controller is on the Force, but MPC started without it.",
     "Switch the Force off and on, wait until MPC is up, and start the app again."),
    (r"has to be installed on this Force",
     "The one-time setup was answered with No.",
     "Start again and choose Yes. Save your project first: MPC restarts once."),
    (r"HTTP 409|wasn't found",
     "The Force shows its state, but button presses don't get into MPC.",
     "Switch the Force off and on and start the app again."),
    (r"Remote Screen password|refused the password",
     "The Remote Screen password isn't right.",
     "Type the password that is set on the Force under Preferences > Remote Screen."),
    (r"lights are not mirrored|lights and knob displays are not mirrored|USB device not found",
     "The controls work, but the Force's lights and knob displays can't be read.",
     "Switch the Force off and on. If it stays, send this report."),
    (r"Mac sound output|Core Audio|sound output stopped|Could not use ",
     "The Mac's sound output had a problem.",
     "Pick another output under Sound, or Mac default."),
    (r"ffmpeg|could not capture the window|Record(ing)? failed",
     "Record couldn't make its file.",
     "Check the free space on the disk, then send this report."),
    (r"addin through SSH|SSH tunnel closed|Connection reset|Connection closed|Broken pipe|did not answer",
     "The connection to the Force was cut.",
     "Check the network (cable or Wi-Fi) and that the Force didn't restart, then start the app again."),
    (r"Error\b|Exception\b|Traceback",
     "A fault in the app itself.",
     "Send this report: the lines below show where it happened."),
]


# ------------------------------------------------------------------ writing
def add_secret(text, instead):
    if text and len(str(text)) >= 3:
        _secrets[str(text)] = instead


def clean(text):
    """The text without addresses, names and passwords."""
    text = str(text)
    for s in sorted(_secrets, key=len, reverse=True):
        text = re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(s), _secrets[s], text)
    text = _IP4.sub(lambda m: m.group(0) if m.group(0) in ("127.0.0.1", "0.0.0.0") else "<address>", text)
    text = _MAC.sub("<address>", text)
    text = _IP6.sub(lambda m: m.group(0) if m.group(0) == "::1" else "<address>", text)
    return _KEY.sub("<key>", text)


def log(text):
    line = "%7.2f  %s" % (time.monotonic() - _t0, clean(text).rstrip().replace("\n", "\n         "))
    with _lock:
        _lines.append(line)
        del _lines[:-3000]
        if _file is not None:
            try:
                _file.write(line + "\n")
                _file.flush()
            except Exception:
                pass


def error(where, text):
    text = str(text).strip()
    with _lock:
        for i, (_when, w, t) in enumerate(_errors):       # the same error again: counted in the log only
            if (w, t) == (where, text):
                log("ERROR again: %s: %s" % (where, text[:120]))
                return
        _errors.append((datetime.datetime.now().strftime("%H:%M:%S"), where, text))
        del _errors[:-40]
    log("ERROR: %s: %s" % (where, text))


def exception(where, exc, val, tb):
    error(where, "%s: %s" % (getattr(exc, "__name__", exc), val))
    log("".join(traceback.format_exception(exc, val, tb)))


def check(name, ok, detail=""):
    with _lock:
        _checks[:] = [c for c in _checks if c[0] != name] + [(name, ok, str(detail))]
    log("CHECK %s: %s%s" % (name, {True: "ok", False: "FAILED"}.get(ok, "-"), " - %s" % detail if detail else ""))


# ------------------------------------------------------------------ start and end
def start(version, config):
    """Open this start's log and catch every error that nothing else catches."""
    global _file, _path, _version, _unclean
    _version = version
    add_secret(os.path.expanduser("~"), "~")
    for name in (getpass.getuser(), socket.gethostname(), socket.gethostname().split(".")[0]):
        add_secret(name, "<name>")
    know(config)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        marker = os.path.join(LOG_DIR, "running")
        if os.path.exists(marker):
            with open(marker, encoding="utf-8") as f:
                pid, _, last = f.read().partition("\n")
            if not _alive(pid):
                _unclean = last.strip()
        _path = os.path.join(LOG_DIR, "log %s.txt" % datetime.datetime.now().strftime("%Y-%m-%d %H.%M.%S"))
        _file = open(_path, "a", encoding="utf-8")
        with open(marker, "w", encoding="utf-8") as f:
            f.write("%d\n%s" % (os.getpid(), _path))
        faulthandler.enable(_file)                        # a hard crash writes where it happened
        for old in sorted(n for n in os.listdir(LOG_DIR) if n.startswith("log "))[:-KEEP]:
            os.remove(os.path.join(LOG_DIR, old))
    except Exception as e:
        log("No log file: %s" % e)
    for line in system():
        log(line)
    if _unclean:
        log("The last run did not close properly (its log is in the report)")
    sys.excepthook = lambda *a: exception("The app", *a)
    threading.excepthook = lambda a: exception("In the background", a.exc_type, a.exc_value, a.exc_traceback)
    _watch_ssh()


def know(config):
    """Keep the saved address and password out of the log."""
    add_secret(config.get("host"), "<Force address>")
    add_secret(config.get("force_screen_password"), "<password>")


def end():
    log("Closed")
    try:
        os.remove(os.path.join(LOG_DIR, "running"))
    except OSError:
        pass


def _alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def system():
    out = ["Force Virtual Controller %s for Mac, %s" % (_version, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))]
    rosetta = ""
    try:
        r = _RUN(["/usr/sbin/sysctl", "-n", "sysctl.proc_translated"], capture_output=True, text=True, timeout=5)
        rosetta = ", Intel app on an Apple Silicon Mac" if r.stdout.strip() == "1" else ""
    except Exception:
        pass
    out.append("macOS %s, %s%s" % (platform.mac_ver()[0] or platform.platform(), platform.machine(), rosetta))
    try:
        import tkinter
        import PIL
        out.append("Python %s, Tk %s, Pillow %s" % (platform.python_version(),
                                                    tkinter.Tcl().eval("info patchlevel"), PIL.__version__))
    except Exception as e:
        out.append("Python %s (%s)" % (platform.python_version(), e))
    return out


# ------------------------------------------------------------------ ssh
_RUN = subprocess.run


def _watch_ssh():
    """Log every ssh / scp command with its result: most problems show there first."""
    def run(argv, *a, **kw):
        if not (isinstance(argv, (list, tuple)) and argv and argv[0] in ("ssh", "scp")):
            return _RUN(argv, *a, **kw)
        t = time.monotonic()
        what = "%s: %s" % (argv[0], str(argv[-1]).strip().split("\n")[0][:90])
        try:
            r = _RUN(argv, *a, **kw)
        except Exception as e:
            error("Command", "%s -> %s" % (what, type(e).__name__))
            raise
        err = r.stderr or b""
        err = err.decode("utf-8", "replace") if isinstance(err, bytes) else err
        log("%s -> %d (%.1f s)%s" % (what, r.returncode, time.monotonic() - t,
                                     " " + err.strip()[-300:] if err.strip() else ""))
        return r
    subprocess.run = run


# ------------------------------------------------------------------ checks before connecting
def _port(ip, port, wait=4.0):
    try:
        with socket.create_connection((ip, port), wait):
            return True, "answers"
    except socket.timeout:
        return False, "no answer"
    except ConnectionRefusedError:
        return False, "refused"
    except OSError as e:
        return False, e.strerror or str(e)


def check_force(host, user):
    """The way to the Force step by step. Raises with a plain reason at the first step that fails. Only reads."""
    ssh = shutil.which("ssh")
    check("SSH on this Mac", bool(ssh), ssh or "not found")
    try:
        ip = socket.getaddrinfo(host, 22, type=socket.SOCK_STREAM)[0][4][0]
        add_secret(ip, "<Force address>")
        check("Force address", True, "found")
    except OSError as e:
        check("Force address", False, e)
        ip = None                                         # ssh may still know it (its config file)
    if ip:
        ok, why = _port(ip, 22)
        check("SSH port", ok, why)
    r = subprocess.run(["ssh", *SSH, "%s@%s" % (user, host),
                        "echo fvc-ok; uname -rm; grep -E '^(NAME|VERSION)=' /etc/os-release"],
                       capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL)
    if "fvc-ok" not in (r.stdout or ""):
        why = (r.stderr or "").strip()[-500:] or "ssh stopped with code %d" % r.returncode
        check("SSH login", False, why)
        if ip and not ok:
            why += "\nSSH port: %s" % _checks_detail("SSH port")
        raise RuntimeError("Could not log in to the Force.\n\n%s" % why)
    check("SSH login", True, "; ".join(r.stdout.split("\n")[1:4]).strip("; "))
    if ip:
        ok, why = _port(ip, 7447, 3.0)
        check("Remote Screen on the Force", ok, why if ok else "%s (it is switched on in Preferences)" % why)


def _checks_detail(name):
    return next((c[2] for c in _checks if c[0] == name), "")


# ------------------------------------------------------------------ while the panel is open
def watch_panel(app):
    """Look at the open panel after 15 seconds and once a minute: picture, lights, sound."""
    global _state

    def state():
        s = app.sound_player.status()
        proc = app._led_proc
        return [("Connection", app.conn.alive(), ""),
                ("Picture", app._last_frame_pil is not None,
                 "Akai Remote Screen" if app._rs is not None else "from the add-in"),
                ("Lights", bool(proc is not None and proc.poll() is None), ""),
                ("Sound", None if not s["enabled"] else s["error"] is None,
                 "off" if not s["enabled"] else "%s, %s Hz, %s%s" % (
                     app.screen_audio.status(), s["rate"], s["device"] or "Mac default",
                     ", " + s["error"] if s["error"] else ""))]
    _state = state
    log("Panel open: window %d x %d, screen %d x %d" % (app.root.winfo_width(), app.root.winfo_height(),
                                                        app.root.winfo_screenwidth(), app.root.winfo_screenheight()))
    last = []

    def look():
        if app._closing:
            return
        now = state()
        if now != last:
            last[:] = now
            for name, ok, detail in now:
                check(name, ok, detail)
        app.root.after(60000, look)
    app.root.after(15000, look)


# ------------------------------------------------------------------ the report
def explain(text):
    """(likely cause, what to do) for an error."""
    for pattern, cause, do in CAUSES:
        if re.search(pattern, text, re.I | re.S):
            return cause, do
    return "Not one of the known causes.", "Send this report."


def build():
    """Write the report and return its path."""
    try:
        for name, ok, detail in _state():
            check(name, ok, detail)
    except Exception as e:
        log("State not read: %s" % e)
    with _lock:
        errors, checks, lines = list(_errors), list(_checks), list(_lines)
    out = ["FORCE VIRTUAL CONTROLLER - PROBLEM REPORT", ""] + system()
    out += ["Addresses, names and passwords are left out.", "", "WHAT FAILED", "-----------"]
    if not errors:
        out.append("No errors were recorded in this run.")
    for when, where, text in errors:
        cause, do = explain(text)
        out += ["%s  %s: %s" % (when, where, text.replace("\n", "\n          ")),
                "          Likely cause: " + cause, "          What to do:   " + do, ""]
    out += ["", "CHECKS", "------"]
    out += ["%-7s %s%s" % ({True: "ok", False: "FAILED"}.get(ok, "-"), name, ": " + detail if detail else "")
            for name, ok, detail in checks] or ["None were made."]
    out += ["", "LOG", "---"] + lines[-600:]
    if _unclean:
        out += ["", "THE RUN BEFORE THIS ONE DID NOT CLOSE PROPERLY", "----------------------------------------------"]
        try:
            with open(_unclean, encoding="utf-8", errors="replace") as f:
                out += f.read().splitlines()[-200:]
        except OSError as e:
            out.append("Its log is gone (%s)." % e.strerror)
    text = clean("\n".join(out)) + "\n"
    path = os.path.join(LOG_DIR, REPORT)
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def show(parent=None, failed=None):
    """The report window. After a failed start (failed = the error): returns "retry", "address" or "close"."""
    import tkinter as tk
    from mac_support import reveal
    bg, fg = "#101010", "#e9e9e9"
    font = "Helvetica Neue"
    path = build()
    root = parent or tk.Tk()
    w = tk.Toplevel(root) if parent is not None else root
    w.title("Force Virtual Controller")
    w.configure(bg=bg)
    w.resizable(False, False)
    answer = {"do": "close"}
    if failed is not None:
        cause, do = explain(str(failed))
        head, body = "The controller could not start", cause
    elif _errors:
        cause, do = explain(_errors[-1][2])
        head, body = "Last problem", cause
    else:
        head, body, do = "No errors in this run", "If something still isn't right, send the report with a few words " \
                                                  "about what you see.", ""
    tk.Label(w, text=head, bg=bg, fg="#ffffff", font=(font, 17, "bold")).pack(anchor="w", padx=22, pady=(18, 6))
    tk.Label(w, text=body, bg=bg, fg=fg, font=(font, 13), justify=tk.LEFT, wraplength=600).pack(anchor="w", padx=22)
    if do:
        tk.Label(w, text=do, bg=bg, fg="#ffc36b", font=(font, 13), justify=tk.LEFT, wraplength=600).pack(
            anchor="w", padx=22, pady=(8, 0))
    if failed is not None:
        tk.Label(w, text=str(failed).strip()[-400:], bg=bg, fg="#b8b8b8", font=(font, 11), justify=tk.LEFT,
                 wraplength=600).pack(anchor="w", padx=22, pady=(12, 0))
    note = tk.Label(w, text="To get help, send the report. Your address, name and password are not in it.", bg=bg,
                    fg="#b8b8b8", font=(font, 11), justify=tk.LEFT, wraplength=600)
    note.pack(anchor="w", padx=22, pady=(14, 10))

    def copy():
        with open(path, encoding="utf-8") as f:
            text = f.read()
        w.clipboard_clear()
        w.clipboard_append(text)
        w.update()
        note.configure(text="Copied. Paste it into your message.", fg="#9be39b")

    def finish(what):
        answer["do"] = what
        w.destroy()
    row = tk.Frame(w, bg=bg)
    row.pack(anchor="e", padx=18, pady=(4, 18))
    items = [("Copy report", copy), ("Show report file", lambda: reveal(path))]
    if failed is not None:
        items += [("Change address", lambda: finish("address")), ("Try again", lambda: finish("retry"))]
    items.append(("Close", lambda: finish("close")))
    for text, cmd in items:
        tk.Button(row, text=text, command=cmd, font=(font, 12), bg="#333333", fg="#ededed").pack(side=tk.LEFT, padx=4)
    w.protocol("WM_DELETE_WINDOW", lambda: finish("close"))
    w.update_idletasks()
    w.geometry("+%d+%d" % (max(0, (w.winfo_screenwidth() - w.winfo_reqwidth()) // 2),
                           max(40, (w.winfo_screenheight() - w.winfo_reqheight()) // 3)))
    if parent is None:
        root.mainloop()
    return answer["do"]
