#!/usr/bin/env bash
# =============================================================================
# test-transcribe.sh — 冒烟测试: ffmpeg 录音 N 秒 → FunASR 转写 → 打印结果
#
# 用法:   scripts/test-transcribe.sh [秒数=5] [设备=:1] [已有wav文件]
#         第 3 个参数传入已有 wav 时跳过录音 (用于无麦克风环境验证 ASR)
# 日志:   logs/test-YYYYMMDD-HHMMSS.log
# 依赖:   ffmpeg; 首次录音 macOS 会弹麦克风权限, 请允许
# 设备:   ffmpeg -f avfoundation -list_devices true -i "" 查看;
#         本机 [0] 可能是 iPhone 麦克风 (Continuity Camera), MacBook 麦克风通常为 :1
# 退出码: 0 成功; 1 录音/转写失败; 2 参数错误
# =============================================================================
set -Eeuo pipefail
trap 'echo "[ERR] line $LINENO" >&2' ERR

cd "$(dirname "$0")/.."
mkdir -p logs
LOG="logs/test-$(date +%Y%m%d-%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

SECS="${1:-5}"
DEVICE="${2:-:1}"
WAV_IN="${3:-}"
WAV="/tmp/voice-asr-test-$(date +%s).wav"

ts() { date -u +%Y-%m-%dT%H:%M:%SZ; }

if [[ -n "$WAV_IN" ]]; then
  WAV="$WAV_IN"
  echo "$(ts) [test] step 1/2 skip record, use existing: $WAV"
else
  echo "$(ts) [test] step 1/2 record ${SECS}s from avfoundation '${DEVICE}' -> $WAV"
  ffmpeg -hide_banner -loglevel error -f avfoundation -i "$DEVICE" -t "$SECS" -ar 16000 -ac 1 -y "$WAV"
  echo "$(ts) [test] record done, $(stat -f%z "$WAV") bytes"
fi

echo "$(ts) [test] step 2/2 transcribe"
uv run python scripts/transcribe_cli.py "$WAV" zh

echo "$(ts) [test] done"
echo "SUMMARY: ok=1 fail=0 skipped=0"
