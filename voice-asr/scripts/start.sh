#!/usr/bin/env bash
# =============================================================================
# start.sh — 启动 voice-asr 服务 (+ 可选 hotkey 长按 Option 触发器)
#
# 用法:   scripts/start.sh [--server-only] [--with-hotkey]
#           默认: 只启动 ASR 服务 (hotkey 需先授辅助功能权限, 建议手动启动一次)
#           --with-hotkey: 同时后台启动 hotkey.py
# 日志:   logs/start-YYYYMMDD-HHMMSS.log; 服务/hotkey 各有独立日志
# 幂等:   已在运行则跳过 (服务按 /health 判断, hotkey 按 pgrep 判断)
# 退出码: 0 成功/已运行; 1 启动失败或健康检查超时
# =============================================================================
set -Eeuo pipefail
trap 'echo "[ERR] line $LINENO" >&2' ERR

cd "$(dirname "$0")/.."
mkdir -p logs
LOG="logs/start-$(date +%Y%m%d-%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

ASR_URL="http://127.0.0.1:9877"
WITH_HOTKEY=0
[[ "${1:-}" == "--with-hotkey" ]] && WITH_HOTKEY=1
[[ "${1:-}" == "--server-only" ]] && WITH_HOTKEY=0

ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# ---- step 1: ASR 服务 ----
echo "$(ts) [start] step 1/2 check ASR service $ASR_URL"
if curl -fsS --max-time 2 "$ASR_URL/health" >/dev/null 2>&1; then
  echo "$(ts) [start] ASR service already running, skip"
else
  echo "$(ts) [start] spawning server (nohup, model load takes seconds)..."
  nohup uv run python server.py >/dev/null 2>&1 &
  for i in $(seq 1 90); do
    sleep 1
    if curl -fsS --max-time 2 "$ASR_URL/health" >/dev/null 2>&1; then
      echo "$(ts) [start] ASR service healthy after ${i}s"
      break
    fi
    [[ $i -eq 90 ]] && { echo "$(ts) [start] ERROR: health check timeout (see logs/server-*.log)"; exit 1; }
  done
fi

# ---- step 2: hotkey 触发器 ----
if [[ $WITH_HOTKEY -eq 1 ]]; then
  echo "$(ts) [start] step 2/2 check hotkey listener"
  if pgrep -f "voice-asr.*hotkey.py" >/dev/null 2>&1; then
    echo "$(ts) [start] hotkey already running, skip"
  else
    nohup uv run python hotkey.py >/dev/null 2>&1 &
    sleep 2
    pgrep -f "voice-asr.*hotkey.py" >/dev/null 2>&1 \
      && echo "$(ts) [start] hotkey started" \
      || { echo "$(ts) [start] ERROR: hotkey failed (辅助功能权限? 见 logs/hotkey-*.log)"; exit 1; }
  fi
else
  echo "$(ts) [start] step 2/2 hotkey skipped (use --with-hotkey to enable)"
fi

echo "$(ts) [start] done"
echo "SUMMARY: ok=1 fail=0 skipped=0"
