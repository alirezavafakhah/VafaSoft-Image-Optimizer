r"""
VafaSoft Image Optimizer Pro - Windows COM Shell Extension Context Menu Integration
Registers VafaSoftShellExt64.dll under HKCU\Software\Classes (no admin required)
for full compatibility with Windows File Explorer, GPSoft Directory Opus, and other managers.
"""

from __future__ import annotations
import json
import sys
from pathlib import Path
from typing import Optional, Tuple

from core.profile_manager import ProfileManager
from core.settings_manager import get_app_base_dir

SUPPORTED_EXTS = [".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".pcx", ".gif", ".psd"]
MENU_KEY_NAME = "VafaSoftImageOptimizer"
MENU_TITLE = "VafaSoft Image Optimizer"
SHELL_EXT_CLSID = "{A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}"
REG_CONFIG_KEY = r"Software\VafaSoft\ImageOptimizer"
SUBCOMMANDS_CLASS = "VafaSoftImageOptimizer.ContextMenu"
SUBCOMMANDS_CLASS_MODE2 = "VafaSoftImageOptimizer.ContextMenu.Mode2Only"


def _is_compiled_app() -> bool:
    """Detects whether the app is running as a compiled executable (PyInstaller or Nuitka)."""
    if getattr(sys, "frozen", False):
        return True
    if "__compiled__" in globals() or hasattr(sys, "__nuitka_binary_dir"):
        return True
    if sys.argv:
        argv0 = Path(sys.argv[0]).resolve()
        if argv0.suffix.lower() == ".exe" and argv0.is_file():
            return True
    return False


def _get_compiled_exe_path() -> str:
    """Resolves the actual .exe path for PyInstaller or Nuitka standalone builds."""
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve())
    if sys.argv:
        argv0 = Path(sys.argv[0]).resolve()
        if argv0.suffix.lower() == ".exe" and argv0.is_file():
            return str(argv0)
    exe_dir = Path(sys.executable).resolve().parent
    cand = exe_dir / "VafaSoft_Image_Optimizer_Pro.exe"
    if cand.is_file():
        return str(cand)
    return str(Path(sys.executable).resolve())


def _get_python_executable(gui: bool = True) -> str:
    """Returns path to pythonw.exe if available to suppress console window."""
    py_path = Path(sys.executable)
    if gui:
        pyw = py_path.parent / "pythonw.exe"
        if pyw.is_file():
            return str(pyw)
    return str(py_path)


def _get_main_script_path() -> str:
    """Resolves absolute path to main.py."""
    return str(Path(__file__).resolve().parent.parent / "main.py")


