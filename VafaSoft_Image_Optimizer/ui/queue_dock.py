"""
VafaSoft Image Optimizer Pro - Queue Dock Widget
Batch processing file queue with drag & drop, recursive folder loading,
multi-threaded execution controls, and responsive progress tracking.
"""

from __future__ import annotations
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from PySide6.QtCore import QObject, QPoint, QRunnable, QSize, Qt, Signal, QThreadPool
from PySide6.QtGui import QAction, QColor, QDragEnterEvent, QDropEvent, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QDockWidget, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMenu, QMessageBox, QProgressBar, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget
)
from PIL import Image

from core.batch_worker import (
    BatchSignals, BatchTaskItem, SingleItemWorker, determine_output_path
)
from core.image_loader import SUPPORTED_EXTENSIONS, is_supported_file, load_image
from core.stats_manager import StatsManager
from ui.i18n_manager import I18nManager


class _ThumbSignals(QObject):
    thumb_ready = Signal(str, object)  # file_path, QImage


class _ThumbWorker(QRunnable):
    """Generates a 32x32 table thumbnail on a background thread."""

    def __init__(self, path: Path, signals: _ThumbSignals):
        super().__init__()
        self.path = path
        self.signals = signals

    def run(self) -> None:
        try:
            if self.path.suffix.lower() == ".psd":
                return
            with Image.open(self.path) as img:
                img.thumbnail((32, 32))
                if img.mode != "RGBA":
                    img = img.convert("RGBA")
                data = img.tobytes("raw", "RGBA")
                qimg = QImage(
                    data, img.width, img.height,
                    img.width * 4, QImage.Format.Format_RGBA8888
                ).copy()
                self.signals.thumb_ready.emit(str(self.path), qimg)
        except Exception:
            pass


