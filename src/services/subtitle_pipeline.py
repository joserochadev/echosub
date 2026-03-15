import os
import subprocess
import tempfile
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import whisper
from deep_translator import GoogleTranslator
from faster_whisper import WhisperModel
from moviepy import AudioFileClip, VideoFileClip

from config import PERFORMANCE_PROFILES, AppSettings
from models.subtitle import Segment, Subtitle, Word
from models.video import Video


@dataclass
class ProcessingProgress:
    """Informações de progresso do processamento"""

    stage: str
    progress: float  # 0.0 to 1.0
    message: str
    estimated_time_remaining: Optional[float] = None


@dataclass
class ProcessingResult:
    """Resultado do processamento"""

    subtitle_path: Path
    subtitle: Subtitle
    metrics: dict
    success: bool = True
    error: Optional[str] = None


class SubtitlePipeline:
    """Pipeline otimizado para geração de legendas"""

    def __init__(self, settings: AppSettings):
        self.settings = settings
        self.progress_callback: Optional[Callable[[ProcessingProgress], None]] = None
        self._whisper_model: Optional[WhisperModel] = None
        self._translator: Optional[GoogleTranslator] = None

    def set_progress_callback(
        self, callback: Callable[[ProcessingProgress], None]
    ) -> None:
        """Define callback para receber updates de progresso"""
        self.progress_callback = callback

    def _notify_progress(
        self, stage: str, progress: float, message: str, eta: Optional[float] = None
    ) -> None:
        """Notifica progresso se callback estiver definido"""
        if self.progress_callback:
            self.progress_callback(ProcessingProgress(stage, progress, message, eta))

    def _get_whisper_model(self) -> WhisperModel:
        """Carrega modelo Whisper sob demanda (singleton)"""
        if self._whisper_model is None:
            self._notify_progress(
                "initialization",
                0.1,
                f"Loading Whisper model: {self.settings.whisper_model}...",
            )

            self._whisper_model = WhisperModel(
                self.settings.whisper_model,
                device=self.settings.device,
                compute_type=self.settings.compute_type,
            )

        return self._whisper_model

    def _get_translator(self) -> GoogleTranslator:
        """Obtém tradutor sob demanda"""
        if self._translator is None:
            self._translator = GoogleTranslator(
                source="auto", target=self.settings.target_language
            )
        return self._translator

    def extract_audio(self, video: Video) -> Path:
        """Extrai áudio do vídeo de forma otimizada"""
        self._notify_progress("extraction", 0.2, "Extracting audio...")

        start_time = time.perf_counter()

        # Cria diretório temporário
        self.settings.temp_dir.mkdir(parents=True, exist_ok=True)
        audio_path = (
            self.settings.temp_dir / f"{video.info.name}.{self.settings.audio_format}"
        )

        num_threads = self.settings.num_threads or os.cpu_count() or 4

        try:
            with video.get_clip() as clip:
                if clip.audio is None:
                    raise ValueError("Video has no audio track")

                # Extrai áudio com configurações otimizadas
                clip.audio.write_audiofile(
                    str(audio_path),
                    bitrate=self.settings.audio_bitrate,
                    fps=16000,  # Whisper funciona melhor com 16kHz
                    nbytes=2,
                    codec="pcm_s16le",
                    ffmpeg_params=[
                        "-ac",
                        "1",  # Mono
                        "-threads",
                        str(num_threads),
                        "-preset",
                        "ultrafast",
                    ],
                    logger=None,  # Desativa logs do MoviePy
                )

            elapsed = time.perf_counter() - start_time
            self._notify_progress(
                "extraction", 0.3, f"Audio extracted in {elapsed:.1f}s"
            )

            return audio_path

        except Exception as e:
            raise IOError(f"Failed to extract audio: {e}")

    def transcribe_audio(self, audio_path: Path, video_duration: float) -> Subtitle:
        """Transcreve áudio usando OpenAI Whisper Python API"""

        self._notify_progress("transcription", 0.4, "Starting transcription...")

        start_time = time.perf_counter()
        segments_list = []
        segment_idx = 1
        converted_audio = None

        try:
            # PASSO 1: Converter áudio com ffmpeg
            # temp_dir = tempfile.gettempdir()
            # converted_audio = (
            #     Path(temp_dir) / f"whisper_converted_{int(time.time() * 1000)}.wav"
            # )

            # self._notify_progress("transcription", 0.35, "Converting audio format...")

            # ffmpeg_cmd = [
            #     "ffmpeg",
            #     "-i",
            #     str(audio_path),
            #     "-acodec",
            #     "pcm_s16le",
            #     "-ar",
            #     "16000",
            #     "-ac",
            #     "1",
            #     "-y",
            #     str(converted_audio),
            # ]

            # result = subprocess.run(
            #     ffmpeg_cmd, capture_output=True, text=True, timeout=300
            # )

            # if result.returncode != 0:
            #     raise RuntimeError(f"FFmpeg conversion failed: {result.stderr}")

            # PASSO 2: Carregar modelo Whisper
            self._notify_progress("transcription", 0.38, "Loading Whisper model...")
            model = whisper.load_model(
                "base", device="cpu"
            )  # Mude para "cpu" se sem GPU

            # PASSO 3: Transcrever
            self._notify_progress("transcription", 0.4, "Transcribing audio...")
            result = model.transcribe(
                str(audio_path), language=None, verbose=False  # Auto-detect
            )

            # PASSO 4: Processar segmentos
            for seg in result["segments"]:
                elapsed = time.perf_counter() - start_time
                start_time_seg = seg.get("start", 0)
                progress = 0.4 + (start_time_seg / video_duration) * 0.4
                eta = (
                    (elapsed / start_time_seg) * (video_duration - start_time_seg)
                    if start_time_seg > 0
                    else None
                )

                self._notify_progress(
                    "transcription",
                    progress,
                    f"Transcribing: {start_time_seg:.1f}s / {video_duration:.1f}s",
                    eta,
                )

                # Whisper Python API não fornece word-level timestamps por padrão
                # Mas podemos usar o texto inteiro como um "word"
                words = [
                    Word(
                        text=seg.get("text", "").strip(),
                        start=seg.get("start", 0),
                        end=seg.get("end", 0),
                        probability=1.0,
                    )
                ]

                segment = Segment(
                    index=segment_idx,
                    start=seg.get("start", 0),
                    end=seg.get("end", 0),
                    text=seg.get("text", "").strip(),
                    words=words,
                )

                segments_list.append(segment)
                segment_idx += 1

            language = result.get("language", "auto")

            self._notify_progress("transcription", 0.8, f"Transcription complete!")

            return Subtitle(
                segments=segments_list,
                language=language,
            )

        except Exception as e:
            msg = (
                str(e)
                .encode("utf-8", errors="replace")
                .decode("utf-8", errors="replace")
            )
            tb = traceback.format_exc()
            raise RuntimeError(f"Transcription failed: {msg}\n{tb}") from e

        finally:
            if converted_audio and converted_audio.exists():
                try:
                    converted_audio.unlink()
                except Exception as e:
                    self.logger.warning(f"Failed to clean up temp file: {e}")

    def translate_subtitle(self, subtitle: Subtitle) -> Subtitle:
        """Traduz legendas para o idioma alvo"""
        if not self.settings.enable_translation:
            return subtitle

        self._notify_progress("translation", 0.85, "Translating subtitles...")

        translator = self._get_translator()
        translated_segments = []

        total = len(subtitle.segments)
        for i, seg in enumerate(subtitle.segments):
            progress = 0.85 + (i / total) * 0.1  # 85% to 95%
            self._notify_progress(
                "translation", progress, f"Translating segment {i + 1}/{total}"
            )

            try:
                translated_text = translator.translate(seg.text)
                translated_seg = Segment(
                    index=seg.index,
                    start=seg.start,
                    end=seg.end,
                    text=translated_text,
                    words=seg.words,  # Mantém timestamps originais
                )
                translated_segments.append(translated_seg)
            except Exception as e:
                print(f"Translation warning for segment {i}: {e}")
                translated_segments.append(seg)  # Usa original se falhar

        return Subtitle(
            segments=translated_segments,
            language=self.settings.target_language,
            video_name=subtitle.video_name,
        )

    def process(self, video: Video) -> ProcessingResult:
        """Processa vídeo completo e gera legendas"""
        start_time = time.perf_counter()
        metrics = {
            "video_duration": video.info.duration,
            "video_size_mb": video.info.size_mb,
        }

        audio_path = None

        try:
            # 1. Extração de áudio (20-30%)
            audio_path = self.extract_audio(video)
            metrics["extraction_time"] = time.perf_counter() - start_time

            # 2. Transcrição (40-80%)
            transcription_start = time.perf_counter()
            subtitle = self.transcribe_audio(audio_path, video.info.duration or 0)
            metrics["transcription_time"] = time.perf_counter() - transcription_start
            subtitle.video_name = video.info.name

            # 3. Tradução (85-95%) - opcional
            if self.settings.enable_translation:
                translation_start = time.perf_counter()
                subtitle = self.translate_subtitle(subtitle)
                metrics["translation_time"] = time.perf_counter() - translation_start

            # 4. Salvar legendas (95-100%)
            self._notify_progress("saving", 0.95, "Saving subtitle file...")

            lang_suffix = (
                f"_{subtitle.language}" if self.settings.enable_translation else ""
            )
            subtitle_filename = (
                f"{video.info.name}{lang_suffix}.{self.settings.subtitle_format}"
            )
            subtitle_path = self.settings.output_dir / subtitle_filename

            subtitle.save(subtitle_path, self.settings.subtitle_format)

            # Métricas finais
            total_time = time.perf_counter() - start_time
            metrics["total_time"] = total_time
            metrics["rtf"] = (
                metrics["transcription_time"] / video.info.duration
                if video.info.duration
                else 0
            )
            metrics["segments_count"] = len(subtitle)
            metrics["words_count"] = subtitle.word_count

            self._notify_progress("complete", 1.0, "Subtitle generated successfully!")

            return ProcessingResult(
                subtitle_path=subtitle_path,
                subtitle=subtitle,
                metrics=metrics,
                success=True,
            )

        except Exception as e:
            return ProcessingResult(
                subtitle_path=Path(),
                subtitle=Subtitle(segments=[]),
                metrics=metrics,
                success=False,
                error=str(e),
            )

        finally:
            # Limpeza
            if audio_path and audio_path.exists():
                try:
                    audio_path.unlink()
                except:
                    pass

    def cleanup(self) -> None:
        """Limpa recursos"""
        self._whisper_model = None
        self._translator = None
