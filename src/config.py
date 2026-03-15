from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class WhisperModelSize(str, Enum):
    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    TURBO = "turbo"


class ProcessingStrategy(str, Enum):
    MEMORY_EFFICIENT = "memory_efficient"  # Para vídeos grandes
    BALANCED = "balanced"  # Padrão
    FAST = "fast"  # Para vídeos pequenos


class SubtitleFormat(str, Enum):
    SRT = "srt"
    VTT = "vtt"
    ASS = "ass"


class AppSettings(BaseModel):
    # Paths
    output_dir: Path = Field(default_factory=lambda: Path.home() / "Downloads")
    temp_dir: Path = Field(default_factory=lambda: Path("temp"))

    # Whisper config
    whisper_model: WhisperModelSize = WhisperModelSize.BASE
    device: str = "cpu"
    compute_type: str = "int8"

    # Processing config
    processing_strategy: ProcessingStrategy = ProcessingStrategy.BALANCED
    max_memory_mb: int = 2048  # Limite de memória para processamento
    chunk_duration: int = 300  # Segundos por chunk para vídeos grandes

    # Audio extraction
    audio_bitrate: str = "128k"
    audio_format: str = "wav"
    num_threads: Optional[int] = None  # None = auto-detect

    # Subtitle config
    subtitle_format: SubtitleFormat = SubtitleFormat.SRT
    max_chars_per_line: int = 42
    max_lines: int = 2

    # Translation
    enable_translation: bool = False
    target_language: str = "pt"  # Código ISO 639-1

    # UI
    window_width: int = 800
    window_height: int = 600
    theme: str = "dark"

    class Config:
        use_enum_values = True


# Mapeamento de idiomas suportados
SUPPORTED_LANGUAGES = {
    "pt": "Português",
    "en": "English",
    "es": "Español",
    "fr": "Français",
    "de": "Deutsch",
    "it": "Italiano",
    "ja": "日本語",
    "ko": "한국어",
    "zh-CN": "中文 (简体)",
    "zh-TW": "中文 (繁體)",
    "ru": "Русский",
    "ar": "العربية",
    "hi": "हिन्दी",
}

# Formatos de vídeo suportados
SUPPORTED_VIDEO_FORMATS = [".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv"]

# Performance profiles
PERFORMANCE_PROFILES = {
    ProcessingStrategy.MEMORY_EFFICIENT: {
        "chunk_size": 180,  # 3 minutos
        "batch_size": 1,
        "buffer_size": 512,
    },
    ProcessingStrategy.BALANCED: {
        "chunk_size": 300,  # 5 minutos
        "batch_size": 2,
        "buffer_size": 1024,
    },
    ProcessingStrategy.FAST: {
        "chunk_size": 600,  # 10 minutos
        "batch_size": 4,
        "buffer_size": 2048,
    },
}
