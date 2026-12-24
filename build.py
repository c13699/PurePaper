"""一键打包 PurePaper 为 Windows 独立免安装可执行程序 (.exe).

用法:
    python -m pip install pyinstaller
    python build.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def generate_ico(ico_path: Path) -> Path:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PIL import Image
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import QApplication

    from purepaper.ui.icons import create_app_icon

    app = QApplication.instance() or QApplication([])
    icon = create_app_icon()
    pm = icon.pixmap(256, 256)

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pm.save(buf, "PNG")
    raw_png = bytes(buf.data())
    buf.close()

    with Image.open(BytesIO(raw_png)) as img:
        img.save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    return ico_path


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("未检测到 PyInstaller，请先运行：python -m pip install pyinstaller")
        return 1

    build_dir = ROOT / "build"
    build_dir.mkdir(exist_ok=True)
    ico_path = generate_ico(build_dir / "purepaper.ico")

    excludes = [
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtSql",
        "PySide6.QtTest",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--name",
        "PurePaper",
        "--icon",
        str(ico_path),
    ]
    for mod in excludes:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(ROOT / "main.py"))

    print("开始打包 PurePaper.exe …")
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode == 0:
        print(f"\n打包完成！可执行文件位于：{ROOT / 'dist' / 'PurePaper.exe'}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
