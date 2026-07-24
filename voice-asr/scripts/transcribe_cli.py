#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
transcribe_cli — 冒烟测试: 转写单个 WAV 文件, 打印 JSON 结果

用法:
  uv run python scripts/transcribe_cli.py <wav_path> [lang]

退出码: 0 成功; 1 转写失败; 2 参数错误
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asr_core import ASREngine  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    wav_path, lang = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "zh")
    if not Path(wav_path).is_file():
        print(f"file not found: {wav_path}", file=sys.stderr)
        return 2

    engine = ASREngine()
    engine.load()
    result = engine.transcribe(wav_path, lang)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
