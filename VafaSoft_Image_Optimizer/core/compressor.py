"""
VafaSoft Image Optimizer Pro - Dual Compression Engine
Mode 1: Perceptually Lossless Auto-Optimization (JpegMini SSIM search)
Mode 2: Advanced Custom & Target-Size Compression with pre-enhancements and smart resizing
"""

from __future__ import annotations
import io
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple, Union

import numpy as np
from PIL import Image, ImageEnhance, ImageFile

# Increase Pillow's MAXBLOCK (default 64KB) so progressive/optimized JPEG encoding
# does not fail with "Suspension not allowed here" on high-resolution images.
ImageFile.MAXBLOCK = max(ImageFile.MAXBLOCK, 16 * 1024 * 1024)

# SSIM evaluation
try:
    from skimage.metrics import structural_similarity as ski_ssim
    HAS_SKIMAGE = True
except ImportError:
    HAS_SKIMAGE = False

from core.image_loader import LoadedImage, flatten_alpha_on_matte


@dataclass
class CompressionResult:
    """Detailed compression statistics and payload."""
    data: bytes
    compressed_size_bytes: int
    original_size_bytes: int
    saved_bytes: int
    saved_percent: float
    final_quality: int
    final_ssim: float
    output_format: str
    output_dimensions: Tuple[int, int]
    pillow_image: Image.Image


def compute_edge_density(gray_arr: np.ndarray, threshold: float = 20.0) -> float:
    """
    Computes high-frequency edge density using discrete gradients.
    Returns the fraction of pixels containing significant edges (0.0 to 1.0).
    """
    if gray_arr.ndim != 2:
        return 0.0
    # Downsample if too large for instant computation
    h, w = gray_arr.shape
    if max(h, w) > 1000:
        step = 2
        gray_arr = gray_arr[::step, ::step]

    dy = np.abs(np.diff(gray_arr.astype(np.float32), axis=0))[:, :-1]
    dx = np.abs(np.diff(gray_arr.astype(np.float32), axis=1))[:-1, :]
    grad = dx + dy
    return float(np.mean(grad > threshold))


