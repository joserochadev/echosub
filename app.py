import locale
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["LC_ALL"] = "C.UTF-8"
os.environ["LANG"] = "C.UTF-8"

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

# Adiciona src ao path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.ui.main_window import MainWindow


def main():
    """Função principal da aplicação"""

    # Configurações de High DPI
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    # Cria aplicação
    app = QApplication(sys.argv)
    app.setApplicationName("EchoSub")
    app.setApplicationVersion("0.2.0")
    app.setOrganizationName("EchoSub")
    app.setDesktopFileName("EchoSub")

    # Cria e mostra janela principal
    window = MainWindow()
    window.show()

    # Inicia loop de eventos
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
