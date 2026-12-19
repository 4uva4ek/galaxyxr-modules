#!/system/bin/sh
# Controller Suite steady-state helpers. Android mksh, no background processes.
# The caller owns the EXIT trap and the restoration path.

poll_same_process() {
 case "$1" in ''|*[!0-9]*) return 1;; esac
 [ "$1" -gt 1 ] || return 1
 IFS= read -r poll_stat < "/proc/$1/stat" || return 1
 case "$poll_stat" in "$1 ("*") "*) ;; *) return 1;; esac
 # The command may contain spaces and ')'. Field 22 is field 20 after comm.
 poll_fields=${poll_stat##*) }
 poll_expected=$2
 case $- in
  *f*) set -- $poll_fields;;
  *) set -f; set -- $poll_fields; set +f;;
 esac
 [ "$#" -ge 20 ] && [ "$1" != Z ] || return 1
 case "${20}" in ''|*[!0-9]*) return 1;; esac
 [ "${20}" = "$poll_expected" ]
}

poll_owner() {
 poll_same_process "$OWNER" "$OWNER_START" &&
 [ "$(readlink "/proc/$OWNER/exe" 2>/dev/null)" = "$BIN" ]
}

poll_controller() {
 # pidof must return exactly one service, even if the old PID is still alive.
 poll_pid=$(pidof "$SERVICE" 2>/dev/null) || return 1
 [ "$poll_pid" = "${EXPECTED_TARGET%:*}" ] || return 1
 IFS= read -r -d '' poll_argv0 < "/proc/$poll_pid/cmdline" || return 1
 [ "$poll_argv0" = "$SERVICE_PATH" ] &&
 poll_same_process "$poll_pid" "${EXPECTED_TARGET#*:}"
}

poll_line() {
 # These coordinator files each contain exactly one line.
 {
  poll_value=
  IFS= read -r poll_value || [ -n "$poll_value" ] || return 1
  poll_extra=
  if IFS= read -r poll_extra || [ -n "$poll_extra" ]; then return 1; fi
 } < "$1" || return 1
 [ "$poll_value" = "$2" ]
}

poll_stage() {
 poll_dir=/dev/ksu-restart-stage
 for poll_path in "$poll_dir" "$poll_dir/ready" "$poll_dir/generation" "$poll_dir/busy" "$poll_dir/error"; do
  [ ! -L "$poll_path" ] || return 1
 done
 [ -d "$poll_dir" ] && [ -f "$poll_dir/ready" ] && [ -f "$poll_dir/generation" ] &&
 [ ! -e "$poll_dir/busy" ] && [ ! -e "$poll_dir/error" ] &&
 poll_line "$poll_dir/ready" ready && poll_line "$poll_dir/generation" "$1"
}

poll_gate() {
 # START_GENERATION passed the full gate (including UUID format) at activation.
 [ "$(getprop sys.boot_completed)" = 1 ] && poll_stage "$START_GENERATION" || return 1
 poll_info=$(timeout 2 /data/adb/ksud debug info 2>/dev/null) || return 1
 poll_nl='
'
 case "$poll_nl$poll_info$poll_nl" in *"${poll_nl}late_load: true$poll_nl"*) ;; *) return 1;; esac
 case "$poll_nl$poll_info$poll_nl" in *"${poll_nl}runtime_mode: late-load$poll_nl"*) ;; *) return 1;; esac
 poll_stage "$START_GENERATION"
}
