#!/system/bin/sh
# suinject.sh v4 - place su2 into PATH by overlaying /system/bin (upper on /metadata ext4)
# Idempotent: verifies merged su hash; repairs stale upper overlay; breaks stale locks.
UPD=/metadata/.suroot/up
WKD=/metadata/.suroot/wk
SRC=/data/local/tmp/su2
LOG=/data/local/tmp/suinject.log
LCK=/data/local/tmp/suinject.lock
log() { echo "$(date +%H:%M:%S) $*" >> "$LOG"; }

cleanup() { rm -rf "$LCK" 2>/dev/null; }

if ! mkdir "$LCK" 2>/dev/null; then
  old=$(cat "$LCK/pid" 2>/dev/null)
  if [ -n "$old" ] && [ -d "/proc/$old" ]; then
    log "another suinject pid=$old in progress; skip"
    exit 0
  fi
  log "stale suinject lock pid=$old; removing"
  rm -rf "$LCK" 2>/dev/null
  mkdir "$LCK" 2>/dev/null || { log "lock retry failed; skip"; exit 0; }
fi
echo $$ > "$LCK/pid" 2>/dev/null
trap cleanup EXIT

log "suinject start pid=$$"
[ -f "$SRC" ] || { log "missing $SRC"; exit 2; }
W=$(md5sum "$SRC" 2>/dev/null | cut -d' ' -f1)

if grep -q ' /system/bin ' /proc/self/mountinfo; then
  A=$(md5sum /system/bin/su 2>/dev/null | cut -d' ' -f1)
  if [ "$A" = "$W" ]; then
    log "already mounted and current; merged_su=$A"
    exit 0
  fi
  log "already mounted but stale merged_su=$A want=$W; repairing upper"
  mkdir -p "$UPD" "$WKD" || { log "mkdir failed"; exit 1; }
  cp "$SRC" "$UPD/su.new" && chmod 755 "$UPD/su.new" && chown 0:0 "$UPD/su.new" || { log "upper copy failed"; rm -f "$UPD/su.new"; exit 1; }
  mv -f "$UPD/su.new" "$UPD/su" || { log "upper mv failed"; rm -f "$UPD/su.new"; exit 1; }
  A2=$(md5sum /system/bin/su 2>/dev/null | cut -d' ' -f1)
  if [ "$A2" = "$W" ]; then
    log "repair ok merged_su=$A2"
    exit 0
  fi
  log "repair failed merged_su=$A2 want=$W"
  exit 1
fi

rm -rf "$UPD" "$WKD"
mkdir -p "$UPD" "$WKD" || { log "mkdir failed"; exit 1; }
cp "$SRC" "$UPD/su" && chmod 755 "$UPD/su" && chown 0:0 "$UPD/su" || { log "copy failed"; exit 1; }
mount -t overlay overlay -o lowerdir=/system/bin,upperdir=$UPD,workdir=$WKD /system/bin
RC=$?
A=$(md5sum /system/bin/su 2>/dev/null | cut -d' ' -f1)
log "mount rc=$RC merged_su=$A want=$W"
if [ "$RC" -ne 0 ]; then exit "$RC"; fi
if [ "$A" != "$W" ]; then exit 1; fi
exit 0