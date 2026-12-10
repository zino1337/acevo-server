#!/usr/bin/env bash
# Runs and supervises the AC EVO dedicated server in the foreground.
# Invoked by the dashboard (dashboard/server_control.py) on Start / Restart, NOT by the
# container entrypoint — so a Steam/server failure here never takes the dashboard down.
# Assumes the PUID/PGID switch already happened in start.sh.
set -euo pipefail

APP_ID=4564210
SERVER_INSTALL_DIR=/data/server
DEDICATED_EXE_NAME=AssettoCorsaEVOServer.exe
LAUNCHER_EXE_NAME=ServerLauncher.exe
PROTON_BIN=/usr/local/bin/proton
WINE_SERVER_BIN=/usr/local/bin/files/bin/wineserver
XVFB_BIN=/usr/bin/Xvfb
XVFB_DISPLAY="${XVFB_DISPLAY:-:99}"
XVFB_SERVER_ARGS=(-screen 0 1024x768x24 -nolisten tcp -ac +extension GLX +render)
ACEVO_FORCE_SOFTWARE_RENDERING="${ACEVO_FORCE_SOFTWARE_RENDERING:-true}"
PAYLOAD_GENERATOR=/opt/acevo/scripts/launch_payloads.py
SERVER_PATCHER=/opt/acevo/scripts/server_patch.py
ACEVO_TRAFFIC_CRASH_FIX="${ACEVO_TRAFFIC_CRASH_FIX:-true}"
SERVER_PAYLOAD_PATH=/tmp/acevo-serverconfig.b64
SEASON_PAYLOAD_PATH=/tmp/acevo-seasondefinition.b64
PAYLOAD_REPORT_PATH=/tmp/acevo-resolved-env.json
XDG_RUNTIME_DIR=/tmp/acevo-xdg-runtime
STEAM_COMPAT_CLIENT_INSTALL_PATH=/root/.steam/steam
COMPATDATA_ROOT="${SERVER_INSTALL_DIR}/steamapps/compatdata"
STEAM_COMPAT_DATA_PATH="${SERVER_INSTALL_DIR}/steamapps/compatdata/${APP_ID}"
WINEPREFIX="${STEAM_COMPAT_DATA_PATH}/pfx"
MIN_CPU_CORES=2
MIN_MEM_BYTES=$((4 * 1024 * 1024 * 1024))
MAX_SERVER_START_ATTEMPTS=3
SERVER_RETRY_DELAY_SECONDS=2
SERVER_STABLE_RUN_SECONDS=300

export STEAM_COMPAT_CLIENT_INSTALL_PATH
export STEAM_COMPAT_DATA_PATH
export WINEPREFIX
export ACEVO_SERVER_INSTALL_DIR="${SERVER_INSTALL_DIR}"
export XDG_RUNTIME_DIR

XVFB_PID=""
RESOURCE_BELOW_MIN=false
RESOURCE_CPU_LIMIT="unknown"
RESOURCE_MEM_MIB="unknown"

is_true() {
  local value="${1:-}"
  case "${value,,}" in
    1 | true | yes | y | on) return 0 ;;
    *) return 1 ;;
  esac
}

print_minimum_requirements_hint() {
  echo "Recommendation: allocate at least ${MIN_CPU_CORES} CPU cores and 4 GiB RAM to the container." >&2
}

cleanup_xvfb() {
  if [[ -n "${XVFB_PID}" ]] && kill -0 "${XVFB_PID}" 2>/dev/null; then
    kill -TERM "${XVFB_PID}" 2>/dev/null || true
    wait "${XVFB_PID}" 2>/dev/null || true
  fi
}

cleanup_wine() {
  if [[ -x "${WINE_SERVER_BIN}" ]]; then
    "${WINE_SERVER_BIN}" -k >/dev/null 2>&1 || true
    "${WINE_SERVER_BIN}" -w >/dev/null 2>&1 || true
  fi
}

cleanup_runtime() {
  cleanup_wine
  cleanup_xvfb
}

start_xvfb() {
  export DISPLAY="${XVFB_DISPLAY}"
  export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-x11}"
  if is_true "${ACEVO_FORCE_SOFTWARE_RENDERING}"; then
    export PROTON_USE_WINED3D=1
    export LIBGL_ALWAYS_SOFTWARE=1
    export MESA_LOADER_DRIVER_OVERRIDE=llvmpipe
    export GALLIUM_DRIVER=llvmpipe
  fi
  "${XVFB_BIN}" "${XVFB_DISPLAY}" "${XVFB_SERVER_ARGS[@]}" >/dev/null 2>&1 &
  XVFB_PID=$!
  sleep 1
  if ! kill -0 "${XVFB_PID}" 2>/dev/null; then
    echo "ERROR: Failed to start Xvfb on display ${XVFB_DISPLAY}." >&2
    exit 1
  fi
}

