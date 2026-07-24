#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
voice-asr server — FunASR (SenseVoiceSmall) 本地 HTTP 转写服务

用途:
  常驻进程, 启动时预加载模型; 接收 WAV 音频字节流, 返回识别文本。
  仅供本机 127.0.0.1 调用 (pi voice-input 扩展)。

用法:
  uv run python server.py [--host 127.0.0.1] [--port 9877] [--model iic/SenseVoiceSmall] [--lang zh]

接口:
  GET  /health                  -> {"status":"ok","model":...,"loaded":true}
  POST /transcribe?lang=zh      body=WAV bytes -> {"text":...,"audio_ms":...,"elapsed_ms":...}

日志:
  logs/server-YYYYMMDD-HHMMSS.log (同时输出 stdout)

退出码:
  0 正常退出; 1 模型加载/端口绑定失败; 2 参数错误
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"


def setup_logging() -> logging.Logger:
    LOG_DIR.mkdir(exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    log_file = LOG_DIR / f"server-{ts}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )
    logger = logging.getLogger("voice-asr")
    logger.info("log file: %s", log_file)
    return logger


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="FunASR local HTTP transcribe service")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9877)
    p.add_argument("--model", default="iic/SenseVoiceSmall")
    p.add_argument("--lang", default="zh", help="默认识别语言: zh/en/yue/ja/ko/auto")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    logger = setup_logging()

    # 1. 预加载模型(慢, 必须先于端口监听, 保证 /health 可用时模型已就绪)
    from asr_core import ASREngine

    engine = ASREngine(model_name=args.model)
    try:
        engine.load()
    except Exception:
        logger.exception("model load failed")
        return 1

    app = FastAPI(title="voice-asr", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "model": args.model, "loaded": engine.loaded, "device": engine.device}

    @app.post("/transcribe")
    async def transcribe(request: Request, lang: str = Query(default=args.lang)):
        body = await request.body()
        if len(body) < 200:
            return JSONResponse({"error": "empty or too-short audio body"}, status_code=400)

        fd, wav_path = tempfile.mkstemp(prefix="voice-asr-", suffix=".wav")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(body)
            logger.info("transcribe start: %d bytes, lang=%s", len(body), lang)
            result = await asyncio.to_thread(engine.transcribe, wav_path, lang)
            logger.info(
                "transcribe done: audio=%dms elapsed=%dms text=%s",
                result["audio_ms"],
                result["elapsed_ms"],
                result["text"][:80],
            )
            return {k: result[k] for k in ("text", "audio_ms", "elapsed_ms")}
        except Exception as e:
            logger.exception("transcribe failed")
            return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=500)
        finally:
            try:
                os.unlink(wav_path)
            except OSError:
                pass

    # 3. 启动
    import uvicorn

    logger.info("serving on http://%s:%d", args.host, args.port)
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    except OSError as e:
        logger.error("bind failed: %s (端口被占用? 执行 scripts/stop.sh 或检查已有实例)", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
