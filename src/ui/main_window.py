from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import (
    SUPPORTED_LANGUAGES,
    SUPPORTED_VIDEO_FORMATS,
    AppSettings,
    SubtitleFormat,
    WhisperModelSize,
)
from models.video import Video
from services.subtitle_pipeline import (
    ProcessingProgress,
    ProcessingResult,
    SubtitlePipeline,
)


class ProcessingWorker(QThread):
    """Worker thread para processar vídeo sem travar a UI"""

    progress_updated = Signal(ProcessingProgress)
    processing_complete = Signal(ProcessingResult)
    error_occurred = Signal(str)

    def __init__(self, video_path: Path, settings: AppSettings):
        super().__init__()
        self.video_path = video_path
        self.settings = settings
        self._is_running = True

    def run(self):
        """Executa o processamento em background"""
        try:
            # Carrega vídeo
            video = Video(self.video_path)

            # Cria pipeline com callback de progresso
            pipeline = SubtitlePipeline(self.settings)
            pipeline.set_progress_callback(self.progress_updated.emit)

            # Processa
            result = pipeline.process(video)

            # Cleanup
            video.close()
            pipeline.cleanup()

            if result.success:
                self.processing_complete.emit(result)
            else:
                self.error_occurred.emit(result.error or "Unknown error")

        except Exception as e:
            self.error_occurred.emit(str(e))

    def stop(self):
        """Para o processamento"""
        self._is_running = False