class QueueDock(QDockWidget):
    """Dockable panel presenting the batch queue table and execution controls."""

    item_selected = Signal(str)         # Path string of selected image
    batch_started = Signal()
    batch_finished = Signal(int, int, int) # total, errors, total_saved_bytes
    total_space_saved_changed = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("QueueDock")

        self.thread_pool = QThreadPool.globalInstance()
        self._cancellation_flag: list[bool] = [False]
        self._items_data: List[Dict[str, Any]] = []
        self._total_session_saved_bytes: int = 0
        self._is_processing: bool = False
        self._completed_count: int = 0
        self._error_count: int = 0
        self._active_batch_total: int = 0
        self._last_selected_row: int = -1

        self._thumb_signals = _ThumbSignals()
        self._thumb_signals.thumb_ready.connect(self._on_thumb_ready)

        self.signals = BatchSignals()
        self.signals.file_started.connect(self._on_worker_file_started)
        self.signals.file_finished.connect(self._on_worker_file_finished)
        self.signals.file_error.connect(self._on_worker_file_error)

        self._init_ui()
        self.setAcceptDrops(True)
        self.retranslate_ui()
        I18nManager.instance().language_changed.connect(self.retranslate_ui)

    def _init_ui(self) -> None:
        container = QWidget(self)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(5)

        # Toolbar above table
        btn_bar = QHBoxLayout()
        btn_bar.setSpacing(4)

        self.btn_add_files = QPushButton(container)
        self.btn_add_files.setObjectName("btnSecondary")
        self.btn_add_files.clicked.connect(self._on_add_files_clicked)
        btn_bar.addWidget(self.btn_add_files)

        self.btn_add_folder = QPushButton(container)
        self.btn_add_folder.setObjectName("btnSecondary")
        self.btn_add_folder.clicked.connect(self._on_add_folder_clicked)
        btn_bar.addWidget(self.btn_add_folder)

        self.btn_remove = QPushButton(container)
        self.btn_remove.setObjectName("btnSecondary")
        self.btn_remove.clicked.connect(self._on_remove_selected_clicked)
        btn_bar.addWidget(self.btn_remove)

        self.btn_clear = QPushButton(container)
        self.btn_clear.setObjectName("btnSecondary")
        self.btn_clear.clicked.connect(self.clear_queue)
        btn_bar.addWidget(self.btn_clear)

        btn_bar.addStretch()

        self.edit_filter = QLineEdit(container)
        self.edit_filter.setFixedWidth(180)
        self.edit_filter.setClearButtonEnabled(True)
        self.edit_filter.textChanged.connect(self._apply_filter)
        btn_bar.addWidget(self.edit_filter)

        self.btn_start = QPushButton(container)
        self.btn_start.clicked.connect(self._on_start_batch_clicked)
        btn_bar.addWidget(self.btn_start)

        self.btn_stop = QPushButton(container)
        self.btn_stop.setObjectName("btnDanger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._on_stop_batch_clicked)
        btn_bar.addWidget(self.btn_stop)

        layout.addLayout(btn_bar)

        # Table
        self.table = QTableWidget(container)
        self.table.setColumnCount(9)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setIconSize(QSize(22, 22))

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents) # Icon
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # Name
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents) # Mode
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents) # Orig Dims
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents) # New Dims
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents) # Orig Size
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents) # New Size
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents) # Saved %
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.ResizeToContents) # Status

        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(self._on_cell_double_clicked)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        layout.addWidget(self.table, 1)

        # Bottom Progress & Summary Bar
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        self.lbl_queue_info = QLabel(container)
        self.lbl_queue_info.setStyleSheet("color: #94A3B8;")
        bottom_bar.addWidget(self.lbl_queue_info)

        bottom_bar.addStretch()

        self.progress_bar = QProgressBar(container)
        self.progress_bar.setFixedWidth(200)
        self.progress_bar.setFixedHeight(14)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        bottom_bar.addWidget(self.progress_bar)

        layout.addLayout(bottom_bar)

        self.setWidget(container)

    # ==================== Drag & Drop Support ====================

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = []
        for url in event.mimeData().urls():
            local_path = url.toLocalFile()
            if local_path:
                paths.append(Path(local_path))
        if paths:
            self.add_paths(paths)
            event.acceptProposedAction()

    # ==================== Adding Files & Folders ====================

    def _get_last_dir(self, key: str) -> str:
        main_win = self.window()
        settings_mgr = getattr(main_win, "settings_mgr", None)
        if settings_mgr:
            return str(settings_mgr.data.get("general", {}).get(key, ""))
        return ""

    def _save_last_dir(self, key: str, path_str: str) -> None:
        main_win = self.window()
        settings_mgr = getattr(main_win, "settings_mgr", None)
        if settings_mgr and path_str:
            settings_mgr.data.setdefault("general", {})[key] = path_str
            settings_mgr.save()

    def _on_add_files_clicked(self) -> None:
        filters = "Supported Images (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.pcx *.gif *.psd);;All Files (*.*)"
        start_dir = self._get_last_dir("last_open_file_dir")
        files, _ = QFileDialog.getOpenFileNames(self, "Add Image Files", start_dir, filters)
        if files:
            self._save_last_dir("last_open_file_dir", str(Path(files[0]).parent))
            self.add_paths([Path(f) for f in files])

    def _on_add_folder_clicked(self) -> None:
        start_dir = self._get_last_dir("last_open_folder_dir")
        folder = QFileDialog.getExistingDirectory(self, "Add Folder of Images", start_dir)
        if folder:
            self._save_last_dir("last_open_folder_dir", folder)
            self.add_paths([Path(folder)])

    def add_paths(self, paths: List[Path], recursive: Optional[bool] = None) -> None:
        """Adds files or scans folders (optionally asking whether to include subdirectories)."""
        has_dirs = any(p.is_dir() for p in paths)
        if has_dirs and recursive is None:
            i18n = I18nManager.instance()
            reply = QMessageBox.question(
                self,
                i18n.t("queue.ask_subfolders_title", default="Scan Subdirectories"),
                i18n.t(
                    "queue.ask_subfolders_msg",
                    default="Do you want to scan all subdirectories inside the selected folder as well?\n\n• Yes: Include all subdirectories\n• No: Selected folder only"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            recursive = (reply == QMessageBox.StandardButton.Yes)

        collected: List[Path] = []
        for p in paths:
            if p.is_file() and is_supported_file(p):
                collected.append(p)
            elif p.is_dir():
                if recursive:
                    for root, _, files in os.walk(p):
                        for file in files:
                            fp = Path(root) / file
                            if is_supported_file(fp):
                                collected.append(fp)
                else:
                    for fp in sorted(p.iterdir()):
                        if fp.is_file() and is_supported_file(fp):
                            collected.append(fp)

        # Eliminate duplicates already in queue
        existing_paths: Set[str] = {str(item["path"]) for item in self._items_data}
        new_items = [p for p in collected if str(p) not in existing_paths]

        self.table.setUpdatesEnabled(False)
        try:
            for p in new_items:
                self._add_single_file(p)
        finally:
            self.table.setUpdatesEnabled(True)

        self._apply_filter(self.edit_filter.text())
        self._update_queue_label()

        # If nothing is selected/previewed, select the first row in the queue
        if self.table.rowCount() > 0:
            main_win = self.window()
            canvas = getattr(getattr(main_win, "preview_widget", None), "canvas", None)
            no_preview = canvas is None or canvas._pixmap_before is None
            if not self.table.selectedItems() or no_preview:
                self._last_selected_row = -1
                self.table.selectRow(0)

    def _add_single_file(self, path: Path) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)

        file_size = 0
        try:
            file_size = os.path.getsize(path)
        except Exception:
            pass

        i18n = I18nManager.instance()
        b_ltr = i18n.bidi_ltr

        # Queue async thumbnail generation so adding many/large files never blocks UI
        thumb_icon = QIcon()
        self.thread_pool.start(_ThumbWorker(path, self._thumb_signals))

        item_data = {
            "path": path,
            "status": "pending",
            "orig_size": file_size,
            "comp_size": 0,
            "saved_bytes": 0,
            "saved_pct": 0.0,
            "output_path": None,
            "mode_str": path.suffix.replace(".", "").upper(),
            "orig_dims": (0, 0),
            "new_dims": (0, 0),
        }
        self._items_data.append(item_data)

        # 0: Icon
        item_icon = QTableWidgetItem()
        item_icon.setIcon(thumb_icon)
        item_icon.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row, 0, item_icon)

        # 1: File Name
        item_name = QTableWidgetItem(path.name)
        item_name.setToolTip(str(path))
        self.table.setItem(row, 1, item_name)

        # 2: Format / Mode
        item_mode = QTableWidgetItem(b_ltr(item_data["mode_str"]))
        item_mode.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row, 2, item_mode)

        # 3: Original Dims
        item_orig_dims = QTableWidgetItem("--")
        item_orig_dims.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row, 3, item_orig_dims)

        # 4: Output Dims
        item_new_dims = QTableWidgetItem("--")
        item_new_dims.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row, 4, item_new_dims)

        # 5: Original Size
        item_orig_size = QTableWidgetItem(i18n.format_bytes(file_size))
        item_orig_size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.table.setItem(row, 5, item_orig_size)

        # 6: Compressed Size
        item_new_size = QTableWidgetItem("--")
        item_new_size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.table.setItem(row, 6, item_new_size)

        # 7: Reduction %
        item_saved = QTableWidgetItem("--")
        item_saved.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row, 7, item_saved)

        # 8: Status
        status_text = i18n.t("queue.status_pending", default="Pending")
        item_status = QTableWidgetItem(status_text)
        item_status.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        item_status.setForeground(QColor("#94A3B8"))
        self.table.setItem(row, 8, item_status)

        self.table.setRowHeight(row, 28)

    def _generate_quick_thumb(self, path: Path) -> QIcon:
        """Generates a small thumbnail icon for the table view."""
        try:
            suffix = path.suffix.lower()
            if suffix != ".psd":
                with Image.open(path) as img:
                    img.thumbnail((32, 32))
                    if img.mode != "RGBA":
                        img = img.convert("RGBA")
                    data = img.tobytes("raw", "RGBA")
                    from PySide6.QtGui import QImage
                    qimg = QImage(
                        data, img.width, img.height,
                        img.width * 4, QImage.Format.Format_RGBA8888
                    ).copy()
                    return QIcon(QPixmap.fromImage(qimg))
        except Exception:
            pass
        return QIcon()

    def _on_thumb_ready(self, path_str: str, qimg: QImage) -> None:
        """Applies asynchronously generated thumbnail icon to matching queue row."""
        for row, item in enumerate(self._items_data):
            if str(item["path"]) == path_str and row < self.table.rowCount():
                cell = self.table.item(row, 0)
                if cell is not None:
                    cell.setIcon(QIcon(QPixmap.fromImage(qimg)))
                break

    def _on_remove_selected_clicked(self) -> None:
        selected_rows = sorted({idx.row() for idx in self.table.selectedIndexes()}, reverse=True)
        for r in selected_rows:
            self.table.removeRow(r)
            if r < len(self._items_data):
                self._items_data.pop(r)
        self._last_selected_row = -1
        self._update_queue_label()

    def clear_queue(self) -> None:
        if self._is_processing:
            return
        self.table.setRowCount(0)
        self._items_data.clear()
        self._last_selected_row = -1
        self.progress_bar.setValue(0)
        self._update_queue_label()

    def _apply_filter(self, text: str) -> None:
        """Instantly filters queue rows by filename, format/mode, status, or path."""
        query = text.strip().lower()
        for row in range(self.table.rowCount()):
            if not query:
                self.table.setRowHidden(row, False)
                continue
            name_txt = (self.table.item(row, 1).text() if self.table.item(row, 1) else "").lower()
            mode_txt = (self.table.item(row, 2).text() if self.table.item(row, 2) else "").lower()
            status_txt = (self.table.item(row, 8).text() if self.table.item(row, 8) else "").lower()
            path_txt = str(self._items_data[row]["path"]).lower() if row < len(self._items_data) else ""
            matched = (query in name_txt) or (query in mode_txt) or (query in status_txt) or (query in path_txt)
            self.table.setRowHidden(row, not matched)

    def _update_queue_label(self) -> None:
        count = len(self._items_data)
        text = I18nManager.instance().t("queue.items_count", count=count, default=f"{count} items in queue")
        self.lbl_queue_info.setText(text)

    # ==================== Selection & Preview Binding ====================

    def _on_selection_changed(self) -> None:
        selected = self.table.selectedIndexes()
        if not selected:
            self._last_selected_row = -1
            return
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items_data):
            row = selected[0].row()
        if row == self._last_selected_row:
            return
        if 0 <= row < len(self._items_data):
            self._last_selected_row = row
            file_path = str(self._items_data[row]["path"])
            self.item_selected.emit(file_path)

    def get_selected_file_path(self) -> Optional[Path]:
        selected = self.table.selectedIndexes()
        if not selected:
            return None
        row = selected[0].row()
        if 0 <= row < len(self._items_data):
            return self._items_data[row]["path"]
        return None

    def _on_cell_double_clicked(self, row: int, col: int) -> None:
        if 0 <= row < len(self._items_data):
            out_path = self._items_data[row].get("output_path")
            src_path = self._items_data[row].get("path")
            target = out_path if (out_path and Path(out_path).exists()) else src_path
            if target and Path(target).exists():
                try:
                    if sys.platform == "win32":
                        os.startfile(str(target))
                    else:
                        subprocess.run(["xdg-open", str(target)])
                except Exception:
                    pass

    # ==================== Context Menu & Batch Processing ====================

    def _reveal_in_explorer(self, target_path: Optional[Union[str, Path]]) -> None:
        """Opens the system file manager and highlights the target file."""
        if not target_path:
            return
        p = Path(target_path).resolve()
        if not p.exists():
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(p)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(p)])
            else:
                subprocess.Popen(["xdg-open", str(p.parent)])
        except Exception:
            pass

    def _on_table_context_menu(self, pos: QPoint) -> None:
        """Displays the right-click context menu on the queue table."""
        clicked_item = self.table.itemAt(pos)
        if clicked_item is not None:
            clicked_row = clicked_item.row()
            selected_rows_now = {idx.row() for idx in self.table.selectedIndexes()}
            if clicked_row not in selected_rows_now:
                self.table.selectRow(clicked_row)

        selected_rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        i18n = I18nManager.instance()

        menu = QMenu(self)

        # 1. Run Compression (on selected rows, or whole queue if none selected)
        act_compress = QAction(i18n.t("queue.ctx_compress", default="Run Compression"), menu)
        act_compress.setEnabled(bool(self._items_data) and not self._is_processing)
        act_compress.triggered.connect(
            lambda: self._start_batch_for_indices(selected_rows if selected_rows else list(range(len(self._items_data))))
        )
        menu.addAction(act_compress)

        menu.addSeparator()

        # 2. Select Source File in Explorer
        src_path = self._items_data[selected_rows[0]].get("path") if selected_rows else None
        act_reveal_src = QAction(i18n.t("queue.ctx_reveal_source", default="Select Source File in Explorer"), menu)
        act_reveal_src.setEnabled(bool(src_path and Path(src_path).exists()))
        act_reveal_src.triggered.connect(lambda: self._reveal_in_explorer(src_path))
        menu.addAction(act_reveal_src)

        # 3. Select Output File in Explorer
        out_path = self._items_data[selected_rows[0]].get("output_path") if selected_rows else None
        act_reveal_out = QAction(i18n.t("queue.ctx_reveal_output", default="Select Output File in Explorer"), menu)
        act_reveal_out.setEnabled(bool(out_path and Path(out_path).exists()))
        act_reveal_out.triggered.connect(lambda: self._reveal_in_explorer(out_path))
        menu.addAction(act_reveal_out)

        menu.addSeparator()

        # 4. Remove Selected Row(s)
        act_remove = QAction(i18n.t("queue.ctx_remove_selected", default="Remove Selected Row(s)"), menu)
        act_remove.setEnabled(bool(selected_rows) and not self._is_processing)
        act_remove.triggered.connect(self._on_remove_selected_clicked)
        menu.addAction(act_remove)

        # 5. Clear All Rows
        act_clear = QAction(i18n.t("queue.ctx_clear_all", default="Clear All Rows"), menu)
        act_clear.setEnabled(bool(self._items_data) and not self._is_processing)
        act_clear.triggered.connect(self.clear_queue)
        menu.addAction(act_clear)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _on_start_batch_clicked(self) -> None:
        self._start_batch_for_indices(list(range(len(self._items_data))))

    def _start_batch_for_indices(self, indices: List[int]) -> None:
        if self._is_processing or not self._items_data or not indices:
            return

        valid_indices = [i for i in indices if 0 <= i < len(self._items_data)]
        if not valid_indices:
            return

        main_win = self.window()
        settings_dock = getattr(main_win, "settings_dock", None)
        if not settings_dock:
            return

        mode = settings_dock.get_active_mode()
        config = settings_dock.get_active_config()
        mode2_config = settings_dock.get_mode2_config()
        output_rules = settings_dock.get_output_rules()

        self._is_processing = True
        self._cancellation_flag[0] = False
        self._completed_count = 0
        self._error_count = 0
        self._active_batch_total = len(valid_indices)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.btn_add_files.setEnabled(False)
        self.btn_add_folder.setEnabled(False)
        self.btn_clear.setEnabled(False)
        self.btn_remove.setEnabled(False)
        self.progress_bar.setMaximum(self._active_batch_total)
        self.progress_bar.setValue(0)

        self.batch_started.emit()

        for idx in valid_indices:
            item = self._items_data[idx]
            task = BatchTaskItem(
                index=idx,
                file_path=item["path"],
                mode=mode,
                config=config,
                output_rules=output_rules,
                fallback_mode2_config=mode2_config,
            )
            worker = SingleItemWorker(task, self.signals, self._cancellation_flag)
            self.thread_pool.start(worker)

    def _on_stop_batch_clicked(self) -> None:
        self._cancellation_flag[0] = True
        self.btn_stop.setEnabled(False)

    def _on_worker_file_started(self, idx: int, file_path: str) -> None:
        if idx < self.table.rowCount():
            item_status = self.table.item(idx, 8)
            if item_status:
                i18n = I18nManager.instance()
                item_status.setText(i18n.t("queue.status_processing", default="Processing..."))
                item_status.setForeground(QColor("#38BDF8"))

    def _on_worker_file_finished(self, idx: int, res: dict) -> None:
        i18n = I18nManager.instance()
        b_ltr = i18n.bidi_ltr

        if idx < len(self._items_data):
            item_data = self._items_data[idx]
            item_data["status"] = "done"
            item_data["output_path"] = res["output_path"]
            item_data["comp_size"] = res["compressed_size"]
            item_data["saved_bytes"] = res["saved_bytes"]
            item_data["saved_pct"] = res["saved_percent"]

            self._total_session_saved_bytes += res["saved_bytes"]
            StatsManager.instance().record_compression(max(0, res["saved_bytes"]), 1)
            self.total_space_saved_changed.emit(self._total_session_saved_bytes)

        if idx < self.table.rowCount():
            # Mode
            item_mode = self.table.item(idx, 2)
            if item_mode:
                item_mode.setText(b_ltr(res.get("original_mode", "")))

            # Orig Dims
            od = res.get("original_dims", (0, 0))
            item_od = self.table.item(idx, 3)
            if item_od:
                item_od.setText(i18n.format_dimensions(od[0], od[1]))

            # New Dims
            nd = res.get("output_dimensions", (0, 0))
            item_nd = self.table.item(idx, 4)
            if item_nd:
                item_nd.setText(i18n.format_dimensions(nd[0], nd[1]))

            # Compressed size
            item_cs = self.table.item(idx, 6)
            if item_cs:
                item_cs.setText(i18n.format_bytes(res["compressed_size"]))

            # Saved %
            item_saved = self.table.item(idx, 7)
            if item_saved:
                saved_pct = res["saved_percent"]
                item_saved.setText(f"-{i18n.format_percent(saved_pct, signed=False)}")
                item_saved.setForeground(QColor("#10B981")) # Vibrant Green

            # Status
            item_status = self.table.item(idx, 8)
            if item_status:
                item_status.setText(i18n.t("queue.status_done", default="Done"))
                item_status.setForeground(QColor("#10B981"))

        self._completed_count += 1
        self._check_batch_progress()

    def _on_worker_file_error(self, idx: int, err: str) -> None:
        i18n = I18nManager.instance()
        if idx < len(self._items_data):
            self._items_data[idx]["status"] = "error"

        if idx < self.table.rowCount():
            item_status = self.table.item(idx, 8)
            if item_status:
                item_status.setText(i18n.t("queue.status_error", default="Error"))
                item_status.setToolTip(err)
                item_status.setForeground(QColor("#EF4444")) # Red

        self._error_count += 1
        self._completed_count += 1
        self._check_batch_progress()

    def _check_batch_progress(self) -> None:
        total = self._active_batch_total or len(self._items_data)
        self.progress_bar.setValue(self._completed_count)
        self.signals.batch_progress.emit(self._completed_count, total, 0.0)

        if self._completed_count >= total or self._cancellation_flag[0]:
            self._is_processing = False
            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)
            self.btn_add_files.setEnabled(True)
            self.btn_add_folder.setEnabled(True)
            self.btn_clear.setEnabled(True)
            self.btn_remove.setEnabled(True)

            self.batch_finished.emit(
                self._completed_count,
                self._error_count,
                self._total_session_saved_bytes
            )

    # ==================== Localization ====================

    def retranslate_ui(self) -> None:
        i18n = I18nManager.instance()
        self.setWindowTitle(i18n.t("queue.title", default="Batch Processing Queue"))

        self.btn_add_files.setText(i18n.t("queue.btn_add_files", default="Add Files"))
        self.btn_add_folder.setText(i18n.t("queue.btn_add_folder", default="Add Folder"))
        self.btn_remove.setText(i18n.t("queue.btn_remove", default="Remove"))
        self.btn_clear.setText(i18n.t("queue.btn_clear", default="Clear"))
        self.btn_start.setText(i18n.t("queue.btn_start", default="Start Batch Compression"))
        self.btn_stop.setText(i18n.t("queue.btn_stop", default="Stop"))
        self.edit_filter.setPlaceholderText(i18n.t("queue.filter_placeholder", default="Filter..."))

        headers = [
            i18n.t("queue.col_icon", default="Preview"),
            i18n.t("queue.col_name", default="File Name"),
            i18n.t("queue.col_mode", default="Format / Mode"),
            i18n.t("queue.col_orig_dims", default="Original Dims"),
            i18n.t("queue.col_new_dims", default="Output Dims"),
            i18n.t("queue.col_orig_size", default="Original Size"),
            i18n.t("queue.col_new_size", default="New Size"),
            i18n.t("queue.col_saved", default="Reduction %"),
            i18n.t("queue.col_status", default="Status"),
        ]
        self.table.setHorizontalHeaderLabels(headers)
        self._update_queue_label()
