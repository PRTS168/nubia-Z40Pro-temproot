#!/system/bin/sh
# restart_rootd.sh - restart the rootd4 daemon safely even when invoked from inside a rootd handler.
# Run detached:  ( setsid sh /data/local/tmp/restart_rootd.sh </dev/null >/dev/null 2>&1 & )
# If a valid /data/local/tmp/rootd4.new is present it is installed first.
# All daemon instances (comm=rootd4, root or rogue) are killed; handler children (rootd4-h) of live
# shells are left alone. Result is verified (daemon uid 0 + socket present) before logging success.
D=/data/local/tmp
LOG=$D/restart_rootd.log
exec </dev/null >/dev/null 2>&1
[ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 65536 ] && mv "$LOG" "$LOG.1"
if [ -s "$D/rootd4.new" ]; then
  magic=$(od -An -tx1 -N4 "$D/rootd4.new" 2>/dev/null | tr -d ' \n')
  sz=$(wc -c < "$D/rootd4.new" 2>/dev/null)
  if [ "$magic" = "7f454c46" ] && [ "${sz:-0}" -gt 5000 ]; then
    mv "$D/rootd4.new" "$D/rootd4"
    chmod 755 "$D/rootd4"
    echo "$(date +%H:%M:%S) installed new rootd4 (size=$sz)" >> "$LOG"
  fi
fi
for p in $(ls /proc | grep -E '^[0-9]+$'); do
  [ "$(cat /proc/$p/comm 2>/dev/null)" = "rootd4" ] && kill -9 "$p" 2>/dev/null
done
sleep 0.3
rm -f "$D/rootd.sock"
setsid "$D/rootd4" </dev/null >/dev/null 2>&1 &
sleep 1
chmod 666 "$D/rootd.sock" 2>/dev/null
np=$(cat "$D/rootd.pid" 2>/dev/null)
if [ -n "$np" ] && [ "$(cat /proc/$np/comm 2>/dev/null)" = "rootd4" ] && [ "$(stat -c %u /proc/$np 2>/dev/null)" = "0" ] && [ -S "$D/rootd.sock" ]; then
  echo "$(date +%H:%M:%S) restart done pid=$np sock=$(ls -l $D/rootd.sock 2>&1)" >> "$LOG"
else
  echo "$(date +%H:%M:%S) restart FAILED pid=[$np] sock=$(ls -l $D/rootd.sock 2>&1)" >> "$LOG"
fi
exit 0