"""Force Virtual Controller: one program that does what START-FORCE-CONTROLLER.bat does, with no console windows.

1. Stops an add-in started earlier this way on the Force.
2. Copies the remote add-in and the Force button profile to /tmp/fvc on the Force (emptied at restart).
3. Starts that add-in beside MPC on port 6721 (hidden; it stops when the panel closes).
   But if mpc-addin-remote is already running inside MPC (port 6720) and has hooked MPC's own button input
   (a stock Force with jacob-sabella's remote installed), that one is used instead: from inside MPC it is
   the only way to press buttons on a Force without MockbaMod. The Force button profile is put beside it
   while the panel is open, and the Force's own buttons.conf is put back when the panel closes.
4. Opens the Force panel.

Nothing installed on the Force is changed. The address is read from config.json next to the program,
or asked once and saved there.
"""
import os
import subprocess
import sys
import threading
import time

os.environ["MPC_REMOTE_PORT"] = "6721"          # before the app reads it at import

import tkinter as tk
from tkinter import messagebox

import mpc_virtual_controller as m

TITLE = "Force Virtual Controller"
REMOTE_DIR = "/tmp/fvc"
STOP_OLD = ("for p in $(pidof ld-linux-armhf.so.3); do grep -aq standalone /proc/$p/cmdline && kill $p; done; "
            "sleep 1")
PREPARE = ("mkdir -p /tmp/fvc; { grep -v port /data/mpc-addins/remote/mpc_remote_addin.conf 2>/dev/null; "
           "echo port=6721; } > /tmp/fvc/mpc_remote_addin.conf")
START = ("MPC_REMOTE_ADDIN_CONF=/tmp/fvc/mpc_remote_addin.conf /lib/ld-linux-armhf.so.3 "
         "/data/mpc-addins/remote/standalone /tmp/fvc/mpc_remote_addin.so")
SSH = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=6"]
INSIDE_PORT = 6720                                  # mpc-addin-remote installed inside MPC
INSIDE_DIR = "/data/mpc-addins/remote"
HOOKED = "straight into MPC's input"                # its button status once it has hooked MPC's own input
PROFILE_IN = ("cd %s && if [ -f buttons.conf.fvc-backup ] || [ -f buttons.conf.fvc-none ]; then :; "
              "elif [ -f buttons.conf ]; then cp buttons.conf buttons.conf.fvc-backup; "
              "else : > buttons.conf.fvc-none; fi" % INSIDE_DIR)
PROFILE_OUT = ("cd %s && if [ -f buttons.conf.fvc-backup ]; then mv -f buttons.conf.fvc-backup buttons.conf; "
               "elif [ -f buttons.conf.fvc-none ]; then rm -f buttons.conf buttons.conf.fvc-none; fi" % INSIDE_DIR)


def _addin_path():
    for p in (m._res(os.path.join("addin-crossfader", "mpc_remote_addin.so")), m._res("mpc_remote_addin.so")):
        if os.path.exists(p):
            return p
    raise RuntimeError("mpc_remote_addin.so is missing next to the program (addin-crossfader folder).")


def _run(argv, timeout=30):
    r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, creationflags=m._no_window())
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "exit %d" % r.returncode).strip())
    return r


