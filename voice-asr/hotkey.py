#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hotkey — 长按 Option (>=0.2s) 触发 pi 语音输入 (push-to-talk)

原理:
  pynput 全局监听键盘。Option 按下后启动 0.2s 计时器, 期间未松开且未按其它键
  (避免劫持 Option+方向键等组合键) 则判定为"长按", POST /ptt/start 给 pi 扩展;
  松开 Option 时若已在录音, POST /ptt/stop (停止+转写+填入编辑器)。

  --mode toggle 时: 每次"长按"翻转 开始/停止, 松手不停止。

  仅在指定前台应用 (--frontmost, 默认按 TERM_PROGRAM 推断终端) 激活时触发,
  防止在其它 App 里误触。

权限:
  macOS 需在 系统设置 → 隐私与安全性 → 辅助功能 (或 输入监听) 中允许终端 App。

用法:
  uv run python hotkey.py [--url http://127.0.0.1:9878] [--hold 0.2]
                          [--mode hold|toggle] [--frontmost Ghostty] [--dry-run]

日志:
  logs/hotkey-YYYYMMDD-HHMMSS.log (同时输出 stdout)

退出码:
  0 正常退出; 1 监听启动失败(多为权限问题); 2 参数错误
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"

# TERM_PROGRAM -> macOS 前台进程名 (用于 --frontmost 自动推断)
TERM_PROGRAM_MAP = {
    "iTerm.app": "iterm2",
    "Apple_Terminal": "terminal",
    "ghostty": "ghostty",
    "WezTerm": "wezterm",
    "vscode": "code",
    "WarpTerminal": "warp",
    "Alacritty": "alacritty",
    "kitty": "kitty",
}

logger = logging.getLogger("voice-hotkey")


def setup_logging() -> None:
    LOG_DIR.mkdir(exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    log_file = LOG_DIR / f"hotkey-{ts}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )
    logger.info("log file: %s", log_file)


def frontmost_app() -> str:
    """获取当前前台 App 进程名 (小写)。失败返回空串。"""
    try:
        r = subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'],
            capture_output=True, text=True, timeout=2,
        )
        return r.stdout.strip().lower()
    except Exception:
        return ""


class PTTTrigger:
    def __init__(self, url: str, hold: float, mode: str, frontmost: str | None, dry_run: bool):
        self.url = url.rstrip("/")
        self.hold = hold
        self.mode = mode
        self.frontmost = frontmost.lower() if frontmost else None
        self.dry_run = dry_run

        self.alt_down = False
        self.ptt_active = False
        self.timer: threading.Timer | None = None
        self.lock = threading.Lock()
        self._last_conn_err = 0.0

    # ---- actions ----
    def _frontmost_ok(self) -> bool:
        if not self.frontmost:
            return True
        ok = self.frontmost in frontmost_app()
        if not ok:
            logger.info("skip: terminal not frontmost")
        return ok

    def _post(self, path: str, timeout: float) -> bool:
        if self.dry_run:
            logger.info("[dry-run] POST %s%s", self.url, path)
            return True
        try:
            r = requests.post(self.url + path, timeout=timeout)
            logger.info("POST %s -> %d %s", path, r.status_code, r.text[:120])
            return r.ok
        except requests.RequestException as e:
            now = time.time()
            if now - self._last_conn_err > 10:  # 限流: 同类错误 10s 打一条
                logger.warning("POST %s failed: %s (pi 未运行或扩展未加载?)", path, e)
                self._last_conn_err = now
            return False

    def ptt_start(self) -> None:
        if not self._frontmost_ok():
            return
        if self._post("/ptt/start", timeout=5):
            self.ptt_active = True
            logger.info("PTT start (recording)")

    def ptt_stop(self) -> None:
        # stop 会等待转写完成, 超时给足
        if self._post("/ptt/stop", timeout=90):
            logger.info("PTT stop (transcribed)")
        self.ptt_active = False

    # ---- key events ----
    def on_alt_press(self) -> None:
        with self.lock:
            if self.alt_down:
                return
            self.alt_down = True
            self._cancel_timer_locked()
            self.timer = threading.Timer(self.hold, self._on_hold_fired)
            self.timer.daemon = True
            self.timer.start()

    def _on_hold_fired(self) -> None:
        with self.lock:
            if not self.alt_down:
                return
        logger.info("long-press detected (>=%.2fs)", self.hold)
        if self.mode == "hold":
            self.ptt_start()
        else:  # toggle
            if self.ptt_active:
                self.ptt_stop()
            else:
                self.ptt_start()

    def on_alt_release(self) -> None:
        with self.lock:
            self.alt_down = False
            self._cancel_timer_locked()
            active = self.ptt_active
        if self.mode == "hold" and active:
            self.ptt_stop()

    def on_other_key(self) -> None:
        # Option 作为修饰键的组合键 (如 Option+Left 词跳转): 取消长按判定
        with self.lock:
            self._cancel_timer_locked()

    def _cancel_timer_locked(self) -> None:
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None


def main() -> int:
    p = argparse.ArgumentParser(description="Long-press Option PTT trigger for pi voice input")
    p.add_argument("--url", default="http://127.0.0.1:9878", help="pi voice-input 扩展监听地址")
    p.add_argument("--hold", type=float, default=0.2, help="长按阈值(秒)")
    p.add_argument("--mode", choices=["hold", "toggle"], default="hold")
    p.add_argument("--frontmost", default=None, help="仅在该前台 App 激活时触发; 默认按 TERM_PROGRAM 推断")
    p.add_argument("--dry-run", action="store_true", help="只打日志, 不真正 POST")
    args = p.parse_args()

    setup_logging()

    frontmost = args.frontmost
    if frontmost is None:
        frontmost = TERM_PROGRAM_MAP.get(os.environ.get("TERM_PROGRAM", ""))
        if frontmost:
            logger.info("frontmost inferred from TERM_PROGRAM: %s", frontmost)
        else:
            logger.info("no frontmost restriction (TERM_PROGRAM=%r unknown)", os.environ.get("TERM_PROGRAM"))

    trigger = PTTTrigger(args.url, args.hold, args.mode, frontmost, args.dry_run)

    from pynput import keyboard

    alt_keys = {keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r}

    def on_press(key):
        if key in alt_keys:
            trigger.on_alt_press()
        else:
            trigger.on_other_key()

    def on_release(key):
        if key in alt_keys:
            trigger.on_alt_release()

    logger.info("listening: hold Option >=%.2fs (%s mode) -> %s", args.hold, args.mode, args.url)
    try:
        with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
            listener.join()
    except KeyboardInterrupt:
        logger.info("stopped by user")
        return 0
    except Exception as e:
        logger.error("listener failed: %s", e)
        logger.error("macOS 需要在 系统设置→隐私与安全性→辅助功能/输入监听 中允许终端 App")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
