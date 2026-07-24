# pi-extension — pi 语音输入扩展

[pi](https://pi.dev) 的语音输入扩展。按住 **Option ≥0.2 秒** 说话，松开后自动转写并填入输入框。

## 工作流

```
长按 Option → hotkey.py → POST /ptt/start → 本扩展 ffmpeg 录音 (状态栏 ● 录音中)
松开 Option → POST /ptt/stop → POST wav 到 voice-asr (9877) → 文本填入编辑器
```

默认**填入编辑器人工确认后回车发送**；`/voice auto` 可切换为自动发送。

## 安装

```bash
# 1. 把本目录复制为 pi 全局扩展
cp -r pi-extension ~/.pi/agent/extensions/voice-input
cd ~/.pi/agent/extensions/voice-input

# 2. 生成本地配置并按需修改
cp config.example.json config.json

# 3. 在 pi 中 /reload
```

## 命令

| 命令 | 说明 |
|---|---|
| `/voice` | 手动切换：开始录音 / 停止并转写（不用 hotkey 也能用） |
| `/voice auto` | 切换 autoSend（本次会话生效） |
| `/voice status` | 查看 ASR 服务/录音/配置状态 |

## 配置 `config.json`

| 键 | 默认 | 说明 |
|---|---|---|
| `asrUrl` | `http://127.0.0.1:9877` | voice-asr 服务地址 |
| `listenPort` | `9878` | 本扩展 HTTP 监听端口（hotkey 调用） |
| `autoSend` | `false` | true=转写后直接发送 |
| `language` | `zh` | 识别语言 zh/en/yue/ja/ko/auto |
| `audioDevice` | `":0"` | ffmpeg avfoundation 音频设备索引。**注意：iPhone Continuity Camera 可能把 iPhone 麦克风注册为 `:0`**，用 `ffmpeg -f avfoundation -list_devices true -i ""` 确认本机麦克风序号 |
| `autoStartService` | `true` | 会话启动时自动拉起 ASR 服务 |
| `serviceDir` | — | voice-asr 服务所在目录（clone 本仓库后的 `voice-asr/` 路径） |

## 依赖

- 后端服务：[`../voice-asr`](../voice-asr/README.md)（FunASR SenseVoiceSmall）
- `ffmpeg`（录音）
- hotkey 触发器需辅助功能权限，见 voice-asr README

## 注意

- 多个 pi 实例同时运行时，只有第一个能绑定 9878 端口，其余实例 hotkey 无效（`/voice` 仍可用）
- `setEditorText` 会替换编辑器现有内容——有未发送的草稿时先处理草稿
