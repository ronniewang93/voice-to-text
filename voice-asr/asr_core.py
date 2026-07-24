# -*- coding: utf-8 -*-
"""
asr_core — FunASR (SenseVoiceSmall) 模型加载与转写核心逻辑

被 server.py (HTTP 服务) 与 scripts/transcribe_cli.py (CLI 冒烟测试) 共用。

模型:
  iic/SenseVoiceSmall (ModelScope), CPU 推理
  - 中英日韩粤多语种, 自带标点与 ITN (逆文本正则化)
  - 输出含 <|zh|><|HAPPY|><|Speech|> 等元标签, 需 rich_transcription_postprocess 清洗
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger("voice-asr")

DEFAULT_MODEL = "iic/SenseVoiceSmall"


@dataclass
class ASREngine:
    """FunASR AutoModel 封装。加载较慢(数秒), 务必常驻复用。"""

    model_name: str = DEFAULT_MODEL
    device: str = "cpu"
    _model: object = field(default=None, init=False, repr=False)

    def load(self) -> None:
        if self._model is not None:
            return
        t0 = time.time()
        logger.info("loading model: %s (device=%s) ...", self.model_name, self.device)
        from funasr import AutoModel

        self._model = AutoModel(
            model=self.model_name,
            model_revision="master",
            device=self.device,
            disable_update=True,
        )
        logger.info("model loaded in %.1fs", time.time() - t0)

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def transcribe(self, wav_path: str, language: str = "zh") -> dict:
        """转写 WAV 文件, 返回 {text, audio_ms, elapsed_ms}。"""
        if self._model is None:
            raise RuntimeError("model not loaded; call load() first")

        import soundfile as sf

        from funasr.utils.postprocess_utils import rich_transcription_postprocess

        info = sf.info(wav_path)
        audio_ms = int(info.duration * 1000)

        t0 = time.time()
        res = self._model.generate(
            input=wav_path,
            cache={},
            language=language,
            use_itn=True,
        )
        elapsed_ms = int((time.time() - t0) * 1000)

        raw = res[0]["text"] if res else ""
        text = rich_transcription_postprocess(raw).strip()
        return {"text": text, "audio_ms": audio_ms, "elapsed_ms": elapsed_ms, "raw": raw}
