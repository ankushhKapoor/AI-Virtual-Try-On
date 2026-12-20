import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Union

import cv2
import torch
import numpy as np
from diffusers.image_processor import VaeImageProcessor
from huggingface_hub import snapshot_download
from PIL import Image, UnidentifiedImageError

from ai.config import (
    CatVTONSettings,
    DEFAULT_SETTINGS,
    DEFAULT_CLOTH_TYPE,
    SUPPORTED_CLOTH_TYPES,
)


# ---------------------------------------------------------------------------
# CatVTON repository path
# ---------------------------------------------------------------------------

CATVTON_ROOT = Path(__file__).resolve().parent / "CatVTON"

if str(CATVTON_ROOT) not in sys.path:
    sys.path.insert(0, str(CATVTON_ROOT))


from model.cloth_masker import AutoMasker
from model.pipeline import CatVTONPipeline

from utils import (
    init_weight_dtype,
    resize_and_crop,
    resize_and_padding,
)


logger = logging.getLogger(__name__)

BASE_MASK_WIDTH = 576
BASE_MASK_HEIGHT = 768


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw.strip())


def _postprocess_mask(
    mask: Image.Image,
    cloth_type: str,
    width: int,
    height: int,
    dilate_px: int,
    extend_down_px: int,
) -> Image.Image:
    """Dilate mask with an elliptical kernel and extend overall masks downward."""
    mask_np = np.array(mask.convert("L"), dtype=np.uint8)
    scale_x = width / float(BASE_MASK_WIDTH)
    scale_y = height / float(BASE_MASK_HEIGHT)

    if dilate_px > 0:
        rx = max(1, round(dilate_px * scale_x))
        ry = max(1, round(dilate_px * scale_y))
        kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE,
            (2 * rx + 1, 2 * ry + 1),
        )
        mask_np = cv2.dilate(mask_np, kernel, iterations=1)

    if cloth_type == "overall" and extend_down_px > 0:
        ext = max(1, round(extend_down_px * scale_y))
        # Vertical-only kernel anchored at the bottom row expands pixels downward only.
        vert_kernel = np.ones((ext + 1, 1), dtype=np.uint8)
        mask_np = cv2.dilate(
            mask_np,
            vert_kernel,
            anchor=(0, ext),
            iterations=1,
        )

    return Image.fromarray(mask_np, mode="L")


def _build_mask_overlay(
    person: Image.Image,
    mask: Image.Image,
    alpha: float = 0.45,
) -> Image.Image:
    """Return person image with the final mask tinted in semi-transparent red."""
    person_rgb = np.array(person.convert("RGB"), dtype=np.float32)
    mask_l = mask.convert("L")
    if mask_l.size != person.size:
        mask_l = mask_l.resize(person.size, Image.Resampling.BILINEAR)
    mask_alpha = (np.array(mask_l, dtype=np.float32) / 255.0)[..., None] * alpha
    red = np.array([255.0, 0.0, 0.0], dtype=np.float32)
    blended = person_rgb * (1.0 - mask_alpha) + red * mask_alpha
    return Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), mode="RGB")


