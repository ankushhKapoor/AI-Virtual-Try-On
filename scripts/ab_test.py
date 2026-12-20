"""A/B grid test for CatVTON cloth_type and mask dilation settings.

Runs try_on across cloth_type in {guessed, upper, overall, outer} x
dilate in {0, 20, 40} with a fixed seed (default 42) and writes one labelled
contact sheet per person image to ab_results/.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai.garment_type import resolve_garment_type

logger = logging.getLogger(__name__)
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
DEFAULT_DILATES = (0, 20, 40)


def _list_person_images(persons_dir: Path) -> list[Path]:
    if not persons_dir.is_dir():
        raise FileNotFoundError(f"Person image directory not found: {persons_dir}")
    paths = [
        p for p in sorted(persons_dir.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]
    if not paths:
        raise ValueError(f"No supported images found in {persons_dir}")
    return paths


def _unique_cloth_types(guessed: str) -> list[tuple[str, str]]:
    """Return ordered (label, cloth_type) pairs covering {guessed, upper, overall, outer}."""
    ordered: list[tuple[str, str]] = []
    seen: set[str] = set()
    for candidate in (guessed, "upper", "overall", "outer"):
        if candidate in seen:
            continue
        seen.add(candidate)
        label = f"{candidate} (guessed)" if candidate == guessed else candidate
        ordered.append((label, candidate))
    return ordered


def build_contact_sheet(
    tiles: list[list[tuple[Image.Image, str]]],
    header_text: str,
    padding: int = 16,
    label_height: int = 36,
    header_height: int = 48,
) -> Image.Image:
    """Arrange rows of (image, label) tiles into a single labelled PIL contact sheet."""
    if not tiles or not tiles[0]:
        raise ValueError("Contact sheet requires at least one tile.")

    font = ImageFont.load_default()
    tile_w, tile_h = tiles[0][0][0].size
    rows = len(tiles)
    cols = max(len(row) for row in tiles)

    sheet_w = padding + cols * (tile_w + padding)
    sheet_h = header_height + padding + rows * (tile_h + label_height + padding)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)

    draw.rectangle([(0, 0), (sheet_w, header_height)], fill=(30, 30, 30))
    draw.text((padding, (header_height - 12) // 2), header_text, fill=(255, 255, 255), font=font)

    for row_idx, row in enumerate(tiles):
        y = header_height + padding + row_idx * (tile_h + label_height + padding)
        for col_idx, (img, label) in enumerate(row):
            x = padding + col_idx * (tile_w + padding)
            tile = img.convert("RGB")
            if tile.size != (tile_w, tile_h):
                tile = tile.resize((tile_w, tile_h), Image.Resampling.BICUBIC)
            sheet.paste(tile, (x, y))
            label_box = [(x, y + tile_h), (x + tile_w, y + tile_h + label_height)]
            draw.rectangle(label_box, fill=(255, 255, 255), outline=(210, 210, 210))
            draw.text((x + 8, y + tile_h + 11), label, fill=(20, 20, 20), font=font)

    return sheet


def run_ab_test(
    persons_dir: Path,
    garment_path: Path,
    garment_name: str,
    garment_category: str | None = None,
    output_dir: Path = Path("ab_results"),
    seed: int = 42,
    extend_down: int | None = None,
) -> list[Path]:
    from ai.catvton_service import CatVTONService

    person_paths = _list_person_images(persons_dir)
    if not garment_path.is_file():
        raise FileNotFoundError(f"Garment image not found: {garment_path}")

    cloth_pil = Image.open(garment_path).convert("RGB")
    guessed = resolve_garment_type(None, garment_name, garment_category)
    cloth_type_entries = _unique_cloth_types(guessed)

    service = CatVTONService()
    output_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[Path] = []

    logger.info(
        "Running A/B test on %d person image(s) | garment=%r | guessed=%s | "
        "types=%s | dilates=%s | seed=%d | size=%dx%d",
        len(person_paths),
        garment_name,
        guessed,
        [ct for _, ct in cloth_type_entries],
        DEFAULT_DILATES,
        seed,
        service.width,
        service.height,
    )

    for person_path in person_paths:
        with Image.open(person_path) as opened:
            person_pil = ImageOps.exif_transpose(opened).convert("RGB")

        grid_tiles: list[list[tuple[Image.Image, str]]] = []
        for row_label, cloth_type in cloth_type_entries:
            row_tiles: list[tuple[Image.Image, str]] = []
            for dilate in DEFAULT_DILATES:
                logger.info(
                    "Person=%s | cloth_type=%s | dilate=%d | seed=%d",
                    person_path.name,
                    cloth_type,
                    dilate,
                    seed,
                )
                output = service.try_on(
                    person_image=person_pil,
                    cloth_image=cloth_pil,
                    cloth_type=cloth_type,
                    garment_name=garment_name,
                    garment_category=garment_category,
                    mask_dilate=dilate,
                    mask_extend_down=extend_down,
                    num_inference_steps=50,
                    guidance_scale=2.5,
                    seed=seed,
                )
                label = f"{row_label} | dilate={dilate} | {output['processing_time_seconds']}s"
                row_tiles.append((output["result"], label))
            grid_tiles.append(row_tiles)

        header = (
            f"Person: {person_path.name} | Garment: {garment_name} | "
            f"Guessed: {guessed} | Seed: {seed} | Size: {service.width}x{service.height}"
        )
        sheet = build_contact_sheet(grid_tiles, header_text=header)
        out_path = output_dir / f"{person_path.stem}_contact_sheet.png"
        sheet.save(out_path)
        logger.info("Saved contact sheet: %s", out_path)
        saved_paths.append(out_path)

    return saved_paths


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Run CatVTON A/B grid over cloth_type and mask dilation settings."
    )
    parser.add_argument("persons_dir", type=Path, help="Folder of person images")
    parser.add_argument("garment_image", type=Path, help="Path to garment image")
    parser.add_argument("garment_name", type=str, help="Garment title/name for type guessing")
    parser.add_argument("--garment-category", type=str, default=None, help="Optional garment category")
    parser.add_argument("--output-dir", type=Path, default=Path("ab_results"), help="Output directory")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument(
        "--extend-down",
        type=int,
        default=None,
        help="Optional override for TRYON_MASK_EXTEND_DOWN (overall only)",
    )
    args = parser.parse_args()

    run_ab_test(
        persons_dir=args.persons_dir,
        garment_path=args.garment_image,
        garment_name=args.garment_name,
        garment_category=args.garment_category,
        output_dir=args.output_dir,
        seed=args.seed,
        extend_down=args.extend_down,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
