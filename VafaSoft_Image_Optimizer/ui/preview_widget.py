"""
VafaSoft Image Optimizer Pro - Interactive Split-Screen Comparison Canvas
Features draggable curtain splitter, mouse-wheel zoom centered on cursor,
pan navigation, checkerboard transparency background, and live HUD metrics overlay.
"""

from __future__ import annotations
import math
from typing import Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QCursor, QFont, QFontMetrics, QImage,
    QPainter, QPainterPath, QPen, QPixmap, QWheelEvent, QMouseEvent
)
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget, QFrame
)
from PIL import Image

from ui.i18n_manager import I18nManager


def pil_to_qimage(pil_img: Optional[Image.Image]) -> Optional[QImage]:
    """Converts a PIL Image to QImage (thread-safe, can run on worker threads)."""
    if pil_img is None:
        return None
    try:
        if pil_img.mode == "RGBA":
            data = pil_img.tobytes("raw", "RGBA")
            return QImage(
                data, pil_img.width, pil_img.height,
                pil_img.width * 4, QImage.Format.Format_RGBA8888
            ).copy()
        rgb_img = pil_img.convert("RGB")
        data = rgb_img.tobytes("raw", "RGB")
        return QImage(
            data, rgb_img.width, rgb_img.height,
            rgb_img.width * 3, QImage.Format.Format_RGB888
        ).copy()
    except Exception:
        return None


def pil_to_qpixmap(pil_img: Optional[Image.Image]) -> Optional[QPixmap]:
    """Converts a PIL Image to QPixmap cleanly with explicit stride alignment."""
    qimg = pil_to_qimage(pil_img)
    return QPixmap.fromImage(qimg) if qimg is not None else None


