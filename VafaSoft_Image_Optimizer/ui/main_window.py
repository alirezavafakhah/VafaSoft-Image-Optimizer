"""
VafaSoft Image Optimizer Pro - Main Application Window
Coordinates smart dockable workspace, central split comparison canvas,
toolbar, menus, live preview updates, and smart multi-section status bar.
"""

from __future__ import annotations
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QPoint, QRunnable, QSize, QThreadPool, QTime, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QDragEnterEvent, QDropEvent, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QLabel, QMainWindow, QMessageBox,
    QPushButton, QStatusBar, QToolBar, QWidget
)

from core.compressor import compress_image, compute_best_auto_tone
from core.image_loader import LoadedImage, load_image
from core.profile_manager import ProfileManager
from core.settings_manager import SettingsManager
from core.stats_manager import StatsManager
from core.win_context_menu import register_context_menu, unregister_context_menu
from ui.about_dialog import AboutDialog
from ui.donate_dialog import DonateDialog
from ui.i18n_manager import I18nManager
from ui.preview_widget import PreviewWidget, pil_to_qimage
from ui.profile_dialog import ProfileDialog
from ui.queue_dock import QueueDock
from ui.settings_dock import SettingsDock


class PreviewSignals(QObject):
    """Thread-safe signals for async preview loading & compression."""
    preview_ready = Signal(int, object, object, dict)  # gen_id, loaded_image, result, metrics
    preview_error = Signal(int, str)                   # gen_id, error_msg


class PreviewWorker(QRunnable):
    """Loads (if needed) and compresses an image for preview on a background thread."""

    def __init__(
        self,
        gen_id: int,
        gen_ref: list[int],
        file_path: Optional[str],
        loaded_image: Optional[LoadedImage],
        mode: int,
        config: dict,
        matte_color: str,
        signals: PreviewSignals,
    ):
        super().__init__()
        self.gen_id = gen_id
        self.gen_ref = gen_ref
        self.file_path = file_path
        self.loaded_image = loaded_image
        self.mode = mode
        self.config = config
        self.matte_color = matte_color
        self.signals = signals

    def _is_stale(self) -> bool:
        return self.gen_id != self.gen_ref[0]

    def run(self) -> None:
        try:
            if self._is_stale():
                return

            loaded = self.loaded_image
            if loaded is None and self.file_path:
                loaded = load_image(self.file_path, matte_color=self.matte_color)
            if loaded is None or self._is_stale():
                return

            result = compress_image(loaded, mode=self.mode, config=self.config, matte_color=self.matte_color)
            if self._is_stale():
                return

            before_qimg = pil_to_qimage(loaded.image)
            after_qimg = pil_to_qimage(result.pillow_image)
            if self._is_stale():
                return

            metrics = {
                "original_size": result.original_size_bytes,
                "compressed_size": result.compressed_size_bytes,
                "saved_bytes": result.saved_bytes,
                "saved_percent": result.saved_percent,
                "ssim": result.final_ssim,
                "dimensions": result.output_dimensions,
                "is_indexed": ("Indexed" in loaded.original_mode or "1-bit" in loaded.original_mode),
                "before_qimg": before_qimg,
                "after_qimg": after_qimg,
            }
            self.signals.preview_ready.emit(self.gen_id, loaded, result, metrics)
        except Exception as e:
            if not self._is_stale():
                self.signals.preview_error.emit(self.gen_id, str(e))


