#!/usr/bin/env bash
# =============================================================================
# download-models.sh — 预下载 FunASR 模型 (ModelScope → ~/.cache/modelscope)
#
# 用法:   scripts/download-models.sh [model_id]   默认 iic/SenseVoiceSmall
# 日志:   logs/download-YYYYMMDD-HHMMSS.log
# 幂等:   已下载则 ModelScope 自动跳过
# 退出码: 0 成功; 1 下载失败; 2 参数错误
# =============================================================================
set -Eeuo pipefail
trap 'echo "[ERR] line $LINENO" >&2' ERR

cd "$(dirname "$0")/.."
mkdir -p logs
LOG="logs/download-$(date +%Y%m%d-%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

MODEL="${1:-iic/SenseVoiceSmall}"
echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) [download-models] start model=$MODEL"

uv run python - "$MODEL" <<'EOF'
import sys, time
from modelscope.hub.snapshot_download import snapshot_download
t0 = time.time()
path = snapshot_download(sys.argv[1])
print(f"model ready at {path} ({time.time()-t0:.1f}s)")
EOF

echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) [download-models] done"
echo "SUMMARY: ok=1 fail=0 skipped=0"
