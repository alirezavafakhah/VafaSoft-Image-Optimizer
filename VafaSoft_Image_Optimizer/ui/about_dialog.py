"""
VafaSoft Image Optimizer Pro - About Dialog
Presents developer credits, website, phone, and WhatsApp with BiDi-safe LTR rendering.
"""

from __future__ import annotations
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
)

from ui.i18n_manager import I18nManager


class AboutDialog(QDialog):
    """Modern About Dialog displaying developer credits, website, phone, and WhatsApp."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setModal(True)
        self.setFixedSize(450, 470)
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

        # App Icon
        self.lbl_app_icon = QLabel(self.header_card)
        self.lbl_app_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_png = Path(__file__).resolve().parent.parent / "assets" / "app_icon.png"
        if icon_png.is_file():
            pix = QPixmap(str(icon_png)).scaled(
                64, 64,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.lbl_app_icon.setPixmap(pix)
        h_layout.addWidget(self.lbl_app_icon, 0, Qt.AlignmentFlag.AlignCenter)

        # Software Title
        self.lbl_app_name = QLabel("VafaSoft Image Optimizer Pro", self.header_card)
        self.lbl_app_name.setStyleSheet("font-size: 16px; font-weight: bold; color: #0284C7;")
        self.lbl_app_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_layout.addWidget(self.lbl_app_name)

        # Version Badge
        self.lbl_version = QLabel("v2.5.0 Pro Edition", self.header_card)
        self.lbl_version.setStyleSheet("""
            background-color: #0284C7;
            color: #FFFFFF;
            border-radius: 8px;
            padding: 2px 10px;
            font-size: 10.5px;
            font-weight: 600;
        """)
        self.lbl_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_layout.addWidget(self.lbl_version, 0, Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self.header_card)

        # Info Card
        self.info_card = QFrame(self)
        info_layout = QVBoxLayout(self.info_card)
        info_layout.setSpacing(8)

        # Developer Row
        row_dev = QHBoxLayout()
        self.lbl_dev_title = QLabel(self.info_card)
        self.lbl_dev_title.setStyleSheet("font-weight: bold;")
        self.lbl_dev_val = QLabel(self.info_card)
        self.lbl_dev_val.setStyleSheet("font-weight: 600;")
        row_dev.addWidget(self.lbl_dev_title)
        row_dev.addWidget(self.lbl_dev_val)
        row_dev.addStretch()
        info_layout.addLayout(row_dev)

        # Website Row (Clickable)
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

        # Phone Row (Strictly LTR formatted: 0913 277 2836)
        row_phone = QHBoxLayout()
        self.lbl_phone_title = QLabel(self.info_card)
        self.lbl_phone_title.setStyleSheet("font-weight: bold;")
        self.lbl_phone_val = QLabel(self.info_card)
        self.lbl_phone_val.setStyleSheet("font-weight: 600; color: #0284C7;")
        row_phone.addWidget(self.lbl_phone_title)
        row_phone.addWidget(self.lbl_phone_val)
        row_phone.addStretch()
        info_layout.addLayout(row_phone)

        # WhatsApp Row (Clickable: https://wa.me/989132772836)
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

        layout.addWidget(self.info_card)

        # Description / License Note
        self.lbl_desc = QLabel(self)
        self.lbl_desc.setWordWrap(True)
        self.lbl_desc.setStyleSheet("font-size: 10.5px;")
        self.lbl_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_desc)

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
            self.lbl_desc.setStyleSheet("color: #6B7280; font-size: 10.5px;")
        else:
            card_style = """
                QFrame {
                    background-color: #1A1A1C;
                    border: 1px solid #2B2B2E;
                    border-radius: 6px;
                    padding: 10px;
                }
            """
            self.lbl_desc.setStyleSheet("color: #7A7A80; font-size: 10.5px;")

        self.header_card.setStyleSheet(card_style)
        self.info_card.setStyleSheet(card_style)

    def retranslate_ui(self) -> None:
        i18n = I18nManager.instance()
        b_ltr = i18n.bidi_ltr

        self.setWindowTitle(i18n.t("dialog_about.title", default="About VafaSoft Image Optimizer Pro"))

        # Exact required values
        developer_text = (
            "مهندس علیرضا وفاخواه (Eng. Alireza Vafakhah)"
            if i18n.is_rtl()
            else "Eng. Alireza Vafakhah (مهندس علیرضا وفاخواه)"
        )

        phone_strict = "\u200E0913 277 2836\u200E"
        wa_number = "\u200E+989132772836\u200E"
        wa_link = f'<a href="https://wa.me/989132772836" style="color: #10B981; text-decoration: none; font-weight: bold;">{wa_number}</a>'
        web_link = '<a href="https://VafaSoft.ir" style="color: #38BDF8; text-decoration: none; font-weight: bold;">\u200Ehttps://VafaSoft.ir\u200E</a>'

        self.lbl_app_name.setText(b_ltr("VafaSoft Image Optimizer Pro"))
        self.lbl_version.setText(b_ltr("v2.5.0 Pro Edition"))

        self.lbl_dev_title.setText(i18n.t("dialog_about.developer_label", default="Developer:"))
        self.lbl_dev_val.setText(developer_text)

        self.lbl_web_title.setText(i18n.t("dialog_about.website_label", default="Website:"))
        self.lbl_web_val.setText(web_link)

        self.lbl_phone_title.setText(i18n.t("dialog_about.phone_label", default="Phone Number:"))
        self.lbl_phone_val.setText(phone_strict)

        self.lbl_wa_title.setText(i18n.t("dialog_about.whatsapp_label", default="WhatsApp:"))
        self.lbl_wa_val.setText(wa_link)

        self.lbl_desc.setText(i18n.t("dialog_about.license_text", default="High-performance batch image optimization suite."))
        self.btn_close.setText(i18n.t("dialog_about.btn_close", default="Close"))
