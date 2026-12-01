"""
VafaSoft Image Optimizer Pro - Main Entry Point
Handles full GUI workspace mode as well as silent CLI profile mode
with a floating system-tray progress toast notification.
"""

from __future__ import annotations
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

# Ensure package roots are on sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from PySide6.QtCore import QLockFile, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget
)

from core.batch_worker import determine_output_path
from core.compressor import compress_image
from core.image_loader import is_supported_file, load_image
from core.profile_manager import ProfileManager
from core.stats_manager import StatsManager
from ui.i18n_manager import I18nManager
from ui.main_window import MainWindow


class FloatingToastNotification(QWidget):
    """
    Sleek floating progress/toast notification displayed near the Windows system tray
    during silent right-click context menu compression.
    """

    def __init__(self, title: str, message: str, total_files: int = 1):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(390, 120)

        self.total_files = total_files
        self.current_count = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Card container
        self.card = QFrame(self)
        self.card.setObjectName("toastCard")
        self.card.setStyleSheet("""
            QFrame#toastCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1E293B, stop:1 #0F172A);
                border: 1px solid #38BDF8;
                border-radius: 10px;
                padding: 12px 16px;
            }
            QLabel {
                color: #F8FAFC;
                border: none;
                background: transparent;
                padding: 0px;
            }
        """)
        c_layout = QVBoxLayout(self.card)
        c_layout.setSpacing(6)

        # Top row: title & badge
        top_row = QHBoxLayout()
        self.lbl_title = QLabel(title, self.card)
        self.lbl_title.setStyleSheet("font-weight: bold; font-size: 13px; color: #38BDF8;")
        top_row.addWidget(self.lbl_title)
        top_row.addStretch()

        self.lbl_counter = QLabel(f"0 / {total_files}", self.card)
        self.lbl_counter.setStyleSheet("font-size: 11px; color: #94A3B8;")
        top_row.addWidget(self.lbl_counter)
        c_layout.addLayout(top_row)

        # Message
        self.lbl_msg = QLabel(message, self.card)
        self.lbl_msg.setStyleSheet("font-size: 12px; color: #E2E8F0;")
        self.lbl_msg.setWordWrap(True)
        c_layout.addWidget(self.lbl_msg)

        # Progress bar
        self.progress_bar = QProgressBar(self.card)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setMaximum(total_files)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: none;
                background-color: #334155;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background-color: #38BDF8;
                border-radius: 4px;
            }
        """)
        c_layout.addWidget(self.progress_bar)

        layout.addWidget(self.card)
        self._position_near_tray()

    def _position_near_tray(self) -> None:
        """Positions the toast at the bottom-right corner above the Windows taskbar."""
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.right() - self.width() - 20
            y = geo.bottom() - self.height() - 20
            self.move(QPoint(x, y))

    def update_progress(self, current: int, msg: str) -> None:
        self.current_count = current
        self.progress_bar.setValue(current)
        self.lbl_counter.setText(f"{current} / {self.total_files}")
        self.lbl_msg.setText(msg)
        QApplication.processEvents()

    def show_completed(self, summary: str, auto_exit_ms: int = 2500, quit_app: bool = False) -> None:
        self.progress_bar.setValue(self.total_files)
        self.lbl_counter.setText(f"{self.total_files} / {self.total_files}")
        self.lbl_msg.setText(summary)
        self.card.setStyleSheet("""
            QFrame#toastCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #132E27, stop:1 #061914);
                border: 1px solid #10B981;
                border-radius: 10px;
                padding: 12px 16px;
            }
            QLabel {
                color: #F8FAFC;
                border: none;
                background: transparent;
                padding: 0px;
            }
        """)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: none;
                background-color: #1E3A2F;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background-color: #10B981;
                border-radius: 4px;
            }
        """)
        self.lbl_title.setStyleSheet("font-weight: bold; font-size: 13px; color: #10B981; border: none; background: transparent;")
        QApplication.processEvents()

        def _finish():
            self.close()
            if quit_app:
                app = QApplication.instance()
                if app is not None:
                    app.quit()

        QTimer.singleShot(auto_exit_ms, _finish)


GUI_IPC_SERVER = "VafaSoft_Image_Optimizer_GUI_IPC"
CLI_IPC_SERVER = "VafaSoft_Image_Optimizer_CLI_IPC"


