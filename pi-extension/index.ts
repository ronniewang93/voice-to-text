/**
 * voice-input — pi 语音输入扩展 (FunASR 后端)
 *
 * 触发方式:
 *   1. 外部 hotkey.py 长按 Option >=0.2s -> POST 127.0.0.1:9878/ptt/{start,stop}
 *   2. /voice 命令手动切换 录音/停止+转写
 *
 * 流程: 录音 (ffmpeg avfoundation) -> POST wav 到 voice-asr 服务 (127.0.0.1:9877)
 *       -> 文本填入编辑器 (默认) 或直接发送 (config.autoSend=true / /voice auto)
 *
 * 配置: 同目录 config.json
 *   audioDevice 默认 ":1" (本机 MacBook 麦克风; ":0" 可能是 iPhone Continuity Camera,
 *   用 `ffmpeg -f avfoundation -list_devices true -i ""` 确认)
 */
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";

interface VoiceConfig {
  asrUrl: string;
  listenHost: string;
  listenPort: number;
  autoSend: boolean;
  language: string;
  audioDevice: string;
  autoStartService: boolean;
  serviceDir: string;
}

const DEFAULTS: VoiceConfig = {
  asrUrl: "http://127.0.0.1:9877",
  listenHost: "127.0.0.1",
  listenPort: 9878,
  autoSend: false,
  language: "zh",
  audioDevice: ":1",
  autoStartService: true,
  serviceDir: "~/.pi/agent/voice-asr",
};

interface Session {
  ctx: ExtensionContext;
  cfg: VoiceConfig;
  server: http.Server | null;
  ffmpeg: ChildProcess | null;
  ffmpegStderr: string;
  wavPath: string | null;
  busy: boolean; // 正在转写
}

function expandHome(p: string): string {
  return p.startsWith("~") ? path.join(os.homedir(), p.slice(1)) : p;
}

