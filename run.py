"""
LabelX — application entry point.

Usage:
    .venv\\Scripts\\python.exe run.py
    .venv\\Scripts\\python.exe run.py --workspace "D:\\My_Workspace"
"""
import sys
import argparse
import logging
from pathlib import Path

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont
from PyQt6.QtCore import Qt

from labelx.ui.main_window import MainWindow

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="LabelX - Multi-task Vision Labeler")
    parser.add_argument(
        "--workspace", "-w",
        type=str,
        default=None,
        help="Path to workspace directory (default: ~/LabelX_Workspace)",
    )
    args = parser.parse_args()

    # Enable high-DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("LabelX")
    app.setOrganizationName("LabelX")

    # Set default font
    font = QFont("Segoe UI", 13)
    app.setFont(font)

    ws_dir = Path(args.workspace) if args.workspace else None
    window = MainWindow(workspace_dir=ws_dir)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