def _acquire_single_instance_or_forward(server_name: str, payload: dict) -> Optional[QLocalServer]:
    """
    Ensures only one instance handles simultaneous Explorer multi-file launches.
    If an existing instance is running, forwards `payload` over QLocalSocket and returns None.
    Otherwise starts and returns a listening QLocalServer.
    """
    lock_path = str(Path(tempfile.gettempdir()) / f"{server_name}.lock")
    lock = QLockFile(lock_path)
    lock.setStaleLockTime(5000)
    lock.lock()
    try:
        sock = QLocalSocket()
        sock.connectToServer(server_name)
        if sock.waitForConnected(250):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            sock.write(data)
            sock.waitForBytesWritten(1000)
            sock.disconnectFromServer()
            return None

        QLocalServer.removeServer(server_name)
        server = QLocalServer()
        if server.listen(server_name):
            return server
        return None
    finally:
        lock.unlock()


def _read_ipc_payloads(server: QLocalServer) -> List[dict]:
    """Reads all pending JSON payloads from incoming IPC socket connections."""
    payloads: List[dict] = []
    while server.hasPendingConnections():
        client = server.nextPendingConnection()
        if client is None:
            continue
        if client.bytesAvailable() == 0:
            client.waitForReadyRead(200)
        raw = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
        client.disconnectFromServer()
        if raw:
            try:
                payloads.append(json.loads(raw))
            except Exception:
                pass
    return payloads


def _collect_supported_paths(file_paths: List[str]) -> List[Path]:
    valid_paths: List[Path] = []
    for fp in file_paths:
        p = Path(fp)
        if p.is_file() and is_supported_file(p):
            valid_paths.append(p)
        elif p.is_dir():
            for root, _, files in os.walk(p):
                for f in files:
                    sub_p = Path(root) / f
                    if is_supported_file(sub_p):
                        valid_paths.append(sub_p)
    return valid_paths


def run_headless_profile(profile_name: str, file_paths: List[str], auto_exit_ms: int = 2500) -> None:
    """
    Executes fast silent batch optimization using a TOML profile
    and displays a floating tray notification. Coalesces simultaneous
    multi-file Explorer launches into a single batch toast.
    """
    app = QApplication.instance() or QApplication(sys.argv)

    server = _acquire_single_instance_or_forward(
        CLI_IPC_SERVER,
        {"profile": profile_name, "files": file_paths},
    )
    if server is None:
        return

    i18n = I18nManager.instance()
    i18n.apply_layout_direction()
    app.setStyleSheet(i18n.get_stylesheet())

    pm = ProfileManager()
    profile = pm.get_profile(profile_name)
    if profile is None:
        server.close()
        print(f"Error: Profile '{profile_name}' not found.", file=sys.stderr)
        return

    valid_paths: List[Path] = _collect_supported_paths(file_paths)
    seen_paths = {str(p.resolve()) for p in valid_paths}

    def _drain_ipc_files() -> None:
        for payload in _read_ipc_payloads(server):
            for p in _collect_supported_paths(payload.get("files", [])):
                rp = str(p.resolve())
                if rp not in seen_paths:
                    seen_paths.add(rp)
                    valid_paths.append(p)

    # Brief 120ms window to collect simultaneous Explorer-spawned files
    QTimer.singleShot(120, lambda: None)
    app.processEvents()
    _drain_ipc_files()

    if not valid_paths:
        server.close()
        return

    toast = FloatingToastNotification(
        title=i18n.t("toast.headless_title", default="VafaSoft Quick Optimizer"),
        message=f"Starting optimization with {profile.get('name', profile_name)}...",
        total_files=len(valid_paths)
    )
    toast.show()
    QApplication.processEvents()

    mode = int(profile.get("mode", 1))
    output_rules = {
        "output_mode": profile.get("output_mode", "source_suffix"),
        "suffix": profile.get("suffix", "_opt"),
        "custom_dir": profile.get("custom_dir", ""),
        "create_backup": profile.get("create_backup", True),
        "matte_color": "#FFFFFF",
    }

    total_saved = 0
    success_count = 0
    idx = 0

    while idx < len(valid_paths):
        _drain_ipc_files()
        toast.total_files = len(valid_paths)
        toast.progress_bar.setMaximum(len(valid_paths))

        path = valid_paths[idx]
        msg = i18n.t(
            "toast.headless_processing",
            filename=path.name,
            profile=profile.get("name", profile_name),
            default=f"Optimizing {path.name}..."
        )
        toast.update_progress(idx, msg)

        try:
            loaded = load_image(path)
            effective_mode = mode
            effective_cfg = profile
            is_mode1_blocked = (
                "Indexed" in loaded.original_mode
                or "1-bit" in loaded.original_mode
                or loaded.original_format.upper() == "PSD"
            )
            if effective_mode == 1 and is_mode1_blocked:
                effective_mode = 2
                effective_cfg = {
                    "format": "PNG" if loaded.has_alpha or "Indexed" in loaded.original_mode else "JPEG",
                    "quality": 85,
                    "optimize": True,
                    "progressive": True,
                    "strip_metadata": bool(profile.get("strip_metadata", True)),
                }

            res = compress_image(loaded, mode=effective_mode, config=effective_cfg)
            out_path = determine_output_path(path, res.output_format, output_rules)

            with open(out_path, "wb") as f:
                f.write(res.data)

            total_saved += res.saved_bytes
            success_count += 1
            StatsManager.instance().record_compression(max(0, res.saved_bytes), 1)

        except Exception as e:
            print(f"Error processing {path.name}: {e}", file=sys.stderr)

        idx += 1
        _drain_ipc_files()

    saved_str = i18n.format_bytes(total_saved)
    summary = f"Done: {success_count} file(s) optimized. Saved {saved_str}."
    toast.show_completed(summary, auto_exit_ms=auto_exit_ms, quit_app=True)
    app.exec()
    server.close()