class MainWindow(QMainWindow):
    """Main window of VafaSoft Image Optimizer Pro."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("MainWindow")
        icon_file = Path(__file__).resolve().parent.parent / "assets" / "app_icon.ico"
        if not icon_file.is_file():
            icon_file = Path(__file__).resolve().parent.parent / "assets" / "app_icon.png"
        if icon_file.is_file():
            self.setWindowIcon(QIcon(str(icon_file)))

        self.i18n = I18nManager.instance()
        self.profile_mgr = ProfileManager()
        self.settings_mgr = SettingsManager()
        self.stats_mgr = StatsManager.instance()
        self._session_saved_bytes: int = 0
        self._saved_unit: str = "auto"

        self._current_loaded_image: Optional[LoadedImage] = None
        self._current_file_path: Optional[str] = None
        self._preview_gen: int = 0
        self._preview_gen_ref: list[int] = [0]
        self._pending_select_path: Optional[str] = None
        self._select_debounce_timer = QTimer(self)
        self._select_debounce_timer.setSingleShot(True)
        self._select_debounce_timer.setInterval(90)
        self._select_debounce_timer.timeout.connect(self._start_selected_preview)
        self._preview_signals = PreviewSignals()
        self._preview_signals.preview_ready.connect(self._on_preview_ready)
        self._preview_signals.preview_error.connect(self._on_preview_error)

        self._init_ui()
        self._setup_statusbar_clock()
        self._restore_workspace_state()
        self.retranslate_ui()

        # Connect signals
        self.i18n.language_changed.connect(self._on_language_changed)
        self.i18n.theme_changed.connect(self._on_theme_changed)
        self.queue_dock.item_selected.connect(self._on_queue_item_selected)
        self.queue_dock.total_space_saved_changed.connect(self._on_total_saved_changed)
        self.queue_dock.batch_started.connect(self._on_batch_started)
        self.queue_dock.signals.batch_progress.connect(self._on_batch_progress)
        self.queue_dock.batch_finished.connect(self._on_batch_finished)
        self.settings_dock.settings_changed.connect(self._on_settings_changed)
        self.settings_dock.history_changed.connect(self._on_history_changed)
        self.settings_dock.best_auto_tone_requested.connect(self._on_best_auto_tone_requested)
        self.preview_widget.empty_double_clicked.connect(self._on_empty_preview_double_clicked)

    def _init_ui(self) -> None:
        self.setMinimumSize(1000, 700)
        self.resize(1280, 820)
        self.setAcceptDrops(True)

        # 1. Central Widget: Before/After Preview Canvas
        self.preview_widget = PreviewWidget(self)
        self.setCentralWidget(self.preview_widget)

        # 2. Docks
        # Settings Dock (Right)
        self.settings_dock = SettingsDock(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.settings_dock)

        # Queue Dock (Bottom)
        self.queue_dock = QueueDock(self)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.queue_dock)

        # Set default width of Settings Dock to 500px
        self.resizeDocks([self.settings_dock], [500], Qt.Orientation.Horizontal)

        # Configure dock nesting and corner behavior
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)

        # 3. Menus & Toolbars
        self._create_actions()
        self._create_menus()
        self._create_toolbar()

        # 4. Smart Status Bar
        self._create_statusbar()

    def _create_actions(self) -> None:
        # File Actions
        self.act_add_files = QAction(self)
        self.act_add_files.setShortcut(QKeySequence.StandardKey.Open)
        self.act_add_files.triggered.connect(self.queue_dock._on_add_files_clicked)

        self.act_add_folder = QAction(self)
        self.act_add_folder.setShortcut(QKeySequence("Ctrl+Shift+O"))
        self.act_add_folder.triggered.connect(self.queue_dock._on_add_folder_clicked)

        self.act_clear_queue = QAction(self)
        self.act_clear_queue.triggered.connect(self.queue_dock.clear_queue)

        self.act_exit = QAction(self)
        self.act_exit.setShortcut(QKeySequence.StandardKey.Quit)
        self.act_exit.triggered.connect(self.close)

        # Edit Actions
        self.act_undo = QAction(self)
        self.act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.act_undo.setEnabled(False)
        self.act_undo.triggered.connect(self.settings_dock.undo)

        self.act_redo = QAction(self)
        self.act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self.act_redo.setEnabled(False)
        self.act_redo.triggered.connect(self.settings_dock.redo)

        self.act_remove_selected = QAction(self)
        self.act_remove_selected.setShortcut(QKeySequence.StandardKey.Delete)
        self.act_remove_selected.triggered.connect(self.queue_dock._on_remove_selected_clicked)

        # View Actions
        self.act_toggle_queue = self.queue_dock.toggleViewAction()
        self.act_toggle_settings = self.settings_dock.toggleViewAction()

        self.act_reset_layout = QAction(self)
        self.act_reset_layout.triggered.connect(self.reset_default_layout)

        # Profiles Actions
        self.act_manage_profiles = QAction(self)
        self.act_manage_profiles.setShortcut(QKeySequence("Ctrl+P"))
        self.act_manage_profiles.triggered.connect(self._open_profile_dialog)

        # Tools Actions
        self.act_update_context = QAction(self)
        self.act_update_context.triggered.connect(self._quick_update_context_menu)

        self.act_remove_context = QAction(self)
        self.act_remove_context.triggered.connect(self._quick_remove_context_menu)

        # Language Actions
        self.act_lang_fa = QAction(self)
        self.act_lang_fa.setCheckable(True)
        self.act_lang_fa.triggered.connect(lambda: self.i18n.set_language("fa"))

        self.act_lang_en = QAction(self)
        self.act_lang_en.setCheckable(True)
        self.act_lang_en.triggered.connect(lambda: self.i18n.set_language("en"))

        # Theme Actions
        self.act_theme_dark = QAction(self)
        self.act_theme_dark.setCheckable(True)
        self.act_theme_dark.triggered.connect(lambda: self.i18n.set_theme("dark"))

        self.act_theme_light = QAction(self)
        self.act_theme_light.setCheckable(True)
        self.act_theme_light.triggered.connect(lambda: self.i18n.set_theme("light"))

        self.theme_group = QActionGroup(self)
        self.theme_group.addAction(self.act_theme_dark)
        self.theme_group.addAction(self.act_theme_light)

        # Help Actions
        self.act_about = QAction(self)
        self.act_about.setShortcut(QKeySequence("F1"))
        self.act_about.triggered.connect(self._open_about_dialog)

        self.act_donate = QAction(self)
        self.act_donate.triggered.connect(self._open_donate_dialog)

    def _create_menus(self) -> None:
        menubar = self.menuBar()

        # File Menu
        self.menu_file = menubar.addMenu("")
        self.menu_file.addAction(self.act_add_files)
        self.menu_file.addAction(self.act_add_folder)
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_clear_queue)
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_exit)

        # Edit Menu
        self.menu_edit = menubar.addMenu("")
        self.menu_edit.addAction(self.act_undo)
        self.menu_edit.addAction(self.act_redo)
        self.menu_edit.addSeparator()
        self.menu_edit.addAction(self.act_remove_selected)

        # View Menu
        self.menu_view = menubar.addMenu("")
        self.menu_view.addAction(self.act_toggle_queue)
        self.menu_view.addAction(self.act_toggle_settings)
        self.menu_view.addSeparator()
        self.menu_view.addAction(self.act_reset_layout)

        # Profiles Menu
        self.menu_profiles = menubar.addMenu("")
        self.menu_profiles.addAction(self.act_manage_profiles)

        # Tools Menu
        self.menu_tools = menubar.addMenu("")
        self.menu_tools.addAction(self.act_update_context)
        self.menu_tools.addAction(self.act_remove_context)

        # Language Menu
        self.menu_lang = menubar.addMenu("")
        self.menu_lang.addAction(self.act_lang_fa)
        self.menu_lang.addAction(self.act_lang_en)

        # Theme Menu
        self.menu_theme = menubar.addMenu("")
        self.menu_theme.addAction(self.act_theme_dark)
        self.menu_theme.addAction(self.act_theme_light)

        # Help Menu
        self.menu_help = menubar.addMenu("")
        self.menu_help.addAction(self.act_donate)
        self.menu_help.addSeparator()
        self.menu_help.addAction(self.act_about)

    def _create_toolbar(self) -> None:
        self.toolbar = QToolBar("MainToolbar", self)
        self.toolbar.setObjectName("MainToolbar")
        self.toolbar.setMovable(False)
        self.toolbar.setIconSize(QSize(15, 15))
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

        tb_dir = Path(__file__).resolve().parent.parent / "assets" / "toolbar"
        def _tb_icon(name: str) -> QIcon:
            p = tb_dir / name
            return QIcon(str(p)) if p.is_file() else QIcon()

        self.act_add_files.setIcon(_tb_icon("tb_add_files.png"))
        self.act_add_folder.setIcon(_tb_icon("tb_add_folder.png"))
        self.act_clear_queue.setIcon(_tb_icon("tb_clear.png"))
        self.act_manage_profiles.setIcon(_tb_icon("tb_profiles.png"))
        self.act_undo.setIcon(_tb_icon("tb_undo.png"))
        self.act_redo.setIcon(_tb_icon("tb_redo.png"))
        self.act_donate.setIcon(_tb_icon("tb_donate.png"))
        self.act_about.setIcon(_tb_icon("tb_about.png"))

        self.toolbar.addAction(self.act_add_files)
        self.toolbar.addAction(self.act_add_folder)
        self.toolbar.addSeparator()

        self.act_tb_start = self.toolbar.addAction("")
        self.act_tb_start.setIcon(_tb_icon("tb_start.png"))
        self.act_tb_start.triggered.connect(self.queue_dock._on_start_batch_clicked)

        self.act_tb_stop = self.toolbar.addAction("")
        self.act_tb_stop.setIcon(_tb_icon("tb_stop.png"))
        self.act_tb_stop.triggered.connect(self.queue_dock._on_stop_batch_clicked)
        self.act_tb_stop.setEnabled(False)

        self.toolbar.addSeparator()
        self.toolbar.addAction(self.act_clear_queue)
        self.toolbar.addAction(self.act_manage_profiles)
        self.toolbar.addSeparator()
        self.toolbar.addAction(self.act_undo)
        self.toolbar.addAction(self.act_redo)

        # Spacer to push Donate & About to right
        spacer = QWidget(self)
        spacer.setSizePolicy(
            QWidget().sizePolicy().Policy.Expanding,
            QWidget().sizePolicy().Policy.Preferred
        )
        self.toolbar.addWidget(spacer)

        self.toolbar.addAction(self.act_donate)
        self.toolbar.addAction(self.act_about)

    def _create_statusbar(self) -> None:
        status_bar = self.statusBar()

        # Section 1: Active Mode
        self.lbl_status_mode = QLabel(status_bar)
        self.lbl_status_mode.setStyleSheet("font-weight: 600; color: #38BDF8;")
        status_bar.addWidget(self.lbl_status_mode, 1)

        # Section 2: Selected Image Specs
        self.lbl_status_specs = QLabel(status_bar)
        self.lbl_status_specs.setStyleSheet("color: #E2E8F0;")
        status_bar.addWidget(self.lbl_status_specs, 2)

        # Section 3: Session & Lifetime Saved Space + Unit Switcher
        self.lbl_status_saved = QLabel(status_bar)
        self.lbl_status_saved.setStyleSheet("font-weight: bold; color: #10B981;")
        status_bar.addPermanentWidget(self.lbl_status_saved)

        self.btn_saved_unit = QPushButton("Auto", status_bar)
        self.btn_saved_unit.setObjectName("btnSecondary")
        self.btn_saved_unit.setFixedHeight(20)
        self.btn_saved_unit.setStyleSheet("padding: 1px 6px; font-weight: 600;")
        self.btn_saved_unit.clicked.connect(self._cycle_saved_unit)
        status_bar.addPermanentWidget(self.btn_saved_unit)

        # Section 4: Date & Clock
        self.lbl_status_date = QLabel(status_bar)
        self.lbl_status_date.setStyleSheet("color: #94A3B8;")
        status_bar.addPermanentWidget(self.lbl_status_date)

    def _setup_statusbar_clock(self) -> None:
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock_display)
        self._clock_timer.start()
        self._update_clock_display()

    def _update_clock_display(self) -> None:
        date_str = self.i18n.get_current_date_display()
        time_str = self.i18n.bidi_ltr(QTime.currentTime().toString("HH:mm:ss"))
        self.lbl_status_date.setText(f"{date_str}  {time_str}")

    def _update_mode_status(self) -> None:
        mode = self.settings_dock.get_active_mode()
        i18n = self.i18n
        mode_text = (
            i18n.t("settings.mode1_name", default="Mode 1: Perceptual Auto (SSIM)")
            if mode == 1
            else i18n.t("settings.mode2_name", default="Mode 2: Advanced Custom")
        )
        self.lbl_status_mode.setText(f"{i18n.t('statusbar.mode_prefix', default='Active:')} {mode_text}")

    # ==================== Live Preview & Queue Interaction ====================

    def _on_empty_preview_double_clicked(self) -> None:
        """Prompts user to import via File(s) or Directory when double-clicking empty canvas."""
        box = QMessageBox(self)
        box.setWindowTitle(self.i18n.t("preview.import_title", default="Import Images"))
        box.setText(self.i18n.t("preview.import_prompt", default="How would you like to import images?"))
        box.setIcon(QMessageBox.Icon.Question)

        tb_dir = Path(__file__).resolve().parent.parent / "assets" / "toolbar"
        btn_files = box.addButton(
            self.i18n.t("preview.import_files", default="Select File(s)..."),
            QMessageBox.ButtonRole.AcceptRole,
        )
        if (tb_dir / "tb_add_files.png").is_file():
            btn_files.setIcon(QIcon(str(tb_dir / "tb_add_files.png")))
            btn_files.setIconSize(QSize(16, 16))

        btn_folder = box.addButton(
            self.i18n.t("preview.import_folder", default="Select Folder..."),
            QMessageBox.ButtonRole.ActionRole,
        )
        if (tb_dir / "tb_add_folder.png").is_file():
            btn_folder.setIcon(QIcon(str(tb_dir / "tb_add_folder.png")))
            btn_folder.setIconSize(QSize(16, 16))
        box.addButton(
            self.i18n.t("preview.import_cancel", default="Cancel"),
            QMessageBox.ButtonRole.RejectRole,
        )
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_files:
            self.queue_dock._on_add_files_clicked()
        elif clicked == btn_folder:
            self.queue_dock._on_add_folder_clicked()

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
            self.queue_dock.add_paths(paths)
            event.acceptProposedAction()

    def _on_queue_item_selected(self, file_path_str: str) -> None:
        self._current_file_path = file_path_str
        self._current_loaded_image = None
        self._preview_gen += 1
        self._preview_gen_ref[0] = self._preview_gen
        self._pending_select_path = file_path_str

        name = Path(file_path_str).name
        self.lbl_status_specs.setText(
            f"{self.i18n.t('statusbar.selected_specs', default='Specs:')} Loading {name}..."
        )
        self.preview_widget.show_progress(
            self.i18n.t("preview.loading_item", name=name, default=f"Loading & processing {name}...")
        )
        self._select_debounce_timer.start()

    def _start_selected_preview(self) -> None:
        file_path_str = self._pending_select_path
        if not file_path_str:
            return
        gen_id = self._preview_gen

        mode = self.settings_dock.get_active_mode()
        cfg = self.settings_dock.get_active_config()
        matte = self.settings_dock.get_output_rules().get("matte_color", "#FFFFFF")

        worker = PreviewWorker(
            gen_id=gen_id,
            gen_ref=self._preview_gen_ref,
            file_path=file_path_str,
            loaded_image=None,
            mode=mode,
            config=cfg,
            matte_color=matte,
            signals=self._preview_signals,
        )
        QThreadPool.globalInstance().start(worker)

    def _on_best_auto_tone_requested(self) -> None:
        if self._current_loaded_image is not None:
            b, c, s = compute_best_auto_tone(self._current_loaded_image.image)
        else:
            b, c, s = 5, 10, 12
        self.settings_dock.set_tone_values(b, c, s)

    def _on_settings_changed(self) -> None:
        self._update_mode_status()
        self._refresh_saved_status_display()
        self._update_preview()

    def _update_preview(self) -> None:
        if self._current_loaded_image is None:
            return

        self._preview_gen += 1
        self._preview_gen_ref[0] = self._preview_gen
        gen_id = self._preview_gen
        mode = self.settings_dock.get_active_mode()
        cfg = self.settings_dock.get_active_config()
        matte = self.settings_dock.get_output_rules().get("matte_color", "#FFFFFF")

        self.preview_widget.show_progress(
            self.i18n.t("preview.processing_preview", default="Applying compression preview...")
        )

        worker = PreviewWorker(
            gen_id=gen_id,
            gen_ref=self._preview_gen_ref,
            file_path=self._current_file_path,
            loaded_image=self._current_loaded_image,
            mode=mode,
            config=cfg,
            matte_color=matte,
            signals=self._preview_signals,
        )
        QThreadPool.globalInstance().start(worker)

    def _on_preview_ready(self, gen_id: int, loaded: LoadedImage, result: object, metrics: dict) -> None:
        if gen_id != self._preview_gen:
            return  # Stale result from earlier selection/slider position
        is_same_image = self._current_loaded_image is not None
        if not is_same_image:
            self._current_loaded_image = loaded
            self.lbl_status_specs.setText(f"{self.i18n.t('statusbar.selected_specs', default='Specs:')} {loaded.color_mode_desc}")
            self.settings_dock.set_reference_dimensions(loaded.width, loaded.height)

            is_mode1_blocked = (
                "Indexed" in loaded.original_mode
                or "1-bit" in loaded.original_mode
                or loaded.original_format.upper() == "PSD"
            )
            self.settings_dock.set_mode1_allowed(not is_mode1_blocked)

        before_qimg = metrics.pop("before_qimg", None)
        after_qimg = metrics.pop("after_qimg", None)
        self.preview_widget.set_images(
            before_img=loaded.image,
            after_img=result.pillow_image,
            metrics=metrics,
            preserve_view=is_same_image,
            before_qimg=before_qimg,
            after_qimg=after_qimg,
        )
        self.preview_widget.hide_progress()

    def _on_preview_error(self, gen_id: int, err: str) -> None:
        if gen_id != self._preview_gen:
            return
        self.preview_widget.hide_progress()
        name = Path(self._current_file_path).name if self._current_file_path else ""
        self.lbl_status_specs.setText(f"Error reading {name}: {err}")

    def _on_history_changed(self, can_undo: bool, can_redo: bool) -> None:
        self.act_undo.setEnabled(can_undo)
        self.act_redo.setEnabled(can_redo)

    def _cycle_saved_unit(self) -> None:
        units = ["auto", "KB", "MB", "GB", "TB"]
        cur = self._saved_unit if self._saved_unit in units else "auto"
        nxt = units[(units.index(cur) + 1) % len(units)]
        self._saved_unit = nxt
        self.settings_mgr.data.setdefault("general", {})["saved_unit"] = nxt
        self.settings_mgr.save()
        self._refresh_saved_status_display()

    def _refresh_saved_status_display(self) -> None:
        unit = self._saved_unit
        self.btn_saved_unit.setText("Auto" if unit == "auto" else unit)
        self.btn_saved_unit.setToolTip(
            self.i18n.t("statusbar.unit_tooltip", default="Click to switch display unit (Auto / KB / MB / GB / TB)")
        )

        session_str = self.i18n.format_bytes(self._session_saved_bytes, unit=unit)
        total_files, total_lifetime_bytes = self.stats_mgr.get_stats()
        lifetime_str = self.i18n.format_bytes(total_lifetime_bytes, unit=unit)

        sess_lbl = self.i18n.t("statusbar.session_saved", default="Session:")
        life_lbl = self.i18n.t(
            "statusbar.lifetime_summary",
            files=self.i18n.bidi_ltr(total_files),
            saved=lifetime_str,
            default=f"Lifetime: {total_files} files, {lifetime_str} freed"
        )
        self.lbl_status_saved.setText(f"{sess_lbl} {session_str}  |  {life_lbl}")

    def _on_total_saved_changed(self, total_bytes: int) -> None:
        self._session_saved_bytes = total_bytes
        self._refresh_saved_status_display()

    def _on_batch_started(self) -> None:
        total = self.queue_dock._active_batch_total or len(self.queue_dock._items_data)
        self.preview_widget.show_progress(
            self.i18n.t("preview.processing_batch", current=0, total=total, default=f"Compressing queue (0 / {total})..."),
            value=0,
            maximum=total,
        )

    def _on_batch_progress(self, current: int, total: int, _pct: float) -> None:
        self.preview_widget.show_progress(
            self.i18n.t("preview.processing_batch", current=current, total=total, default=f"Compressing queue ({current} / {total})..."),
            value=current,
            maximum=total,
        )

    def _on_batch_finished(self, total: int, errors: int, saved_bytes: int) -> None:
        self.preview_widget.hide_progress()
        self.act_tb_start.setEnabled(True)
        self.act_tb_stop.setEnabled(False)

        saved_str = self.i18n.format_bytes(saved_bytes, unit=self._saved_unit)
        msg = self.i18n.t(
            "statusbar.batch_done",
            count=total,
            errors=errors,
            saved=saved_str,
            default=f"Batch completed! Processed: {total} | Errors: {errors} | Total Saved: {saved_str}"
        )
        self.statusBar().showMessage(msg, 10000)
        self._refresh_saved_status_display()

        if total > 0 and self.queue_dock.table.rowCount() > 0:
            reply = QMessageBox.question(
                self,
                self.i18n.t("queue.ask_clear_title", default="Batch Processing Completed"),
                self.i18n.t(
                    "queue.ask_clear_msg",
                    count=total,
                    errors=errors,
                    saved=saved_str,
                    default=f"Processed {total} file(s) (Errors: {errors}, Saved: {saved_str}).\n\nDo you want to clear the queue list?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.queue_dock.clear_queue()

    # ==================== Dialogs & Tools ====================

    def _open_profile_dialog(self) -> None:
        dlg = ProfileDialog(
            current_settings_getter=self._get_current_full_settings,
            parent=self
        )
        dlg.profile_applied.connect(self._apply_profile)
        dlg.exec()

    def _apply_profile(self, profile_data: dict) -> None:
        self.settings_dock.apply_profile_dict(profile_data)
        self._update_mode_status()
        self._refresh_saved_status_display()

    def _get_current_full_settings(self) -> dict:
        mode = self.settings_dock.get_active_mode()
        cfg = self.settings_dock.get_active_config()
        cfg["mode"] = mode
        return cfg

    def _open_about_dialog(self) -> None:
        dlg = AboutDialog(self)
        dlg.exec()

    def _open_donate_dialog(self) -> None:
        dlg = DonateDialog(self)
        dlg.exec()

    def _quick_update_context_menu(self) -> None:
        ok, msg = register_context_menu()
        if ok:
            QMessageBox.information(
                self,
                self.i18n.t("dialog_profile.title", default="Windows Context Menu"),
                self.i18n.t("dialog_profile.msg_success_register", default="Windows Context Menu successfully updated with all profiles!")
            )
        else:
            QMessageBox.warning(self, "Windows Context Menu", msg)

    def _quick_remove_context_menu(self) -> None:
        ok, msg = unregister_context_menu()
        if ok:
            QMessageBox.information(
                self,
                self.i18n.t("dialog_profile.title", default="Windows Context Menu"),
                self.i18n.t("dialog_profile.msg_success_unregister", default="Windows Context Menu successfully removed!")
            )
        else:
            QMessageBox.warning(self, "Windows Context Menu", msg)

    def _toggle_language(self) -> None:
        new_lang = "en" if self.i18n.current_lang == "fa" else "fa"
        self.i18n.set_language(new_lang)

    def _toggle_theme(self) -> None:
        new_theme = "light" if self.i18n.current_theme == "dark" else "dark"
        self.i18n.set_theme(new_theme)

    def _on_theme_changed(self, theme_code: str) -> None:
        self.setStyleSheet(self.i18n.get_stylesheet())
        self.settings_mgr.data.setdefault("general", {})["theme"] = theme_code
        self.settings_mgr.save()
        self.retranslate_ui()

    def _on_language_changed(self, lang_code: str) -> None:
        self.setStyleSheet(self.i18n.get_stylesheet())
        self.settings_mgr.data.setdefault("general", {})["language"] = lang_code
        self.settings_mgr.save()
        self.retranslate_ui()

    def reset_default_layout(self) -> None:
        """Restores dock positions to default layout."""
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.settings_dock)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.queue_dock)
        self.settings_dock.show()
        self.queue_dock.show()
        self.resize(1280, 820)
        self.resizeDocks([self.settings_dock], [500], Qt.Orientation.Horizontal)

    # ==================== Workspace State Persistence (Portable TOML) ====================

    def _restore_workspace_state(self) -> None:
        gen = self.settings_mgr.data.get("general", {})
        saved_lang = gen.get("language", "fa")
        if saved_lang in ("fa", "en") and saved_lang != self.i18n.current_lang:
            self.i18n.set_language(saved_lang)

        saved_theme = gen.get("theme", "dark")
        if saved_theme in ("dark", "light"):
            self.i18n.set_theme(saved_theme)

        saved_unit = gen.get("saved_unit", "auto")
        if saved_unit in ("auto", "KB", "MB", "GB", "TB"):
            self._saved_unit = saved_unit
        self._refresh_saved_status_display()

        w = int(gen.get("window_width", 1280))
        h = int(gen.get("window_height", 820))
        self.resize(w, h)
        x = int(gen.get("window_x", -1))
        y = int(gen.get("window_y", -1))
        if x >= 0 and y >= 0:
            self.move(x, y)
        if gen.get("maximized", False):
            self.showMaximized()

        # Restore compression & output settings from TOML
        snap = {
            "mode": gen.get("active_mode", 1),
            "mode1": self.settings_mgr.data.get("mode1", {}),
            "mode2": self.settings_mgr.data.get("mode2", {}),
            "output": self.settings_mgr.data.get("output", {}),
        }
        self.settings_dock.restore_snapshot(snap)

    def closeEvent(self, event) -> None:
        gen = self.settings_mgr.data.setdefault("general", {})
        gen["language"] = self.i18n.current_lang
        gen["theme"] = self.i18n.current_theme
        gen["active_mode"] = self.settings_dock.get_active_mode()
        gen["maximized"] = self.isMaximized()
        if not self.isMaximized():
            gen["window_width"] = self.width()
            gen["window_height"] = self.height()
            gen["window_x"] = self.x()
            gen["window_y"] = self.y()

        self.settings_mgr.data["mode1"] = self.settings_dock.get_mode1_config()
        self.settings_mgr.data["mode2"] = self.settings_dock.get_mode2_config()
        self.settings_mgr.data["output"] = self.settings_dock.get_output_rules()
        self.settings_mgr.save()
        super().closeEvent(event)

    # ==================== Localization ====================

    def retranslate_ui(self) -> None:
        i18n = self.i18n
        self.setWindowTitle(i18n.t("app.title", default="VafaSoft Image Optimizer Pro"))

        # Menus
        self.menu_file.setTitle(i18n.t("menu.file", default="&File"))
        self.act_add_files.setText(i18n.t("menu.add_files", default="Add &Files..."))
        self.act_add_folder.setText(i18n.t("menu.add_folder", default="Add F&older..."))
        self.act_clear_queue.setText(i18n.t("menu.clear_queue", default="&Clear Queue"))
        self.act_exit.setText(i18n.t("menu.exit", default="E&xit"))

        self.menu_edit.setTitle(i18n.t("menu.edit", default="&Edit"))
        self.act_undo.setText("↶ " + ("بازگشت" if i18n.current_lang == "fa" else "Undo"))
        self.act_redo.setText("↷ " + ("تکرار" if i18n.current_lang == "fa" else "Redo"))
        self.act_remove_selected.setText(i18n.t("menu.remove_selected", default="&Remove Selected"))

        self.menu_view.setTitle(i18n.t("menu.view", default="&View"))
        self.act_toggle_queue.setText(i18n.t("menu.toggle_queue", default="Batch &Queue Panel"))
        self.act_toggle_settings.setText(i18n.t("menu.toggle_settings", default="Compression &Settings Panel"))
        self.act_reset_layout.setText(i18n.t("menu.reset_layout", default="&Reset Default Layout"))

        self.menu_profiles.setTitle(i18n.t("menu.profiles", default="&Profiles"))
        self.act_manage_profiles.setText(i18n.t("menu.manage_profiles", default="&Manage Profiles..."))

        self.menu_tools.setTitle(i18n.t("menu.tools", default="&Tools"))
        self.act_update_context.setText(i18n.t("menu.update_context_menu", default="&Update Windows Context Menu"))
        self.act_remove_context.setText(i18n.t("menu.remove_context_menu", default="Re&move Windows Context Menu"))

        self.menu_lang.setTitle(i18n.t("menu.language", default="&Language"))
        self.act_lang_fa.setText(i18n.t("menu.lang_fa", default="فارسی (Persian)"))
        self.act_lang_en.setText(i18n.t("menu.lang_en", default="English"))
        self.act_lang_fa.setChecked(i18n.current_lang == "fa")
        self.act_lang_en.setChecked(i18n.current_lang == "en")

        self.menu_theme.setTitle(i18n.t("menu.theme", default="&Theme"))
        self.act_theme_dark.setText(i18n.t("menu.theme_dark", default="Dark (Charcoal Black)"))
        self.act_theme_light.setText(i18n.t("menu.theme_light", default="Light"))
        self.act_theme_dark.setChecked(i18n.current_theme == "dark")
        self.act_theme_light.setChecked(i18n.current_theme == "light")

        self.menu_help.setTitle(i18n.t("menu.help", default="&Help"))
        self.act_donate.setText("☕ " + ("حمایت (Donate)" if i18n.current_lang == "fa" else "Donate"))
        self.act_about.setText(i18n.t("menu.about", default="&About VafaSoft Image Optimizer Pro"))

        # Toolbar
        self.act_tb_start.setText(i18n.t("toolbar.start_batch", default="Start Batch"))
        self.act_tb_stop.setText(i18n.t("toolbar.stop_batch", default="Stop"))

        self._update_mode_status()
        self._refresh_saved_status_display()
        self._on_total_saved_changed(self.queue_dock._total_session_saved_bytes)
        self._update_clock_display()
