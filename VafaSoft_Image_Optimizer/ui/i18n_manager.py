"""
VafaSoft Image Optimizer Pro - Bilingual (Persian/English), Theme & BiDi Engine
Provides dynamic switching between Persian & English, Pure Black Dark Theme & Light Theme,
BiDi text protection, and compact minimal control styling with checkmark icons.
"""

from __future__ import annotations
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional
import datetime

# TOML parsing: Python 3.11+ has tomllib built-in
try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore

from PySide6.QtCore import QLocale, QObject, Signal, Qt
from PySide6.QtWidgets import QApplication

# Try importing jdatetime for Jalali calendar; fallback to pure Python converter
try:
    import jdatetime
    HAS_JDATETIME = True
except ImportError:
    HAS_JDATETIME = False


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Pure-Python Gregorian to Jalali (Solar Hijri) calendar converter fallback."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy if (gm > 2) else (gy - 1)
    days = (365 * gy) + ((gy2 + 4) // 4) - ((gy2 + 100) // 100) + ((gy2 + 400) // 400) - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


def to_persian_digits(text: str | int) -> str:
    """Converts English numerals to Persian numerals."""
    persian_digits = "۰۱۲۳۴۵۶۷۸۹"
    s = str(text)
    return "".join(persian_digits[int(ch)] if ch.isdigit() else ch for ch in s)


class I18nManager(QObject):
    """
    Singleton Internationalization, Theme, and BiDi manager.
    Handles dynamic language switching, theme toggling, and compact minimal stylesheets.
    """
    language_changed = Signal(str)
    theme_changed = Signal(str)

    _instance: Optional["I18nManager"] = None

    def __init__(self, lang_dir: Optional[Path] = None):
        super().__init__()
        if lang_dir is None:
            self.lang_dir = Path(__file__).resolve().parent.parent / "lang"
        else:
            self.lang_dir = Path(lang_dir)

        self._current_lang = "fa"
        self._current_theme = "dark"
        self._translations: Dict[str, Dict[str, Any]] = {"en": {}, "fa": {}}
        self._load_translations()

    @classmethod
    def instance(cls, lang_dir: Optional[Path] = None) -> "I18nManager":
        if cls._instance is None:
            cls._instance = I18nManager(lang_dir)
        return cls._instance

    def _load_translations(self) -> None:
        """Loads all TOML translation files from the lang directory."""
        for code in ["en", "fa"]:
            path = self.lang_dir / f"{code}.toml"
            if path.exists():
                try:
                    with open(path, "rb") as f:
                        self._translations[code] = tomllib.load(f)
                except Exception as e:
                    print(f"Error loading translation {path}: {e}", file=sys.stderr)
                    self._translations[code] = {}

    @property
    def current_lang(self) -> str:
        return self._current_lang

    @property
    def current_theme(self) -> str:
        return self._current_theme

    def set_language(self, lang_code: str) -> None:
        """Sets application language ('fa' or 'en') and updates layout direction."""
        if lang_code not in ["fa", "en"]:
            lang_code = "fa"

        if self._current_lang == lang_code:
            return

        self._current_lang = lang_code
        self.apply_layout_direction()
        self.apply_theme()
        self.language_changed.emit(lang_code)

    def set_theme(self, theme_name: str) -> None:
        """Sets application theme ('dark' or 'light') and applies stylesheet."""
        if theme_name not in ["dark", "light"]:
            theme_name = "dark"

        if self._current_theme == theme_name:
            return

        self._current_theme = theme_name
        self.apply_theme()
        self.theme_changed.emit(theme_name)

    def apply_theme(self) -> None:
        """Applies current stylesheet to the QApplication instance."""
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(self.get_stylesheet())

    def apply_layout_direction(self) -> None:
        """Applies Qt layout direction based on current language and enforces English digits in numeric inputs."""
        QLocale.setDefault(QLocale.c())
        app = QApplication.instance()
        if app is not None:
            if self._current_lang == "fa":
                app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            else:
                app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    def is_rtl(self) -> bool:
        return self._current_lang == "fa"

    def t(self, key_path: str, default: str = "", **kwargs) -> str:
        """
        Translates a dotted key path (e.g. 'settings.mode1_name').
        Falls back to English if missing in Persian.
        """
        keys = key_path.split(".")
        val = self._lookup(self._translations.get(self._current_lang, {}), keys)
        if val is None and self._current_lang != "en":
            val = self._lookup(self._translations.get("en", {}), keys)

        if val is None:
            return default or key_path

        text = str(val)
        if kwargs:
            try:
                text = text.format(**kwargs)
            except Exception:
                pass
        return text

    def _lookup(self, root: Dict[str, Any], keys: list[str]) -> Optional[Any]:
        curr: Any = root
        for k in keys:
            if isinstance(curr, dict) and k in curr:
                curr = curr[k]
            else:
                return None
        return curr

    # ==================== BiDi & Formatting Helpers ====================

    @staticmethod
    def bidi_ltr(text: Any) -> str:
        """Wraps content in Unicode Left-to-Right Marks (\\u200E...\\u200E)."""
        s = str(text).strip()
        return f"\u200E{s}\u200E"

    @classmethod
    def format_bytes(cls, bytes_count: int | float, unit: str = "auto") -> str:
        """
        Formats byte count to human-readable size wrapped in BiDi LTR protection.
        Supports explicit unit ('KB', 'MB', 'GB', 'TB') or 'auto'.
        """
        if bytes_count < 0:
            bytes_count = 0

        unit_upper = str(unit).upper()
        unit_divisors = {
            "KB": 1024.0,
            "MB": 1024.0 ** 2,
            "GB": 1024.0 ** 3,
            "TB": 1024.0 ** 4,
        }
        if unit_upper in unit_divisors:
            val = float(bytes_count) / unit_divisors[unit_upper]
            if val == 0:
                formatted = f"0.00 {unit_upper}"
            elif val < 0.01:
                formatted = f"{val:.4f} {unit_upper}"
            elif val >= 100:
                formatted = f"{val:.1f} {unit_upper}"
            else:
                formatted = f"{val:.2f} {unit_upper}"
            return cls.bidi_ltr(formatted)

        units = ["B", "KB", "MB", "GB", "TB"]
        size = float(bytes_count)
        idx = 0
        while size >= 1024.0 and idx < len(units) - 1:
            size /= 1024.0
            idx += 1

        if idx == 0:
            formatted = f"{int(size)} {units[idx]}"
        elif size >= 100:
            formatted = f"{size:.1f} {units[idx]}"
        else:
            formatted = f"{size:.2f} {units[idx]}"

        return cls.bidi_ltr(formatted)

    @classmethod
    def format_dimensions(cls, w: int, h: int) -> str:
        """Formats pixel dimensions safely for BiDi."""
        return cls.bidi_ltr(f"{w}x{h}")

    @classmethod
    def format_percent(cls, pct: float, signed: bool = True) -> str:
        """Formats percentages safely for BiDi."""
        sign = ("+" if pct > 0 else "") if signed else ""
        return cls.bidi_ltr(f"{sign}{pct:.1f}%")

    def get_current_date_display(self) -> str:
        """Returns Jalali date for Persian mode, Gregorian date for English mode."""
        now = datetime.datetime.now()
        if self._current_lang == "fa":
            if HAS_JDATETIME:
                j_now = jdatetime.datetime.now()
                date_str = j_now.strftime("%Y/%m/%d")
                return self.bidi_ltr(to_persian_digits(date_str))
            else:
                jy, jm, jd = gregorian_to_jalali(now.year, now.month, now.day)
                date_str = f"{jy:04d}/{jm:02d}/{jd:02d}"
                return self.bidi_ltr(to_persian_digits(date_str))
        else:
            return self.bidi_ltr(now.strftime("%Y-%m-%d"))

    # ==================== Stylesheet Generator ====================

    def get_stylesheet(self, theme: Optional[str] = None) -> str:
        """
        Generates a compact, minimal, sleek Qt stylesheet.
        Supports:
        - Pure Charcoal Black Dark Theme (no purplish tint)
        - Crisp Clean Light Theme
        - Native vector checkmark in checkboxes (no filled squares!)
        - Compact minimal menu and control sizing
        """
        active_theme = theme or self._current_theme

        font_family = (
            '"Vazirmatn", "Segoe UI", "Tahoma", sans-serif'
            if self._current_lang == "fa"
            else '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
        )

        assets_dir = Path(__file__).resolve().parent.parent / "assets"
        checkmark_png = str(assets_dir / "checkmark.png").replace("\\", "/")
        spin_up_png = str(assets_dir / ("spin_up_light.png" if active_theme == "light" else "spin_up_dark.png")).replace("\\", "/")
        spin_down_png = str(assets_dir / ("spin_down_light.png" if active_theme == "light" else "spin_down_dark.png")).replace("\\", "/")

        if active_theme == "light":
            # Clean Light Theme Palette
            c_bg_main = "#F1F3F5"
            c_bg_panel = "#FFFFFF"
            c_bg_card = "#FFFFFF"
            c_bg_input = "#FFFFFF"
            c_border = "#D1D5DB"
            c_border_light = "#E5E7EB"
            c_text_primary = "#1F2937"
            c_text_secondary = "#4B5563"
            c_text_muted = "#6B7280"
            c_accent = "#0284C7"
            c_accent_hover = "#0369A1"
            c_accent_active = "#075985"
            c_table_alt = "#F9FAFB"
            c_selection = "#E0F2FE"
            c_selection_text = "#0284C7"
            c_menu_hover = "#F3F4F6"
            c_btn_sec_bg = "#F3F4F6"
            c_btn_sec_border = "#D1D5DB"
            c_btn_sec_text = "#374151"
            c_btn_sec_hover = "#E5E7EB"
            c_slider_groove = "#E2E8F0"
        else:
            # Pure Black Dark Theme Palette (No Purplish Tones)
            c_bg_main = "#0F0F10"
            c_bg_panel = "#171718"
            c_bg_card = "#1C1C1D"
            c_bg_input = "#1E1E20"
            c_border = "#2B2B2E"
            c_border_light = "#38383C"
            c_text_primary = "#EEEEEE"
            c_text_secondary = "#B0B0B5"
            c_text_muted = "#7A7A80"
            c_accent = "#0284C7"
            c_accent_hover = "#0369A1"
            c_accent_active = "#075985"
            c_table_alt = "#131314"
            c_selection = "#0369A1"
            c_selection_text = "#FFFFFF"
            c_menu_hover = "#252528"
            c_btn_sec_bg = "#222224"
            c_btn_sec_border = "#333336"
            c_btn_sec_text = "#E2E8F0"
            c_btn_sec_hover = "#2E2E32"
            c_slider_groove = "#2B2B2E"

        return f"""
        * {{
            font-family: {font_family};
            font-size: 9pt;
            color: {c_text_primary};
        }}
        QMainWindow, QDialog {{
            background-color: {c_bg_main};
        }}
        QDockWidget, QScrollArea {{
            background-color: {c_bg_main};
            border: none;
        }}
        QScrollArea > QWidget > QWidget {{
            background-color: {c_bg_main};
        }}
        QLabel, QCheckBox, QRadioButton {{
            background-color: transparent;
        }}
        QLabel:disabled {{
            color: {"#9CA3AF" if active_theme == "light" else "#52525B"};
        }}
        QFrame#previewTopBar {{
            background-color: {c_bg_panel};
            border-bottom: 1px solid {c_border};
        }}

        /* Compact & Minimal Menu Bar */
        QMenuBar {{
            background-color: {c_bg_panel};
            border-bottom: 1px solid {c_border};
            padding: 1px 4px;
        }}
        QMenuBar::item {{
            padding: 3px 8px;
            border-radius: 3px;
            background: transparent;
            font-size: 11.5px;
        }}
        QMenuBar::item:selected {{
            background-color: {c_menu_hover};
            color: {c_accent};
        }}

        /* Compact Minimal Dropdown Menus */
        QMenu {{
            background-color: {c_bg_panel};
            border: 1px solid {c_border};
            border-radius: 4px;
            padding: 2px;
        }}
        QMenu::item {{
            padding: 4px 16px 4px 12px;
            border-radius: 3px;
            font-size: 11.5px;
        }}
        QMenu::item:selected {{
            background-color: {c_accent};
            color: #FFFFFF;
        }}
        QMenu::item:disabled {{
            color: {"#9CA3AF" if active_theme == "light" else "#52525B"};
            background-color: transparent;
        }}
        QMenu::item:selected:disabled {{
            background-color: transparent;
            color: {"#9CA3AF" if active_theme == "light" else "#52525B"};
        }}
        QMenu::separator {{
            height: 1px;
            background-color: {c_border};
            margin: 2px 4px;
        }}

        /* Compact Toolbar */
        QToolBar {{
            background-color: {c_bg_panel};
            border-bottom: 1px solid {c_border};
            spacing: 4px;
            padding: 2px 8px;
        }}
        QToolButton {{
            background-color: {c_btn_sec_bg};
            border: 1px solid {c_btn_sec_border};
            border-radius: 4px;
            padding: 4px 8px;
            font-weight: 500;
            font-size: 11px;
        }}
        QToolButton:hover {{
            background-color: {c_accent};
            border-color: {c_accent};
            color: #FFFFFF;
        }}
        QToolButton:pressed {{
            background-color: {c_accent_active};
        }}

        /* Compact Dock Widgets */
        QDockWidget {{
            titlebar-close-icon: none;
            titlebar-normal-icon: none;
        }}
        QDockWidget::title {{
            background-color: {c_bg_panel};
            padding: 4px 8px;
            border-bottom: 1px solid {c_border};
            font-weight: bold;
            font-size: 11.5px;
            color: {c_accent};
        }}

        /* Compact Tabs */
        QTabWidget::pane {{
            border: 1px solid {c_border};
            border-radius: 4px;
            background-color: {c_bg_panel};
            padding: 2px;
        }}
        QTabBar::tab {{
            background-color: {c_bg_main};
            border: 1px solid {c_border};
            border-bottom: none;
            border-top-left-radius: 4px;
            border-top-right-radius: 4px;
            padding: 4px 12px;
            margin-right: 2px;
            font-size: 11px;
            color: {c_text_muted};
        }}
        QTabBar::tab:selected {{
            background-color: {c_bg_panel};
            color: {c_accent};
            border-bottom: 2px solid {c_accent};
            font-weight: bold;
        }}
        QTabBar::tab:hover:!selected {{
            background-color: {c_bg_panel};
            color: {c_text_primary};
        }}

        /* Compact Buttons */
        QPushButton {{
            background-color: {c_accent};
            border: 1px solid {c_accent};
            border-radius: 4px;
            padding: 4px 12px;
            font-weight: 600;
            font-size: 11px;
            color: #FFFFFF;
            min-height: 20px;
        }}
        QPushButton:hover {{
            background-color: {c_accent_hover};
            border-color: {c_accent_hover};
        }}
        QPushButton:pressed {{
            background-color: {c_accent_active};
        }}
        QPushButton:disabled {{
            background-color: {c_btn_sec_bg};
            border-color: {c_border};
            color: {c_text_muted};
        }}
        QPushButton#btnSecondary {{
            background-color: {c_btn_sec_bg};
            border: 1px solid {c_btn_sec_border};
            color: {c_btn_sec_text};
        }}
        QPushButton#btnSecondary:hover {{
            background-color: {c_btn_sec_hover};
            color: {c_text_primary};
        }}
        QPushButton#btnDanger {{
            background-color: #BE123C;
            border: 1px solid #BE123C;
            color: #FFFFFF;
        }}
        QPushButton#btnDanger:hover {{
            background-color: #9F1239;
        }}
        QPushButton#btnZoom {{
            padding: 0px;
            font-weight: bold;
        }}

        /* Compact Inputs */
        QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
            background-color: {c_bg_input};
            border: 1px solid {c_border};
            border-radius: 4px;
            padding: 3px 6px;
            font-size: 11px;
            color: {c_text_primary};
            selection-background-color: {c_accent};
            min-height: 18px;
        }}
        QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
            border: 1px solid {c_accent};
        }}
        QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
            background-color: {c_bg_main};
            color: {"#9CA3AF" if active_theme == "light" else "#52525B"};
            border-color: {c_border_light};
        }}
        QSpinBox, QDoubleSpinBox {{
            padding-right: 17px;
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 14px;
            margin: 1px 1px 0px 0px;
            border-left: 1px solid {c_border};
            border-bottom: 1px solid {c_border_light};
            border-top-right-radius: 2px;
            background-color: {c_btn_sec_bg};
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 14px;
            margin: 0px 1px 1px 0px;
            border-left: 1px solid {c_border};
            border-bottom-right-radius: 2px;
            background-color: {c_btn_sec_bg};
        }}
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
            background-color: {c_btn_sec_hover};
        }}
        QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed,
        QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {{
            background-color: {c_accent};
        }}
        QSpinBox::up-button:disabled, QDoubleSpinBox::up-button:disabled,
        QSpinBox::down-button:disabled, QDoubleSpinBox::down-button:disabled {{
            background-color: {c_bg_main};
            border-color: {c_border_light};
        }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
            image: url({spin_up_png});
            width: 7px;
            height: 7px;
        }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
            image: url({spin_down_png});
            width: 7px;
            height: 7px;
        }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 18px;
            border-left: 1px solid {c_border};
        }}
        QComboBox::down-arrow {{
            image: url({spin_down_png});
            width: 8px;
            height: 8px;
        }}
        QComboBox QAbstractItemView {{
            background-color: {c_bg_panel};
            border: 1px solid {c_border};
            selection-background-color: {c_accent};
            selection-color: #FFFFFF;
            padding: 2px;
        }}

        /* Compact Sliders (RTL-aware filled track) */
        QSlider::groove:horizontal {{
            height: 4px;
            background: {c_slider_groove};
            border-radius: 2px;
        }}
        QSlider::sub-page:horizontal {{
            background: {c_slider_groove if self._current_lang == "fa" else c_accent};
            border-radius: 2px;
        }}
        QSlider::add-page:horizontal {{
            background: {c_accent if self._current_lang == "fa" else c_slider_groove};
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            background: {c_accent};
            border: 2px solid {c_bg_panel};
            width: 13px;
            margin-top: -5px;
            margin-bottom: -5px;
            border-radius: 6px;
        }}
        QSlider::handle:horizontal:hover {{
            background: #38BDF8;
        }}
        QSlider::sub-page:horizontal:disabled,
        QSlider::add-page:horizontal:disabled {{
            background: {c_slider_groove};
        }}
        QSlider::handle:horizontal:disabled {{
            background: {"#9CA3AF" if active_theme == "light" else "#52525B"};
            border: 2px solid {c_bg_panel};
        }}

        /* CHECKBOX WITH TRUE TICK MARK (NO FILLED SQUARE) */
        QCheckBox {{
            spacing: 6px;
            font-size: 11px;
            color: {c_text_primary};
        }}
        QCheckBox::indicator {{
            width: 14px;
            height: 14px;
            border-radius: 3px;
            border: 1px solid {c_border_light};
            background-color: {c_bg_input};
        }}
        QCheckBox::indicator:hover {{
            border-color: {c_accent};
        }}
        QCheckBox::indicator:checked {{
            background-color: {c_accent};
            border-color: {c_accent};
            image: url('{checkmark_png}');
        }}
        QCheckBox:disabled {{
            color: {"#9CA3AF" if active_theme == "light" else "#52525B"};
        }}
        QCheckBox::indicator:disabled {{
            background-color: {c_bg_main};
            border-color: {c_border_light};
        }}

        /* Radio Buttons */
        QRadioButton {{
            spacing: 6px;
            font-size: 11.5px;
            color: {c_text_primary};
        }}
        QRadioButton:disabled {{
            color: {"#9CA3AF" if active_theme == "light" else "#52525B"};
        }}
        QRadioButton::indicator {{
            width: 14px;
            height: 14px;
            border-radius: 8px;
            border: 1.5px solid {c_border};
            background-color: {c_bg_input};
        }}
        QRadioButton::indicator:hover {{
            border-color: {c_accent};
        }}
        QRadioButton::indicator:disabled {{
            background-color: {c_bg_main};
            border-color: {c_border_light};
        }}
        QRadioButton::indicator:checked {{
            border: 1.5px solid {c_accent};
            background-color: qradialgradient(
                cx: 0.5, cy: 0.5, radius: 0.48,
                fx: 0.5, fy: 0.5,
                stop: 0 {c_accent},
                stop: 0.52 {c_accent},
                stop: 0.58 {c_bg_input},
                stop: 1 {c_bg_input}
            );
        }}
        QRadioButton::indicator:checked:disabled {{
            border: 1.5px solid {c_border_light};
            background-color: {c_bg_main};
        }}

        /* Compact Table */
        QTableWidget {{
            background-color: {c_bg_panel};
            alternate-background-color: {c_table_alt};
            border: 1px solid {c_border};
            border-radius: 4px;
            gridline-color: {c_border};
            selection-background-color: {c_selection};
            selection-color: {c_selection_text};
            font-size: 11px;
        }}
        QHeaderView::section {{
            background-color: {c_bg_main};
            color: {c_text_muted};
            font-weight: 600;
            font-size: 10.5px;
            padding: 4px 6px;
            border: none;
            border-bottom: 1px solid {c_border};
            border-right: 1px solid {c_border};
        }}

        /* Compact Scrollbars */
        QScrollBar:vertical {{
            border: none;
            background: {c_bg_main};
            width: 8px;
            margin: 0;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical {{
            background: {c_border_light};
            min-height: 20px;
            border-radius: 4px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {c_text_muted};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
        }}
        QScrollBar:horizontal {{
            border: none;
            background: {c_bg_main};
            height: 8px;
            margin: 0;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {c_border_light};
            min-width: 20px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {c_text_muted};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
            width: 0px;
        }}

        /* Compact Progress Bar */
        QProgressBar {{
            border: 1px solid {c_border};
            border-radius: 3px;
            text-align: center;
            background-color: {c_bg_input};
            color: {c_text_primary};
            font-size: 10px;
            font-weight: bold;
        }}
        QProgressBar::chunk {{
            background: {c_accent};
            border-radius: 2px;
        }}

        /* Status Bar */
        QStatusBar {{
            background-color: {c_bg_panel};
            border-top: 1px solid {c_border};
            padding: 1px 6px;
            color: {c_text_muted};
            font-size: 11px;
        }}
        QStatusBar QLabel {{
            padding: 0 4px;
        }}

        /* Compact Group Boxes */
        QGroupBox {{
            background-color: {c_bg_panel};
            border: 1px solid {c_border};
            border-radius: 4px;
            margin-top: 8px;
            padding-top: 8px;
            padding-bottom: 4px;
            font-weight: 600;
            font-size: 11px;
            color: {c_accent};
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            subcontrol-position: top left;
            padding: 0 4px;
        }}
        """