run_gracefully() {
  local label="$1"
  shift

  "$@" &
  local child_pid=$!
  echo "Started ${label} (pid=${child_pid})"

  trap 'echo "Stopping ${label} (pid=${child_pid})"; kill -TERM "${child_pid}" 2>/dev/null || true' INT TERM

  set +e
  wait "${child_pid}"
  local exit_code=$?
  set -e

  trap - INT TERM
  echo "${label} exited with code ${exit_code}"
  return "${exit_code}"
}

detect_cpu_limit() {
  local host_cpus quota period
  host_cpus="$(getconf _NPROCESSORS_ONLN 2>/dev/null || nproc 2>/dev/null || echo 1)"

  if [[ -r /sys/fs/cgroup/cpu.max ]]; then
    read -r quota period < /sys/fs/cgroup/cpu.max || true
    if [[ -n "${quota:-}" && "${quota}" != "max" && "${period:-0}" =~ ^[0-9]+$ && "${period}" -gt 0 ]]; then
      awk -v q="${quota}" -v p="${period}" 'BEGIN { printf "%.2f", q / p }'
      return
    fi
  fi

  if [[ -r /sys/fs/cgroup/cpu/cpu.cfs_quota_us && -r /sys/fs/cgroup/cpu/cpu.cfs_period_us ]]; then
    quota="$(cat /sys/fs/cgroup/cpu/cpu.cfs_quota_us 2>/dev/null || echo -1)"
    period="$(cat /sys/fs/cgroup/cpu/cpu.cfs_period_us 2>/dev/null || echo 100000)"
    if [[ "${quota}" =~ ^-?[0-9]+$ && "${period}" =~ ^[0-9]+$ && "${quota}" -gt 0 && "${period}" -gt 0 ]]; then
      awk -v q="${quota}" -v p="${period}" 'BEGIN { printf "%.2f", q / p }'
      return
    fi
  fi

  echo "${host_cpus}"
}

detect_mem_limit_bytes() {
  local limit=""

  if [[ -r /sys/fs/cgroup/memory.max ]]; then
    limit="$(tr -d '\n' < /sys/fs/cgroup/memory.max)"
  elif [[ -r /sys/fs/cgroup/memory/memory.limit_in_bytes ]]; then
    limit="$(tr -d '\n' < /sys/fs/cgroup/memory/memory.limit_in_bytes)"
  fi

  if [[ -n "${limit}" && "${limit}" != "max" && "${limit}" =~ ^[0-9]+$ ]]; then
    if awk -v l="${limit}" 'BEGIN { exit !(l > 900000000000000000) }'; then
      limit=""
    fi
  else
    limit=""
  fi

  if [[ -z "${limit}" ]]; then
    limit="$(awk '/MemTotal:/ {printf "%.0f", $2 * 1024; exit}' /proc/meminfo 2>/dev/null || echo 0)"
  fi

  echo "${limit:-0}"
}

report_resource_limits() {
  local cpu_limit mem_bytes mem_mib
  cpu_limit="$(detect_cpu_limit)"
  mem_bytes="$(detect_mem_limit_bytes)"
  mem_mib="$(awk -v b="${mem_bytes}" 'BEGIN { printf "%.0f", b / 1024 / 1024 }')"

  RESOURCE_CPU_LIMIT="${cpu_limit}"
  RESOURCE_MEM_MIB="${mem_mib}"

  echo "Runtime resources detected: cpu_limit=${cpu_limit} mem_limit=${mem_mib} MiB"

  if ! awk -v c="${cpu_limit}" -v min="${MIN_CPU_CORES}" 'BEGIN { exit !(c >= min) }'; then
    RESOURCE_BELOW_MIN=true
  fi
  if [[ "${mem_bytes}" -lt "${MIN_MEM_BYTES}" ]]; then
    RESOURCE_BELOW_MIN=true
  fi

  if [[ "${RESOURCE_BELOW_MIN}" == "true" ]]; then
    echo "WARNING: Resource limits are below recommended minimum for AC EVO." >&2
    print_minimum_requirements_hint
  fi
}

configure_proton_runtime() {
  export WINEDLLOVERRIDES="${WINEDLLOVERRIDES:-winemenubuilder.exe=d}"
  export WINEDEBUG="${WINEDEBUG:--all}"
  export DXVK_LOG_LEVEL="${DXVK_LOG_LEVEL:-none}"
  export VKD3D_DEBUG="${VKD3D_DEBUG:-none}"
}

