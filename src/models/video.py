from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from moviepy import VideoFileClip

from config import SUPPORTED_VIDEO_FORMATS, ProcessingStrategy


@dataclass
class VideoInfo:
    """Informações básicas do vídeo sem carregar o arquivo completo"""

    path: Path
    name: str
    format: str
    size_bytes: int
    duration: Optional[float] = None
    fps: Optional[float] = None
    resolution: Optional[tuple[int, int]] = None
    has_audio: bool = True

    @property
    def size_mb(self) -> float:
        return self.size_bytes / (1024 * 1024)

    @property
    def is_large(self) -> bool:
        """Vídeo é considerado grande se > 500MB ou > 30min"""
        return self.size_mb > 500 or (self.duration or 0) > 1800

    @property
    def recommended_strategy(self) -> ProcessingStrategy:
        """Recomenda estratégia baseada no tamanho do vídeo"""
        if self.is_large:
            return ProcessingStrategy.MEMORY_EFFICIENT
        elif self.size_mb < 100 and (self.duration or 0) < 600:
            return ProcessingStrategy.FAST
        return ProcessingStrategy.BALANCED


class Video:
    """Classe principal de vídeo com lazy loading"""

    def __init__(self, video_path: Path):
        self._validate_path(video_path)
        self._path = video_path
        self._clip: Optional[VideoFileClip] = None
        self._info: Optional[VideoInfo] = None

    def _validate_path(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"Video file not found: {path}")

        if path.suffix.lower() not in SUPPORTED_VIDEO_FORMATS:
            raise ValueError(
                f"Unsupported video format: {path.suffix}. "
                f"Supported: {', '.join(SUPPORTED_VIDEO_FORMATS)}"
            )

    @property
    def info(self) -> VideoInfo:
        """Carrega informações básicas sem abrir o vídeo completo"""
        if self._info is None:
            self._info = self._load_info()
        return self._info

    def _load_info(self) -> VideoInfo:
        """Carrega metadados do vídeo de forma eficiente"""
        try:
            # Abre o vídeo apenas para pegar metadados
            with VideoFileClip(str(self._path)) as clip:
                return VideoInfo(
                    path=self._path,
                    name=self._path.stem,
                    format=self._path.suffix,
                    size_bytes=self._path.stat().st_size,
                    duration=clip.duration,
                    fps=clip.fps,
                    resolution=(clip.w, clip.h) if clip.w and clip.h else None,
                    has_audio=clip.audio is not None,
                )
        except Exception as e:
            raise IOError(f"Failed to load video metadata: {e}")

    def get_clip(self) -> VideoFileClip:
        """Obtém o clip do vídeo (carrega sob demanda)"""
        if self._clip is None:
            self._clip = VideoFileClip(str(self._path))
        return self._clip

    def close(self) -> None:
        """Fecha o clip e libera memória"""
        if self._clip is not None:
            self._clip.close()
            self._clip = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def __str__(self) -> str:
        return f"Video({self.info.name}{self.info.format})"

    def __repr__(self) -> str:
        return f"Video(path={self._path}, duration={self.info.duration}s)"
