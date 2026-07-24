# voice-asr — FunASR 本地语音识别服务

语音输入的后端。基于 FunASR `iic/SenseVoiceSmall`（CPU 推理，自带标点/ITN），完全本地运行，录音不出本机。

## 组件

| 文件 | 说明 |
|---|---|
| `server.py` | FastAPI 常驻服务，`127.0.0.1:9877`：`GET /health`、`POST /transcribe?lang=zh`（body=WAV 字节） |
| `hotkey.py` | 长按 Option ≥0.2s 触发 PTT：POST 到 pi 扩展 `127.0.0.1:9878/ptt/{start,stop}` |
| `asr_core.py` | 模型加载/转写共用逻辑 |
| `scripts/start.sh` | 幂等启动服务（`--with-hotkey` 同时启动 hotkey） |
| `scripts/stop.sh` | 停止服务与 hotkey |
| `scripts/test-transcribe.sh` | 冒烟测试：录音 N 秒 → 转写 |
| `scripts/download-models.sh` | 预下载模型（ModelScope） |

## 安装与启动

```bash
cd voice-asr
uv sync                          # 安装依赖（uv 自动管理 Python 3.11）
scripts/download-models.sh       # 预下载模型（约 1GB，ModelScope）
scripts/test-transcribe.sh 5     # 冒烟测试：录 5 秒说话，应打印识别文本
scripts/start.sh --with-hotkey   # 启动服务 + hotkey 触发器
```

## 日常使用

```bash
scripts/start.sh --with-hotkey   # 启动全部
scripts/stop.sh                  # 停止全部
```

配合 [pi 扩展](../pi-extension/README.md) 使用时，扩展会在会话启动时自动拉起 `server.py`（config.autoStartService=true），hotkey 需手动启动一次以完成权限授权。

## macOS 权限（首次）

1. **麦克风**：首次录音时系统弹窗，允许你的终端 App（Ghostty / iTerm2 / Terminal 等）。
2. **辅助功能 / 输入监听**：首次运行 hotkey.py 时，系统设置 → 隐私与安全性 → 辅助功能（或输入监听）→ 允许终端 App，然后重启 hotkey。

## hotkey 参数

```bash
uv run python hotkey.py --help
  --hold 0.2          长按阈值（秒）
  --mode hold|toggle  hold=按住说话松手转写(默认); toggle=长按开始再长按停止
  --frontmost Ghostty 仅指定前台 App 时触发(默认按 TERM_PROGRAM 自动推断终端)
  --dry-run           只打日志不 POST（调试用）
```

防误触设计：
- Option 按下后阈值内若按了其它键（如 Option+方向键跳词），取消长按判定
- 仅当终端 App 在前台时才触发，切到其它 App 长按 Option 不会误录

## 日志

`logs/` 下按时间戳分文件（本地生成，已 gitignore）：`server-*.log` / `hotkey-*.log` / `start-*.log` / `test-*.log`

## 性能参考（Apple Silicon CPU）

9.5s 音频转写约 0.6s（RTF≈0.065）。模型首次加载约 4~8s，常驻内存后仅推理耗时。

## 环境

[uv](https://docs.astral.sh/uv/) 管理，Python 3.11（pin），不污染全局 Python。依赖见 `pyproject.toml`。
