"""
VafaSoft Image Optimizer Pro - Portable TOML Settings Manager
Stores all application settings in a TOML file next to the .py script or frozen .exe.
"""

from __future__ import annotations
import sys
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore

try:
    import tomli_w
    HAS_TOMLI_W = True
except ImportError:
    HAS_TOMLI_W = False


def get_app_base_dir() -> Path:
    """Returns the directory containing the .exe (if frozen) or main.py."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


class SettingsManager:
    """Manages portable TOML configuration persistence."""

    def __init__(self, settings_path: Optional[Path] = None):
        if settings_path is None:
            base = get_app_base_dir()
            config_dir = base / "config"
            config_dir.mkdir(parents=True, exist_ok=True)
            self.settings_path = config_dir / "settings.toml"
        else:
            self.settings_path = Path(settings_path)
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)

        self.data: Dict[str, Any] = self._default_settings()
        self.load()

    @staticmethod
    def _default_settings() -> Dict[str, Any]:
        return {
            "general": {
                "language": "fa",
                "theme": "dark",
                "active_mode": 1,
                "active_profile": "jpegmini_auto",
                "saved_unit": "auto",
                "last_open_file_dir": "",
                "last_open_folder_dir": "",
                "window_width": 1280,
                "window_height": 820,
                "window_x": -1,
                "window_y": -1,
                "maximized": False,
            },
            "output": {
                "output_mode": "source_suffix",
                "suffix": "_opt",
                "custom_dir": "",
                "create_backup": True,
                "matte_color": "#FFFFFF",
            },
            "mode1": {
                "ssim_threshold": 0.992,
                "min_quality": 65,
                "max_quality": 96,
                "chroma_subsampling": "auto",
                "progressive": True,
                "optimize": True,
                "strip_metadata": True,
            },
            "mode2": {
                "format": "JPEG",
                "quality": 85,
                "target_size_enabled": False,
                "target_size_kb": 200,
                "brightness": 0,
                "contrast": 0,
                "sharpness": 0,
                "enable_resize": False,
                "resize_type": "max_edge",
                "width": 1920,
                "height": 1080,
                "percentage": 80,
                "max_edge": 1920,
                "keep_aspect_ratio": True,
                "resampling": "Lanczos",
                "chroma_subsampling": "4:2:0",
                "progressive": True,
                "optimize": True,
                "strip_metadata": True,
            },
        }

    def load(self) -> Dict[str, Any]:
        """Loads settings from TOML file, merging with defaults."""
        if self.settings_path.is_file():
            try:
                with open(self.settings_path, "rb") as f:
                    loaded = tomllib.load(f)
                for section, values in loaded.items():
                    if isinstance(values, dict) and section in self.data:
                        self.data[section].update(values)
                    else:
                        self.data[section] = values
            except Exception as e:
                print(f"Error loading settings from {self.settings_path}: {e}", file=sys.stderr)
        return self.data

    def save(self) -> None:
        """Writes current settings to the TOML file."""
        try:
            if HAS_TOMLI_W:
                with open(self.settings_path, "wb") as f:
                    tomli_w.dump(self.data, f)
            else:
                lines = []
                for section, values in self.data.items():
                    if isinstance(values, dict):
                        lines.append(f"[{section}]")
                        for k, v in values.items():
                            if isinstance(v, bool):
                                lines.append(f"{k} = {'true' if v else 'false'}")
                            elif isinstance(v, (int, float)):
                                lines.append(f"{k} = {v}")
                            elif isinstance(v, str):
                                esc = v.replace("\\", "\\\\").replace('"', '\\"')
                                lines.append(f'{k} = "{esc}"')
                        lines.append("")
                self.settings_path.write_text("\n".join(lines), encoding="utf-8")
        except Exception as e:
            print(f"Error saving settings to {self.settings_path}: {e}", file=sys.stderr)
