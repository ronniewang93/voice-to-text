#!/usr/bin/env bash
# =============================================================================
# stop.sh — 停止 voice-asr 服务与 hotkey 触发器
#
# 用法:   scripts/stop.sh
# 日志:   logs/stop-YYYYMMDD-HHMMSS.log
# 退出码: 0 成功 (含本就未运行的情况)
# =============================================================================
set -Eeuo pipefail
trap 'echo "[ERR] line $LINENO" >&2' ERR

cd "$(dirname "$0")/.."
mkdir -p logs
LOG="logs/stop-$(date +%Y%m%d-%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }
STOPPED=0

for pat in "voice-asr.*server.py" "voice-asr.*hotkey.py"; do
  if pgrep -f "$pat" >/dev/null 2>&1; then
    pkill -f "$pat"
    # 等待进程真正退出, 避免 start.sh 健康检查命中垂死进程
    for i in $(seq 1 10); do
      pgrep -f "$pat" >/dev/null 2>&1 || break
      sleep 0.5
    done
    pgrep -f "$pat" >/dev/null 2>&1 && pkill -9 -f "$pat" || true
    echo "$(ts) [stop] killed: $pat"
    STOPPED=$((STOPPED+1))
  else
    echo "$(ts) [stop] not running, skip: $pat"
  fi
done

echo "$(ts) [stop] done"
echo "SUMMARY: ok=$STOPPED fail=0 skipped=$((2-STOPPED))"