class MainWindow(QMainWindow):
    """Janela principal do EchoSub"""

    def __init__(self):
        super().__init__()
        self.settings = AppSettings()
        self.worker: Optional[ProcessingWorker] = None
        self.video_info: Optional[Video] = None

        self.setup_ui()
        self.setup_styles()

    def setup_ui(self):
        """Configura a interface"""
        self.setWindowTitle("EchoSub - Subtitle Generator")
        self.setMinimumSize(self.settings.window_width, self.settings.window_height)

        # Widget central
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # Título
        title = QLabel("🎬 EchoSub")
        title.setFont(QFont("Arial", 24, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title)

        # Seção de entrada de vídeo
        self.create_video_input_section(main_layout)

        # Seção de configurações
        self.create_settings_section(main_layout)

        # Seção de saída
        self.create_output_section(main_layout)

        # Barra de progresso
        self.create_progress_section(main_layout)

        # Botões de ação
        self.create_action_buttons(main_layout)

        # Log de status
        self.create_log_section(main_layout)

        main_layout.addStretch()

    def create_video_input_section(self, parent_layout):
        """Cria seção de seleção de vídeo"""
        group = QGroupBox("📁 Input Video")
        layout = QVBoxLayout()

        # Campo de path + botão
        input_layout = QHBoxLayout()

        self.video_path_input = QLineEdit()
        self.video_path_input.setPlaceholderText("Select a video file...")
        self.video_path_input.setReadOnly(True)
        input_layout.addWidget(self.video_path_input)

        self.browse_button = QPushButton("Browse")
        self.browse_button.setFixedWidth(100)
        self.browse_button.setCursor(Qt.PointingHandCursor)
        self.browse_button.clicked.connect(self.browse_video)
        input_layout.addWidget(self.browse_button)

        layout.addLayout(input_layout)

        # Informações do vídeo
        self.video_info_label = QLabel("No video selected")
        self.video_info_label.setStyleSheet("color: #888; font-size: 12px;")
        layout.addWidget(self.video_info_label)

        group.setLayout(layout)
        parent_layout.addWidget(group)

    def create_settings_section(self, parent_layout):
        """Cria seção de configurações"""
        group = QGroupBox("⚙️ Settings")
        layout = QFormLayout()
        layout.setSpacing(10)

        # Modelo Whisper
        self.model_combo = QComboBox()
        self.model_combo.addItems([m.value for m in WhisperModelSize])
        self.model_combo.setCurrentText(self.settings.whisper_model)
        self.model_combo.setCursor(Qt.PointingHandCursor)
        layout.addRow("Whisper Model:", self.model_combo)

        # Formato de legenda
        self.format_combo = QComboBox()
        self.format_combo.addItems([f.value for f in SubtitleFormat])
        self.format_combo.setCurrentText(self.settings.subtitle_format)
        self.format_combo.setCursor(Qt.PointingHandCursor)
        layout.addRow("Subtitle Format:", self.format_combo)

        # Tradução
        translation_layout = QHBoxLayout()
        self.enable_translation_checkbox = QCheckBox("Enable Translation")
        self.enable_translation_checkbox.setChecked(self.settings.enable_translation)
        self.enable_translation_checkbox.stateChanged.connect(self.toggle_translation)
        translation_layout.addWidget(self.enable_translation_checkbox)

        self.language_combo = QComboBox()
        for code, name in SUPPORTED_LANGUAGES.items():
            self.language_combo.addItem(f"{name} ({code})", code)
        self.language_combo.setCurrentText(self.settings.target_language)
        self.language_combo.setEnabled(self.settings.enable_translation)
        self.language_combo.setCursor(Qt.PointingHandCursor)
        translation_layout.addWidget(self.language_combo)

        layout.addRow("Translation:", translation_layout)

        group.setLayout(layout)
        parent_layout.addWidget(group)

    def create_output_section(self, parent_layout):
        """Cria seção de saída"""
        group = QGroupBox("💾 Output")
        layout = QHBoxLayout()

        self.output_path_input = QLineEdit()
        self.output_path_input.setText(str(self.settings.output_dir))
        self.output_path_input.setReadOnly(True)
        layout.addWidget(self.output_path_input)

        self.output_browse_button = QPushButton("Browse")
        self.output_browse_button.setFixedWidth(100)
        self.output_browse_button.setCursor(Qt.PointingHandCursor)
        self.output_browse_button.clicked.connect(self.browse_output)
        layout.addWidget(self.output_browse_button)

        group.setLayout(layout)
        parent_layout.addWidget(group)

    def create_progress_section(self, parent_layout):
        """Cria seção de progresso"""
        group = QGroupBox("📊 Progress")
        layout = QVBoxLayout()

        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Ready to process")
        self.status_label.setStyleSheet("color: #888; font-size: 12px;")
        layout.addWidget(self.status_label)

        # ETA
        self.eta_label = QLabel("")
        self.eta_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self.eta_label)

        group.setLayout(layout)
        parent_layout.addWidget(group)

    def create_action_buttons(self, parent_layout):
        """Cria botões de ação"""
        layout = QHBoxLayout()

        self.generate_button = QPushButton("🚀 Generate Subtitle")
        self.generate_button.setFixedHeight(45)
        self.generate_button.setFont(QFont("Arial", 12, QFont.Bold))
        self.generate_button.setCursor(Qt.PointingHandCursor)
        self.generate_button.clicked.connect(self.generate_subtitle)
        layout.addWidget(self.generate_button)

        self.cancel_button = QPushButton("❌ Cancel")
        self.cancel_button.setFixedHeight(45)
        self.cancel_button.setFixedWidth(120)
        self.cancel_button.setEnabled(False)
        self.cancel_button.setCursor(Qt.PointingHandCursor)
        self.cancel_button.clicked.connect(self.cancel_processing)
        layout.addWidget(self.cancel_button)

        parent_layout.addLayout(layout)

    def create_log_section(self, parent_layout):
        """Cria seção de log"""
        group = QGroupBox("📝 Log")
        layout = QVBoxLayout()

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(150)
        self.log_text.setStyleSheet(
            "background-color: #1e1e1e; color: #d4d4d4; font-family: 'Consolas', monospace;"
        )
        layout.addWidget(self.log_text)

        group.setLayout(layout)
        parent_layout.addWidget(group)

    def setup_styles(self):
        """Aplica estilos à interface"""
        self.setStyleSheet(
            """
            QMainWindow {
                background-color: #2b2b2b;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #444;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 10px;
                color: #e0e0e0;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QLabel {
                color: #e0e0e0;
            }
            QLineEdit {
                padding: 8px;
                border: 2px solid #444;
                border-radius: 6px;
                background-color: #3a3a3a;
                color: #e0e0e0;
                font-size: 13px;
            }
            QComboBox {
                padding: 8px;
                border: 2px solid #444;
                border-radius: 6px;
                background-color: #3a3a3a;
                color: #e0e0e0;
                font-size: 13px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: url(down_arrow.png);
            }
            QPushButton {
                background-color: #9370DB;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #7A5DC7;
            }
            QPushButton:pressed {
                background-color: #6B4DB5;
            }
            QPushButton:disabled {
                background-color: #555;
                color: #888;
            }
            QProgressBar {
                border: 2px solid #444;
                border-radius: 6px;
                background-color: #3a3a3a;
                text-align: center;
                color: white;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #9370DB;
                border-radius: 4px;
            }
            QCheckBox {
                color: #e0e0e0;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #444;
                border-radius: 4px;
                background-color: #3a3a3a;
            }
            QCheckBox::indicator:checked {
                background-color: #9370DB;
                border-color: #9370DB;
            }
        """
        )

    def browse_video(self):
        """Abre diálogo para selecionar vídeo"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Video File",
            str(Path.home()),
            f"Video Files ({' '.join(['*' + ext for ext in SUPPORTED_VIDEO_FORMATS])})",
        )

        if file_path:
            self.video_path_input.setText(file_path)
            self.load_video_info(Path(file_path))

    def load_video_info(self, path: Path):
        """Carrega e exibe informações do vídeo"""
        try:
            self.video_info = Video(path)
            info = self.video_info.info

            duration_str = self.format_duration(info.duration or 0)
            size_str = f"{info.size_mb:.1f} MB"
            strategy = info.recommended_strategy.value

            info_text = (
                f"📊 Duration: {duration_str} | Size: {size_str} | "
                f"Resolution: {info.resolution[0]}x{info.resolution[1]} | "
                f"Strategy: {strategy}"
            )

            self.video_info_label.setText(info_text)
            self.video_info_label.setStyleSheet("color: #9370DB; font-size: 12px;")
            self.log(f"Video loaded: {info.name}{info.format}")

        except Exception as e:
            self.video_info_label.setText(f"❌ Error: {str(e)}")
            self.video_info_label.setStyleSheet("color: #ff5555; font-size: 12px;")
            self.log(f"Error loading video: {e}", error=True)

    def browse_output(self):
        """Abre diálogo para selecionar pasta de saída"""
        folder_path = QFileDialog.getExistingDirectory(
            self, "Select Output Folder", str(self.settings.output_dir)
        )

        if folder_path:
            self.output_path_input.setText(folder_path)
            self.settings.output_dir = Path(folder_path)

    def toggle_translation(self, state):
        """Habilita/desabilita tradução"""
        enabled = state == Qt.Checked
        self.language_combo.setEnabled(enabled)
        self.settings.enable_translation = enabled

    def generate_subtitle(self):
        """Inicia geração de legenda"""
        video_path = self.video_path_input.text()

        if not video_path:
            QMessageBox.warning(
                self, "No Video Selected", "Please select a video file first."
            )
            return

        # Atualiza settings
        self.settings.whisper_model = self.model_combo.currentText()
        self.settings.subtitle_format = self.format_combo.currentText()
        self.settings.target_language = self.language_combo.currentData()

        # Desabilita controles
        self.set_processing_mode(True)

        # Inicia worker
        self.worker = ProcessingWorker(Path(video_path), self.settings)
        self.worker.progress_updated.connect(self.update_progress)
        self.worker.processing_complete.connect(self.processing_finished)
        self.worker.error_occurred.connect(self.processing_error)
        self.worker.start()

        self.log("🚀 Starting subtitle generation...")

    def cancel_processing(self):
        """Cancela processamento"""
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait()
            self.log("⚠️ Processing cancelled by user", warning=True)
            self.set_processing_mode(False)

    def update_progress(self, progress: ProcessingProgress):
        """Atualiza barra de progresso"""
        percentage = int(progress.progress * 100)
        self.progress_bar.setValue(percentage)
        self.status_label.setText(progress.message)

        if progress.estimated_time_remaining:
            eta_str = self.format_duration(progress.estimated_time_remaining)
            self.eta_label.setText(f"⏱️ ETA: {eta_str}")
        else:
            self.eta_label.setText("")

        self.log(f"[{progress.stage}] {progress.message}")

    def processing_finished(self, result: ProcessingResult):
        """Processamento finalizado com sucesso"""
        self.set_processing_mode(False)

        metrics = result.metrics
        duration = self.format_duration(metrics.get("video_duration", 0))
        total_time = self.format_duration(metrics.get("total_time", 0))
        rtf = metrics.get("rtf", 0)

        message = (
            f"✅ Subtitle generated successfully!\n\n"
            f"📁 Saved to: {result.subtitle_path}\n\n"
            f"📊 Metrics:\n"
            f"  • Video Duration: {duration}\n"
            f"  • Processing Time: {total_time}\n"
            f"  • Real-Time Factor: {rtf:.2f}x\n"
            f"  • Segments: {metrics.get('segments_count', 0)}\n"
            f"  • Words: {metrics.get('words_count', 0)}"
        )

        self.log("✅ Processing completed successfully!")

        QMessageBox.information(self, "Success", message)

        # Reset
        self.progress_bar.setValue(0)
        self.status_label.setText("Ready to process")
        self.eta_label.setText("")

    def processing_error(self, error: str):
        """Erro no processamento"""
        self.set_processing_mode(False)
        self.log(f"❌ Error: {error}", error=True)

        QMessageBox.critical(
            self, "Processing Error", f"An error occurred during processing:\n\n{error}"
        )

        self.progress_bar.setValue(0)
        self.status_label.setText("Error occurred")

    def set_processing_mode(self, processing: bool):
        """Habilita/desabilita controles durante processamento"""
        self.browse_button.setEnabled(not processing)
        self.output_browse_button.setEnabled(not processing)
        self.model_combo.setEnabled(not processing)
        self.format_combo.setEnabled(not processing)
        self.enable_translation_checkbox.setEnabled(not processing)
        self.language_combo.setEnabled(
            not processing and self.settings.enable_translation
        )
        self.generate_button.setEnabled(not processing)
        self.cancel_button.setEnabled(processing)

    def log(self, message: str, error: bool = False, warning: bool = False):
        """Adiciona mensagem ao log"""
        if error:
            color = "#ff5555"
        elif warning:
            color = "#ffaa55"
        else:
            color = "#50fa7b"

        self.log_text.append(f'<span style="color: {color};">{message}</span>')

        # Auto-scroll
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    @staticmethod
    def format_duration(seconds: float) -> str:
        """Formata duração em formato legível"""
        seconds = int(seconds)
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        if hours > 0:
            return f"{hours}h {minutes}m {seconds}s"
        elif minutes > 0:
            return f"{minutes}m {seconds}s"
        else:
            return f"{seconds}s"
