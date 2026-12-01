"""
VafaSoft Image Optimizer Pro - Unified Image Loader
Handles RGB, RGBA, Indexed-Color (1-bit, 4-bit, 8-bit), CMYK, and Adobe Photoshop (.psd) layer flattening.
"""

from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple, Union

from PIL import Image, ImageOps, ImageColor

# Try importing psd-tools
try:
    from psd_tools import PSDImage
    HAS_PSD_TOOLS = True
except ImportError:
    HAS_PSD_TOOLS = False


SUPPORTED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".pcx", ".gif", ".psd"
}


@dataclass
class LoadedImage:
    """Represents a normalized, decoded image along with its original metadata."""
    image: Image.Image
    original_format: str
    original_mode: str
    original_size_bytes: int
    width: int
    height: int
    layer_count: int
    color_mode_desc: str
    file_path: Path
    icc_profile: Optional[bytes] = None
    has_alpha: bool = False


class ImageLoadError(Exception):
    """Raised when an image file cannot be opened or normalized."""
    pass


def is_supported_file(file_path: Union[str, Path]) -> bool:
    """Checks if the given file has a supported image extension."""
    return Path(file_path).suffix.lower() in SUPPORTED_EXTENSIONS


def flatten_alpha_on_matte(
    img: Image.Image,
    matte_color: str = "#FFFFFF"
) -> Image.Image:
    """
    Composites an RGBA or transparency-enabled image onto a solid matte background.
    Returns an RGB image.
    """
    if img.mode not in ("RGBA", "LA"):
        return img.convert("RGB")

    bg_rgb = ImageColor.getrgb(matte_color)
    background = Image.new("RGB", img.size, bg_rgb)
    
    alpha = img.split()[-1]
    background.paste(img.convert("RGB"), mask=alpha)
    return background


def load_image(
    file_path: Union[str, Path],
    matte_color: str = "#FFFFFF"
) -> LoadedImage:
    """
    Loads and normalizes an image file from disk.
    
    - Standard RGB/RGBA images are loaded with EXIF orientation corrected.
    - Indexed-color (1-bit and 8-bit palette 'P' or '1') are converted directly to true
      RGB or RGBA without dithering artifacts.
    - CMYK images are cleanly converted to RGB.
    - PSD files are composited from all visible layers using psd-tools,
      with layer count and original mode extracted.
    """
    path = Path(file_path).resolve()
    if not path.is_file():
        raise ImageLoadError(f"File not found: {path}")

    file_size_bytes = os.path.getsize(path)
    suffix = path.suffix.lower()

    if suffix == ".psd":
        return _load_psd(path, file_size_bytes, matte_color)
    else:
        return _load_standard_image(path, file_size_bytes, matte_color)


def _load_psd(
    path: Path,
    file_size_bytes: int,
    matte_color: str
) -> LoadedImage:
    """Loads and composites an Adobe Photoshop (.psd) file."""
    if not HAS_PSD_TOOLS:
        raise ImageLoadError(
            "psd-tools is required to open .psd files. Please run: pip install psd-tools"
        )

    try:
        psd = PSDImage.open(path)
        
        # Count all descendant layers
        layer_count = sum(1 for _ in psd.descendants())
        if layer_count == 0:
            layer_count = len(psd)
        if layer_count == 0:
            layer_count = 1

        orig_color_mode = str(getattr(psd, "color_mode", "PSD"))
        
        # Composite visible layers
        composite = psd.composite()
        if composite is None:
            # Fallback to top-level composite preview if available
            composite = psd.topil()
            
        if composite is None:
            raise ImageLoadError("Failed to composite raster layers from PSD file.")

        orig_mode = f"PSD ({layer_count} Layers, {orig_color_mode})"
        width, height = composite.size
        has_alpha = composite.mode in ("RGBA", "LA")

        # Normalize to RGB or RGBA
        if composite.mode in ("P", "1"):
            composite = composite.convert("RGBA" if "transparency" in composite.info else "RGB")
        elif composite.mode == "CMYK":
            composite = composite.convert("RGB")
        elif composite.mode not in ("RGB", "RGBA"):
            composite = composite.convert("RGB")

        color_mode_desc = f"PSD ({layer_count} Layers) -> RGB | {width}x{height} px"

        return LoadedImage(
            image=composite,
            original_format="PSD",
            original_mode=orig_mode,
            original_size_bytes=file_size_bytes,
            width=width,
            height=height,
            layer_count=layer_count,
            color_mode_desc=color_mode_desc,
            file_path=path,
            icc_profile=None,
            has_alpha=has_alpha
        )

    except Exception as e:
        raise ImageLoadError(f"Error reading PSD file {path.name}: {e}") from e


def _load_standard_image(
    path: Path,
    file_size_bytes: int,
    matte_color: str
) -> LoadedImage:
    """Loads standard raster formats (JPG, PNG, WebP, BMP, TIFF, etc.)."""
    try:
        with Image.open(path) as img:
            # Correct EXIF rotation if present
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass

            orig_format = img.format or path.suffix.replace(".", "").upper()
            orig_mode_raw = img.mode
            icc_profile = img.info.get("icc_profile")
            width, height = img.size

            # Identify mode description
            if orig_mode_raw == "P":
                orig_mode = "Indexed-8 (Palette)"
                color_desc = f"Indexed-8 -> RGB | {width}x{height} px"
                # Exact conversion preserving palette colors without dithering
                if "transparency" in img.info:
                    normalized = img.convert("RGBA")
                    has_alpha = True
                else:
                    normalized = img.convert("RGB")
                    has_alpha = False

            elif orig_mode_raw == "1":
                orig_mode = "1-bit Monochrome"
                color_desc = f"1-bit Mono -> RGB | {width}x{height} px"
                normalized = img.convert("RGB")
                has_alpha = False

            elif orig_mode_raw == "CMYK":
                orig_mode = "CMYK Print Mode"
                color_desc = f"CMYK -> RGB | {width}x{height} px"
                normalized = img.convert("RGB")
                has_alpha = False

            elif orig_mode_raw in ("RGBA", "LA"):
                orig_mode = f"{orig_mode_raw} (Alpha)"
                color_desc = f"{orig_mode_raw} -> RGB/RGBA | {width}x{height} px"
                normalized = img.copy()
                has_alpha = True

            elif orig_mode_raw == "L":
                orig_mode = "Grayscale (8-bit)"
                color_desc = f"Grayscale -> RGB | {width}x{height} px"
                normalized = img.convert("RGB")
                has_alpha = False

            else:
                orig_mode = orig_mode_raw
                color_desc = f"{orig_format} ({orig_mode_raw}) | {width}x{height} px"
                if orig_mode_raw != "RGB":
                    normalized = img.convert("RGB")
                else:
                    normalized = img.copy()
                has_alpha = False

            return LoadedImage(
                image=normalized,
                original_format=orig_format,
                original_mode=orig_mode,
                original_size_bytes=file_size_bytes,
                width=width,
                height=height,
                layer_count=1,
                color_mode_desc=color_desc,
                file_path=path,
                icc_profile=icc_profile,
                has_alpha=has_alpha
            )

    except Exception as e:
        raise ImageLoadError(f"Error loading image {path.name}: {e}") from e
