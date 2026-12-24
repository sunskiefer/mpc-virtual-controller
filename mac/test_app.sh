#!/bin/bash
# Build test: runs the finished app on this Mac, as a user would, and keeps pictures of it.   test_app.sh APP OUT
# For the build machine only: it writes the app's saved settings.
set -u
[ -n "${CI:-}" ] || { echo "Only for the build machine."; exit 2; }
APP="$1"; OUT="$2"; BIN="$APP/Contents/MacOS/Force Virtual Controller"; HERE="$(cd "$(dirname "$0")" && pwd)"
CONF="$HOME/Library/Application Support/Force Virtual Controller"; LOGS="$HOME/Library/Logs/Force Virtual Controller"
mkdir -p "$OUT" "$CONF"; BAD=0
say() { if [ "$1" = 0 ]; then echo "ok    $2"; else echo "FAIL  $2"; BAD=1; fi; }
gone() {                                                   # the app quits itself (--self-test-quit); true once it is gone
  for _ in $(seq 40); do pgrep -f "$BIN" > /dev/null || return 0; sleep 1; done
  sample "$(pgrep -f "$BIN" | head -1)" 2 2> /dev/null | head -90; pkill -f "$BIN"; return 1
}

codesign --verify --deep --strict "$APP"; say $? "The app's seal is whole"
"$BIN" --self-test "$OUT"; say $? "Self-test"
[ -d "$LOGS" ] && mv "$LOGS" "$OUT/logs-self-test"

echo '{"host": "no-such-force.invalid"}' > "$CONF/config.json"
open "$APP" --args --self-test-quit 30; sleep 22; screencapture -x "$OUT/failed-start.png"
gone; say $? "Cmd-Q closes the window of a failed start"
mv "$LOGS" "$OUT/logs-failed-start"; cat "$OUT"/logs-failed-start/log*.txt; R="$OUT/logs-failed-start/Force Virtual Controller report.txt"
grep -q "address isn't known" "$R"; say $? "A wrong address is explained in the report"
grep -q "no-such-force" "$R"; [ $? = 1 ]; say $? "The address is not in the report"

mkdir -p "$OUT/bin"; cp "$HERE/fake_ssh.py" "$OUT/bin/ssh"; chmod +x "$OUT/bin/ssh"
echo '{"host": "127.0.0.1"}' > "$CONF/config.json"
FAKE_PROFILE="$HERE/../buttons_force.conf" FAKE_ADDIN="$HERE/../addin-inside/mpc_remote_addin.so" PATH="$OUT/bin:$PATH" "$BIN" --self-test-quit 50 &
sleep 40; screencapture -x "$OUT/panel-running.png"
gone; say $? "Cmd-Q closes the running panel"
mv "$LOGS" "$OUT/logs-running"; cat "$OUT"/logs-running/log*.txt > "$OUT/log-running.txt"; cat "$OUT/log-running.txt"
grep -q "Connected: ours-inside" "$OUT/log-running.txt"; say $? "Start to open panel"
grep -q "Panel open" "$OUT/log-running.txt"; say $? "The panel opened"
[ ! -e "$OUT/logs-running/running" ]; say $? "Closed properly"
for p in "$OUT"/*.png; do                                  # the pictures, small, in the build log
  sips -Z 1300 -s format jpeg -s formatOptions 55 "$p" --out "$p.jpg" > /dev/null
  echo "PICTURE $(basename "$p")"; base64 < "$p.jpg" | fold -w 4000 | sed 's/^/PIC /'; echo "PICTURE END"
done
exit $BAD
