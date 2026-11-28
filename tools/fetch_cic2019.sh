#!/usr/bin/env bash
# Downloads the whole CICDDoS2019 CSV set (31 GB, HF mirror baalajimaestro/CICDDoS2019) and converts
# each file with analysis/cic2019.py into results/datasets/cic2019/<day>/<name>/.
# 03-11 raw files are kept. 01-12 raw files are deleted after a good conversion (22 GB, re-downloadable
# from the URL in the log), so New Volume keeps headroom. Runs at nice 19 so Mininet timing is not disturbed.
# Log: results/logs/fetch_cic2019.log. Safe to rerun: finished files are skipped.
cd "$(dirname "$0")/.."
TASK2=$PWD
RAW="$TASK2/../datasets_raw/CICDDoS2019"
OUT="$TASK2/results/datasets/cic2019"
BASE=https://huggingface.co/datasets/baalajimaestro/CICDDoS2019/resolve/main
log() { echo "$(date '+%F %T') $*"; }

size_of() {  # remote size in bytes
  curl -sIL --max-time 30 "$BASE/$1" | grep -i '^x-linked-size' | tail -1 | tr -dc 0-9
}

fetch() {    # fetch DAY/FILE.csv, resuming; returns 0 when the local size matches the remote size
  local rel=$1 dst="$RAW/$1" want got
  want=$(size_of "$rel")
  [ -n "$want" ] || { log "no size for $rel"; return 1; }
  mkdir -p "$(dirname "$dst")"
  for try in 1 2 3 4 5 6; do
    got=$(stat -c %s "$dst" 2>/dev/null || echo 0)
    [ "$got" = "$want" ] && return 0
    local free=$(( $(df --output=avail -B1 "$RAW" | tail -1) ))
    if [ $(( want - got + 3000000000 )) -gt "$free" ]; then log "skip $rel: needs $(( (want-got)/1000000 )) MB, $(( free/1000000 )) MB free"; return 1; fi
    log "get $rel try $try ($(( got/1000000 )) of $(( want/1000000 )) MB) $BASE/$rel"
    nice -n 19 curl -sL --retry 3 --speed-limit 20000 --speed-time 120 -C - -o "$dst" "$BASE/$rel"
  done
  got=$(stat -c %s "$dst" 2>/dev/null || echo 0)
  [ "$got" = "$want" ] || { log "FAIL $rel: $got of $want bytes"; return 1; }
}

convert() {  # DAY NAME -> OUT/DAY/NAME
  local day=$1 name=$2
  rm -rf "$OUT/$day/$name"
  nice -n 19 ./run.sh cic2019 "$RAW/$day/$name.csv" --out "$OUT/$day" 2>&1 | tail -1
  [ -s "$OUT/$day/$name/features.csv" ]
}

# One-time layout move: earlier conversions sat directly under cic2019/.
mkdir -p "$OUT/03-11" "$OUT/01-12"
for n in Portmap UDPLag Syn_part UDP_part; do [ -d "$OUT/$n" ] && mv "$OUT/$n" "$OUT/03-11/$n"; done
# The two 300 MB slices are clean prefixes of the full files (cut at a line end), so resume from them.
for n in Syn UDP; do [ -f "$RAW/03-11/${n}_part.csv" ] && [ ! -f "$RAW/03-11/$n.csv" ] && mv "$RAW/03-11/${n}_part.csv" "$RAW/03-11/$n.csv"; done

# 03-11 first (keep raw), then 01-12 smallest first, TFTP (9.3 GB) last.
for n in Syn UDP LDAP NetBIOS MSSQL Portmap UDPLag; do
  [ -f "$OUT/03-11/$n/.full" ] && continue
  if fetch "03-11/$n.csv" && convert 03-11 "$n"; then touch "$OUT/03-11/$n/.full"; log "ok 03-11/$n"
  else log "FAIL 03-11/$n"; fi
done
for n in Syn UDP; do [ -f "$OUT/03-11/$n/.full" ] && rm -rf "$OUT/03-11/${n}_part"; done

for n in UDPLag Syn DrDoS_NTP DrDoS_LDAP DrDoS_SSDP DrDoS_UDP DrDoS_NetBIOS DrDoS_MSSQL DrDoS_DNS DrDoS_SNMP TFTP; do
  [ -f "$OUT/01-12/$n/.full" ] && continue
  if fetch "01-12/$n.csv" && convert 01-12 "$n"; then
    touch "$OUT/01-12/$n/.full"; rm -f "$RAW/01-12/$n.csv"; log "ok 01-12/$n (raw deleted)"
  else log "FAIL 01-12/$n"; fi
done
log "all done"; du -sh "$RAW" "$OUT"