function loadConfig(): VoiceConfig {
  const cfgPath = path.join(__dirname, "config.json");
  try {
    const raw = JSON.parse(fs.readFileSync(cfgPath, "utf8"));
    return { ...DEFAULTS, ...raw, serviceDir: expandHome(raw.serviceDir ?? DEFAULTS.serviceDir) };
  } catch {
    return { ...DEFAULTS, serviceDir: expandHome(DEFAULTS.serviceDir) };
  }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function (pi: ExtensionAPI) {
  let session: Session | null = null;

  async function pingAsr(cfg: VoiceConfig): Promise<boolean> {
    try {
      const r = await fetch(`${cfg.asrUrl}/health`, { signal: AbortSignal.timeout(2000) });
      return r.ok;
    } catch {
      return false;
    }
  }

  async function ensureAsrReady(s: Session): Promise<boolean> {
    if (await pingAsr(s.cfg)) return true;
    if (!s.cfg.autoStartService) {
      s.ctx.ui.notify(`语音服务未运行: bash ${s.cfg.serviceDir}/scripts/start.sh`, "warning");
      return false;
    }
    s.ctx.ui.notify("语音识别服务启动中(首次需加载模型)…", "info");
    const script = path.join(s.cfg.serviceDir, "scripts", "start.sh");
    const child = spawn("bash", [script, "--server-only"], { detached: true, stdio: "ignore" });
    const code = await new Promise<number>((resolve) => {
      child.on("exit", (c) => resolve(c ?? 1));
      child.on("error", () => resolve(1));
    });
    if (code === 0 && (await pingAsr(s.cfg))) {
      s.ctx.ui.notify("语音识别服务已就绪", "info");
      return true;
    }
    s.ctx.ui.notify(`语音服务启动失败, 查看 ${s.cfg.serviceDir}/logs/`, "error");
    return false;
  }

  function startRecording(s: Session): { ok: boolean; reason?: string } {
    if (s.ffmpeg) return { ok: false, reason: "already recording" };
    if (s.busy) return { ok: false, reason: "transcribing" };

    s.wavPath = path.join(os.tmpdir(), `pi-voice-${Date.now()}.wav`);
    s.ffmpegStderr = "";
    const proc = spawn("ffmpeg", [
      "-hide_banner", "-loglevel", "error",
      "-f", "avfoundation", "-i", s.cfg.audioDevice,
      "-ar", "16000", "-ac", "1", "-y", s.wavPath,
    ]);
    proc.stderr?.on("data", (d) => {
      s.ffmpegStderr = (s.ffmpegStderr + String(d)).slice(-2000);
    });
    proc.on("error", (e) => {
      s.ctx.ui.notify(`ffmpeg 启动失败: ${e.message}`, "error");
      s.ffmpeg = null;
    });
    s.ffmpeg = proc;
    s.ctx.ui.setStatus("voice", s.ctx.ui.theme.fg("error", "● 录音中… (松开 Option 停止)"));
    return { ok: true };
  }

  async function stopRecording(s: Session): Promise<string | null> {
    const proc = s.ffmpeg;
    if (!proc || !s.wavPath) return null;
    s.ffmpeg = null;
    await new Promise<void>((resolve) => {
      const timer = setTimeout(() => { proc.kill("SIGKILL"); resolve(); }, 3000);
      proc.once("exit", () => { clearTimeout(timer); resolve(); });
      proc.kill("SIGINT");
    });
    const wav = s.wavPath;
    s.wavPath = null;
    try {
      if (fs.statSync(wav).size < 1000) { fs.unlinkSync(wav); return null; } // 过短/空录音
    } catch { return null; }
    return wav;
  }

  async function transcribe(s: Session, wavPath: string): Promise<string> {
    const buf = fs.readFileSync(wavPath);
    const r = await fetch(`${s.cfg.asrUrl}/transcribe?lang=${encodeURIComponent(s.cfg.language)}`, {
      method: "POST",
      headers: { "Content-Type": "audio/wav" },
      body: new Uint8Array(buf),
      signal: AbortSignal.timeout(90_000),
    });
    const json = (await r.json()) as { text?: string; error?: string; elapsed_ms?: number };
    if (!r.ok) throw new Error(json.error ?? `HTTP ${r.status}`);
    return (json.text ?? "").trim();
  }

  async function stopAndTranscribe(s: Session): Promise<{ ok: boolean; text?: string; reason?: string }> {
    const wav = await stopRecording(s);
    s.ctx.ui.setStatus("voice", undefined);
    if (!wav) return { ok: false, reason: "no recording" };

    s.busy = true;
    s.ctx.ui.setStatus("voice", s.ctx.ui.theme.fg("accent", "⏳ 转写中…"));
    try {
      if (!(await ensureAsrReady(s))) return { ok: false, reason: "asr unavailable" };
      const text = await transcribe(s, wav);
      if (!text) {
        s.ctx.ui.notify("未识别到语音内容", "warning");
        return { ok: false, reason: "empty" };
      }
      if (s.cfg.autoSend) {
        pi.sendUserMessage(text);
      } else {
        s.ctx.ui.setEditorText(text);
      }
      return { ok: true, text };
    } catch (e) {
      s.ctx.ui.notify(`转写失败: ${e instanceof Error ? e.message : e}`, "error");
      return { ok: false, reason: String(e) };
    } finally {
      s.busy = false;
      s.ctx.ui.setStatus("voice", undefined);
      try { fs.unlinkSync(wav); } catch { /* ignore */ }
    }
  }

  function json(res: http.ServerResponse, code: number, obj: unknown) {
    res.writeHead(code, { "Content-Type": "application/json" });
    res.end(JSON.stringify(obj));
  }

  function startListener(s: Session) {
    const server = http.createServer(async (req, res) => {
      try {
        if (req.method === "GET" && req.url === "/state") {
          return json(res, 200, { recording: !!s.ffmpeg, busy: s.busy, autoSend: s.cfg.autoSend });
        }
        if (req.method === "POST" && req.url === "/ptt/start") {
          if (!(await ensureAsrReady(s))) return json(res, 503, { ok: false, reason: "asr unavailable" });
          const r = startRecording(s);
          return json(res, r.ok ? 200 : 409, r);
        }
        if (req.method === "POST" && req.url === "/ptt/stop") {
          const r = await stopAndTranscribe(s);
          return json(res, r.ok ? 200 : 400, r);
        }
        json(res, 404, { error: "not found" });
      } catch (e) {
        json(res, 500, { error: String(e) });
      }
    });
    server.on("error", (e: NodeJS.ErrnoException) => {
      if (e.code === "EADDRINUSE") {
        s.ctx.ui.notify(`voice-input: 端口 ${s.cfg.listenPort} 被占用(另一个 pi 实例?), hotkey 将无效`, "warning");
      } else {
        s.ctx.ui.notify(`voice-input 监听失败: ${e.message}`, "error");
      }
    });
    server.listen(s.cfg.listenPort, s.cfg.listenHost);
    s.server = server;
  }

  pi.on("session_start", async (_event, ctx) => {
    if (ctx.mode !== "tui") return;
    const cfg = loadConfig();
    const s: Session = { ctx, cfg, server: null, ffmpeg: null, ffmpegStderr: "", wavPath: null, busy: false };
    session = s;
    startListener(s);
    // 后台预热 ASR 服务 (不阻塞会话启动)
    void ensureAsrReady(s);
  });

  pi.on("session_shutdown", async () => {
    const s = session;
    session = null;
    if (!s) return;
    if (s.ffmpeg) s.ffmpeg.kill("SIGKILL");
    s.server?.close();
  });

  pi.registerCommand("voice", {
    description: "语音输入: /voice 开始或停止录音并转写; /voice auto 切换自动发送; /voice status 查看状态",
    handler: async (args, ctx) => {
      const s = session;
      if (!s) { ctx.ui.notify("voice-input 未初始化(非 TUI 模式?)", "error"); return; }

      const sub = (args ?? "").trim();
      if (sub === "auto") {
        s.cfg.autoSend = !s.cfg.autoSend;
        ctx.ui.notify(`autoSend = ${s.cfg.autoSend} (本次会话生效, 持久化请改 config.json)`, "info");
        return;
      }
      if (sub === "status") {
        const asr = await pingAsr(s.cfg);
        ctx.ui.notify(
          `ASR服务: ${asr ? "运行中" : "未运行"} | 录音: ${s.ffmpeg ? "是" : "否"} | autoSend: ${s.cfg.autoSend} | 设备: ${s.cfg.audioDevice} | 监听: ${s.cfg.listenPort}`,
          "info",
        );
        return;
      }
      // 默认: 手动切换
      if (s.ffmpeg) {
        await stopAndTranscribe(s);
      } else {
        if (!(await ensureAsrReady(s))) return;
        const r = startRecording(s);
        if (!r.ok) ctx.ui.notify(`无法开始录音: ${r.reason}`, "warning");
      }
    },
  });
}