def _get_app_icon_path() -> Optional[Path]:
    """Resolves the application icon path (.ico on Windows, .png fallback)."""
    roots = [BASE_DIR]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.insert(0, Path(meipass) / "VafaSoft_Image_Optimizer")
        roots.insert(0, Path(meipass))
    for root in roots:
        for name in ("app_icon.ico", "app_icon.png"):
            cand = root / "assets" / name
            if cand.is_file():
                return cand
    return None


def main() -> None:
    """Main CLI and GUI launcher."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VafaSoft.ImageOptimizerPro.2.5")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="VafaSoft Image Optimizer Pro")
    parser.add_argument("--profile", type=str, help="Silent headless optimization using specified profile")
    parser.add_argument("--open", action="store_true", help="Launch GUI and load specified files")
    parser.add_argument("files", nargs="*", help="File or folder paths to process")

    args = parser.parse_args()

    # Headless CLI Profile Mode
    if args.profile and args.files:
        run_headless_profile(args.profile, args.files)
        return

    # Full GUI Mode (Single-instance with IPC forwarding for multi-file Explorer selection)
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)

    ipc_server = _acquire_single_instance_or_forward(
        GUI_IPC_SERVER,
        {"action": "open", "files": args.files},
    )
    if ipc_server is None:
        return

    app.setApplicationName("VafaSoft Image Optimizer Pro")
    app.setOrganizationName("VafaSoft")
    app.setOrganizationDomain("VafaSoft.ir")

    icon_path = _get_app_icon_path()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))

    i18n = I18nManager.instance()
    i18n.apply_layout_direction()
    app.setStyleSheet(i18n.get_stylesheet())

    window = MainWindow()
    window.show()

    def _handle_gui_ipc() -> None:
        incoming: List[Path] = []
        for payload in _read_ipc_payloads(ipc_server):
            for f in payload.get("files", []):
                incoming.append(Path(f))
        if incoming:
            had_items = window.queue_dock.table.rowCount() > 0
            window.queue_dock.add_paths(incoming)
            if not had_items and window.queue_dock.table.rowCount() > 0:
                window.queue_dock.table.selectRow(0)
                window.queue_dock.table.setFocus()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    ipc_server.newConnection.connect(_handle_gui_ipc)

    # Load initial files if passed via CLI or Windows right-click Open
    if args.files:
        paths = [Path(f) for f in args.files]

        def _load_cli_files() -> None:
            window.queue_dock.add_paths(paths)
            if window.queue_dock.table.rowCount() > 0:
                window.queue_dock.table.selectRow(0)
                window.queue_dock.table.setFocus()

        QTimer.singleShot(0, _load_cli_files)

    exit_code = app.exec()
    ipc_server.close()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
