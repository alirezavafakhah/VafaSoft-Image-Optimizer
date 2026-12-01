"""
VafaSoft Image Optimizer Pro - Settings Dock Widget
Controls for Mode 1 (JpegMini Perceptual SSIM) & Mode 2 (Advanced Custom/Target-Size/Tone/Resize)
and Output Destination Rules.
"""

from __future__ import annotations
from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import QLocale, QObject, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDockWidget, QDoubleSpinBox,
    QFileDialog, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QRadioButton, QScrollArea, QSlider, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget
)

from ui.i18n_manager import I18nManager


class SettingsDock(QDockWidget):
    """Dockable panel holding all optimization, image tone, resizing, and output settings."""

    settings_changed = Signal()
    history_changed = Signal(bool, bool)  # can_undo, can_redo
    best_auto_tone_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("SettingsDock")

        # Debounce timer for smooth real-time preview updates
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(180)  # 180 ms
        self._debounce_timer.timeout.connect(self._on_debounced_change)

        self._aspect_ratio: float = 16.0 / 9.0
        self._aspect_locked: bool = True
        self._suppress_signals: bool = False

        # Undo / Redo history stacks
        self._undo_stack: list[Dict[str, Any]] = []
        self._redo_stack: list[Dict[str, Any]] = []
        self._is_restoring_history: bool = False

        self._init_ui()
        self.retranslate_ui()
        I18nManager.instance().language_changed.connect(self.retranslate_ui)
        self._push_history_snapshot()

    def _init_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget(scroll)
        self.main_layout = QVBoxLayout(container)
        self.main_layout.setContentsMargins(8, 8, 8, 8)
        self.main_layout.setSpacing(6)

        # 1. Mode Selector (Mode 1 vs Mode 2)
        self.mode_group_box = QGroupBox(container)
        mode_layout = QVBoxLayout(self.mode_group_box)
        mode_layout.setSpacing(4)

        self.btn_group_mode = QButtonGroup(self)
        self.radio_mode1 = QRadioButton(self.mode_group_box)
        self.radio_mode2 = QRadioButton(self.mode_group_box)
        self.radio_mode1.setChecked(True)

        self.btn_group_mode.addButton(self.radio_mode1, 1)
        self.btn_group_mode.addButton(self.radio_mode2, 2)
        self.btn_group_mode.idToggled.connect(self._on_mode_toggled)

        mode_layout.addWidget(self.radio_mode1)
        mode_layout.addWidget(self.radio_mode2)
        self.main_layout.addWidget(self.mode_group_box)

        # 2. Mode 1 Container
        self.mode1_widget = QGroupBox(container)
        m1_layout = QVBoxLayout(self.mode1_widget)
        m1_layout.setSpacing(5)

        # SSIM Threshold
        ssim_box = QHBoxLayout()
        self.lbl_ssim_thresh = QLabel(self.mode1_widget)
        self.spin_ssim = QDoubleSpinBox(self.mode1_widget)
        self.spin_ssim.setRange(0.950, 0.999)
        self.spin_ssim.setSingleStep(0.002)
        self.spin_ssim.setDecimals(3)
        self.spin_ssim.setValue(0.992)
        self.spin_ssim.valueChanged.connect(self._emit_changed)
        ssim_box.addWidget(self.lbl_ssim_thresh)
        ssim_box.addWidget(self.spin_ssim)
        m1_layout.addLayout(ssim_box)

        self.lbl_ssim_hint = QLabel(self.mode1_widget)
        self.lbl_ssim_hint.setStyleSheet("color: #7A7A80; font-size: 10px;")
        self.lbl_ssim_hint.setWordWrap(True)
        m1_layout.addWidget(self.lbl_ssim_hint)

        # Quality search range
        q_range_box = QHBoxLayout()
        self.lbl_q_range = QLabel(self.mode1_widget)
        self.spin_min_q = QSpinBox(self.mode1_widget)
        self.spin_min_q.setRange(20, 95)
        self.spin_min_q.setValue(65)
        self.spin_min_q.valueChanged.connect(self._emit_changed)
        self.spin_max_q = QSpinBox(self.mode1_widget)
        self.spin_max_q.setRange(50, 100)
        self.spin_max_q.setValue(96)
        self.spin_max_q.valueChanged.connect(self._emit_changed)
        q_range_box.addWidget(self.lbl_q_range)
        q_range_box.addWidget(self.spin_min_q)
        q_range_box.addWidget(QLabel("-", self.mode1_widget))
        q_range_box.addWidget(self.spin_max_q)
        m1_layout.addLayout(q_range_box)

        self.chk_m1_chroma = QCheckBox(self.mode1_widget)
        self.chk_m1_chroma.setChecked(True)
        self.chk_m1_chroma.toggled.connect(self._emit_changed)
        m1_layout.addWidget(self.chk_m1_chroma)

        self.chk_m1_prog = QCheckBox(self.mode1_widget)
        self.chk_m1_prog.setChecked(True)
        self.chk_m1_prog.toggled.connect(self._emit_changed)
        m1_layout.addWidget(self.chk_m1_prog)

        self.chk_m1_opt = QCheckBox(self.mode1_widget)
        self.chk_m1_opt.setChecked(True)
        self.chk_m1_opt.toggled.connect(self._emit_changed)
        m1_layout.addWidget(self.chk_m1_opt)

        self.chk_m1_strip = QCheckBox(self.mode1_widget)
        self.chk_m1_strip.setChecked(True)
        self.chk_m1_strip.toggled.connect(self._emit_changed)
        m1_layout.addWidget(self.chk_m1_strip)

        self.main_layout.addWidget(self.mode1_widget)

        # 3. Mode 2 Container (Tabbed: Encoding, Tone, Resize)
        self.mode2_widget = QGroupBox(container)
        m2_layout = QVBoxLayout(self.mode2_widget)
        m2_layout.setContentsMargins(4, 8, 4, 8)

        self.m2_tabs = QTabWidget(self.mode2_widget)

        # Tab A: Encoding
        tab_enc = QWidget()
        enc_layout = QVBoxLayout(tab_enc)
        enc_layout.setSpacing(10)

        fmt_box = QHBoxLayout()
        self.lbl_format = QLabel(tab_enc)
        self.combo_format = QComboBox(tab_enc)
        self.combo_format.addItems(["JPEG", "WebP", "PNG"])
        self.combo_format.currentTextChanged.connect(self._emit_changed)
        fmt_box.addWidget(self.lbl_format)
        fmt_box.addWidget(self.combo_format)
        enc_layout.addLayout(fmt_box)

        # Quality Slider
        self.lbl_quality = QLabel(tab_enc)
        enc_layout.addWidget(self.lbl_quality)
        q_box = QHBoxLayout()
        self.slider_quality = QSlider(Qt.Orientation.Horizontal, tab_enc)
        self.slider_quality.setRange(1, 100)
        self.slider_quality.setValue(85)
        self.slider_quality.valueChanged.connect(self._on_quality_slider_changed)
        self.lbl_quality_val = QLabel("85%", tab_enc)
        self.lbl_quality_val.setFixedWidth(40)
        q_box.addWidget(self.slider_quality)
        q_box.addWidget(self.lbl_quality_val)
        enc_layout.addLayout(q_box)

        # Target size override
        self.chk_target_size = QCheckBox(tab_enc)
        self.chk_target_size.toggled.connect(self._on_target_size_toggled)
        enc_layout.addWidget(self.chk_target_size)

        target_val_box = QHBoxLayout()
        self.lbl_target_kb = QLabel(tab_enc)
        self.lbl_target_kb.setEnabled(False)
        self.spin_target_kb = QSpinBox(tab_enc)
        self.spin_target_kb.setRange(10, 50000)
        self.spin_target_kb.setValue(200)
        self.spin_target_kb.setSuffix(" KB")
        self.spin_target_kb.setEnabled(False)
        self.spin_target_kb.valueChanged.connect(self._emit_changed)
        target_val_box.addWidget(self.lbl_target_kb)
        target_val_box.addWidget(self.spin_target_kb)
        enc_layout.addLayout(target_val_box)

        # Chroma subsampling
        chroma_box = QHBoxLayout()
        self.lbl_chroma = QLabel(tab_enc)
        self.combo_chroma = QComboBox(tab_enc)
        self.combo_chroma.addItems(["4:2:0", "4:2:2", "4:4:4"])
        self.combo_chroma.currentTextChanged.connect(self._emit_changed)
        chroma_box.addWidget(self.lbl_chroma)
        chroma_box.addWidget(self.combo_chroma)
        enc_layout.addLayout(chroma_box)

        self.chk_m2_prog = QCheckBox(tab_enc)
        self.chk_m2_prog.setChecked(True)
        self.chk_m2_prog.toggled.connect(self._emit_changed)
        enc_layout.addWidget(self.chk_m2_prog)

        self.chk_m2_strip = QCheckBox(tab_enc)
        self.chk_m2_strip.setChecked(True)
        self.chk_m2_strip.toggled.connect(self._emit_changed)
        enc_layout.addWidget(self.chk_m2_strip)

        enc_layout.addStretch()
        self.m2_tabs.addTab(tab_enc, "Encoding")

        # Tab B: Tone & Adjustments
        tab_tone = QWidget()
        tone_layout = QVBoxLayout(tab_tone)
        tone_layout.setSpacing(10)

        # Brightness
        self.lbl_brightness = QLabel(tab_tone)
        tone_layout.addWidget(self.lbl_brightness)
        b_box = QHBoxLayout()
        self.slider_bright = QSlider(Qt.Orientation.Horizontal, tab_tone)
        self.slider_bright.setRange(-100, 100)
        self.slider_bright.setValue(0)
        self.slider_bright.valueChanged.connect(self._on_tone_slider_changed)
        self.lbl_bright_val = QLabel("0", tab_tone)
        self.lbl_bright_val.setFixedWidth(35)
        b_box.addWidget(self.slider_bright)
        b_box.addWidget(self.lbl_bright_val)
        tone_layout.addLayout(b_box)

        # Contrast
        self.lbl_contrast = QLabel(tab_tone)
        tone_layout.addWidget(self.lbl_contrast)
        c_box = QHBoxLayout()
        self.slider_contrast = QSlider(Qt.Orientation.Horizontal, tab_tone)
        self.slider_contrast.setRange(-100, 100)
        self.slider_contrast.setValue(0)
        self.slider_contrast.valueChanged.connect(self._on_tone_slider_changed)
        self.lbl_contrast_val = QLabel("0", tab_tone)
        self.lbl_contrast_val.setFixedWidth(35)
        c_box.addWidget(self.slider_contrast)
        c_box.addWidget(self.lbl_contrast_val)
        tone_layout.addLayout(c_box)

        # Sharpness
        self.lbl_sharpness = QLabel(tab_tone)
        tone_layout.addWidget(self.lbl_sharpness)
        s_box = QHBoxLayout()
        self.slider_sharpness = QSlider(Qt.Orientation.Horizontal, tab_tone)
        self.slider_sharpness.setRange(-100, 100)
        self.slider_sharpness.setValue(0)
        self.slider_sharpness.valueChanged.connect(self._on_tone_slider_changed)
        self.lbl_sharp_val = QLabel("0", tab_tone)
        self.lbl_sharp_val.setFixedWidth(35)
        s_box.addWidget(self.slider_sharpness)
        s_box.addWidget(self.lbl_sharp_val)
        tone_layout.addLayout(s_box)

        tone_btn_row = QHBoxLayout()
        tone_btn_row.setSpacing(6)

        self.btn_best_auto_tone = QPushButton(tab_tone)
        self.btn_best_auto_tone.clicked.connect(self.best_auto_tone_requested.emit)
        tone_btn_row.addWidget(self.btn_best_auto_tone)

        self.btn_reset_tone = QPushButton(tab_tone)
        self.btn_reset_tone.setObjectName("btnSecondary")
        self.btn_reset_tone.clicked.connect(self._reset_tone_adjustments)
        tone_btn_row.addWidget(self.btn_reset_tone)

        tone_layout.addLayout(tone_btn_row)

        tone_layout.addStretch()
        self.m2_tabs.addTab(tab_tone, "Tone & Light")

        # Tab C: Resizing
        tab_res = QWidget()
        res_layout = QVBoxLayout(tab_res)
        res_layout.setContentsMargins(8, 10, 8, 8)
        res_layout.setSpacing(10)

        label_col_width = 125

        self.chk_enable_resize = QCheckBox(tab_res)
        self.chk_enable_resize.toggled.connect(self._on_resize_enabled_toggled)
        res_layout.addWidget(self.chk_enable_resize)

        method_box = QHBoxLayout()
        method_box.setSpacing(10)
        self.lbl_res_mode = QLabel(tab_res)
        self.lbl_res_mode.setFixedWidth(label_col_width)
        self.combo_res_mode = QComboBox(tab_res)
        self.combo_res_mode.addItems(["Max Long Edge", "Exact Pixels", "Percentage"])
        self.combo_res_mode.currentIndexChanged.connect(self._on_resize_mode_changed)
        method_box.addWidget(self.lbl_res_mode)
        method_box.addWidget(self.combo_res_mode, 1)
        res_layout.addLayout(method_box)

        # Max Edge Box
        self.box_max_edge = QWidget(tab_res)
        me_layout = QHBoxLayout(self.box_max_edge)
        me_layout.setContentsMargins(0, 0, 0, 0)
        me_layout.setSpacing(10)
        self.lbl_max_edge = QLabel(self.box_max_edge)
        self.lbl_max_edge.setFixedWidth(label_col_width)
        self.spin_max_edge = QSpinBox(self.box_max_edge)
        self.spin_max_edge.setRange(100, 16000)
        self.spin_max_edge.setValue(1920)
        self.spin_max_edge.setSuffix(" px")
        self.spin_max_edge.valueChanged.connect(self._emit_changed)
        me_layout.addWidget(self.lbl_max_edge)
        me_layout.addWidget(self.spin_max_edge, 1)
        res_layout.addWidget(self.box_max_edge)

        # Exact Pixels Box
        self.box_exact = QWidget(tab_res)
        exact_layout = QGridLayout(self.box_exact)
        exact_layout.setContentsMargins(0, 0, 0, 0)
        exact_layout.setHorizontalSpacing(10)
        exact_layout.setVerticalSpacing(10)
        self.lbl_w = QLabel(self.box_exact)
        self.lbl_w.setFixedWidth(label_col_width)
        self.spin_w = QSpinBox(self.box_exact)
        self.spin_w.setRange(10, 16000)
        self.spin_w.setValue(1920)
        self.spin_w.valueChanged.connect(self._on_width_changed)

        self.lbl_h = QLabel(self.box_exact)
        self.lbl_h.setFixedWidth(label_col_width)
        self.spin_h = QSpinBox(self.box_exact)
        self.spin_h.setRange(10, 16000)
        self.spin_h.setValue(1080)
        self.spin_h.valueChanged.connect(self._on_height_changed)

        self.btn_aspect_lock = QCheckBox(self.box_exact)
        self.btn_aspect_lock.setChecked(True)
        self.btn_aspect_lock.setToolTip("Keep Aspect Ratio")
        self.btn_aspect_lock.toggled.connect(self._on_aspect_lock_toggled)

        exact_layout.addWidget(self.lbl_w, 0, 0)
        exact_layout.addWidget(self.spin_w, 0, 1)
        exact_layout.addWidget(self.btn_aspect_lock, 0, 2, 2, 1, Qt.AlignmentFlag.AlignCenter)
        exact_layout.addWidget(self.lbl_h, 1, 0)
        exact_layout.addWidget(self.spin_h, 1, 1)
        exact_layout.setColumnStretch(1, 1)
        res_layout.addWidget(self.box_exact)
        self.box_exact.setVisible(False)

        # Percentage Box (Width % and Height % with Aspect Lock support)
        self.box_pct = QWidget(tab_res)
        pct_layout = QGridLayout(self.box_pct)
        pct_layout.setContentsMargins(0, 0, 0, 0)
        pct_layout.setHorizontalSpacing(10)
        pct_layout.setVerticalSpacing(10)
        self.lbl_pct = QLabel(self.box_pct)
        self.lbl_pct.setFixedWidth(label_col_width)
        self.spin_pct = QSpinBox(self.box_pct)
        self.spin_pct.setRange(10, 300)
        self.spin_pct.setValue(80)
        self.spin_pct.setSuffix(" %")
        self.spin_pct.valueChanged.connect(self._on_pct_w_changed)

        self.lbl_pct_h = QLabel("H %:", self.box_pct)
        self.lbl_pct_h.setFixedWidth(label_col_width)
        self.spin_pct_h = QSpinBox(self.box_pct)
        self.spin_pct_h.setRange(10, 300)
        self.spin_pct_h.setValue(80)
        self.spin_pct_h.setSuffix(" %")
        self.spin_pct_h.valueChanged.connect(self._on_pct_h_changed)

        self.btn_aspect_lock_pct = QCheckBox(self.box_pct)
        self.btn_aspect_lock_pct.setChecked(True)
        self.btn_aspect_lock_pct.setToolTip("Keep Aspect Ratio")
        self.btn_aspect_lock_pct.toggled.connect(self._on_aspect_lock_toggled)

        pct_layout.addWidget(self.lbl_pct, 0, 0)
        pct_layout.addWidget(self.spin_pct, 0, 1)
        pct_layout.addWidget(self.btn_aspect_lock_pct, 0, 2, 2, 1, Qt.AlignmentFlag.AlignCenter)
        pct_layout.addWidget(self.lbl_pct_h, 1, 0)
        pct_layout.addWidget(self.spin_pct_h, 1, 1)
        pct_layout.setColumnStretch(1, 1)
        res_layout.addWidget(self.box_pct)
        self.box_pct.setVisible(False)

        # Filter Box
        filter_box = QHBoxLayout()
        filter_box.setSpacing(10)
        self.lbl_filter = QLabel(tab_res)
        self.lbl_filter.setFixedWidth(label_col_width)
        self.combo_filter = QComboBox(tab_res)
        self.combo_filter.addItems(["Lanczos", "Bicubic", "Bilinear", "Nearest Neighbor"])
        self.combo_filter.currentTextChanged.connect(self._emit_changed)
        filter_box.addWidget(self.lbl_filter)
        filter_box.addWidget(self.combo_filter, 1)
        res_layout.addLayout(filter_box)

        res_layout.addStretch()
        self.m2_tabs.addTab(tab_res, "Dimensions")

        m2_layout.addWidget(self.m2_tabs)
        self.main_layout.addWidget(self.mode2_widget)
        self.mode2_widget.setVisible(False)

        # 4. Output Rules
        self.output_group_box = QGroupBox(container)
        out_layout = QVBoxLayout(self.output_group_box)
        out_layout.setSpacing(8)

        self.btn_group_dest = QButtonGroup(self)
        self.radio_dest_suffix = QRadioButton(self.output_group_box)
        self.radio_dest_custom = QRadioButton(self.output_group_box)
        self.radio_dest_overwrite = QRadioButton(self.output_group_box)
        self.radio_dest_suffix.setChecked(True)

        self.btn_group_dest.addButton(self.radio_dest_suffix, 1)
        self.btn_group_dest.addButton(self.radio_dest_custom, 2)
        self.btn_group_dest.addButton(self.radio_dest_overwrite, 3)
        self.btn_group_dest.idToggled.connect(self._on_dest_mode_toggled)

        out_layout.addWidget(self.radio_dest_suffix)

        # Suffix text input
        self.suffix_widget = QWidget(self.output_group_box)
        suf_layout = QHBoxLayout(self.suffix_widget)
        suf_layout.setContentsMargins(18, 0, 0, 0)
        self.lbl_suffix = QLabel(self.suffix_widget)
        self.edit_suffix = QLineEdit("_opt", self.suffix_widget)
        self.edit_suffix.setFixedWidth(90)
        suf_layout.addWidget(self.lbl_suffix)
        suf_layout.addWidget(self.edit_suffix)
        suf_layout.addStretch()
        out_layout.addWidget(self.suffix_widget)

        out_layout.addWidget(self.radio_dest_custom)

        # Custom dir picker
        self.custom_dir_widget = QWidget(self.output_group_box)
        cd_layout = QHBoxLayout(self.custom_dir_widget)
        cd_layout.setContentsMargins(18, 0, 0, 0)
        self.edit_custom_dir = QLineEdit(self.custom_dir_widget)
        self.btn_browse = QPushButton(self.custom_dir_widget)
        self.btn_browse.setObjectName("btnSecondary")
        self.btn_browse.clicked.connect(self._browse_custom_dir)
        cd_layout.addWidget(self.edit_custom_dir)
        cd_layout.addWidget(self.btn_browse)
        self.custom_dir_widget.setEnabled(False)
        out_layout.addWidget(self.custom_dir_widget)

        out_layout.addWidget(self.radio_dest_overwrite)

        self.chk_backup = QCheckBox(self.output_group_box)
        self.chk_backup.setChecked(True)
        self.chk_backup.setEnabled(False)
        self.chk_backup.setStyleSheet("margin-left: 18px;")
        out_layout.addWidget(self.chk_backup)

        self.main_layout.addWidget(self.output_group_box)
        self.main_layout.addStretch()

        scroll.setWidget(container)
        self.setWidget(scroll)

        # Force English digits (0-9) on all numeric spin boxes regardless of UI language
        en_locale = QLocale.c()
        for spin in self.findChildren(QSpinBox) + self.findChildren(QDoubleSpinBox):
            spin.setLocale(en_locale)

    # ==================== Event Handlers ====================

    def _emit_changed(self) -> None:
        if not self._suppress_signals:
            self._debounce_timer.start()

    def _on_debounced_change(self) -> None:
        if not self._is_restoring_history:
            self._push_history_snapshot()
        self.settings_changed.emit()

    def get_full_snapshot(self) -> Dict[str, Any]:
        """Captures a complete snapshot of Mode 1, Mode 2, and Output settings."""
        return {
            "mode": self.get_active_mode(),
            "mode1": self.get_mode1_config(),
            "mode2": self.get_mode2_config(),
            "output": self.get_output_rules(),
        }

    def restore_snapshot(self, snap: Dict[str, Any]) -> None:
        """Restores a previously captured settings snapshot."""
        self._is_restoring_history = True
        self._suppress_signals = True
        try:
            mode = int(snap.get("mode", 1))
            if mode == 1:
                self.radio_mode1.setChecked(True)
            else:
                self.radio_mode2.setChecked(True)
            self.mode1_widget.setVisible(mode == 1)
            self.mode2_widget.setVisible(mode == 2)

            m1 = snap.get("mode1", {})
            if m1:
                self.spin_ssim.setValue(float(m1.get("ssim_threshold", 0.992)))
                self.spin_min_q.setValue(int(m1.get("min_quality", 65)))
                self.spin_max_q.setValue(int(m1.get("max_quality", 96)))
                self.chk_m1_chroma.setChecked(m1.get("chroma_subsampling", "auto") == "auto")
                self.chk_m1_prog.setChecked(bool(m1.get("progressive", True)))
                self.chk_m1_opt.setChecked(bool(m1.get("optimize", True)))
                self.chk_m1_strip.setChecked(bool(m1.get("strip_metadata", True)))

            m2 = snap.get("mode2", {})
            if m2:
                idx = self.combo_format.findText(str(m2.get("format", "JPEG")).upper())
                if idx >= 0:
                    self.combo_format.setCurrentIndex(idx)
                q = int(m2.get("quality", 85))
                self.slider_quality.setValue(q)
                self.lbl_quality_val.setText(f"{q}%")
                t_on = bool(m2.get("target_size_enabled", False))
                self.chk_target_size.setChecked(t_on)
                self._apply_target_size_ui_state(t_on)
                self.spin_target_kb.setValue(int(m2.get("target_size_kb", 200)))
                self.slider_bright.setValue(int(m2.get("brightness", 0)))
                self.slider_contrast.setValue(int(m2.get("contrast", 0)))
                self.slider_sharpness.setValue(int(m2.get("sharpness", 0)))
                self._on_tone_slider_changed()
                r_on = bool(m2.get("enable_resize", False))
                self.chk_enable_resize.setChecked(r_on)
                self._on_resize_enabled_toggled(r_on)
                res_map = {"max_edge": 0, "exact": 1, "percentage": 2}
                self.combo_res_mode.setCurrentIndex(res_map.get(str(m2.get("resize_type", "max_edge")), 0))
                self.spin_w.setValue(int(m2.get("width", 1920)))
                self.spin_h.setValue(int(m2.get("height", 1080)))
                self.spin_pct.setValue(int(m2.get("percentage", 80)))
                self.spin_max_edge.setValue(int(m2.get("max_edge", 1920)))
                f_idx = self.combo_filter.findText(str(m2.get("resampling", "Lanczos")))
                if f_idx >= 0:
                    self.combo_filter.setCurrentIndex(f_idx)
                c_idx = self.combo_chroma.findText(str(m2.get("chroma_subsampling", "4:2:0")))
                if c_idx >= 0:
                    self.combo_chroma.setCurrentIndex(c_idx)
                self.chk_m2_prog.setChecked(bool(m2.get("progressive", True)))
                self.chk_m2_strip.setChecked(bool(m2.get("strip_metadata", True)))

            out = snap.get("output", {})
            if out:
                om = out.get("output_mode", "source_suffix")
                if om == "custom_folder":
                    self.radio_dest_custom.setChecked(True)
                elif om == "overwrite":
                    self.radio_dest_overwrite.setChecked(True)
                else:
                    self.radio_dest_suffix.setChecked(True)
                self.edit_suffix.setText(str(out.get("suffix", "_opt")))
                self.edit_custom_dir.setText(str(out.get("custom_dir", "")))
                self.chk_backup.setChecked(bool(out.get("create_backup", True)))
        finally:
            self._suppress_signals = False
            self._is_restoring_history = False
            self.settings_changed.emit()

    def _push_history_snapshot(self) -> None:
        snap = self.get_full_snapshot()
        if not self._undo_stack or self._undo_stack[-1] != snap:
            self._undo_stack.append(snap)
            if len(self._undo_stack) > 50:
                self._undo_stack.pop(0)
            self._redo_stack.clear()
            self.history_changed.emit(len(self._undo_stack) > 1, len(self._redo_stack) > 0)

    def undo(self) -> None:
        if len(self._undo_stack) > 1:
            current = self._undo_stack.pop()
            self._redo_stack.append(current)
            self.restore_snapshot(self._undo_stack[-1])
            self.history_changed.emit(len(self._undo_stack) > 1, len(self._redo_stack) > 0)

    def redo(self) -> None:
        if self._redo_stack:
            nxt = self._redo_stack.pop()
            self._undo_stack.append(nxt)
            self.restore_snapshot(nxt)
            self.history_changed.emit(len(self._undo_stack) > 1, len(self._redo_stack) > 0)

    def set_mode1_allowed(self, allowed: bool) -> None:
        """Enables or disables Mode 1 (disabled for 8-bit Indexed Color and PSD files)."""
        self.radio_mode1.setEnabled(allowed)
        if not allowed and self.radio_mode1.isChecked():
            self.radio_mode2.setChecked(True)
            self.mode1_widget.setVisible(False)
            self.mode2_widget.setVisible(True)

    def _on_mode_toggled(self, btn_id: int, checked: bool) -> None:
        if checked:
            is_mode1 = (btn_id == 1)
            self.mode1_widget.setVisible(is_mode1)
            self.mode2_widget.setVisible(not is_mode1)
            self._emit_changed()

    def _on_quality_slider_changed(self, val: int) -> None:
        self.lbl_quality_val.setText(f"{val}%")
        self._emit_changed()

    def _apply_target_size_ui_state(self, checked: bool) -> None:
        self.lbl_target_kb.setEnabled(checked)
        self.spin_target_kb.setEnabled(checked)
        self.lbl_quality.setEnabled(not checked)
        self.slider_quality.setEnabled(not checked)
        self.lbl_quality_val.setEnabled(not checked)

    def _on_target_size_toggled(self, checked: bool) -> None:
        self._apply_target_size_ui_state(checked)
        self._emit_changed()

    def _on_tone_slider_changed(self) -> None:
        self.lbl_bright_val.setText(str(self.slider_bright.value()))
        self.lbl_contrast_val.setText(str(self.slider_contrast.value()))
        self.lbl_sharp_val.setText(str(self.slider_sharpness.value()))
        self._emit_changed()

    def set_tone_values(self, brightness: int, contrast: int, sharpness: int) -> None:
        """Applies (brightness, contrast, sharpness) atomically and triggers preview."""
        self._suppress_signals = True
        try:
            self.slider_bright.setValue(int(brightness))
            self.slider_contrast.setValue(int(contrast))
            self.slider_sharpness.setValue(int(sharpness))
            self.lbl_bright_val.setText(str(self.slider_bright.value()))
            self.lbl_contrast_val.setText(str(self.slider_contrast.value()))
            self.lbl_sharp_val.setText(str(self.slider_sharpness.value()))
        finally:
            self._suppress_signals = False
        self._on_debounced_change()

    def _reset_tone_adjustments(self) -> None:
        self.slider_bright.setValue(0)
        self.slider_contrast.setValue(0)
        self.slider_sharpness.setValue(0)
        self._emit_changed()

    def _on_resize_enabled_toggled(self, checked: bool) -> None:
        self.combo_res_mode.setEnabled(checked)
        self.box_max_edge.setEnabled(checked)
        self.box_exact.setEnabled(checked)
        self.box_pct.setEnabled(checked)
        self.combo_filter.setEnabled(checked)
        self._emit_changed()

    def _on_resize_mode_changed(self, idx: int) -> None:
        self.box_max_edge.setVisible(idx == 0)
        self.box_exact.setVisible(idx == 1)
        self.box_pct.setVisible(idx == 2)
        self._emit_changed()

    def _on_aspect_lock_toggled(self, checked: bool) -> None:
        self._aspect_locked = checked
        if self.btn_aspect_lock.isChecked() != checked:
            self.btn_aspect_lock.setChecked(checked)
        if self.btn_aspect_lock_pct.isChecked() != checked:
            self.btn_aspect_lock_pct.setChecked(checked)
        if checked and self.spin_h.value() > 0:
            self._aspect_ratio = self.spin_w.value() / float(self.spin_h.value())
        if checked and not self._suppress_signals:
            self._suppress_signals = True
            self.spin_pct_h.setValue(self.spin_pct.value())
            self._suppress_signals = False
            self._emit_changed()

    def _on_pct_w_changed(self, val: int) -> None:
        if self._aspect_locked and not self._suppress_signals:
            self._suppress_signals = True
            self.spin_pct_h.setValue(val)
            self._suppress_signals = False
        self._emit_changed()

    def _on_pct_h_changed(self, val: int) -> None:
        if self._aspect_locked and not self._suppress_signals:
            self._suppress_signals = True
            self.spin_pct.setValue(val)
            self._suppress_signals = False
        self._emit_changed()

    def _on_width_changed(self, w: int) -> None:
        if self._aspect_locked and self._aspect_ratio > 0 and not self._suppress_signals:
            self._suppress_signals = True
            new_h = max(1, int(round(w / self._aspect_ratio)))
            self.spin_h.setValue(new_h)
            self._suppress_signals = False
        self._emit_changed()

    def _on_height_changed(self, h: int) -> None:
        if self._aspect_locked and self._aspect_ratio > 0 and not self._suppress_signals:
            self._suppress_signals = True
            new_w = max(1, int(round(h * self._aspect_ratio)))
            self.spin_w.setValue(new_w)
            self._suppress_signals = False
        self._emit_changed()

    def _on_dest_mode_toggled(self, btn_id: int, checked: bool) -> None:
        if checked:
            self.suffix_widget.setEnabled(btn_id == 1)
            self.custom_dir_widget.setEnabled(btn_id == 2)
            self.chk_backup.setEnabled(btn_id == 3)

    def _browse_custom_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if folder:
            self.edit_custom_dir.setText(folder)

    def set_reference_dimensions(self, w: int, h: int) -> None:
        """Sets reference dimensions from selected image for exact resize calc."""
        if w > 0 and h > 0:
            self._suppress_signals = True
            self._aspect_ratio = w / float(h)
            self.spin_w.setValue(w)
            self.spin_h.setValue(h)
            self.spin_max_edge.setValue(max(w, h))
            self._suppress_signals = False

    # ==================== Configuration Data Mapping ====================

    def get_active_mode(self) -> int:
        return 1 if self.radio_mode1.isChecked() else 2

    def get_mode1_config(self) -> Dict[str, Any]:
        return {
            "ssim_threshold": self.spin_ssim.value(),
            "min_quality": self.spin_min_q.value(),
            "max_quality": self.spin_max_q.value(),
            "chroma_subsampling": "auto" if self.chk_m1_chroma.isChecked() else "4:2:0",
            "progressive": self.chk_m1_prog.isChecked(),
            "optimize": self.chk_m1_opt.isChecked(),
            "strip_metadata": self.chk_m1_strip.isChecked(),
        }

    def get_mode2_config(self) -> Dict[str, Any]:
        resize_modes = ["max_edge", "exact", "percentage"]
        res_idx = self.combo_res_mode.currentIndex()
        res_type = resize_modes[res_idx] if 0 <= res_idx < len(resize_modes) else "max_edge"

        return {
            "format": self.combo_format.currentText(),
            "quality": self.slider_quality.value(),
            "target_size_enabled": self.chk_target_size.isChecked(),
            "target_size_kb": self.spin_target_kb.value(),
            "chroma_subsampling": self.combo_chroma.currentText(),
            "progressive": self.chk_m2_prog.isChecked(),
            "strip_metadata": self.chk_m2_strip.isChecked(),
            "brightness": self.slider_bright.value(),
            "contrast": self.slider_contrast.value(),
            "sharpness": self.slider_sharpness.value(),
            "enable_resize": self.chk_enable_resize.isChecked(),
            "resize_type": res_type,
            "width": self.spin_w.value(),
            "height": self.spin_h.value(),
            "percentage": self.spin_pct.value(),
            "percentage_w": self.spin_pct.value(),
            "percentage_h": self.spin_pct_h.value(),
            "max_edge": self.spin_max_edge.value(),
            "keep_aspect_ratio": self._aspect_locked,
            "resampling": self.combo_filter.currentText(),
        }

    def get_active_config(self) -> Dict[str, Any]:
        return self.get_mode1_config() if self.get_active_mode() == 1 else self.get_mode2_config()

    def get_output_rules(self) -> Dict[str, Any]:
        dest_id = self.btn_group_dest.checkedId()
        mode_str = "source_suffix" if dest_id == 1 else ("custom_folder" if dest_id == 2 else "overwrite")
        return {
            "output_mode": mode_str,
            "suffix": self.edit_suffix.text().strip() or "_opt",
            "custom_dir": self.edit_custom_dir.text().strip(),
            "create_backup": self.chk_backup.isChecked(),
            "matte_color": "#FFFFFF",
        }

    def apply_profile_dict(self, data: Dict[str, Any]) -> None:
        """Applies a profile's settings dictionary to the controls."""
        self._suppress_signals = True
        try:
            mode = int(data.get("mode", 1))
            if mode == 1:
                self.radio_mode1.setChecked(True)
                self.spin_ssim.setValue(float(data.get("ssim_threshold", 0.992)))
                self.spin_min_q.setValue(int(data.get("min_quality", 65)))
                self.spin_max_q.setValue(int(data.get("max_quality", 96)))
                self.chk_m1_chroma.setChecked(data.get("chroma_subsampling", "auto") == "auto")
                self.chk_m1_prog.setChecked(bool(data.get("progressive", True)))
                self.chk_m1_opt.setChecked(bool(data.get("optimize", True)))
                self.chk_m1_strip.setChecked(bool(data.get("strip_metadata", True)))
            else:
                self.radio_mode2.setChecked(True)
                fmt = str(data.get("format", "JPEG")).upper()
                idx = self.combo_format.findText(fmt)
                if idx >= 0:
                    self.combo_format.setCurrentIndex(idx)

                q = int(data.get("quality", 85))
                self.slider_quality.setValue(q)
                self.lbl_quality_val.setText(f"{q}%")

                target_on = bool(data.get("target_size_enabled", False))
                self.chk_target_size.setChecked(target_on)
                self.spin_target_kb.setEnabled(target_on)
                self.spin_target_kb.setValue(int(data.get("target_size_kb", 200)))

                self.slider_bright.setValue(int(data.get("brightness", 0)))
                self.slider_contrast.setValue(int(data.get("contrast", 0)))
                self.slider_sharpness.setValue(int(data.get("sharpness", 0)))
                self._on_tone_slider_changed()

                resize_on = bool(data.get("enable_resize", False))
                self.chk_enable_resize.setChecked(resize_on)
                self._on_resize_enabled_toggled(resize_on)

                res_type = str(data.get("resize_type", "max_edge"))
                res_map = {"max_edge": 0, "exact": 1, "percentage": 2}
                self.combo_res_mode.setCurrentIndex(res_map.get(res_type, 0))

                self.spin_w.setValue(int(data.get("width", 1920)))
                self.spin_h.setValue(int(data.get("height", 1080)))
                self.spin_pct.setValue(int(data.get("percentage", 80)))
                self.spin_max_edge.setValue(int(data.get("max_edge", 1920)))

                resample = str(data.get("resampling", "Lanczos"))
                idx = self.combo_filter.findText(resample)
                if idx >= 0:
                    self.combo_filter.setCurrentIndex(idx)
        finally:
            self._suppress_signals = False
            self.settings_changed.emit()

    # ==================== Localization ====================

    def retranslate_ui(self) -> None:
        i18n = I18nManager.instance()
        self.setWindowTitle(i18n.t("settings.title", default="Compression Engine & Rules"))

        self.mode_group_box.setTitle(i18n.t("settings.mode_selection", default="Optimization Engine Mode"))
        self.radio_mode1.setText(i18n.t("settings.mode1_name", default="Mode 1: Perceptual Auto (JpegMini SSIM)"))
        self.radio_mode2.setText(i18n.t("settings.mode2_name", default="Mode 2: Advanced Custom & Target-Size"))

        self.lbl_ssim_thresh.setText(i18n.t("mode1_controls.ssim_threshold", default="SSIM Quality Threshold:"))
        self.lbl_ssim_hint.setText(i18n.t("mode1_controls.ssim_hint", default="Higher values preserve more detail. 0.992 is visually indistinguishable."))
        self.lbl_q_range.setText(i18n.t("mode1_controls.quality_range", default="Quality Range (Min - Max):"))
        self.chk_m1_chroma.setText(i18n.t("mode1_controls.chroma_auto", default="Auto Chroma Subsampling"))
        self.chk_m1_prog.setText(i18n.t("mode1_controls.progressive", default="Progressive Encoding"))
        self.chk_m1_opt.setText(i18n.t("mode1_controls.optimize_huffman", default="Optimize Huffman Tables"))
        self.chk_m1_strip.setText(i18n.t("mode1_controls.strip_metadata", default="Strip EXIF & Metadata"))

        self.m2_tabs.setTabText(0, i18n.t("mode2_controls.tab_compression", default="Encoding"))
        self.m2_tabs.setTabText(1, i18n.t("mode2_controls.tab_adjustments", default="Tone & Light"))
        self.m2_tabs.setTabText(2, i18n.t("mode2_controls.tab_resize", default="Dimensions"))

        self.lbl_format.setText(i18n.t("mode2_controls.format", default="Output Format:"))
        self.lbl_quality.setText(i18n.t("mode2_controls.quality", default="Quality / Compression Factor:"))
        self.chk_target_size.setText(i18n.t("mode2_controls.target_size_enable", default="Target File Size Override"))
        self.lbl_target_kb.setText(i18n.t("mode2_controls.target_size_val", default="Target Size (KB):"))
        self.lbl_chroma.setText(i18n.t("mode2_controls.chroma_subsampling", default="Chroma Subsampling:"))
        self.chk_m2_prog.setText(i18n.t("mode2_controls.progressive", default="Progressive Encoding"))
        self.chk_m2_strip.setText(i18n.t("mode2_controls.strip_metadata", default="Strip EXIF / Metadata"))

        self.lbl_brightness.setText(i18n.t("mode2_controls.brightness", default="Brightness / Light Intensity:"))
        self.lbl_contrast.setText(i18n.t("mode2_controls.contrast", default="Contrast:"))
        self.lbl_sharpness.setText(i18n.t("mode2_controls.sharpness", default="Sharpness:"))
        self.btn_best_auto_tone.setText(i18n.t("mode2_controls.best_auto_tone", default="Best Auto"))
        self.btn_reset_tone.setText(i18n.t("mode2_controls.reset_adjustments", default="Reset Tone Adjustments"))

        self.chk_enable_resize.setText(i18n.t("mode2_controls.enable_resize", default="Enable Image Resizing"))
        self.lbl_res_mode.setText(i18n.t("mode2_controls.resize_mode", default="Resize Method:"))
        self.lbl_max_edge.setText(i18n.t("mode2_controls.max_edge", default="Max Edge (px):"))
        self.lbl_w.setText(i18n.t("mode2_controls.width", default="Width (px):"))
        self.lbl_h.setText(i18n.t("mode2_controls.height", default="Height (px):"))
        self.lbl_pct.setText(i18n.t("mode2_controls.percentage", default="Scale (%):"))
        self.lbl_filter.setText(i18n.t("mode2_controls.filter", default="Resampling Filter:"))

        self.output_group_box.setTitle(i18n.t("output.title", default="Output Destination"))
        self.radio_dest_suffix.setText(i18n.t("output.dest_suffix", default="Save in source folder with suffix"))
        self.lbl_suffix.setText(i18n.t("output.suffix_text", default="Suffix:"))
        self.radio_dest_custom.setText(i18n.t("output.dest_custom", default="Save to custom directory"))
        self.btn_browse.setText(i18n.t("output.browse", default="Browse..."))
        self.radio_dest_overwrite.setText(i18n.t("output.dest_overwrite", default="Overwrite original files"))
        self.chk_backup.setText(i18n.t("output.backup_bak", default="Create backup file (.bak) before overwriting"))
