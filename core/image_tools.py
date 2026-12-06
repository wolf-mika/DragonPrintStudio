from pathlib import Path
from typing import List, Tuple
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

PAPER_SIZES_MM = {
    "A3": (297.0, 420.0),
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "A6": (105.0, 148.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "Tabloid": (279.4, 431.8),
    "B4": (250.0, 353.0),
    "B5": (176.0, 250.0),
    "Photo 10x15 cm": (100.0, 150.0),
    "Photo 13x18 cm": (130.0, 180.0),
    "Carte postale": (105.0, 148.0),
    "Enveloppe DL": (110.0, 220.0),
    "Enveloppe C6": (114.0, 162.0),
    "Enveloppe C5": (162.0, 229.0),
}


def unit_to_mm(value: float, unit: str) -> float:
    unit = unit.lower().strip()
    if unit in ("mm", "millimeter", "millimeters"):
        return value
    if unit in ("cm", "centimeter", "centimeters"):
        return value * 10.0
    if unit in ("in", "inch", "inches", "pouce", "pouces"):
        return value * 25.4
    raise ValueError(f"Unité non supportée : {unit}")


def mm_to_px(mm: float, dpi: int = 300) -> int:
    return max(1, int(round((mm / 25.4) * dpi)))


def get_paper_dimensions_mm(
    paper_name: str,
    custom_w: float = 210.0,
    custom_h: float = 297.0,
    custom_unit: str = "mm",
    landscape: bool = False,
) -> Tuple[float, float]:
    if paper_name == "Personnalisé":
        w = unit_to_mm(custom_w, custom_unit)
        h = unit_to_mm(custom_h, custom_unit)
    else:
        w, h = PAPER_SIZES_MM.get(paper_name, (210.0, 297.0))

    if landscape and w < h:
        w, h = h, w
    elif not landscape and w > h:
        w, h = h, w
    return w, h


def apply_photo_studio_effects(
    img: Image.Image,
    color_mode: str = "Couleur",
    effect_name: str = "Aucun",
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    sharpness: float = 1.0,
    temperature: int = 0,
    rotate_deg: int = 0,
    mirror_h: bool = False,
    mirror_v: bool = False,
    border_px: int = 0,
) -> Image.Image:
    out = img.convert("RGB")

    if rotate_deg % 360 != 0:
        out = out.rotate(-(rotate_deg % 360), expand=True)
    if mirror_h:
        out = ImageOps.mirror(out)
    if mirror_v:
        out = ImageOps.flip(out)

    if brightness != 1.0:
        out = ImageEnhance.Brightness(out).enhance(brightness)
    if contrast != 1.0:
        out = ImageEnhance.Contrast(out).enhance(contrast)
    if saturation != 1.0:
        out = ImageEnhance.Color(out).enhance(saturation)
    if sharpness != 1.0:
        out = ImageEnhance.Sharpness(out).enhance(sharpness)

    if temperature != 0:
        shift = max(-60, min(60, temperature))
        r_mult = 1.0 + (shift * 0.004)
        b_mult = 1.0 - (shift * 0.004)
        pixels = [
            (
                max(0, min(255, int(r * r_mult))),
                g,
                max(0, min(255, int(b * b_mult))),
            )
            for (r, g, b) in out.getdata()
        ]
        temp_img = Image.new("RGB", out.size)
        temp_img.putdata(pixels)
        out = temp_img

    eff = (effect_name or "Aucun").lower()
    if "dramatique" in eff:
        out = ImageEnhance.Contrast(ImageOps.grayscale(out)).enhance(1.45).convert("RGB")
    elif "éclat" in eff or "vif" in eff:
        out = ImageEnhance.Color(ImageEnhance.Contrast(out).enhance(1.18)).enhance(1.35)
    elif "doux" in eff or "flou" in eff:
        out = out.filter(ImageFilter.GaussianBlur(radius=1.2))
    elif "contours" in eff or "croquis" in eff:
        out = ImageOps.invert(ImageOps.grayscale(out).filter(ImageFilter.FIND_EDGES)).convert("RGB")
    elif "vintage" in eff or "sépia" in eff:
        gray = ImageOps.grayscale(out)
        sepia_pixels = [
            (
                min(255, int(p * 1.10)),
                min(255, int(p * 0.90)),
                min(255, int(p * 0.70)),
            )
            for p in gray.getdata()
        ]
        sepia = Image.new("RGB", out.size)
        sepia.putdata(sepia_pixels)
        out = sepia
    elif "contre-jour" in eff or "contre jour" in eff:
        out = apply_backlight_recovery(out, intensity=0.65)

    mode = (color_mode or "Couleur").lower()
    if mode in ("niveaux de gris", "grayscale", "gray"):
        out = ImageOps.grayscale(out).convert("RGB")
    elif mode in ("sepia", "sépia"):
        gray = ImageOps.grayscale(out)
        sepia_pixels = [
            (
                min(255, int(p * 1.07)),
                min(255, int(p * 0.90)),
                min(255, int(p * 0.72)),
            )
            for p in gray.getdata()
        ]
        sepia = Image.new("RGB", out.size)
        sepia.putdata(sepia_pixels)
        out = sepia

    if border_px > 0:
        out = ImageOps.expand(out, border=border_px, fill=(255, 255, 255))

    return out


def apply_color_mode_and_adjustments(
    img: Image.Image,
    color_mode: str = "Couleur",
    brightness: float = 1.0,
    contrast: float = 1.0,
    rotate_deg: int = 0,
) -> Image.Image:
    return apply_photo_studio_effects(
        img=img,
        color_mode=color_mode,
        effect_name="Aucun",
        brightness=brightness,
        contrast=contrast,
        rotate_deg=rotate_deg,
    )


def add_copyright_watermark(
    img: Image.Image,
    text: str = "© Plombier Michael",
    enabled: bool = True,
    position: str = "Bas droite",
    opacity: int = 135,
) -> Image.Image:
    if not enabled or not text.strip():
        return img.convert("RGB")

    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(16, int(min(base.size) * 0.025))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
    except Exception:
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except Exception:
            font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    margin = max(12, int(min(base.size) * 0.02))

    pos_map = {
        "Bas droite": (base.width - tw - margin, base.height - th - margin),
        "Bas gauche": (margin, base.height - th - margin),
        "Haut droite": (base.width - tw - margin, margin),
        "Haut gauche": (margin, margin),
        "Centre": ((base.width - tw) // 2, (base.height - th) // 2),
    }
    x, y = pos_map.get(position, pos_map["Bas droite"])

    alpha = max(20, min(255, opacity))
    draw.text((x + 2, y + 2), text, font=font, fill=(0, 0, 0, min(255, alpha)))
    draw.text((x, y), text, font=font, fill=(255, 255, 255, alpha))

    return Image.alpha_composite(base, overlay).convert("RGB")


def build_photo_sheet(
    image_paths: List[str],
    paper_w_mm: float,
    paper_h_mm: float,
    dpi: int = 300,
    grid: Tuple[int, int] = (2, 2),
    margin_mm: float = 8.0,
    gap_mm: float = 4.0,
    fit_mode: str = "contain",
    color_mode: str = "Couleur",
    effect_name: str = "Aucun",
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    sharpness: float = 1.0,
    temperature: int = 0,
    copyright_enabled: bool = True,
    copyright_text: str = "© Plombier Michael",
    copyright_pos: str = "Bas droite",
    copyright_opacity: int = 135,
) -> List[Image.Image]:
    cols, rows = grid
    per_page = max(1, cols * rows)
    canvas_w = mm_to_px(paper_w_mm, dpi)
    canvas_h = mm_to_px(paper_h_mm, dpi)
    margin_px = mm_to_px(margin_mm, dpi)
    gap_px = mm_to_px(gap_mm, dpi)

    cell_w = max(10, (canvas_w - 2 * margin_px - (cols - 1) * gap_px) // cols)
    cell_h = max(10, (canvas_h - 2 * margin_px - (rows - 1) * gap_px) // rows)

    if not image_paths:
        sheet = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
        return [add_copyright_watermark(sheet, copyright_text, copyright_enabled, copyright_pos, copyright_opacity)]

    pages: List[Image.Image] = []
    for start in range(0, len(image_paths), per_page):
        chunk = image_paths[start : start + per_page]
        sheet = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))

        for idx, p in enumerate(chunk):
            r = idx // cols
            c = idx % cols
            x0 = margin_px + c * (cell_w + gap_px)
            y0 = margin_px + r * (cell_h + gap_px)

            with Image.open(p) as raw:
                processed = apply_photo_studio_effects(
                    raw,
                    color_mode=color_mode,
                    effect_name=effect_name,
                    brightness=brightness,
                    contrast=contrast,
                    saturation=saturation,
                    sharpness=sharpness,
                    temperature=temperature,
                )
            processed = add_copyright_watermark(
                processed,
                text=copyright_text,
                enabled=copyright_enabled,
                position=copyright_pos,
                opacity=copyright_opacity,
            )

            if fit_mode == "cover":
                fitted = ImageOps.fit(processed, (cell_w, cell_h), method=Image.Resampling.LANCZOS)
                sheet.paste(fitted, (x0, y0))
            else:
                fitted = ImageOps.contain(processed, (cell_w, cell_h), method=Image.Resampling.LANCZOS)
                px = x0 + (cell_w - fitted.width) // 2
                py = y0 + (cell_h - fitted.height) // 2
                sheet.paste(fitted, (px, py))

        pages.append(sheet)

    return pages


def build_id_photo_sheet(
    photo_path: str,
    paper_w_mm: float = 210.0,
    paper_h_mm: float = 297.0,
    id_w_mm: float = 35.0,
    id_h_mm: float = 45.0,
    dpi: int = 300,
    color_mode: str = "Couleur",
    copyright_enabled: bool = False,
    copyright_text: str = "© Plombier Michael",
) -> Image.Image:
    canvas_w = mm_to_px(paper_w_mm, dpi)
    canvas_h = mm_to_px(paper_h_mm, dpi)
    id_w_px = mm_to_px(id_w_mm, dpi)
    id_h_px = mm_to_px(id_h_mm, dpi)
    gap_px = mm_to_px(3.0, dpi)

    sheet = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)

    with Image.open(photo_path) as raw:
        face = apply_color_mode_and_adjustments(raw, color_mode=color_mode)
        face = ImageOps.fit(face, (id_w_px, id_h_px), method=Image.Resampling.LANCZOS)
        face = add_copyright_watermark(face, copyright_text, copyright_enabled, "Bas droite", 110)

    margin_x = mm_to_px(10.0, dpi)
    margin_y = mm_to_px(10.0, dpi)
    cols = max(1, (canvas_w - 2 * margin_x + gap_px) // (id_w_px + gap_px))
    rows = max(1, (canvas_h - 2 * margin_y + gap_px) // (id_h_px + gap_px))

    for r in range(rows):
        for c in range(cols):
            x = margin_x + c * (id_w_px + gap_px)
            y = margin_y + r * (id_h_px + gap_px)
            sheet.paste(face, (x, y))
            draw.rectangle([x - 1, y - 1, x + id_w_px, y + id_h_px], outline=(180, 180, 180), width=1)

    return sheet


def auto_deskew_and_trim(img: Image.Image, trim_border_px: int = 8) -> Image.Image:
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w <= trim_border_px * 2 or h <= trim_border_px * 2:
        return rgb
    return rgb.crop((trim_border_px, trim_border_px, w - trim_border_px, h - trim_border_px))


def save_images_as_pdf(images: List[Image.Image], output_pdf_path: str, dpi: int = 300) -> str:
    if not images:
        raise ValueError("Aucune image à exporter en PDF.")
    rgb_pages = [im.convert("RGB") for im in images]
    out_path = Path(output_pdf_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rgb_pages[0].save(
        str(out_path),
        "PDF",
        resolution=float(dpi),
        save_all=True,
        append_images=rgb_pages[1:],
    )
    return str(out_path)


def rotate_fine(img, angle_deg: float):
    if img is None or abs(angle_deg) < 0.01:
        return img
    return img.rotate(-float(angle_deg), resample=Image.Resampling.BICUBIC, expand=True)


def save_multipage_pdf(pages, out_path: str, dpi: int = 300):
    if not pages:
        raise ValueError("Aucune page a exporter")
    rgb_pages = [p.convert("RGB") for p in pages]
    if not out_path.lower().endswith(".pdf"):
        out_path += ".pdf"
    rgb_pages[0].save(
        out_path,
        save_all=True,
        append_images=rgb_pages[1:],
        resolution=float(dpi),
    )
    return out_path


def crop_by_margins_pct(img, top_pct=0.0, bottom_pct=0.0, left_pct=0.0, right_pct=0.0):
    rgb = img.convert("RGB")
    w, h = rgb.size
    x0 = max(0, min(w - 2, int(w * (left_pct / 100.0))))
    y0 = max(0, min(h - 2, int(h * (top_pct / 100.0))))
    x1 = max(x0 + 1, min(w, int(w * (1.0 - right_pct / 100.0))))
    y1 = max(y0 + 1, min(h, int(h * (1.0 - bottom_pct / 100.0))))
    return rgb.crop((x0, y0, x1, y1))

def split_images_odd_even(pages):
    odd_pages = [p for idx, p in enumerate(pages, start=1) if idx % 2 == 1]
    even_pages = [p for idx, p in enumerate(pages, start=1) if idx % 2 == 2]
    return odd_pages, even_pages

def apply_backlight_recovery(img, intensity=0.65):
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter

    k = max(0.0, min(1.0, float(intensity)))
    if k <= 0.001:
        return img.copy()

    alpha = img.getchannel("A") if img.mode == "RGBA" else None
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32) / 255.0

    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    shadow_mask = np.clip((0.75 - luma) / 0.75, 0.0, 1.0) ** 1.6

    lifted = np.power(np.clip(arr + 0.04, 0.0, 1.0), 1.0 - (0.55 * k))
    gain = 1.0 + (lifted - arr) * (shadow_mask[:, :, None] * (0.45 + 0.75 * k))

    out = Image.fromarray((np.clip(arr * gain, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB")
    if k > 0.15:
        out = ImageEnhance.Contrast(out).enhance(1.0 + (0.12 * k))
    if k >= 0.35:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=int(25 * k), threshold=3))

    if alpha is not None:
        rgba = out.convert("RGBA")
        rgba.putalpha(alpha)
        return rgba
    return out
