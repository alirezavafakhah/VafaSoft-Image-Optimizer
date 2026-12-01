"""
VafaSoft Image Optimizer Pro - Donate Dialog
Allows users to support the developer with clean, bilingual, theme-adaptive UI.
"""

from __future__ import annotations
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
)

from ui.i18n_manager import I18nManager


class DonateDialog(QDialog):
    """Modern Donate / Support Developer Dialog."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setModal(True)
        self.setFixedSize(440, 340)
        self._init_ui()
        self.retranslate_ui()
        I18nManager.instance().language_changed.connect(self.retranslate_ui)
        I18nManager.instance().theme_changed.connect(self._apply_theme_styling)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # Header Card
        self.header_card = QFrame(self)
        h_layout = QVBoxLayout(self.header_card)
        h_layout.setSpacing(6)
        h_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_title = QLabel(self.header_card)
        self.lbl_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #F59E0B;")
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_layout.addWidget(self.lbl_title)

        self.lbl_subtitle = QLabel(self.header_card)
        self.lbl_subtitle.setWordWrap(True)
        self.lbl_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_layout.addWidget(self.lbl_subtitle)

        layout.addWidget(self.header_card)

        # Support Info Card
        self.info_card = QFrame(self)
        info_layout = QVBoxLayout(self.info_card)
        info_layout.setSpacing(8)

        # Website / Donation Link
        row_web = QHBoxLayout()
        self.lbl_web_title = QLabel(self.info_card)
        self.lbl_web_title.setStyleSheet("font-weight: bold;")
        self.lbl_web_val = QLabel(self.info_card)
        self.lbl_web_val.setOpenExternalLinks(True)
        self.lbl_web_val.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        row_web.addWidget(self.lbl_web_title)
        row_web.addWidget(self.lbl_web_val)
        row_web.addStretch()
        info_layout.addLayout(row_web)

        # WhatsApp
        row_wa = QHBoxLayout()
        self.lbl_wa_title = QLabel(self.info_card)
        self.lbl_wa_title.setStyleSheet("font-weight: bold;")
        self.lbl_wa_val = QLabel(self.info_card)
        self.lbl_wa_val.setOpenExternalLinks(True)
        self.lbl_wa_val.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        row_wa.addWidget(self.lbl_wa_title)
        row_wa.addWidget(self.lbl_wa_val)
        row_wa.addStretch()
        info_layout.addLayout(row_wa)

        # Phone
        row_phone = QHBoxLayout()
        self.lbl_phone_title = QLabel(self.info_card)
        self.lbl_phone_title.setStyleSheet("font-weight: bold;")
        self.lbl_phone_val = QLabel("\u200E0913 277 2836\u200E", self.info_card)
        self.lbl_phone_val.setStyleSheet("font-weight: 600; color: #0284C7;")
        row_phone.addWidget(self.lbl_phone_title)
        row_phone.addWidget(self.lbl_phone_val)
        row_phone.addStretch()
        info_layout.addLayout(row_phone)

        layout.addWidget(self.info_card)
        layout.addStretch()

        # Close Button
        self.btn_close = QPushButton(self)
        self.btn_close.clicked.connect(self.accept)
        layout.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignCenter)

        self._apply_theme_styling()

    def _apply_theme_styling(self) -> None:
        is_light = I18nManager.instance().current_theme == "light"
        if is_light:
            card_style = """
                QFrame {
                    background-color: #FFFFFF;
                    border: 1px solid #D1D5DB;
                    border-radius: 6px;
                    padding: 10px;
                }
            """
        else:
            card_style = """
                QFrame {
                    background-color: #1A1A1C;
                    border: 1px solid #2B2B2E;
                    border-radius: 6px;
                    padding: 10px;
                }
            """
        self.header_card.setStyleSheet(card_style)
        self.info_card.setStyleSheet(card_style)

    def retranslate_ui(self) -> None:
        i18n = I18nManager.instance()
        is_fa = i18n.is_rtl()

        self.setWindowTitle("حمایت از برنامه‌نویس (Donate)" if is_fa else "Support Developer (Donate)")
        self.lbl_title.setText("☕ حمایت از توسعه نرم‌افزار" if is_fa else "☕ Support VafaSoft Development")
        self.lbl_subtitle.setText(
            "اگر این نرم‌افزار برای شما مفید بوده است، می‌توانید با حمایت مالی به توسعه و بهبود نسخه‌های آینده کمک کنید."
            if is_fa else
            "If you find this software useful, you can support the developer to keep improving future releases."
        )

        self.lbl_web_title.setText("وب‌سایت / درگاه حمایت:" if is_fa else "Website / Support:")
        self.lbl_web_val.setText(
            '<a href="https://VafaSoft.ir" style="color: #0284C7; text-decoration: none; font-weight: bold;">\u200Ehttps://VafaSoft.ir\u200E</a>'
        )

        self.lbl_wa_title.setText("واتساپ جهت هماهنگی:" if is_fa else "WhatsApp:")
        self.lbl_wa_val.setText(
            '<a href="https://wa.me/989132772836" style="color: #10B981; text-decoration: none; font-weight: bold;">\u200E+989132772836\u200E</a>'
        )

        self.lbl_phone_title.setText("شماره تماس:" if is_fa else "Phone:")
        self.btn_close.setText(i18n.t("dialog_about.btn_close", default="Close"))
