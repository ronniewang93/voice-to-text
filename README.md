# voice-to-text

按住 **Option** 说话，松开出字——macOS 本地语音输入，零 API 成本，录音不出本机。

> Push-to-talk voice input for macOS. Hold **Option ≥0.2s**, speak, release — transcribed text lands in your editor. 100% local ASR (FunASR SenseVoiceSmall on CPU), no API keys, audio never leaves your machine.

## 这是什么

一套为终端 AI 编程助手 [pi](https://pi.dev) 打造的语音输入系统，也可以单独作为本地 ASR 服务使用：

```
长按 Option → hotkey.py 检测到 → pi 扩展 ffmpeg 录音 (状态栏 ● 录音中)
松开 Option → WAV 送到本地 FunASR 服务 → 文本填入 pi 输入框 → 人工确认回车
```

- **识别引擎**：FunASR `iic/SenseVoiceSmall`（中英日韩粤，自带标点与 ITN——说"百分之五十"输出"50%"）
- **完全本地**：模型 CPU 推理，不依赖任何云端 ASR API
- **快**：9.5s 音频转写约 0.6s（Apple Silicon，RTF≈0.065）
- **防误触**：长按阈值 0.2s、组合键自动取消、仅终端前台时触发
- **安全设计**：识别结果先填入编辑器人工确认，不直接发送（可开 `autoSend`）

## 仓库结构

| 目录 | 说明 |
|---|---|
| [`voice-asr/`](voice-asr/README.md) | FunASR 本地 ASR 服务（FastAPI）+ 长按 Option 热键触发器 |
| [`pi-extension/`](pi-extension/README.md) | pi 扩展：录音控制、状态显示、转写结果填入编辑器 |

两个组件通过本机 HTTP 解耦（ASR 服务 `127.0.0.1:9877`，扩展监听 `127.0.0.1:9878`），可以独立使用：

- 只要语音识别能力 → 用 `voice-asr/`，`POST /transcribe` 即可
- 要在 pi 里按住说话 → 两个都装

## 快速开始

环境要求：macOS（Apple Silicon 实测）、[uv](https://docs.astral.sh/uv/)、ffmpeg（`brew install ffmpeg`）。

```bash
git clone https://github.com/ronniewang93/voice-to-text.git
cd voice-to-text/voice-asr

uv sync                       # 安装依赖（uv 自动管理 Python 3.11）
scripts/download-models.sh    # 下载模型（约 1GB）
scripts/test-transcribe.sh 5  # 冒烟测试：录 5 秒，应打印识别文本
scripts/start.sh --with-hotkey
```

然后安装 pi 扩展并 `/reload`：

```bash
cp -r ../pi-extension ~/.pi/agent/extensions/voice-input
cd ~/.pi/agent/extensions/voice-input
cp config.example.json config.json   # 按需修改（录音设备、serviceDir 等）
```

详细文档：[`voice-asr/README.md`](voice-asr/README.md) · [`pi-extension/README.md`](pi-extension/README.md)

## macOS 权限（首次必配）

1. **麦克风**：首次录音时允许终端 App
2. **辅助功能 / 输入监听**：hotkey 全局监听 Option 键需要，授权后重启 hotkey

## 常见问题

**录音是空的？** 检查 `audioDevice` 配置。iPhone 的 Continuity Camera 可能把 iPhone 麦克风注册为 `:0`，用 `ffmpeg -f avfoundation -list_devices true -i ""` 找到本机麦克风的真实序号。

**按 Option 没反应？** ① 确认 hotkey 进程在跑（`scripts/start.sh --with-hotkey`）② 确认终端已授辅助功能权限并重启了 hotkey ③ `tail` 一下 `voice-asr/logs/hotkey-*.log` 看有没有按键事件。

## Roadmap

- [ ] 通用粘贴模式（转写后模拟 Cmd+V，任意 App 输入框可用）
- [ ] 流式识别（边说边出字）
- [ ] TTS 朗读回复（全双工对话）

## License

[MIT](LICENSE)
