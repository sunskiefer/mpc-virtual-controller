# PyInstaller: "Force Virtual Controller.app". Run from the repo folder: pyinstaller mac/force_mac.spec
import os
import re

import imageio_ffmpeg

ROOT = os.path.dirname(SPECPATH)
src = lambda *p: os.path.join(ROOT, *p)
VERSION = re.search(r'^FORCE_VERSION = "([^"]+)"', open(src("force_panel.py"), encoding="utf-8").read(), re.M).group(1)
NAME = "Force Virtual Controller"
os.makedirs(src("build", "ffmpeg"), exist_ok=True)
FFMPEG = src("build", "ffmpeg", "ffmpeg")
with open(imageio_ffmpeg.get_ffmpeg_exe(), "rb") as f, open(FFMPEG, "wb") as g:
    g.write(f.read())
os.chmod(FFMPEG, 0o755)

a = Analysis(
    [src("force_launcher.py")],
    pathex=[ROOT, src("mac")],
    binaries=[(FFMPEG, "ffmpeg")],
    datas=[(src(n), ".") for n in ("buttons.conf", "buttons_force.conf", "profile_meta.json", "force_icon.png",
                                   "mpc_icon.png", "usbmon_reader")]
          + [(src("force"), "force"), (src("addin-inside"), "addin-inside"),
             (src("addin-crossfader", "mpc_remote_addin.so"), "addin-crossfader")],
    hiddenimports=["force_panel", "force_layout", "force_font5x7", "akai_screen", "force_audio", "recorder",
                   "mac_support", "mac_audio", "mac_report", "mac_selftest", "zstandard", "lz4.block", "AppKit", "Quartz"],
    excludes=["imageio_ffmpeg", "numpy"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=NAME, console=False, icon=src("force_icon.png"))
app = BUNDLE(
    COLLECT(exe, a.binaries, a.datas, name=NAME),
    name=NAME + ".app",
    icon=src("force_icon.png"),
    bundle_identifier="com.lcronx.force-virtual-controller",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": NAME,
        "NSHighResolutionCapable": True,
        "NSLocalNetworkUsageDescription": "To reach your Akai Force on this network: its screen, buttons and sound.",
        "LSMinimumSystemVersion": os.environ.get("FVC_MIN_MACOS", "11.0"),
    },
)