def _get_shell_ext_dll_path() -> Optional[Path]:
    """Finds VafaSoftShellExt64.dll in assets/ or ContectMenu-Project/bin/."""
    pkg_root = Path(__file__).resolve().parent.parent
    candidates = [
        get_app_base_dir() / "assets" / "VafaSoftShellExt64.dll",
        pkg_root / "assets" / "VafaSoftShellExt64.dll",
        pkg_root.parent / "ContectMenu-Project" / "bin" / "VafaSoftShellExt64.dll",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    return None


def _notify_shell_change() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        # SHCNE_ASSOCCHANGED = 0x08000000, SHCNF_IDLIST = 0x0000
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def is_context_menu_registered() -> bool:
    """Checks whether the COM shell extension context menu is registered."""
    if sys.platform != "win32":
        return False

    import winreg
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for key_path in (
            rf"Software\Classes\AllFilesystemObjects\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}",
            rf"Software\Classes\*\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}",
        ):
            try:
                with winreg.OpenKey(root, key_path, 0, winreg.KEY_READ):
                    return True
            except Exception:
                pass
    return False


def _delete_key_tree(root_hkey, subkey: str) -> None:
    """Recursively deletes a registry subkey and all its children."""
    import winreg
    try:
        with winreg.OpenKey(root_hkey, subkey, 0, winreg.KEY_ALL_ACCESS) as hkey:
            while True:
                try:
                    child = winreg.EnumKey(hkey, 0)
                    _delete_key_tree(root_hkey, f"{subkey}\\{child}")
                except OSError:
                    break
        winreg.DeleteKey(root_hkey, subkey)
    except FileNotFoundError:
        pass
    except Exception:
        pass


def register_context_menu() -> Tuple[bool, str]:
    """
    Registers the COM Shell Extension DLL (VafaSoftShellExt64.dll) under HKCU
    and writes config/context_menu.json with all profiles for dynamic submenu rendering.
    """
    if sys.platform != "win32":
        return False, "Context menu integration is only supported on Windows."

    dll_path = _get_shell_ext_dll_path()
    if dll_path is None:
        return False, "VafaSoftShellExt64.dll not found in assets/ or ContectMenu-Project/bin/."

    try:
        import winreg

        pm = ProfileManager()
        profiles = pm.list_profiles()

        is_compiled = _is_compiled_app()
        icon_file = Path(__file__).resolve().parent.parent / "assets" / "app_icon.ico"
        if not icon_file.is_file():
            icon_file = get_app_base_dir() / "assets" / "app_icon.ico"

        if is_compiled:
            exe_path = _get_compiled_exe_path()
            cmd_prefix = f'"{exe_path}"'
            menu_icon = str(icon_file) if icon_file.is_file() else exe_path
        else:
            python_exe = _get_python_executable(gui=True)
            main_py = _get_main_script_path()
            cmd_prefix = f'"{python_exe}" "{main_py}"'
            menu_icon = str(icon_file) if icon_file.is_file() else ""

        # 1. Write dynamic menu configuration JSON for the COM DLL
        config_dir = get_app_base_dir() / "config"
        config_dir.mkdir(parents=True, exist_ok=True)
        json_path = (config_dir / "context_menu.json").resolve()
        payload = {
            "cmd_prefix": cmd_prefix,
            "menu_title": MENU_TITLE,
            "open_title": "Open in VafaSoft Image Optimizer",
            "icon_path": menu_icon,
            "profiles": [
                {
                    "id": str(prof.get("id", "")),
                    "title": f"Quick Compress [{prof.get('name', prof.get('id', ''))}]",
                    "mode": int(prof.get("mode", 1)),
                }
                for prof in profiles
                if prof.get("id")
            ],
        }
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_CONFIG_KEY) as cfg_key:
            winreg.SetValueEx(cfg_key, "ConfigJsonPath", 0, winreg.REG_SZ, str(json_path))

        # 2. Clean any legacy SubCommands / ExtendedSubCommandsKey / * entries
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                _delete_key_tree(root, rf"Software\Classes\{SUBCOMMANDS_CLASS}")
                _delete_key_tree(root, rf"Software\Classes\{SUBCOMMANDS_CLASS_MODE2}")
                _delete_key_tree(root, rf"Software\Classes\*\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}")
                for ext in SUPPORTED_EXTS:
                    _delete_key_tree(root, rf"Software\Classes\SystemFileAssociations\{ext}\Shell\{MENU_KEY_NAME}")
                    _delete_key_tree(root, rf"Software\Classes\SystemFileAssociations\{ext}\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}")
            except Exception:
                pass

        # 3. Register COM CLSID, Approved entry, and AllFilesystemObjects handler
        # Write to HKCU (always works without admin) AND to HKLM when writable
        # (Windows File Explorer requires HKLM when running elevated or under certain policies).
        def _register_in_hive(root_hive) -> None:
            inproc_path = rf"Software\Classes\CLSID\{SHELL_EXT_CLSID}\InprocServer32"
            with winreg.CreateKey(root_hive, inproc_path) as clsid_key:
                winreg.SetValueEx(clsid_key, "", 0, winreg.REG_SZ, str(dll_path))
                winreg.SetValueEx(clsid_key, "ThreadingModel", 0, winreg.REG_SZ, "Apartment")

            approved_path = r"Software\Microsoft\Windows\CurrentVersion\Shell Extensions\Approved"
            with winreg.CreateKey(root_hive, approved_path) as app_key:
                winreg.SetValueEx(app_key, SHELL_EXT_CLSID, 0, winreg.REG_SZ, MENU_TITLE)

            with winreg.CreateKey(root_hive, REG_CONFIG_KEY) as cfg_k:
                winreg.SetValueEx(cfg_k, "ConfigJsonPath", 0, winreg.REG_SZ, str(json_path))

            handler_path = rf"Software\Classes\AllFilesystemObjects\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}"
            with winreg.CreateKey(root_hive, handler_path) as hkey:
                winreg.SetValueEx(hkey, "", 0, winreg.REG_SZ, SHELL_EXT_CLSID)

        _register_in_hive(winreg.HKEY_CURRENT_USER)
        try:
            _register_in_hive(winreg.HKEY_LOCAL_MACHINE)
        except PermissionError:
            pass
        except OSError:
            pass

        _notify_shell_change()
        return True, "Successfully registered COM context menu with all profiles."

    except Exception as e:
        return False, f"Failed to register context menu: {e}"


def unregister_context_menu() -> Tuple[bool, str]:
    """Removes the COM shell extension and any legacy context menu keys from HKCU."""
    if sys.platform != "win32":
        return False, "Context menu integration is only supported on Windows."

    try:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                _delete_key_tree(root, rf"Software\Classes\{SUBCOMMANDS_CLASS}")
                _delete_key_tree(root, rf"Software\Classes\{SUBCOMMANDS_CLASS_MODE2}")
                _delete_key_tree(root, rf"Software\Classes\CLSID\{SHELL_EXT_CLSID}")
                _delete_key_tree(root, REG_CONFIG_KEY)
                _delete_key_tree(root, rf"Software\Classes\*\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}")
                _delete_key_tree(root, rf"Software\Classes\AllFilesystemObjects\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}")
                try:
                    with winreg.OpenKey(
                        root,
                        r"Software\Microsoft\Windows\CurrentVersion\Shell Extensions\Approved",
                        0,
                        winreg.KEY_SET_VALUE,
                    ) as app_key:
                        winreg.DeleteValue(app_key, SHELL_EXT_CLSID)
                except Exception:
                    pass

                for ext in SUPPORTED_EXTS:
                    _delete_key_tree(root, rf"Software\Classes\SystemFileAssociations\{ext}\Shell\{MENU_KEY_NAME}")
                    _delete_key_tree(root, rf"Software\Classes\SystemFileAssociations\{ext}\ShellEx\ContextMenuHandlers\{MENU_KEY_NAME}")
            except Exception:
                pass

        _notify_shell_change()
        return True, "Successfully removed context menu from Windows Explorer."

    except Exception as e:
        return False, f"Failed to remove context menu: {e}"