def _save_debug_dump(
    person_resized: Image.Image,
    mask: Image.Image,
    cloth_resized: Image.Image,
    cloth_type: str,
    garment_name: str | None,
    garment_category: str | None,
) -> Path:
    """Persist resized inputs, final mask, and overlay under .debug/<timestamp>/."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    debug_dir = Path(".debug") / timestamp
    debug_dir.mkdir(parents=True, exist_ok=True)
    person_resized.save(debug_dir / "person_resized.png")
    mask.convert("L").save(debug_dir / "mask.png")
    _build_mask_overlay(person_resized, mask).save(debug_dir / "overlay.png")
    cloth_resized.save(debug_dir / "cloth.png")
    logger.info(
        "Saved try-on debug dump to %s (cloth_type=%s, garment_name=%r, garment_category=%r)",
        debug_dir,
        cloth_type,
        garment_name,
        garment_category,
    )
    return debug_dir


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class CatVTONServiceError(RuntimeError):
    """Base error for CatVTON service failures."""


class InvalidImageError(CatVTONServiceError):
    """Raised when an input image is missing, unreadable, or invalid."""


class UnsupportedClothTypeError(CatVTONServiceError):
    """Raised when a cloth type is not supported by the mask generation model."""


class InvalidConfigurationError(CatVTONServiceError):
    """Raised when service configuration is missing or invalid."""


# ---------------------------------------------------------------------------
# CatVTON Service
# ---------------------------------------------------------------------------

class CatVTONService:

    _instance: "CatVTONService | None" = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)

        return cls._instance

    def __init__(
        self,
        config: CatVTONSettings | None = None,
        **kwargs: Any,
    ):
        if getattr(self, "_initialized", False):
            return

        if config is not None:
            self.config = config
        else:
            self.config = (
                CatVTONSettings(**kwargs)
                if kwargs
                else CatVTONSettings()
            )

        self.device = self._resolve_device(
            self.config.device
        )

        self.width = self.config.width
        self.height = self.config.height
        self.mixed_precision = self.config.mixed_precision

        # CPU does not support the configured mixed precision mode.
        if self.device == "cpu" and self.mixed_precision != "no":
            self.mixed_precision = "no"

        self.pipeline = None
        self.mask_processor = None
        self.automasker = None

        self.repo_path = self._resolve_repo_path()

        self._load_model()

        self._initialized = True

    # -----------------------------------------------------------------------
    # Device
    # -----------------------------------------------------------------------

    @staticmethod
    def _resolve_device(device: str) -> str:

        if not device:
            device = (
                "cuda"
                if torch.cuda.is_available()
                else "cpu"
            )

        normalized = device.lower()

        if normalized.startswith("cuda"):

            if not torch.cuda.is_available():

                logger.warning(
                    "CUDA requested but not available. "
                    "Falling back to CPU."
                )

                return "cpu"

            return normalized

        return "cpu"

    # -----------------------------------------------------------------------
    # CatVTON repository
    # -----------------------------------------------------------------------

    @staticmethod
    def _resolve_repo_path() -> str:

        candidates = [
            Path(__file__).resolve().parent / "CatVTON",
            Path.cwd() / "ai" / "CatVTON",
            Path.cwd() / "CatVTON",
        ]

        for candidate in candidates:

            if (
                candidate.exists()
                and (candidate / "model").exists()
            ):
                return str(candidate)

        raise FileNotFoundError(
            "CatVTON repository not found. "
            "Clone it into ai/CatVTON before using "
            "CatVTONService."
        )

    # -----------------------------------------------------------------------
    # Model loading
    # -----------------------------------------------------------------------

    def _load_model(self) -> None:

        if (
            self.pipeline is not None
            and self.automasker is not None
        ):
            return

        # snapshot_download reuses Hugging Face's existing local snapshot on
        # later process restarts. `cache_dir` is optional so the standard
        # persistent Hugging Face cache remains the default.
        snapshot_options = {"repo_id": self.config.resume_path}
        if os.getenv("HF_HUB_CACHE"):
            snapshot_options["cache_dir"] = os.environ["HF_HUB_CACHE"]
        self.repo_path = snapshot_download(
            **snapshot_options,
        )

        logger.info(
            "Loading CatVTON pipeline from %s on %s with precision=%s",
            self.repo_path,
            self.device,
            self.mixed_precision,
        )

        self.pipeline = CatVTONPipeline(
            base_ckpt=self.config.base_model_path,
            attn_ckpt=self.repo_path,
            attn_ckpt_version="mix",
            weight_dtype=init_weight_dtype(
                self.mixed_precision
            ),
            use_tf32=False,
            device=self.device,
        )

        self.mask_processor = VaeImageProcessor(
            vae_scale_factor=8,
            do_normalize=False,
            do_binarize=True,
            do_convert_grayscale=True,
        )

        self.automasker = AutoMasker(
            densepose_ckpt=os.path.join(
                self.repo_path,
                "DensePose",
            ),
            schp_ckpt=os.path.join(
                self.repo_path,
                "SCHP",
            ),
            device=self.device,
        )

    # -----------------------------------------------------------------------
    # Image handling
    # -----------------------------------------------------------------------

    @staticmethod
    def _coerce_image(
        image: Union[str, Path, Image.Image],
        label: str,
    ) -> Image.Image:

        if isinstance(image, Image.Image):
            return image.convert("RGB")

        if isinstance(
            image,
            (str, os.PathLike),
        ):

            path = Path(image)

            if not path.exists():

                raise InvalidImageError(
                    f"{label} image not found: {path}"
                )

            try:

                with Image.open(path) as opened:
                    return opened.convert("RGB")

            except (
                FileNotFoundError,
                OSError,
                UnidentifiedImageError,
            ) as exc:

                raise InvalidImageError(
                    f"{label} image could not be opened: {path}"
                ) from exc

        raise InvalidImageError(
            f"{label} image must be a PIL Image "
            "or a valid image path."
        )

    # -----------------------------------------------------------------------
    # Cloth type validation
    # -----------------------------------------------------------------------

    @staticmethod
    def _validate_cloth_type(
        cloth_type: str,
    ) -> str:

        normalized = str(
            cloth_type
        ).lower()

        if normalized not in SUPPORTED_CLOTH_TYPES:

            raise UnsupportedClothTypeError(
                "Unsupported cloth type '"
                f"{cloth_type}'. "
                "Supported values: "
                f"{', '.join(SUPPORTED_CLOTH_TYPES)}"
            )

        return normalized

    # -----------------------------------------------------------------------
    # Save result
    # -----------------------------------------------------------------------

    def save_result(
        self,
        result: Image.Image,
        output_path: Union[str, Path],
    ) -> Path:

        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.save(output)

        logger.info(
            "Saved CatVTON result to %s",
            output,
        )

        return output

    # -----------------------------------------------------------------------
    # Try-on
    # -----------------------------------------------------------------------

    def try_on(
        self,
        person_image: Union[str, Path, Image.Image],
        cloth_image: Union[str, Path, Image.Image],
        lower_cloth_image: Union[str, Path, Image.Image] | None = None,
        cloth_type: str = DEFAULT_CLOTH_TYPE,
        num_inference_steps: int = 50,
        guidance_scale: float = 2.5,
        seed: int = 42,
        garment_name: str | None = None,
        garment_category: str | None = None,
        mask_dilate: int | None = None,
        mask_extend_down: int | None = None,
    ) -> dict[str, Any]:

        # ---------------------------------------------------------------
        # Validate configuration
        # ---------------------------------------------------------------

        if num_inference_steps <= 0:

            raise InvalidConfigurationError(
                "num_inference_steps must be greater than zero."
            )

        if guidance_scale <= 0:

            raise InvalidConfigurationError(
                "guidance_scale must be greater than zero."
            )

        # ---------------------------------------------------------------
        # Validate cloth type
        # ---------------------------------------------------------------

        normalized_cloth_type = (
            self._validate_cloth_type(
                cloth_type
            )
        )

        # ---------------------------------------------------------------
        # Load input images
        # ---------------------------------------------------------------

        person = self._coerce_image(
            person_image,
            "person",
        )

        garment = self._coerce_image(
            cloth_image,
            "garment",
        )

        lower_garment = (
            self._coerce_image(lower_cloth_image, "lower garment")
            if lower_cloth_image is not None
            else None
        )

        # ---------------------------------------------------------------
        # Resize images
        # ---------------------------------------------------------------

        person_resized = resize_and_crop(
            person,
            (
                self.width,
                self.height,
            ),
        )

        cloth_resized = resize_and_padding(
            garment,
            (
                self.width,
                self.height,
            ),
        )

        if lower_garment is not None:
            cloth_resized = self._compose_garments(
                garment,
                lower_garment,
                (self.width, self.height),
            )

        # ---------------------------------------------------------------
        # Ensure models are loaded
        # ---------------------------------------------------------------

        if (
            self.automasker is None
            or self.pipeline is None
            or self.mask_processor is None
        ):
            self._load_model()

        # ---------------------------------------------------------------
        # Start processing
        # ---------------------------------------------------------------

        start = time.perf_counter()

        # ---------------------------------------------------------------
        # Generate clothing mask
        # ---------------------------------------------------------------

        if lower_garment is None:
            mask = self.automasker(
                person_resized,
                normalized_cloth_type,
            )["mask"]
        else:
            upper_mask = self.automasker(person_resized, "upper")["mask"]
            lower_mask = self.automasker(person_resized, "lower")["mask"]
            upper_mask = upper_mask.convert("L")
            lower_mask = lower_mask.convert("L")
            mask = Image.fromarray(
                np.maximum(
                    np.array(upper_mask),
                    np.array(lower_mask),
                ).astype(np.uint8)
            )
            normalized_cloth_type = "overall"

        dilate_px = (
            _env_int("TRYON_MASK_DILATE", 20)
            if mask_dilate is None
            else int(mask_dilate)
        )
        extend_down_px = (
            _env_int("TRYON_MASK_EXTEND_DOWN", 40)
            if mask_extend_down is None
            else int(mask_extend_down)
        )

        mask = _postprocess_mask(
            mask=mask,
            cloth_type=normalized_cloth_type,
            width=self.width,
            height=self.height,
            dilate_px=dilate_px,
            extend_down_px=extend_down_px,
        )

        mask = self.mask_processor.blur(
            mask,
            blur_factor=9,
        )

        logger.info(
            "Mask ready: cloth_type=%s, garment_name=%r, garment_category=%r, "
            "dilate=%d, extend_down=%d, size=%dx%d",
            normalized_cloth_type,
            garment_name,
            garment_category,
            dilate_px,
            extend_down_px if normalized_cloth_type == "overall" else 0,
            self.width,
            self.height,
        )

        if _env_flag("TRYON_DEBUG", False):
            _save_debug_dump(
                person_resized=person_resized,
                mask=mask,
                cloth_resized=cloth_resized,
                cloth_type=normalized_cloth_type,
                garment_name=garment_name,
                garment_category=garment_category,
            )

        # ---------------------------------------------------------------
        # Random generator
        # ---------------------------------------------------------------

        generator = None

        if seed != -1:

            generator = (
                torch.Generator(
                    device=self.device
                ).manual_seed(seed)
            )

        # ---------------------------------------------------------------
        # Run CatVTON
        # ---------------------------------------------------------------

        result = self.pipeline(
            image=person_resized,
            condition_image=cloth_resized,
            mask=mask,
            num_inference_steps=num_inference_steps,
            guidance_scale=guidance_scale,
            generator=generator,
        )[0]

        # ---------------------------------------------------------------
        # Processing time
        # ---------------------------------------------------------------

        elapsed = (
            time.perf_counter()
            - start
        )

        # ---------------------------------------------------------------
        # Return result
        # ---------------------------------------------------------------

        return {
            "result": result,

            # Retained in-memory by the API only.  It lets the evaluation
            # layer score preservation outside the region CatVTON edited.
            "garment_mask": mask,
            "person_image": person_resized,

            "processing_time_seconds": round(
                elapsed,
                3,
            ),

            "image_info": {
                "width": self.width,
                "height": self.height,

                "person_size": person_resized.size,

                "garment_size": cloth_resized.size,
                "lower_garment_size": lower_garment.size if lower_garment else None,
            },

            "cloth_type": normalized_cloth_type,

            "num_inference_steps": (
                num_inference_steps
            ),

            "guidance_scale": guidance_scale,

            "seed": seed,
        }

    @staticmethod
    def _compose_garments(
        upper: Image.Image,
        lower: Image.Image,
        size: tuple[int, int],
    ) -> Image.Image:
        """Arrange two garment references vertically on a clean white canvas."""
        width, height = size
        canvas = Image.new("RGB", size, "white")
        padding = max(8, round(width * 0.04))
        half_height = height // 2
        upper.thumbnail((width - 2 * padding, half_height - 2 * padding), Image.Resampling.LANCZOS)
        lower.thumbnail((width - 2 * padding, half_height - 2 * padding), Image.Resampling.LANCZOS)
        canvas.paste(upper, ((width - upper.width) // 2, (half_height - upper.height) // 2))
        canvas.paste(
            lower,
            ((width - lower.width) // 2, half_height + (half_height - lower.height) // 2),
        )
        return canvas