def _sample_evaluation_crops(ref_arr: np.ndarray, dec_arr: np.ndarray, crop_size: int = 512) -> list[Tuple[np.ndarray, np.ndarray]]:
    """
    For large images (> 2.5MP), samples 5 strategic crops (center + 4 quadrants)
    so textures/text anywhere in the frame are protected, not just the center.
    """
    h, w = ref_arr.shape[:2]
    if h * w <= 2_500_000:
        return [(ref_arr, dec_arr)]

    ch, cw = min(crop_size, h), min(crop_size, w)
    coords = [
        ((h - ch) // 2, (w - cw) // 2),              # Center
        (max(0, h // 4 - ch // 2), max(0, w // 4 - cw // 2)),           # Top-Left quadrant
        (max(0, h // 4 - ch // 2), min(w - cw, 3 * w // 4 - cw // 2)),  # Top-Right quadrant
        (min(h - ch, 3 * h // 4 - ch // 2), max(0, w // 4 - cw // 2)),  # Bottom-Left quadrant
        (min(h - ch, 3 * h // 4 - ch // 2), min(w - cw, 3 * w // 4 - cw // 2)), # Bottom-Right quadrant
    ]
    seen = set()
    crops = []
    for y0, x0 in coords:
        if (y0, x0) not in seen:
            seen.add((y0, x0))
            crops.append((ref_arr[y0:y0 + ch, x0:x0 + cw], dec_arr[y0:y0 + ch, x0:x0 + cw]))
    return crops


def compute_fast_ssim(img1_gray: np.ndarray, img2_gray: np.ndarray) -> float:
    """
    Evaluates Structural Similarity Index (SSIM) between two grayscale images.
    Uses skimage when available, with a fast NumPy vectorized fallback.
    """
    if img1_gray.shape != img2_gray.shape:
        return 0.0

    if HAS_SKIMAGE:
        try:
            return float(ski_ssim(img1_gray, img2_gray, data_range=255.0))
        except Exception:
            pass

    # Pure NumPy fallback implementation of SSIM
    arr1 = img1_gray.astype(np.float64)
    arr2 = img2_gray.astype(np.float64)

    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2

    mu1 = np.mean(arr1)
    mu2 = np.mean(arr2)

    var1 = np.var(arr1)
    var2 = np.var(arr2)
    cov12 = np.mean((arr1 - mu1) * (arr2 - mu2))

    numerator = (2.0 * mu1 * mu2 + c1) * (2.0 * cov12 + c2)
    denominator = (mu1 ** 2 + mu2 ** 2 + c1) * (var1 + var2 + c2)

    if denominator == 0:
        return 1.0
    return float(np.clip(numerator / denominator, 0.0, 1.0))


def evaluate_perceptual_ssim(
    ref_ycbcr: np.ndarray,
    dec_ycbcr: np.ndarray
) -> Tuple[float, float, float]:
    """
    Evaluates global mean luminance SSIM, worst 5th-percentile local SSIM,
    and chrominance (Cb/Cr) SSIM across strategic crops to prevent both
    ringing/blocking and color/texture smearing.
    Returns (mean_y_ssim, local_p5_y_ssim, min_chroma_ssim).
    """
    if ref_ycbcr.shape != dec_ycbcr.shape:
        return 0.0, 0.0, 0.0

    # Handle 2D grayscale inputs gracefully if called directly
    if ref_ycbcr.ndim == 2:
        crops = _sample_evaluation_crops(ref_ycbcr, dec_ycbcr)
        means, p5s = [], []
        for rc, dc in crops:
            if HAS_SKIMAGE and min(rc.shape) >= 7:
                try:
                    m, smap = ski_ssim(rc, dc, data_range=255.0, full=True)
                    means.append(float(m))
                    p5s.append(float(np.percentile(smap, 5)))
                    continue
                except Exception:
                    pass
            v = compute_fast_ssim(rc, dc)
            means.append(v)
            p5s.append(v)
        return float(np.mean(means)), float(np.min(p5s)), 1.0

    crops = _sample_evaluation_crops(ref_ycbcr, dec_ycbcr)
    y_means, y_p5s, chroma_mins = [], [], []

    for rc, dc in crops:
        ref_y, dec_y = rc[:, :, 0], dc[:, :, 0]
        if HAS_SKIMAGE and min(ref_y.shape) >= 7:
            try:
                m_y, smap_y = ski_ssim(ref_y, dec_y, data_range=255.0, full=True)
                y_means.append(float(m_y))
                y_p5s.append(float(np.percentile(smap_y, 5)))
            except Exception:
                v = compute_fast_ssim(ref_y, dec_y)
                y_means.append(v)
                y_p5s.append(v)
        else:
            v = compute_fast_ssim(ref_y, dec_y)
            y_means.append(v)
            y_p5s.append(v)

        # Evaluate chrominance (Cb, Cr) fidelity to catch 4:2:0 color bleeding
        cb_ssim = compute_fast_ssim(rc[:, :, 1], dc[:, :, 1])
        cr_ssim = compute_fast_ssim(rc[:, :, 2], dc[:, :, 2])
        chroma_mins.append(min(cb_ssim, cr_ssim))

    return float(np.mean(y_means)), float(np.min(y_p5s)), float(np.min(chroma_mins))


def compute_best_auto_tone(img: Image.Image) -> Tuple[int, int, int]:
    """
    Analyzes image luminance histogram, dynamic range, and edge acutance to
    compute optimal (brightness, contrast, sharpness) slider values in [-100, 100]
    while protecting highlights and shadows from clipping.
    """
    sample = img.convert("RGB")
    if max(sample.size) > 512:
        sample = sample.copy()
        sample.thumbnail((512, 512), Image.Resampling.BILINEAR)

    luma = np.asarray(sample.convert("L"), dtype=np.float32)
    mean_l = float(np.mean(luma))
    median_l = float(np.median(luma))
    std_l = float(np.std(luma))
    p2 = float(np.percentile(luma, 2))
    p98 = float(np.percentile(luma, 98))

    # 1. Brightness: gently center perceptual midtone (~128) with highlight clipping guard
    mid_ref = 0.5 * mean_l + 0.5 * median_l
    if mid_ref < 1.0:
        b_factor = 1.25
    else:
        b_factor = 128.0 / mid_ref
        if b_factor > 1.0 and p98 > 10.0:
            max_safe = 248.0 / p98
            b_factor = min(b_factor, max(1.0, max_safe))
    b_factor = 1.0 + (b_factor - 1.0) * 0.65
    brightness = int(np.clip(round((b_factor - 1.0) * 100.0), -35, 40))

    # 2. Contrast: expand flat dynamic range without crushing blacks or blowing highlights
    span = max(1.0, p98 - p2)
    if std_l > 72.0 and span > 235.0:
        contrast = -8
    elif span < 210.0 or std_l < 52.0:
        span_boost = 212.0 / max(45.0, span)
        std_boost = 54.0 / max(16.0, std_l)
        c_factor = 1.0 + (min(span_boost, std_boost) - 1.0) * 0.60
        contrast = int(np.clip(round((c_factor - 1.0) * 100.0), 0, 35))
        if p98 > 240.0 and p2 < 14.0:
            contrast = min(contrast, 8)
    else:
        contrast = 4

    # 3. Sharpness: measure micro-contrast / gradient energy so sharp images aren't oversharpened
    dy = np.abs(np.diff(luma, axis=0))[:, :-1]
    dx = np.abs(np.diff(luma, axis=1))[:-1, :]
    grad_mean = float(np.mean(dx + dy))
    if grad_mean < 9.0:
        sharpness = 24
    elif grad_mean < 16.0:
        sharpness = 14
    elif grad_mean < 24.0:
        sharpness = 8
    else:
        sharpness = 0

    return brightness, contrast, sharpness


def apply_pre_enhancements(
    img: Image.Image,
    brightness: int = 0,
    contrast: int = 0,
    sharpness: int = 0
) -> Image.Image:
    """Applies tone and light enhancements (-100 to +100)."""
    result = img
    if brightness != 0:
        factor = max(0.0, 1.0 + (brightness / 100.0))
        result = ImageEnhance.Brightness(result).enhance(factor)
    if contrast != 0:
        factor = max(0.0, 1.0 + (contrast / 100.0))
        result = ImageEnhance.Contrast(result).enhance(factor)
    if sharpness != 0:
        factor = max(0.0, 1.0 + (sharpness / 100.0))
        result = ImageEnhance.Sharpness(result).enhance(factor)
    return result


def apply_smart_resize(
    img: Image.Image,
    resize_type: str = "max_edge",
    target_width: int = 1920,
    target_height: int = 1080,
    percentage: int = 100,
    max_edge: int = 1920,
    keep_aspect_ratio: bool = True,
    resampling_name: str = "Lanczos",
    percentage_w: Optional[int] = None,
    percentage_h: Optional[int] = None
) -> Image.Image:
    """Applies dimension resizing with specified resampling filter."""
    orig_w, orig_h = img.size

    filters = {
        "Lanczos": Image.Resampling.LANCZOS,
        "Bicubic": Image.Resampling.BICUBIC,
        "Bilinear": Image.Resampling.BILINEAR,
        "Nearest": Image.Resampling.NEAREST,
        "Nearest Neighbor": Image.Resampling.NEAREST,
    }
    filter_enum = filters.get(resampling_name, Image.Resampling.LANCZOS)

    if resize_type == "percentage":
        pw = percentage_w if percentage_w is not None else percentage
        ph = percentage_h if percentage_h is not None else percentage
        if keep_aspect_ratio:
            ph = pw
        fw = max(0.05, min(5.0, pw / 100.0))
        fh = max(0.05, min(5.0, ph / 100.0))
        new_w = max(1, int(round(orig_w * fw)))
        new_h = max(1, int(round(orig_h * fh)))

    elif resize_type == "max_edge":
        curr_max = max(orig_w, orig_h)
        if curr_max <= max_edge:
            return img  # No need to upscale if already smaller
        scale = max_edge / float(curr_max)
        new_w = max(1, int(round(orig_w * scale)))
        new_h = max(1, int(round(orig_h * scale)))

    else:  # "exact"
        if keep_aspect_ratio:
            aspect = orig_w / float(orig_h)
            if target_width / float(target_height) > aspect:
                new_h = target_height
                new_w = max(1, int(round(target_height * aspect)))
            else:
                new_w = target_width
                new_h = max(1, int(round(target_width / aspect)))
        else:
            new_w = max(1, target_width)
            new_h = max(1, target_height)

    if (new_w, new_h) == (orig_w, orig_h):
        return img

    return img.resize((new_w, new_h), resample=filter_enum)


def encode_image_to_bytes(
    img: Image.Image,
    fmt: str = "JPEG",
    quality: int = 85,
    subsampling: Union[int, str] = "4:2:0",
    progressive: bool = True,
    optimize: bool = True,
    strip_metadata: bool = True,
    matte_color: str = "#FFFFFF",
    icc_profile: Optional[bytes] = None
) -> Tuple[bytes, Image.Image]:
    """Encodes a PIL Image to in-memory bytes and decodes back for preview."""
    fmt = fmt.upper()
    if fmt in ("JPG", "JPEG"):
        fmt = "JPEG"
        # JPEG cannot store alpha channel; flatten onto matte
        working_img = flatten_alpha_on_matte(img, matte_color)
    else:
        working_img = img

    # Resolve chroma subsampling
    sub_map = {"4:4:4": 0, "4:2:2": 1, "4:2:0": 2, 0: 0, 1: 1, 2: 2}
    sub_val = sub_map.get(subsampling, 2)

    buf = io.BytesIO()
    needed_block = working_img.width * working_img.height * 4
    if ImageFile.MAXBLOCK < needed_block:
        ImageFile.MAXBLOCK = needed_block

    if fmt == "JPEG":
        save_kwargs: Dict[str, Any] = {
            "format": "JPEG",
            "quality": int(np.clip(quality, 1, 100)),
            "optimize": optimize,
            "progressive": progressive,
            "subsampling": sub_val,
        }
        if not strip_metadata:
            if "exif" in img.info:
                save_kwargs["exif"] = img.info["exif"]
            if icc_profile:
                save_kwargs["icc_profile"] = icc_profile

        working_img.save(buf, **save_kwargs)

    elif fmt == "WEBP":
        save_kwargs = {
            "format": "WEBP",
            "quality": int(np.clip(quality, 1, 100)),
            "method": 6,
        }
        if not strip_metadata:
            if "exif" in img.info:
                save_kwargs["exif"] = img.info["exif"]
            if icc_profile:
                save_kwargs["icc_profile"] = icc_profile

        working_img.save(buf, **save_kwargs)

    elif fmt == "PNG":
        q_clipped = int(np.clip(quality, 1, 100))
        save_kwargs = {
            "format": "PNG",
            "optimize": True if q_clipped < 100 else optimize,
            "compress_level": 9,
        }
        if not strip_metadata and icc_profile:
            save_kwargs["icc_profile"] = icc_profile

        if q_clipped < 100:
            # Lossy PNG compression via adaptive palette quantization (like pngquant)
            colors = max(8, min(256, int(round(8 + (q_clipped / 99.0) * 248))))
            if working_img.mode in ("RGBA", "LA"):
                quant_src = working_img.convert("RGBA")
                png_img = quant_src.quantize(
                    colors=colors,
                    method=Image.Quantize.FASTOCTREE,
                    dither=Image.Dither.FLOYDSTEINBERG
                )
            else:
                quant_src = working_img.convert("RGB")
                png_img = quant_src.quantize(
                    colors=colors,
                    method=Image.Quantize.MEDIANCUT,
                    dither=Image.Dither.FLOYDSTEINBERG
                )
            png_img.save(buf, **save_kwargs)

            # Never return a larger lossy PNG if lossless PNG is already smaller (e.g. flat UI/icons)
            lossless_buf = io.BytesIO()
            working_img.save(lossless_buf, **save_kwargs)
            if lossless_buf.tell() < buf.tell():
                buf = lossless_buf
        else:
            working_img.save(buf, **save_kwargs)

    else:
        working_img.save(buf, format=fmt)

    data = buf.getvalue()
    buf.seek(0)
    decoded = Image.open(buf)
    decoded.load()
    return data, decoded


def compress_mode1_perceptual(
    loaded: LoadedImage,
    config: Optional[Dict[str, Any]] = None,
    matte_color: str = "#FFFFFF"
) -> CompressionResult:
    """
    Mode 1: Perceptually Lossless Auto-Optimization (JpegMini-Style).
    Performs binary search across quality levels evaluating global luminance SSIM,
    worst 5% local SSIM, and chrominance (Cb/Cr) SSIM against the uncompressed source.
    Protects fine textures and never destructively downgrades already-optimized JPEGs.
    """
    cfg = config or {}
    ssim_target = float(cfg.get("ssim_threshold", 0.992))
    min_q = int(cfg.get("min_quality", 65))
    max_q = int(cfg.get("max_quality", 96))
    progressive = bool(cfg.get("progressive", True))
    optimize = bool(cfg.get("optimize", True))
    strip_metadata = bool(cfg.get("strip_metadata", True))

    source_img = loaded.image
    if source_img.mode != "RGB":
        source_rgb = flatten_alpha_on_matte(source_img, matte_color)
    else:
        source_rgb = source_img

    # Compute reference YCbCr array for luminance + chrominance perceptual SSIM
    ref_ycbcr = np.array(source_rgb.convert("YCbCr"))
    ref_gray = ref_ycbcr[:, :, 0]

    # Smart Chroma Subsampling:
    # Lower threshold (0.045) protects fine textures, hair, foliage, and sharp text with 4:4:4
    chroma_cfg = cfg.get("chroma_subsampling", "auto")
    if chroma_cfg == "auto":
        edge_density = compute_edge_density(ref_gray)
        subsampling = 0 if edge_density > 0.045 else 2
    else:
        sub_map = {"4:4:4": 0, "4:2:2": 1, "4:2:0": 2}
        subsampling = sub_map.get(chroma_cfg, 2)

    def _binary_search_quality(sub: int) -> Tuple[int, Optional[bytes], Optional[Image.Image], float]:
        low, high = min_q, max_q
        b_q = max_q
        b_data: Optional[bytes] = None
        b_dec: Optional[Image.Image] = None
        b_ssim = 1.0

        while low <= high:
            mid_q = (low + high) // 2
            data, decoded = encode_image_to_bytes(
                source_rgb,
                fmt="JPEG",
                quality=mid_q,
                subsampling=sub,
                progressive=progressive,
                optimize=optimize,
                strip_metadata=strip_metadata,
                matte_color=matte_color,
                icc_profile=loaded.icc_profile,
            )
            dec_ycbcr = np.array(decoded.convert("YCbCr"))
            mean_y, p5_y, min_chroma = evaluate_perceptual_ssim(ref_ycbcr, dec_ycbcr)

            # Global luminance, worst 5% local blocks, AND chrominance must all stay lossless
            if (
                mean_y >= ssim_target
                and p5_y >= (ssim_target - 0.015)
                and min_chroma >= (ssim_target - 0.010)
            ):
                b_q = mid_q
                b_data = data
                b_dec = decoded
                b_ssim = mean_y
                high = mid_q - 1
            else:
                low = mid_q + 1
        return b_q, b_data, b_dec, b_ssim

    best_q, best_data, best_decoded, best_ssim = _binary_search_quality(subsampling)

    # If 4:2:0 auto-selection failed chroma fidelity, retry with 4:4:4 before giving up
    if best_data is None and chroma_cfg == "auto" and subsampling != 0:
        subsampling = 0
        best_q, best_data, best_decoded, best_ssim = _binary_search_quality(0)

    if best_data is None:
        best_data, best_decoded = encode_image_to_bytes(
            source_rgb,
            fmt="JPEG",
            quality=max_q,
            subsampling=subsampling,
            progressive=progressive,
            optimize=optimize,
            strip_metadata=strip_metadata,
            matte_color=matte_color,
            icc_profile=loaded.icc_profile,
        )
        best_q = max_q
        dec_ycbcr = np.array(best_decoded.convert("YCbCr"))
        best_ssim, _, _ = evaluate_perceptual_ssim(ref_ycbcr, dec_ycbcr)

    compressed_size = len(best_data)
    orig_size = loaded.original_size_bytes

    # Non-destructive size guarantee: if input is already JPEG and output is larger,
    # keep the original file intact instead of degrading texture quality.
    if orig_size > 0 and compressed_size > orig_size:
        if loaded.original_format.upper() in ("JPEG", "JPG") and loaded.file_path.is_file():
            try:
                orig_bytes = loaded.file_path.read_bytes()
                if len(orig_bytes) <= compressed_size:
                    best_data = orig_bytes
                    compressed_size = len(orig_bytes)
                    best_decoded = source_rgb
                    best_ssim = 1.0
            except Exception:
                pass

    saved_bytes = max(0, orig_size - compressed_size)
    saved_percent = (saved_bytes / orig_size * 100.0) if orig_size > 0 else 0.0

    return CompressionResult(
        data=best_data,
        compressed_size_bytes=compressed_size,
        original_size_bytes=orig_size,
        saved_bytes=saved_bytes,
        saved_percent=saved_percent,
        final_quality=best_q,
        final_ssim=best_ssim,
        output_format="JPEG",
        output_dimensions=best_decoded.size,
        pillow_image=best_decoded
    )


def _binary_search_quality_for_target(
    img: Image.Image,
    fmt: str,
    target_bytes: int,
    subsampling: Union[int, str],
    progressive: bool,
    optimize: bool,
    strip_metadata: bool,
    matte_color: str,
    icc_profile: Optional[bytes],
    low_q: int = 1,
    high_q: int = 98,
) -> Tuple[int, Optional[bytes], Optional[Image.Image]]:
    """Binary searches quality [low_q..high_q] for highest quality <= target_bytes."""
    best_q = low_q
    best_data: Optional[bytes] = None
    best_decoded: Optional[Image.Image] = None

    while low_q <= high_q:
        mid_q = (low_q + high_q) // 2
        data, decoded = encode_image_to_bytes(
            img,
            fmt=fmt,
            quality=mid_q,
            subsampling=subsampling,
            progressive=progressive,
            optimize=optimize,
            strip_metadata=strip_metadata,
            matte_color=matte_color,
            icc_profile=icc_profile,
        )
        if len(data) <= target_bytes:
            best_q = mid_q
            best_data = data
            best_decoded = decoded
            low_q = mid_q + 1
        else:
            high_q = mid_q - 1

    return best_q, best_data, best_decoded


def compress_mode2_custom(
    loaded: LoadedImage,
    config: Optional[Dict[str, Any]] = None,
    matte_color: str = "#FFFFFF"
) -> CompressionResult:
    """
    Mode 2: Advanced Custom & Target-Size Compression.
    Provides granular control over target file size, quality, brightness,
    contrast, sharpness, dimension resizing, format (JPEG/WebP/PNG), and encoding parameters.
    """
    cfg = config or {}
    fmt = str(cfg.get("format", "JPEG")).upper()
    quality = int(cfg.get("quality", 85))
    target_size_enabled = bool(cfg.get("target_size_enabled", False))
    target_size_kb = float(cfg.get("target_size_kb", 200))
    brightness = int(cfg.get("brightness", 0))
    contrast = int(cfg.get("contrast", 0))
    sharpness = int(cfg.get("sharpness", 0))

    enable_resize = bool(cfg.get("enable_resize", False))
    resize_type = str(cfg.get("resize_type", "max_edge"))
    target_w = int(cfg.get("width", 1920))
    target_h = int(cfg.get("height", 1080))
    percentage = int(cfg.get("percentage", 100))
    percentage_w = cfg.get("percentage_w", None)
    percentage_h = cfg.get("percentage_h", None)
    max_edge = int(cfg.get("max_edge", 1920))
    keep_aspect = bool(cfg.get("keep_aspect_ratio", True))
    resampling = str(cfg.get("resampling", "Lanczos"))

    subsampling = cfg.get("chroma_subsampling", "4:2:0")
    progressive = bool(cfg.get("progressive", True))
    optimize = bool(cfg.get("optimize", True))
    strip_metadata = bool(cfg.get("strip_metadata", True))

    img = loaded.image.copy()

    # 1. Apply tone & light pre-enhancements
    img = apply_pre_enhancements(img, brightness, contrast, sharpness)

    # 2. Apply dimension resizing if enabled
    if enable_resize:
        img = apply_smart_resize(
            img,
            resize_type=resize_type,
            target_width=target_w,
            target_height=target_h,
            percentage=percentage,
            max_edge=max_edge,
            keep_aspect_ratio=keep_aspect,
            resampling_name=resampling,
            percentage_w=int(percentage_w) if percentage_w is not None else None,
            percentage_h=int(percentage_h) if percentage_h is not None else None,
        )

    # 3. Target File Size mode (supports JPEG, WEBP, and PNG)
    if target_size_enabled and target_size_kb > 0 and fmt in ("JPEG", "JPG", "WEBP", "PNG"):
        target_bytes = int(target_size_kb * 1024)
        max_q = 100 if fmt == "PNG" else 98

        # First attempt: fit within target_bytes WITHOUT changing dimensions
        best_q, best_data, best_decoded = _binary_search_quality_for_target(
            img, fmt, target_bytes, subsampling, progressive, optimize,
            strip_metadata, matte_color, loaded.icc_profile, low_q=1, high_q=max_q
        )

        # If full-res still exceeded target_bytes, try max-compression encoding flags (4:2:0 + strip)
        effective_sub = subsampling
        effective_strip = strip_metadata
        if best_data is None and (subsampling != "4:2:0" or not strip_metadata):
            effective_sub = "4:2:0"
            effective_strip = True
            best_q, best_data, best_decoded = _binary_search_quality_for_target(
                img, fmt, target_bytes, effective_sub, progressive, True,
                effective_strip, matte_color, loaded.icc_profile, low_q=1, high_q=max_q
            )

        # If even quality=1 at full dimensions exceeds target_bytes (e.g. huge 4K/8K image for 20KB),
        # progressively downscale dimensions via binary search so size is guaranteed <= target_bytes.
        if best_data is None:
            orig_w, orig_h = img.size
            low_s, high_s = 0.05, 0.95
            best_scaled_img = img
            for _ in range(12):
                mid_s = (low_s + high_s) / 2.0
                nw = max(16, int(round(orig_w * mid_s)))
                nh = max(16, int(round(orig_h * mid_s)))
                cand_img = img.resize((nw, nh), resample=Image.Resampling.LANCZOS)
                cand_data, cand_dec = encode_image_to_bytes(
                    cand_img, fmt=fmt, quality=1, subsampling="4:2:0",
                    progressive=progressive, optimize=True, strip_metadata=True,
                    matte_color=matte_color, icc_profile=None
                )
                if len(cand_data) <= target_bytes:
                    best_scaled_img = cand_img
                    best_data = cand_data
                    best_decoded = cand_dec
                    best_q = 1
                    low_s = mid_s + 0.01
                else:
                    high_s = mid_s - 0.01

            # Maximize quality at the chosen scale
            if best_data is not None:
                best_q, q_data, q_dec = _binary_search_quality_for_target(
                    best_scaled_img, fmt, target_bytes, "4:2:0", progressive, True,
                    True, matte_color, None, low_q=1, high_q=85
                )
                if q_data is not None:
                    best_data, best_decoded = q_data, q_dec
            else:
                # Extreme fallback: shrink until <= target_bytes or min 16px
                cur_img = img
                for _ in range(12):
                    cw, ch = cur_img.size
                    if min(cw, ch) <= 16:
                        break
                    cur_img = cur_img.resize(
                        (max(16, int(cw * 0.7)), max(16, int(ch * 0.7))),
                        resample=Image.Resampling.LANCZOS
                    )
                    best_data, best_decoded = encode_image_to_bytes(
                        cur_img, fmt=fmt, quality=1, subsampling="4:2:0",
                        progressive=progressive, optimize=True, strip_metadata=True,
                        matte_color=matte_color, icc_profile=None
                    )
                    best_q = 1
                    if len(best_data) <= target_bytes:
                        break

        final_quality = best_q
        data = best_data
        decoded = best_decoded

    else:
        final_quality = quality
        data, decoded = encode_image_to_bytes(
            img,
            fmt=fmt,
            quality=final_quality,
            subsampling=subsampling,
            progressive=progressive,
            optimize=optimize,
            strip_metadata=strip_metadata,
            matte_color=matte_color,
            icc_profile=loaded.icc_profile,
        )

    # Compute final SSIM against pre-processed RGB image
    try:
        ref_gray = np.array(flatten_alpha_on_matte(loaded.image, matte_color).resize(decoded.size).convert("L"))
        dec_gray = np.array(decoded.convert("L"))
        final_ssim = compute_fast_ssim(ref_gray, dec_gray)
    except Exception:
        final_ssim = 1.0

    compressed_size = len(data)
    orig_size = loaded.original_size_bytes
    saved_bytes = orig_size - compressed_size
    saved_percent = (saved_bytes / orig_size * 100.0) if orig_size > 0 else 0.0

    return CompressionResult(
        data=data,
        compressed_size_bytes=compressed_size,
        original_size_bytes=orig_size,
        saved_bytes=saved_bytes,
        saved_percent=saved_percent,
        final_quality=final_quality,
        final_ssim=final_ssim,
        output_format=fmt,
        output_dimensions=decoded.size,
        pillow_image=decoded
    )


def compress_image(
    loaded: LoadedImage,
    mode: int = 1,
    config: Optional[Dict[str, Any]] = None,
    matte_color: str = "#FFFFFF"
) -> CompressionResult:
    """Unified entry point for image compression."""
    if mode == 1:
        return compress_mode1_perceptual(loaded, config, matte_color)
    else:
        return compress_mode2_custom(loaded, config, matte_color)
