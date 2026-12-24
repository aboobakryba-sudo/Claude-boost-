import importlib
import struct
import time
from dataclasses import dataclass
from typing import Any

from api.runtime_settings import RuntimeSettings


class LocalTranscriptionError(RuntimeError):
    pass


@dataclass(frozen=True)
class LocalTranscriptSegment:
    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class LocalTranscriptionResult:
    segments: list[LocalTranscriptSegment]
    latency_ms: float


class FasterWhisperTranscriber:
    def __init__(self, settings: RuntimeSettings, model: Any | None = None) -> None:
        self.settings = settings
        self._model = model

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            module = importlib.import_module("faster_whisper")
            whisper_model = getattr(module, "WhisperModel")
        except (ImportError, AttributeError) as error:
            raise LocalTranscriptionError(
                "La transcription locale nécessite l’extra Python faster-whisper"
            ) from error
        options: dict[str, Any] = {
            "device": self.settings.faster_whisper_device,
            "compute_type": self.settings.faster_whisper_compute_type,
        }
        if self.settings.faster_whisper_model_dir:
            options["download_root"] = self.settings.faster_whisper_model_dir
        try:
            self._model = whisper_model(self.settings.faster_whisper_model, **options)
        except Exception as error:
            raise LocalTranscriptionError(
                "Le modèle Whisper local ne peut pas être chargé"
            ) from error
        return self._model

    def transcribe(self, pcm: bytes, offset_s: float = 0.0) -> LocalTranscriptionResult:
        if not pcm or len(pcm) % 2:
            raise LocalTranscriptionError("Audio PCM 16 bits invalide")
        samples = [sample[0] / 32768.0 for sample in struct.iter_unpack("<h", pcm)]
        started = time.perf_counter()
        try:
            segments, _ = self._load_model().transcribe(
                samples,
                language="fr",
                beam_size=1,
                vad_filter=True,
            )
            result = [
                LocalTranscriptSegment(
                    text=segment.text.strip(),
                    start_s=offset_s + float(segment.start),
                    end_s=offset_s + float(segment.end),
                )
                for segment in segments
                if segment.text.strip()
            ]
        except LocalTranscriptionError:
            raise
        except Exception as error:
            raise LocalTranscriptionError("La transcription locale a échoué") from error
        return LocalTranscriptionResult(
            segments=result,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
