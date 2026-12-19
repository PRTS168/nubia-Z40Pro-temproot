#!/system/bin/sh
# modules.sh - run enabled modules under /data/adb/modules (KernelSU-like simplified)
MD=/data/adb/modules
LOG=/data/local/tmp/modules.log
log() { echo "$(date +%H:%M:%S) $*" >> "$LOG"; }
[ -d "$MD" ] || exit 0
[ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 131072 ] && mv "$LOG" "$LOG.1"
HAS_TIMEOUT=0
command -v timeout >/dev/null 2>&1 && HAS_TIMEOUT=1
log "=== modules run $(date) ==="
for m in "$MD"/*; do
  [ -d "$m" ] || continue
  id=${m##*/}
  if [ -f "$m/remove" ]; then rm -rf "$m"; log "removed $id"; continue; fi
  if [ -f "$m/disable" ]; then log "skip $id (disabled)"; continue; fi
  if [ -f "$m/system.prop" ]; then
    while IFS= read -r line; do
      case "$line" in ''|'#'*) continue ;; esac
      k=${line%%=*}; v=${line#*=}
      [ -n "$k" ] && { log "$id: setprop $k"; setprop "$k" "$v" 2>>"$LOG"; }
    done < "$m/system.prop"
  fi
  if [ -f "$m/post-fs-data.sh" ]; then
    log "$id: post-fs-data.sh"
    if [ "$HAS_TIMEOUT" = "1" ]; then
      ( cd "$m" && timeout 60 sh ./post-fs-data.sh >>"$LOG" 2>&1 )
    else
      ( cd "$m" && sh ./post-fs-data.sh >>"$LOG" 2>&1 )
    fi
    log "$id: post-fs-data.sh rc=$?"
  fi
done
for m in "$MD"/*; do
  [ -d "$m" ] || continue
  id=${m##*/}
  [ -f "$m/disable" ] && continue
  if [ -f "$m/service.sh" ]; then
    log "$id: spawn service.sh"
    ( cd "$m" && setsid sh ./service.sh </dev/null >>"$LOG" 2>&1 & )
  fi
done
log "=== done ==="