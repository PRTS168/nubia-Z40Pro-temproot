#!/system/bin/sh
# watchdog.sh - keep rootd4 alive and /system/bin/su injected; log anomalies for the manager app
# Liveness is checked via /data/local/tmp/rootd.pid + comm=rootd4 + uid 0.
# pidof rootd4 is unreliable (handler children share the daemon's cmdline; a non-root daemon
# could also squat on the socket path).
D=/data/local/tmp
B=/system/bin
LOG=$D/watchdog.log
log() { echo "$(date +%H:%M:%S) $*" >> "$LOG"; }
[ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 65536 ] && mv "$LOG" "$LOG.1"
log "watchdog start pid=$$"
LAST_STALE=""
rootd_alive() {
  rp=$(cat $D/rootd.pid 2>/dev/null)
  [ -n "$rp" ] && [ "$(cat /proc/$rp/comm 2>/dev/null)" = "rootd4" ] && [ "$(stat -c %u /proc/$rp 2>/dev/null)" = "0" ]
}
while true; do
  if ! rootd_alive || [ ! -S $D/rootd.sock ]; then
    log "rootd missing -> restart"
    # kill every rootd4 daemon instance (comm rootd4; handlers are rootd4-h), root or rogue
    for p in $(ls /proc | grep -E '^[0-9]+$'); do
      [ "$(cat /proc/$p/comm 2>/dev/null)" = "rootd4" ] && kill -9 "$p" 2>/dev/null
    done
    $B/rm -f $D/rootd.sock
    $B/setsid $D/rootd4 </dev/null >/dev/null 2>&1 &
    $B/sleep 1
    $B/chmod 666 $D/rootd.sock 2>/dev/null
    LAST_STALE=""
  fi
  if [ ! -x $B/su ]; then
    log "su missing -> suinject"
    $B/sh $D/suinject.sh
    LAST_STALE=""
  else
    A=$($B/md5sum $B/su 2>/dev/null | $B/cut -d' ' -f1)
    W=$($B/md5sum $D/su2 2>/dev/null | $B/cut -d' ' -f1)
    if [ "$A" != "$W" ] && [ "$A" != "$LAST_STALE" ]; then
      log "STALE su sys=$A want=$W (attempting upper repair)"
      $B/sh $D/suinject.sh
      A2=$($B/md5sum $B/su 2>/dev/null | $B/cut -d' ' -f1)
      if [ "$A2" = "$W" ]; then
        log "su repair ok sys=$A2"
        LAST_STALE=""
      else
        log "su repair failed sys=$A2 want=$W"
        LAST_STALE="$A"
      fi
    fi
  fi
  $B/sleep 15
done