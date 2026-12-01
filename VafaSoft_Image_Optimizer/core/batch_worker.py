"""
VafaSoft Image Optimizer Pro - Batch Processing Worker
Multi-threaded image compression processor using QThreadPool and QRunnable.
"""

from __future__ import annotations
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, QRunnable, Signal

from core.compressor import CompressionResult, compress_image
from core.image_loader import LoadedImage, load_image


class BatchSignals(QObject):
    """Thread-safe signals emitted during batch execution."""
    file_started = Signal(int, str)             # index, file_path
    file_finished = Signal(int, dict)           # index, result_dict
    file_error = Signal(int, str)               # index, error_message
    batch_progress = Signal(int, int, float)    # current, total, overall_saved_pct
    batch_completed = Signal(int, int, int)     # total_processed, total_errors, total_saved_bytes


@dataclass
class BatchTaskItem:
    """Represents a single file scheduled for batch processing."""
    index: int
    file_path: Path
    mode: int
    config: Dict[str, Any]
    output_rules: Dict[str, Any]
    fallback_mode2_config: Optional[Dict[str, Any]] = None


def determine_output_path(
    source_path: Path,
    output_format: str,
    output_rules: Dict[str, Any]
) -> Path:
    """Calculates the target file path according to output rules."""
    out_mode = output_rules.get("output_mode", "source_suffix")
    suffix_str = output_rules.get("suffix", "_opt")
    custom_dir = output_rules.get("custom_dir", "")

    # Map format to file extension
    ext_map = {
        "JPEG": ".jpg",
        "JPG": ".jpg",
        "WEBP": ".webp",
        "PNG": ".png",
    }
    target_ext = ext_map.get(output_format.upper(), source_path.suffix.lower())

    if out_mode == "overwrite":
        # Keep original stem, but match extension if format converted
        if target_ext == source_path.suffix.lower():
            return source_path
        else:
            return source_path.with_suffix(target_ext)

    elif out_mode == "custom_folder" and custom_dir:
        out_dir = Path(custom_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{source_path.stem}{target_ext}"
        return out_dir / filename

    else:  # source_suffix
        filename = f"{source_path.stem}{suffix_str}{target_ext}"
        return source_path.parent / filename


class SingleItemWorker(QRunnable):
    """Executes compression on a single image file in a worker thread."""

    def __init__(self, task: BatchTaskItem, signals: BatchSignals, cancellation_flag: list[bool]):
        super().__init__()
        self.task = task
        self.signals = signals
        self.cancellation_flag = cancellation_flag

    def run(self) -> None:
        if self.cancellation_flag and self.cancellation_flag[0]:
            return

        idx = self.task.index
        src_path = self.task.file_path
        self.signals.file_started.emit(idx, str(src_path))

        try:
            matte_color = self.task.output_rules.get("matte_color", "#FFFFFF")
            # 1. Load image
            loaded = load_image(src_path, matte_color=matte_color)

            if self.cancellation_flag and self.cancellation_flag[0]:
                return

            # 2. Compress image (enforce Mode 2 for Indexed Color & PSD files)
            effective_mode = self.task.mode
            effective_config = self.task.config
            is_mode1_blocked = (
                "Indexed" in loaded.original_mode
                or "1-bit" in loaded.original_mode
                or loaded.original_format.upper() == "PSD"
            )
            if effective_mode == 1 and is_mode1_blocked:
                effective_mode = 2
                if self.task.fallback_mode2_config is not None:
                    effective_config = self.task.fallback_mode2_config

            result = compress_image(
                loaded=loaded,
                mode=effective_mode,
                config=effective_config,
                matte_color=matte_color
            )

            # 3. Determine output destination and write
            out_path = determine_output_path(
                source_path=src_path,
                output_format=result.output_format,
                output_rules=self.task.output_rules
            )

            # Handle overwrite backup if requested
            out_mode = self.task.output_rules.get("output_mode", "source_suffix")
            create_backup = self.task.output_rules.get("create_backup", True)
            if out_mode == "overwrite" and out_path == src_path and create_backup:
                bak_path = src_path.with_suffix(src_path.suffix + ".bak")
                if not bak_path.exists():
                    shutil.copy2(src_path, bak_path)

            # Write compressed bytes to disk
            with open(out_path, "wb") as f:
                f.write(result.data)

            res_dict = {
                "index": idx,
                "file_path": str(src_path),
                "output_path": str(out_path),
                "original_size": result.original_size_bytes,
                "compressed_size": result.compressed_size_bytes,
                "saved_bytes": result.saved_bytes,
                "saved_percent": result.saved_percent,
                "output_dimensions": result.output_dimensions,
                "output_format": result.output_format,
                "final_quality": result.final_quality,
                "final_ssim": result.final_ssim,
                "original_mode": loaded.original_mode,
                "original_dims": (loaded.width, loaded.height),
            }
            self.signals.file_finished.emit(idx, res_dict)

        except Exception as e:
            self.signals.file_error.emit(idx, str(e))
