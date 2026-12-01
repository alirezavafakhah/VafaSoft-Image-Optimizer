"""
VafaSoft Image Optimizer Pro - Profile & Windows Context Menu Management Dialog
Manages TOML compression profiles and provides one-click Windows Explorer right-click integration.
"""

from __future__ import annotations
from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
    QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget
)

from core.profile_manager import ProfileManager
from core.win_context_menu import (
    is_context_menu_registered, register_context_menu, unregister_context_menu
)
from ui.i18n_manager import I18nManager


class ProfileDialog(QDialog):
    """Dialog for managing TOML profiles and syncing the Windows Context Menu."""

    profile_applied = Signal(dict)

    def __init__(self, current_settings_getter, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setModal(True)
        self.resize(620, 460)

        self._get_current_settings = current_settings_getter
        self.profile_mgr = ProfileManager()

        self._init_ui()
        self._refresh_profiles_list()
        self._refresh_context_menu_status()
        self.retranslate_ui()
        I18nManager.instance().language_changed.connect(self.retranslate_ui)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Profiles List Group
        self.group_profiles = QGroupBox(self)
        p_layout = QVBoxLayout(self.group_profiles)
        p_layout.setSpacing(6)

        self.table_profiles = QTableWidget(self.group_profiles)
        self.table_profiles.setColumnCount(4)
        self.table_profiles.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_profiles.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table_profiles.setAlternatingRowColors(True)
        self.table_profiles.verticalHeader().setVisible(False)

        p_header = self.table_profiles.horizontalHeader()
        p_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents) # Name
        p_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # Desc
        p_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents) # Mode
        p_header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents) # Format

        p_layout.addWidget(self.table_profiles)

        # Profile Actions Bar
        p_btns = QHBoxLayout()
        p_btns.setSpacing(8)

        self.btn_apply = QPushButton(self.group_profiles)
        self.btn_apply.clicked.connect(self._on_apply_profile_clicked)
        p_btns.addWidget(self.btn_apply)

        self.btn_save_new = QPushButton(self.group_profiles)
        self.btn_save_new.setObjectName("btnSecondary")
        self.btn_save_new.clicked.connect(self._on_save_new_profile_clicked)
        p_btns.addWidget(self.btn_save_new)

        self.btn_delete = QPushButton(self.group_profiles)
        self.btn_delete.setObjectName("btnDanger")
        self.btn_delete.clicked.connect(self._on_delete_profile_clicked)
        p_btns.addWidget(self.btn_delete)

        p_btns.addStretch()
        p_layout.addLayout(p_btns)

        layout.addWidget(self.group_profiles, 1)

        # Windows Explorer Context Menu Group
        self.group_context = QGroupBox(self)
        c_layout = QVBoxLayout(self.group_context)
        c_layout.setSpacing(10)

        self.lbl_context_desc = QLabel(self.group_context)
        self.lbl_context_desc.setWordWrap(True)
        self.lbl_context_desc.setStyleSheet("color: #94A3B8; font-size: 12px;")
        c_layout.addWidget(self.lbl_context_desc)

        # Status badge row
        status_row = QHBoxLayout()
        self.lbl_context_status = QLabel(self.group_context)
        self.lbl_context_status.setStyleSheet("font-weight: 600; font-size: 12px;")
        status_row.addWidget(self.lbl_context_status)
        status_row.addStretch()
        c_layout.addLayout(status_row)

        c_btns = QHBoxLayout()
        c_btns.setSpacing(8)

        self.btn_register_context = QPushButton(self.group_context)
        self.btn_register_context.clicked.connect(self._on_register_context_clicked)
        c_btns.addWidget(self.btn_register_context)

        self.btn_unregister_context = QPushButton(self.group_context)
        self.btn_unregister_context.setObjectName("btnSecondary")
        self.btn_unregister_context.clicked.connect(self._on_unregister_context_clicked)
        c_btns.addWidget(self.btn_unregister_context)

        c_btns.addStretch()
        c_layout.addLayout(c_btns)

        layout.addWidget(self.group_context)

        # Dialog Close Button
        btn_close_box = QHBoxLayout()
        btn_close_box.addStretch()
        self.btn_close = QPushButton(self)
        self.btn_close.setObjectName("btnSecondary")
        self.btn_close.clicked.connect(self.accept)
        btn_close_box.addWidget(self.btn_close)
        layout.addLayout(btn_close_box)

    # ==================== Profile Management ====================

    def _refresh_profiles_list(self) -> None:
        self.table_profiles.setRowCount(0)
        profiles = self.profile_mgr.list_profiles()
        i18n = I18nManager.instance()
        is_fa = i18n.current_lang == "fa"

        for row, prof in enumerate(profiles):
            self.table_profiles.insertRow(row)

            # Name
            display_name = prof.get("name_fa" if is_fa else "name") or prof.get("name", prof["id"])
            item_name = QTableWidgetItem(display_name)
            item_name.setData(Qt.ItemDataRole.UserRole, prof["id"])
            item_name.setToolTip(f"ID: {prof['id']}")
            self.table_profiles.setItem(row, 0, item_name)

            # Description
            desc = prof.get("description_fa" if is_fa else "description") or prof.get("description", "")
            item_desc = QTableWidgetItem(desc)
            self.table_profiles.setItem(row, 1, item_desc)

            # Mode
            mode_num = prof.get("mode", 1)
            mode_text = "Mode 1 (SSIM)" if mode_num == 1 else "Mode 2 (Custom)"
            item_mode = QTableWidgetItem(i18n.bidi_ltr(mode_text))
            item_mode.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_profiles.setItem(row, 2, item_mode)

            # Format
            fmt = prof.get("format", "JPEG")
            item_fmt = QTableWidgetItem(i18n.bidi_ltr(fmt))
            item_fmt.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_profiles.setItem(row, 3, item_fmt)

            self.table_profiles.setRowHeight(row, 26)

        if self.table_profiles.rowCount() > 0:
            self.table_profiles.selectRow(0)

    def _on_apply_profile_clicked(self) -> None:
        selected = self.table_profiles.selectedIndexes()
        if not selected:
            return
        row = selected[0].row()
        item = self.table_profiles.item(row, 0)
        if item:
            prof_id = item.data(Qt.ItemDataRole.UserRole)
            prof_data = self.profile_mgr.get_profile(prof_id)
            if prof_data:
                self.profile_applied.emit(prof_data)
                self.accept()

    def _on_save_new_profile_clicked(self) -> None:
        i18n = I18nManager.instance()
        prompt_title = i18n.t("dialog_profile.title", default="New Profile")
        prompt_label = i18n.t("dialog_profile.prompt_profile_name", default="Enter a name for the new profile:")

        name, ok = QInputDialog.getText(self, prompt_title, prompt_label)
        if not ok or not name.strip():
            return

        clean_name = name.strip()
        safe_id = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in clean_name.lower())

        current_settings = self._get_current_settings()
        current_settings["name"] = clean_name
        current_settings["name_fa"] = clean_name
        current_settings["description"] = f"Custom profile: {clean_name}"

        self.profile_mgr.save_profile(safe_id, current_settings)
        self._refresh_profiles_list()

    def _on_delete_profile_clicked(self) -> None:
        selected = self.table_profiles.selectedIndexes()
        if not selected:
            return
        row = selected[0].row()
        item = self.table_profiles.item(row, 0)
        if not item:
            return

        prof_id = item.data(Qt.ItemDataRole.UserRole)
        prof_data = self.profile_mgr.get_profile(prof_id)
        if prof_data and prof_data.get("is_default", False):
            QMessageBox.warning(self, "Default Profile", "Default built-in profiles cannot be deleted.")
            return

        i18n = I18nManager.instance()
        confirm_text = i18n.t("dialog_profile.confirm_delete", name=item.text(), default=f"Are you sure you want to delete profile '{item.text()}'?")
        reply = QMessageBox.question(
            self,
            i18n.t("dialog_profile.title", default="Delete Profile"),
            confirm_text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.profile_mgr.delete_profile(prof_id)
            self._refresh_profiles_list()

    # ==================== Windows Context Menu Sync ====================

    def _refresh_context_menu_status(self) -> None:
        registered = is_context_menu_registered()
        i18n = I18nManager.instance()
        if registered:
            self.lbl_context_status.setText(i18n.t("dialog_profile.context_status_active", default="Status: Context Menu is currently registered"))
            self.lbl_context_status.setStyleSheet("font-weight: bold; color: #10B981;")
            self.btn_unregister_context.setEnabled(True)
        else:
            self.lbl_context_status.setText(i18n.t("dialog_profile.context_status_inactive", default="Status: Context Menu is not registered"))
            self.lbl_context_status.setStyleSheet("font-weight: bold; color: #94A3B8;")
            self.btn_unregister_context.setEnabled(False)

    def _on_register_context_clicked(self) -> None:
        ok, msg = register_context_menu()
        i18n = I18nManager.instance()
        if ok:
            QMessageBox.information(
                self,
                i18n.t("dialog_profile.title", default="Windows Context Menu"),
                i18n.t("dialog_profile.msg_success_register", default="Windows Context Menu successfully updated with all profiles!")
            )
        else:
            QMessageBox.warning(self, "Windows Context Menu", msg)
        self._refresh_context_menu_status()

    def _on_unregister_context_clicked(self) -> None:
        ok, msg = unregister_context_menu()
        i18n = I18nManager.instance()
        if ok:
            QMessageBox.information(
                self,
                i18n.t("dialog_profile.title", default="Windows Context Menu"),
                i18n.t("dialog_profile.msg_success_unregister", default="Windows Context Menu successfully removed!")
            )
        else:
            QMessageBox.warning(self, "Windows Context Menu", msg)
        self._refresh_context_menu_status()

    # ==================== Localization ====================

    def retranslate_ui(self) -> None:
        i18n = I18nManager.instance()
        self.setWindowTitle(i18n.t("dialog_profile.title", default="Compression Profiles & Windows Integration"))

        self.group_profiles.setTitle(i18n.t("dialog_profile.profiles_list", default="Available Profiles"))
        self.table_profiles.setHorizontalHeaderLabels([
            "Name", "Description", "Engine Mode", "Format"
        ])

        self.btn_apply.setText(i18n.t("dialog_profile.btn_apply", default="Apply to Settings"))
        self.btn_save_new.setText(i18n.t("dialog_profile.btn_save_new", default="Save Current as New Profile"))
        self.btn_delete.setText(i18n.t("dialog_profile.btn_delete", default="Delete Profile"))

        self.group_context.setTitle(i18n.t("dialog_profile.context_menu_group", default="Windows Explorer Right-Click Integration"))
        self.lbl_context_desc.setText(i18n.t("dialog_profile.context_menu_desc", default="Adds cascading submenu 'VafaSoft Image Optimizer' to Windows Explorer for JPG, PNG, WebP, PSD, etc."))

        self.btn_register_context.setText(i18n.t("dialog_profile.btn_register_context", default="Register / Update Context Menu"))
        self.btn_unregister_context.setText(i18n.t("dialog_profile.btn_unregister_context", default="Remove from Context Menu"))
        self.btn_close.setText(i18n.t("dialog_about.btn_close", default="Close"))

        self._refresh_context_menu_status()
        self._refresh_profiles_list()