class SplitCanvas(QWidget):
    """Custom canvas painting the split comparison, divider curtain, zoom, and pan."""

    empty_double_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._pixmap_before: Optional[QPixmap] = None
        self._pixmap_after: Optional[QPixmap] = None

        # Split position: 0.0 (left) to 1.0 (right), default 0.5 (center)
        self._split_pos: float = 0.5
        self._is_dragging_split: bool = False
        self._is_panning: bool = False
        self._last_mouse_pos = QPointF(0, 0)

        # Zoom & Pan
        self._scale: float = 1.0
        self._pan = QPointF(0, 0)
        self._crisp_pixels: bool = False

        # Metrics for HUD
        self._metrics: dict = {
            "original_size": 0,
            "compressed_size": 0,
            "saved_bytes": 0,
            "saved_percent": 0.0,
            "ssim": 1.0,
            "dimensions": (0, 0),
        }

        # Checkerboard brush for transparency
        self._checkerboard = self._create_checkerboard()

    def _create_checkerboard(self) -> QBrush:
        """Creates a subtle checkerboard pattern for transparent regions."""
        is_light = I18nManager.instance().current_theme == "light"
        c1 = QColor(255, 255, 255) if is_light else QColor(26, 26, 28)
        c2 = QColor(230, 233, 238) if is_light else QColor(16, 16, 18)

        pix = QPixmap(16, 16)
        p = QPainter(pix)
        p.fillRect(0, 0, 8, 8, c1)
        p.fillRect(8, 8, 8, 8, c1)
        p.fillRect(8, 0, 8, 8, c2)
        p.fillRect(0, 8, 8, 8, c2)
        p.end()
        return QBrush(pix)

    def update_theme(self) -> None:
        """Refreshes canvas brushes and colors when theme changes."""
        self._checkerboard = self._create_checkerboard()
        self.update()

    def set_images(
        self,
        before_img: Optional[Image.Image],
        after_img: Optional[Image.Image],
        metrics: Optional[dict] = None,
        preserve_view: bool = False,
        before_qimg: Optional[QImage] = None,
        after_qimg: Optional[QImage] = None,
    ) -> None:
        """Sets before and after images, optionally preserving current zoom and pan."""
        self._pixmap_before = (
            QPixmap.fromImage(before_qimg) if before_qimg is not None else pil_to_qpixmap(before_img)
        )
        self._pixmap_after = (
            QPixmap.fromImage(after_qimg) if after_qimg is not None else pil_to_qpixmap(after_img)
        )
        self._crisp_pixels = bool(
            (metrics and metrics.get("is_indexed"))
            or (before_img is not None and before_img.mode in ("P", "1"))
            or (after_img is not None and after_img.mode in ("P", "1"))
        )
        if metrics:
            self._metrics.update(metrics)
        else:
            self._metrics = {
                "original_size": 0,
                "compressed_size": 0,
                "saved_bytes": 0,
                "saved_percent": 0.0,
                "ssim": 1.0,
                "dimensions": (
                    before_img.size if before_img else (0, 0)
                ),
            }

        if not preserve_view:
            self.fit_to_screen()
        self.update()

    def fit_to_screen(self) -> None:
        """Calculates scale and pan to center and fit the image within canvas bounds."""
        if self._pixmap_before is None and self._pixmap_after is None:
            self._scale = 1.0
            self._pan = QPointF(0, 0)
            self.update()
            return

        ref_pix = self._pixmap_before or self._pixmap_after
        img_w = ref_pix.width()
        img_h = ref_pix.height()
        canvas_w = max(10, self.width() - 40)
        canvas_h = max(10, self.height() - 70)

        scale_w = canvas_w / float(img_w)
        scale_h = canvas_h / float(img_h)
        self._scale = min(scale_w, scale_h, 1.0)
        if self._scale <= 0:
            self._scale = 1.0

        # Center image
        scaled_w = img_w * self._scale
        scaled_h = img_h * self._scale
        self._pan = QPointF((self.width() - scaled_w) / 2.0, (self.height() - scaled_h) / 2.0)
        self.update()

    def set_actual_size(self) -> None:
        """Sets scale to 1:1 pixel."""
        ref_pix = self._pixmap_before or self._pixmap_after
        if ref_pix:
            self._scale = 1.0
            self._pan = QPointF(
                (self.width() - ref_pix.width()) / 2.0,
                (self.height() - ref_pix.height()) / 2.0
            )
            self.update()

    def zoom_step(self, factor: float) -> None:
        """Zooms by factor centered at screen center."""
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        self._zoom_at(center, factor)

    def _clamp_pan(self) -> None:
        """
        Keeps the zoomed/panned image cleanly framed inside the viewport:
        - Centers the image along any axis where scaled size <= canvas size.
        - Clamps pan to canvas edges when scaled size > canvas size so the image
          never drifts off-screen into empty margins.
        """
        ref_pix = self._pixmap_before or self._pixmap_after
        if ref_pix is None:
            return
        cw = float(self.width())
        ch = float(self.height())
        sw = ref_pix.width() * self._scale
        sh = ref_pix.height() * self._scale

        if sw <= cw:
            px = (cw - sw) / 2.0
        else:
            px = max(cw - sw, min(0.0, self._pan.x()))

        if sh <= ch:
            py = (ch - sh) / 2.0
        else:
            py = max(ch - sh, min(0.0, self._pan.y()))

        self._pan = QPointF(px, py)

    def _zoom_at(self, cursor: QPointF, factor: float) -> None:
        new_scale = max(0.05, min(15.0, self._scale * factor))
        if math.isclose(new_scale, self._scale):
            return

        # Adjust pan so cursor point on image remains under cursor
        rel_x = (cursor.x() - self._pan.x()) / self._scale
        rel_y = (cursor.y() - self._pan.y()) / self._scale

        self._scale = new_scale
        self._pan = QPointF(
            cursor.x() - (rel_x * self._scale),
            cursor.y() - (rel_y * self._scale)
        )
        self._clamp_pan()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._clamp_pan()

    def _get_split_x(self) -> float:
        """
        Computes the screen X coordinate of the divider anchored to image space
        so zooming and panning keep the divider locked to the same image column,
        while clamping within viewport bounds so the handle is never lost off-screen.
        """
        ref_pix = self._pixmap_before or self._pixmap_after
        w = float(self.width())
        if ref_pix is None or ref_pix.width() <= 0:
            return w * self._split_pos
        scaled_w = ref_pix.width() * self._scale
        raw_x = self._pan.x() + scaled_w * self._split_pos
        return max(20.0, min(max(20.0, w - 20.0), raw_x))

    # ==================== Mouse & Wheel Events ====================

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            split_x = self._get_split_x()
            if abs(event.position().x() - split_x) <= 16:
                self._is_dragging_split = True
                self.setCursor(Qt.CursorShape.SplitHCursor)
            else:
                self._is_panning = True
                self._last_mouse_pos = event.position()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif event.button() == Qt.MouseButton.MiddleButton:
            self._is_panning = True
            self._last_mouse_pos = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        split_x = self._get_split_x()

        if self._is_dragging_split:
            ref_pix = self._pixmap_before or self._pixmap_after
            if ref_pix is not None and ref_pix.width() > 0:
                scaled_w = ref_pix.width() * self._scale
                new_split = (event.position().x() - self._pan.x()) / max(1.0, scaled_w)
                self._split_pos = max(0.0, min(1.0, new_split))
            else:
                self._split_pos = max(0.02, min(0.98, event.position().x() / max(1.0, float(self.width()))))
            self.update()

        elif self._is_panning:
            delta = event.position() - self._last_mouse_pos
            self._pan += delta
            self._last_mouse_pos = event.position()
            self._clamp_pan()
            self.update()

        else:
            if abs(event.position().x() - split_x) <= 16:
                self.setCursor(Qt.CursorShape.SplitHCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._is_dragging_split = False
        self._is_panning = False
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._pixmap_before is None
            and self._pixmap_after is None
        ):
            self.empty_double_clicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta != 0:
            factor = 1.15 if delta > 0 else (1.0 / 1.15)
            self._zoom_at(event.position(), factor)
        event.accept()

    # ==================== Paint Logic ====================

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Render exact nearest-neighbor pixels when zooming in on indexed/palette images
        use_smooth = not (self._crisp_pixels and self._scale >= 1.0)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, use_smooth)

        w, h = self.width(), self.height()
        is_light = I18nManager.instance().current_theme == "light"

        # Canvas background (pure dark black or clean light)
        bg_col = QColor("#E2E8F0") if is_light else QColor("#0E0E10")
        painter.fillRect(0, 0, w, h, bg_col)

        if self._pixmap_before is None and self._pixmap_after is None:
            self._paint_empty_state(painter, w, h)
            return

        ref_pix = self._pixmap_before or self._pixmap_after
        target_w = ref_pix.width() * self._scale
        target_h = ref_pix.height() * self._scale
        img_rect = QRectF(self._pan.x(), self._pan.y(), target_w, target_h)

        # Draw checkerboard background under image
        painter.save()
        painter.fillRect(img_rect, self._checkerboard)
        painter.restore()

        split_x = self._get_split_x()

        # Draw Before (Left side of split_x)
        if self._pixmap_before:
            painter.save()
            clip_left = QRectF(0, 0, split_x, h)
            painter.setClipRect(clip_left)
            painter.drawPixmap(img_rect.toRect(), self._pixmap_before)
            painter.restore()

        # Draw After (Right side of split_x)
        if self._pixmap_after:
            painter.save()
            clip_right = QRectF(split_x, 0, w - split_x, h)
            painter.setClipRect(clip_right)
            painter.drawPixmap(img_rect.toRect(), self._pixmap_after)
            painter.restore()

        # Draw vertical divider line
        divider_pen = QPen(QColor("#38BDF8"), 2)
        painter.setPen(divider_pen)
        painter.drawLine(int(split_x), 0, int(split_x), h)

        # Draw Divider Handle (Center circular pill with arrows)
        handle_y = h / 2.0
        handle_r = 18.0
        handle_rect = QRectF(split_x - handle_r, handle_y - handle_r, handle_r * 2, handle_r * 2)

        painter.setPen(QPen(QColor("#0F172A"), 2))
        painter.setBrush(QBrush(QColor("#38BDF8")))
        painter.drawEllipse(handle_rect)

        # Arrow glyphs on handle
        painter.setPen(QColor("#0F172A"))
        font = QFont("Segoe UI", 11, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(handle_rect, Qt.AlignmentFlag.AlignCenter, "◂||▸")

        # Floating Badges: "BEFORE" & "AFTER"
        self._paint_badges(painter, w, h, split_x)

        # Live Metrics Overlay HUD
        self._paint_hud(painter, w, h)

    def _paint_empty_state(self, painter: QPainter, w: int, h: int) -> None:
        """Paints placeholder when no image is loaded."""
        i18n = I18nManager.instance()
        is_light = i18n.current_theme == "light"
        hint_text = i18n.t("preview.no_image", default="Drag & drop images here or select from queue to preview")

        font = QFont("Segoe UI", 11)
        painter.setFont(font)

        # Center card
        card_w = min(420, w - 30)
        card_h = 100
        card_rect = QRectF((w - card_w) / 2.0, (h - card_h) / 2.0, card_w, card_h)

        card_bg = QColor(255, 255, 255, 200) if is_light else QColor(24, 24, 26, 180)
        card_border = QColor(209, 213, 219) if is_light else QColor(48, 48, 52)
        text_color = QColor(75, 85, 99) if is_light else QColor(160, 160, 165)

        painter.setBrush(card_bg)
        painter.setPen(QPen(card_border, 1, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(card_rect, 8, 8)

        painter.setPen(text_color)
        painter.drawText(card_rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, hint_text)

    def _paint_badges(self, painter: QPainter, w: int, h: int, split_x: float) -> None:
        """Paints floating BEFORE and AFTER labels."""
        i18n = I18nManager.instance()
        is_light = i18n.current_theme == "light"
        before_text = i18n.t("preview.before", default="BEFORE (Original)")
        after_text = i18n.t("preview.after", default="AFTER (Optimized)")

        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        fm = painter.fontMetrics()

        # Left badge (Before)
        if split_x > 70:
            bw = fm.horizontalAdvance(before_text) + 16
            b_rect = QRectF(14, 14, bw, 24)
            b_bg = QColor(255, 255, 255, 230) if is_light else QColor(24, 24, 26, 220)
            b_border = QColor(209, 213, 219) if is_light else QColor(48, 48, 52)
            b_text = QColor(31, 41, 55) if is_light else QColor(226, 232, 240)

            painter.setPen(QPen(b_border, 1))
            painter.setBrush(b_bg)
            painter.drawRoundedRect(b_rect, 4, 4)
            painter.setPen(b_text)
            painter.drawText(b_rect, Qt.AlignmentFlag.AlignCenter, before_text)

        # Right badge (After)
        if (w - split_x) > 70:
            aw = fm.horizontalAdvance(after_text) + 16
            a_rect = QRectF(w - aw - 14, 14, aw, 24)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(2, 132, 199, 230))
            painter.drawRoundedRect(a_rect, 4, 4)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(a_rect, Qt.AlignmentFlag.AlignCenter, after_text)

    def _paint_hud(self, painter: QPainter, w: int, h: int) -> None:
        """Paints the HUD bar with live comparison metrics."""
        orig_sz = self._metrics.get("original_size", 0)
        comp_sz = self._metrics.get("compressed_size", 0)
        saved_pct = self._metrics.get("saved_percent", 0.0)
        ssim_val = self._metrics.get("ssim", 1.0)
        dims = self._metrics.get("dimensions", (0, 0))

        if orig_sz == 0 and comp_sz == 0 and dims == (0, 0):
            return

        i18n = I18nManager.instance()
        is_light = i18n.current_theme == "light"
        b_ltr = i18n.bidi_ltr

        orig_str = i18n.format_bytes(orig_sz)
        comp_str = i18n.format_bytes(comp_sz)
        pct_str = i18n.format_percent(saved_pct, signed=False)
        dims_str = i18n.format_dimensions(dims[0], dims[1])
        ssim_str = b_ltr(f"{ssim_val:.3f}")
        zoom_str = b_ltr(f"{int(self._scale * 100)}%")

        lbl_orig = i18n.t("preview.original_label", default="Original")
        lbl_comp = i18n.t("preview.compressed_label", default="Compressed")
        lbl_saved = i18n.t("preview.saved_label", default="Saved")
        lbl_ssim = i18n.t("preview.ssim_label", default="SSIM")

        hud_text = (
            f"{lbl_orig}: {orig_str}  |  "
            f"{lbl_comp}: {comp_str}  |  "
            f"{lbl_saved}: -{pct_str}  |  "
            f"{lbl_ssim}: {ssim_str}  |  "
            f"{dims_str}  |  "
            f"Zoom: {zoom_str}"
        )

        painter.setFont(QFont("Segoe UI", 9.5, QFont.Weight.Medium))
        fm = painter.fontMetrics()
        text_w = fm.horizontalAdvance(hud_text)
        hud_w = min(w - 24, text_w + 24)
        hud_h = 28
        hud_rect = QRectF((w - hud_w) / 2.0, h - hud_h - 10, hud_w, hud_h)

        hud_bg = QColor(255, 255, 255, 235) if is_light else QColor(18, 18, 20, 230)
        hud_border = QColor(2, 132, 199, 140)
        hud_text_col = QColor(31, 41, 55) if is_light else QColor(240, 240, 245)

        painter.setPen(QPen(hud_border, 1))
        painter.setBrush(hud_bg)
        painter.drawRoundedRect(hud_rect, 14, 14)

        painter.setPen(hud_text_col)
        painter.drawText(hud_rect, Qt.AlignmentFlag.AlignCenter, hud_text)


class PreviewWidget(QWidget):
    """Container widget pairing SplitCanvas with sleek zoom/pan control toolbar."""

    empty_double_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top Control Bar (Compact & Minimal)
        self.top_bar = QFrame(self)
        self.top_bar.setObjectName("previewTopBar")
        tb_layout = QHBoxLayout(self.top_bar)
        tb_layout.setContentsMargins(6, 2, 6, 2)
        tb_layout.setSpacing(4)

        self.title_label = QLabel(self)
        self.title_label.setStyleSheet("font-weight: bold; font-size: 11px;")
        tb_layout.addWidget(self.title_label)

        tb_layout.addStretch()

        self.btn_zoom_in = QPushButton("+", self)
        self.btn_zoom_in.setObjectName("btnZoom")
        self.btn_zoom_in.setFixedSize(24, 22)
        self.btn_zoom_in.clicked.connect(lambda: self.canvas.zoom_step(1.2))
        tb_layout.addWidget(self.btn_zoom_in)

        self.btn_zoom_out = QPushButton("-", self)
        self.btn_zoom_out.setObjectName("btnZoom")
        self.btn_zoom_out.setFixedSize(24, 22)
        self.btn_zoom_out.clicked.connect(lambda: self.canvas.zoom_step(1.0 / 1.2))
        tb_layout.addWidget(self.btn_zoom_out)

        self.btn_fit = QPushButton(self)
        self.btn_fit.setObjectName("btnSecondary")
        self.btn_fit.clicked.connect(lambda: self.canvas.fit_to_screen())
        tb_layout.addWidget(self.btn_fit)

        self.btn_actual = QPushButton(self)
        self.btn_actual.setObjectName("btnSecondary")
        self.btn_actual.clicked.connect(lambda: self.canvas.set_actual_size())
        tb_layout.addWidget(self.btn_actual)

        layout.addWidget(self.top_bar)

        # Main Split Canvas
        self.canvas = SplitCanvas(self)
        self.canvas.empty_double_clicked.connect(self.empty_double_clicked)
        layout.addWidget(self.canvas, 1)

        # Centered Processing Progress Overlay on top of Canvas
        self._progress_overlay = QFrame(self.canvas)
        self._progress_overlay.setObjectName("previewProgressOverlay")
        self._progress_overlay.setFixedSize(290, 74)
        self._progress_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        ov_layout = QVBoxLayout(self._progress_overlay)
        ov_layout.setContentsMargins(14, 10, 14, 10)
        ov_layout.setSpacing(8)

        self._progress_label = QLabel(self._progress_overlay)
        self._progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._progress_label.setWordWrap(False)
        ov_layout.addWidget(self._progress_label)

        self._progress_bar = QProgressBar(self._progress_overlay)
        self._progress_bar.setFixedHeight(8)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 0)
        ov_layout.addWidget(self._progress_bar)

        self._progress_overlay.hide()
        self._style_progress_overlay()

        self.retranslate_ui()
        I18nManager.instance().language_changed.connect(self.retranslate_ui)
        I18nManager.instance().theme_changed.connect(self._on_theme_changed)

    def _on_theme_changed(self) -> None:
        self.canvas.update_theme()
        self._style_progress_overlay()

    def _style_progress_overlay(self) -> None:
        is_light = I18nManager.instance().current_theme == "light"
        bg = "rgba(255, 255, 255, 235)" if is_light else "rgba(18, 22, 30, 230)"
        border = "#CBD5E1" if is_light else "#38BDF8"
        txt = "#1E293B" if is_light else "#F8FAFC"
        track = "#E2E8F0" if is_light else "#334155"
        self._progress_overlay.setStyleSheet(f"""
            QFrame#previewProgressOverlay {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QLabel {{
                color: {txt};
                font-weight: 600;
                border: none;
                background: transparent;
            }}
            QProgressBar {{
                border: none;
                background-color: {track};
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: #0284C7;
                border-radius: 4px;
            }}
        """)

    def _center_progress_overlay(self) -> None:
        cw = self.canvas.width()
        ch = self.canvas.height()
        ow = self._progress_overlay.width()
        oh = self._progress_overlay.height()
        self._progress_overlay.move(max(0, (cw - ow) // 2), max(0, (ch - oh) // 2))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._progress_overlay.isVisible():
            self._center_progress_overlay()

    def show_progress(self, message: str = "", value: int = -1, maximum: int = 0) -> None:
        """Displays centered progress indicator over the preview canvas."""
        self._progress_label.setText(message)
        if maximum > 0 and value >= 0:
            self._progress_bar.setRange(0, maximum)
            self._progress_bar.setValue(min(value, maximum))
        else:
            self._progress_bar.setRange(0, 0)
        self._center_progress_overlay()
        self._progress_overlay.show()
        self._progress_overlay.raise_()

    def hide_progress(self) -> None:
        """Hides the centered progress indicator."""
        self._progress_overlay.hide()

    def retranslate_ui(self) -> None:
        i18n = I18nManager.instance()
        self.title_label.setText(i18n.t("preview.title", default="Interactive Comparison Canvas"))
        self.btn_fit.setText(i18n.t("preview.fit_screen", default="Fit to Screen"))
        self.btn_actual.setText(i18n.t("preview.actual_size", default="1:1 Pixel"))
        self.canvas.update()

    def set_images(
        self,
        before_img: Optional[Image.Image],
        after_img: Optional[Image.Image],
        metrics: Optional[dict] = None,
        preserve_view: bool = False,
        before_qimg: Optional[QImage] = None,
        after_qimg: Optional[QImage] = None,
    ) -> None:
        self.canvas.set_images(
            before_img,
            after_img,
            metrics,
            preserve_view=preserve_view,
            before_qimg=before_qimg,
            after_qimg=after_qimg,
        )