def _profile_with_crossfader():
    """The Force profile, plus the crossfader as an absolute controller (mpc-addin-remote's /set)."""
    with open(m.FORCE_PROFILE_PATH, encoding="ascii") as f:
        text = f.read()
    if "CROSSFADER=" not in text:
        text = text.rstrip("\n") + "\nCROSSFADER=cc32 1\n"
    out = os.path.join(m.HERE, "_fvc_buttons.conf")
    with open(out, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    return out


def inside_addin_hooked(host, user):
    """True if mpc-addin-remote runs inside MPC on 6720 and has hooked MPC's own button input."""
    # quick look first: is anything listening on 6720 (0x1A40)? Saves the tunnel's wait where nothing is.
    r = subprocess.run(["ssh", *SSH, "%s@%s" % (user, host), "grep -qi ':1A40 ' /proc/net/tcp /proc/net/tcp6"],
                       capture_output=True, timeout=15, creationflags=m._no_window())
    if r.returncode != 0:
        return False
    m.REMOTE_PORT = INSIDE_PORT
    c = m.MPCConnection(host, user)
    try:
        c.connect()
        return HOOKED in c.mcp_call("list_buttons", {}, timeout=8.0)
    except Exception:
        return False
    finally:
        c.close()


def use_inside_addin(target, say):
    say("Using the remote add-in inside MPC...")
    _run(["ssh", *SSH, target, PROFILE_IN], 20)
    prof = _profile_with_crossfader()
    try:
        _run(["scp", *SSH, prof, "%s:%s/buttons.conf" % (target, INSIDE_DIR)], 30)
    finally:
        try:
            os.remove(prof)
        except OSError:
            pass


def start_addin(target, say):
    say("Stopping an add-in started earlier...")
    try:
        _run(["ssh", *SSH, target, STOP_OLD], 20)
    except Exception as e:
        raise RuntimeError("Could not reach the Force over SSH.\n\n%s" % e)
    say("Copying the add-in to the Force (/tmp/fvc)...")
    _run(["ssh", *SSH, target, PREPARE], 20)
    _run(["scp", *SSH, _addin_path(), "%s:%s/mpc_remote_addin.so" % (target, REMOTE_DIR)], 60)
    _run(["scp", *SSH, m.FORCE_PROFILE_PATH, "%s:%s/buttons.conf" % (target, REMOTE_DIR)], 30)
    say("Starting the add-in...")
    proc = subprocess.Popen(["ssh", *SSH, "-o", "ServerAliveInterval=5", target, START],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=m._no_window())
    time.sleep(4)
    if proc.poll() is not None:
        err = proc.stderr.read().decode("utf-8", "replace").strip() if proc.stderr else ""
        raise RuntimeError("The add-in stopped right after starting.\n\n%s" % err)
    return proc


def stop_addin(target, proc, inside=False):
    try:
        subprocess.run(["ssh", *SSH, target, PROFILE_OUT if inside else STOP_OLD], capture_output=True,
                       timeout=15, creationflags=m._no_window())
    except Exception:
        pass
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass


def main():
    cfg = m.load_config()
    user = os.environ.get("MPC_SSH_USER", "root")
    root = tk.Tk()
    root.title(TITLE)
    try:
        root.iconbitmap(default=m._res("force_icon.ico"))
    except Exception:
        pass
    root.withdraw()
    host = cfg.get("host") or m.ask_host(root, "")
    if not host:
        root.destroy()
        return 1
    if host != cfg.get("host"):
        cfg["host"] = host
        m.save_config(cfg)
    target = "%s@%s" % (user, host)

    # small "starting" window while the add-in is copied and started
    root.deiconify()
    root.resizable(False, False)
    msg = tk.Label(root, text="Connecting to the Force...", font=("Segoe UI", 13), padx=40, pady=30)
    msg.pack()
    result = {}

    def work():
        say = lambda t: root.after(0, msg.config, {"text": t})
        try:
            say("Looking for the remote add-in inside MPC...")
            try:
                inside = inside_addin_hooked(host, user)
            except Exception:
                inside = False
            if inside:
                use_inside_addin(target, say)
                result["inside"] = True
            else:
                m.REMOTE_PORT = 6721
                result["proc"] = start_addin(target, say)
        except Exception as e:
            result["error"] = e
        root.after(0, root.quit)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
    root.destroy()
    if "error" in result:
        r2 = tk.Tk()
        r2.withdraw()
        messagebox.showerror(TITLE, "%s\n\nIs the Force on and on the network? Its address is in config.json "
                                    "next to this program." % result["error"])
        r2.destroy()
        return 1

    proc = result.get("proc")
    inside = result.get("inside", False)
    m.REMOTE_PORT = INSIDE_PORT if inside else 6721
    try:
        return m.main(["--model", "force", "--host", host, "--user", user]) or 0
    finally:
        stop_addin(target, proc, inside)


if __name__ == "__main__":
    sys.exit(main())