log_fingerprint() {
  local proton_version
  proton_version="$(head -n 1 "${PROTON_BIN%/*}/version" 2>/dev/null || true)"
  if [[ -z "${proton_version}" ]]; then
    proton_version="$("${PROTON_BIN}" --version 2>/dev/null | head -n 1 || true)"
  fi
  [[ -n "${proton_version}" ]] || proton_version="unknown"

  echo "Runtime fingerprint: proton='${proton_version}' app_id=${APP_ID} install_dir=${SERVER_INSTALL_DIR} display=${XVFB_DISPLAY}"
  echo "Runtime rendering: ACEVO_FORCE_SOFTWARE_RENDERING=${ACEVO_FORCE_SOFTWARE_RENDERING}"
}

run_payload_generator() {
  echo "Generating launch payload blobs from ENV ..."
  set +e
  python3 "${PAYLOAD_GENERATOR}" \
    --arguments-out "${ARGUMENTS_PATH}" \
    --server-out "${SERVER_PAYLOAD_PATH}" \
    --season-out "${SEASON_PAYLOAD_PATH}" \
    --report-out "${PAYLOAD_REPORT_PATH}"
  local generator_exit=$?
  set -e

  if [[ "${generator_exit}" -ne 0 ]]; then
    echo "ERROR: Launch payload generator failed with exit code ${generator_exit}." >&2
    exit "${generator_exit}"
  fi
}

prepare_wine_prefix() {
  local version_file="${STEAM_COMPAT_DATA_PATH}/version"
  local previous_version="unversioned"
  if [[ -s "${version_file}" ]]; then
    previous_version="$(< "${version_file}")"
  fi

  if [[ -f "${WINEPREFIX}/system.reg" && -f "${WINEPREFIX}/user.reg" ]]; then
    # runinprefix skips Proton prefix migrations. Let Proton check its own
    # version and refresh the existing prefix before launching the server.
    echo "Checking persisted Wine prefix (previous version: ${previous_version}) ..."
    if ! "${PROTON_BIN}" getcompatpath / >/dev/null; then
      echo "ERROR: Proton could not prepare the persisted Wine prefix." >&2
      return 1
    fi
  else
    echo "Preparing fresh/partial Wine prefix at ${WINEPREFIX} ..."
    if ! "${PROTON_BIN}" run wineboot -u > /tmp/acevo-wineboot.log 2>&1; then
      echo "ERROR: Proton wineboot failed." >&2
      tail -n 120 /tmp/acevo-wineboot.log >&2 || true
      return 1
    fi
  fi

  if [[ ! -s "${version_file}" || ! -s "${WINEPREFIX}/system.reg" || ! -s "${WINEPREFIX}/user.reg" ]]; then
    echo "ERROR: Proton prefix preparation did not produce the version and registry files." >&2
    return 1
  fi
  echo "Wine prefix ready: $(< "${version_file}") (previous: ${previous_version})"
}

# Prints the executable to start: a patched copy for server builds with the known
# AI traffic crash, otherwise the installed one.
select_dedicated_exe() {
  local installed="$1" selected=""
  if is_true "${ACEVO_TRAFFIC_CRASH_FIX}"; then
    selected="$(python3 "${SERVER_PATCHER}" "${installed}")" || selected=""
  else
    echo "Traffic crash fix: disabled by ACEVO_TRAFFIC_CRASH_FIX." >&2
  fi
  if [[ -z "${selected}" || ! -f "${selected}" ]]; then
    selected="${installed}"
  fi
  printf '%s\n' "${selected}"
}

print_crash_hint() {
  local exit_code="$1"
  local label="$2"

  if [[ "${exit_code}" -ne 0 && "${exit_code}" -ne 130 && "${exit_code}" -ne 143 ]]; then
    echo "ERROR: ${label} exited unexpectedly (code ${exit_code})." >&2
    print_minimum_requirements_hint
    echo "Detected resource limits: cpu=${RESOURCE_CPU_LIMIT} mem=${RESOURCE_MEM_MIB} MiB" >&2
  fi
}

run_dedicated_server() {
  local dedicated_dir="$1"
  local dedicated_name="$2"
  local dedicated_file="${3:-$2}"
  local started_at runtime_seconds dedicated_exit consecutive_failures=0

  while true; do
    started_at=${SECONDS}
    dedicated_exit=0
    (
      cd "${dedicated_dir}" || exit 1
      run_gracefully "${dedicated_name}" \
        "${PROTON_BIN}" runinprefix "./${dedicated_file}" \
        -log_debug=gameplay "${EXTRA_ARGS[@]}" \
        -serverconfig "${SERVER_PAYLOAD}" \
        -seasondefinition "${SEASON_PAYLOAD}"
    ) || dedicated_exit=$?

    if [[ "${dedicated_exit}" -eq 0 || "${dedicated_exit}" -eq 130 || "${dedicated_exit}" -eq 143 ]]; then
      return "${dedicated_exit}"
    fi
    runtime_seconds=$((SECONDS - started_at))
    if (( runtime_seconds >= SERVER_STABLE_RUN_SECONDS )); then
      consecutive_failures=0
      echo "Restarting ${dedicated_name} after ${runtime_seconds}s of runtime (exit ${dedicated_exit})." >&2
    else
      consecutive_failures=$((consecutive_failures + 1))
      if (( consecutive_failures >= MAX_SERVER_START_ATTEMPTS )); then
        return "${dedicated_exit}"
      fi
      echo "Retrying dedicated server start ($((consecutive_failures + 1))/${MAX_SERVER_START_ATTEMPTS}) after exit ${dedicated_exit}." >&2
    fi
    cleanup_runtime
    sleep "${SERVER_RETRY_DELAY_SECONDS}"
    start_xvfb
  done
}

if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
  return 0
fi

mkdir -p "${SERVER_INSTALL_DIR}"
mkdir -p "${COMPATDATA_ROOT}"
mkdir -p "${STEAM_COMPAT_DATA_PATH}"
mkdir -p "${WINEPREFIX}"
mkdir -p "${XDG_RUNTIME_DIR}"
chmod 700 "${XDG_RUNTIME_DIR}" 2>/dev/null || true

[[ -x "${PROTON_BIN}" ]] || {
  echo "ERROR: Proton launcher missing: ${PROTON_BIN}" >&2
  exit 1
}
[[ -x "${XVFB_BIN}" ]] || {
  echo "ERROR: Xvfb missing: ${XVFB_BIN}" >&2
  exit 1
}
[[ -f "${PAYLOAD_GENERATOR}" ]] || {
  echo "ERROR: Launch payload generator missing: ${PAYLOAD_GENERATOR}" >&2
  exit 1
}

ARGUMENTS_PATH="$(mktemp)"
trap 'cleanup_runtime; rm -f -- "${ARGUMENTS_PATH}"' EXIT

configure_proton_runtime
log_fingerprint
report_resource_limits

run_payload_generator

mapfile -d '' -t EXTRA_ARGS < "${ARGUMENTS_PATH}"
SERVER_PAYLOAD="$(< "${SERVER_PAYLOAD_PATH}")"
SEASON_PAYLOAD="$(< "${SEASON_PAYLOAD_PATH}")"
[[ -n "${SERVER_PAYLOAD}" ]] || {
  echo "ERROR: Empty server payload." >&2
  exit 1
}
[[ -n "${SEASON_PAYLOAD}" ]] || {
  echo "ERROR: Empty season payload." >&2
  exit 1
}

start_xvfb
prepare_wine_prefix

DEDICATED_EXE_PATH="$(find "${SERVER_INSTALL_DIR}" -type f -name "${DEDICATED_EXE_NAME}" | head -n 1 || true)"
if [[ -n "${DEDICATED_EXE_PATH}" ]]; then
  DEDICATED_EXE_DIR="$(dirname "${DEDICATED_EXE_PATH}")"
  DEDICATED_EXE_PATH="$(select_dedicated_exe "${DEDICATED_EXE_PATH}")"
  chmod +x "${DEDICATED_EXE_PATH}"
  echo "Starting dedicated server with Proton + Xvfb (${XVFB_DISPLAY}): ${DEDICATED_EXE_PATH}"

  set +e
  run_dedicated_server "${DEDICATED_EXE_DIR}" "${DEDICATED_EXE_NAME}" "${DEDICATED_EXE_PATH##*/}"
  dedicated_exit=$?
  set -e

  print_crash_hint "${dedicated_exit}" "AssettoCorsaEVOServer.exe"
  exit "${dedicated_exit}"
fi

LAUNCHER_EXE_PATH="$(find "${SERVER_INSTALL_DIR}" -type f -name "${LAUNCHER_EXE_NAME}" | head -n 1 || true)"
if [[ -n "${LAUNCHER_EXE_PATH}" ]]; then
  LAUNCHER_EXE_DIR="$(dirname "${LAUNCHER_EXE_PATH}")"
  chmod +x "${LAUNCHER_EXE_PATH}"
  echo "WARNING: '${DEDICATED_EXE_NAME}' not found. Falling back to '${LAUNCHER_EXE_NAME}'." >&2
  echo "Starting launcher with Proton: ${LAUNCHER_EXE_PATH}"

  set +e
  (
    cd "${LAUNCHER_EXE_DIR}"
    run_gracefully "ServerLauncher.exe" \
      "${PROTON_BIN}" runinprefix "./${LAUNCHER_EXE_NAME}"
  )
  launcher_exit=$?
  set -e

  print_crash_hint "${launcher_exit}" "ServerLauncher.exe"
  exit "${launcher_exit}"
fi

echo "ERROR: Could not find '${DEDICATED_EXE_NAME}' or '${LAUNCHER_EXE_NAME}' in '${SERVER_INSTALL_DIR}'." >&2
exit 1
