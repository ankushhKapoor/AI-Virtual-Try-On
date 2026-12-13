import logging
import os
import time
from pathlib import Path
from typing import Any, Union

import torch
from huggingface_hub import hf_hub_download
from PIL import Image, UnidentifiedImageError

from ai.config import (
    CatVTONSettings,
    DEFAULT_CLOTH_TYPE,
    DEFAULT_SETTINGS,
    SUPPORTED_CLOTH_TYPES,
)

logger = logging.getLogger(__name__)


class CatVTONServiceError(RuntimeError):
    """Base error for virtual try-on service failures."""


class InvalidImageError(CatVTONServiceError):
    """Raised when an input image is missing, unreadable, or invalid."""


class UnsupportedClothTypeError(CatVTONServiceError):
    """Raised when a cloth type is not supported."""


class InvalidConfigurationError(CatVTONServiceError):
    """Raised when service configuration is missing or invalid."""


class CatVTONService:
    """Compatibility service backed by FASHN VTON v1.5."""

    _instance: "CatVTONService | None" = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config: CatVTONSettings | None = None, **kwargs: Any):
        if getattr(self, "_initialized", False):
            return

        self.config = config or (CatVTONSettings(**kwargs) if kwargs else DEFAULT_SETTINGS)
        self.device = self._resolve_device(self.config.device)
        self.width = self.config.width
        self.height = self.config.height
        self.mixed_precision = self.config.mixed_precision
        self.pipeline = None
        self.mask_processor = None
        self.automasker = None
        self.repo_path = self._resolve_weights_dir()
        self._load_model()
        self._initialized = True

    @staticmethod
    def _resolve_device(device: str) -> str:
        if device.lower().startswith("cuda") and torch.cuda.is_available():
            return device.lower()
        if device.lower().startswith("cuda"):
            logger.warning("CUDA requested but unavailable; falling back to CPU.")
        return "cpu"

    def _load_model(self) -> None:
        if self.pipeline is not None:
            return

        try:
            from fashn_vton import TryOnPipeline
        except ImportError as exc:
            raise InvalidConfigurationError(
                "FASHN VTON v1.5 is not installed. Install the fashn-vton package "
                "and its model dependencies before starting inference."
            ) from exc

        self._ensure_weights()
        logger.info("Loading FASHN VTON v1.5 from %s on %s", self.repo_path, self.device)
        self.pipeline = TryOnPipeline(
            weights_dir=self.repo_path,
            device=self.device,
        )

    def _resolve_weights_dir(self) -> str:
        configured = Path(self.config.weights_dir).expanduser()
        if configured.is_absolute():
            return str(configured)
        return str(Path(__file__).resolve().parent.parent / configured)

    def _ensure_weights(self) -> None:
        weights_dir = Path(self.repo_path)
        required_files = (
            weights_dir / "model.safetensors",
            weights_dir / "dwpose" / "yolox_l.onnx",
            weights_dir / "dwpose" / "dw-ll_ucoco_384.onnx",
        )
        if all(path.is_file() for path in required_files):
            return

        weights_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Downloading missing FASHN VTON v1.5 weights into %s", weights_dir)
        try:
            hf_hub_download(
                repo_id="fashn-ai/fashn-vton-1.5",
                filename="model.safetensors",
                local_dir=str(weights_dir),
            )
            for filename in ("yolox_l.onnx", "dw-ll_ucoco_384.onnx"):
                hf_hub_download(
                    repo_id="fashn-ai/DWPose",
                    filename=filename,
                    local_dir=str(weights_dir / "dwpose"),
                )
        except Exception as exc:
            raise InvalidConfigurationError(
                f"Could not download FASHN VTON v1.5 weights into {weights_dir}. "
                "Check network access and Hugging Face availability."
            ) from exc

    @staticmethod
    def _coerce_image(image: Union[str, Path, Image.Image], label: str) -> Image.Image:
        if isinstance(image, Image.Image):
            return image.convert("RGB")
        if isinstance(image, (str, os.PathLike)):
            path = Path(image)
            if not path.exists():
                raise InvalidImageError(f"{label} image not found: {path}")
            try:
                with Image.open(path) as opened:
                    return opened.convert("RGB")
            except (FileNotFoundError, OSError, UnidentifiedImageError) as exc:
                raise InvalidImageError(f"{label} image could not be opened: {path}") from exc
        raise InvalidImageError(f"{label} image must be a PIL Image or a valid image path.")

    @staticmethod
    def _validate_cloth_type(cloth_type: str) -> str:
        normalized = str(cloth_type).lower()
        if normalized not in SUPPORTED_CLOTH_TYPES:
            raise UnsupportedClothTypeError(
                f"Unsupported cloth type '{cloth_type}'. Supported values: "
                f"{', '.join(SUPPORTED_CLOTH_TYPES)}"
            )
        return normalized

    @staticmethod
    def _map_category(cloth_type: str) -> str:
        if cloth_type in {"upper", "inner", "outer"}:
            return "tops"
        if cloth_type == "lower":
            return "bottoms"
        return "one-pieces"

    def save_result(self, result: Image.Image, output_path: Union[str, Path]) -> Path:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        result.save(output)
        logger.info("Saved FASHN VTON result to %s", output)
        return output

    def try_on(
        self,
        person_image: Union[str, Path, Image.Image],
        cloth_image: Union[str, Path, Image.Image],
        cloth_type: str = DEFAULT_CLOTH_TYPE,
        num_inference_steps: int = 30,
        guidance_scale: float = 1.5,
        seed: int = 42,
    ) -> dict[str, Any]:
        if num_inference_steps <= 0:
            raise InvalidConfigurationError("num_inference_steps must be greater than zero.")
        if guidance_scale <= 0:
            raise InvalidConfigurationError("guidance_scale must be greater than zero.")

        normalized_cloth_type = self._validate_cloth_type(cloth_type)
        person = self._coerce_image(person_image, "person")
        garment = self._coerce_image(cloth_image, "garment")
        if self.pipeline is None:
            self._load_model()

        start = time.perf_counter()
        output = self.pipeline(
            person_image=person,
            garment_image=garment,
            category=self._map_category(normalized_cloth_type),
            num_timesteps=num_inference_steps,
            guidance_scale=guidance_scale,
            seed=seed,
        )
        result = output.images[0]
        elapsed = time.perf_counter() - start
        preservation_mask = Image.new("L", result.size, 0)

        return {
            "result": result,
            "garment_mask": preservation_mask,
            "person_image": person.resize(result.size, Image.Resampling.BICUBIC),
            "processing_time_seconds": round(elapsed, 3),
            "image_info": {
                "width": result.width,
                "height": result.height,
                "person_size": person.size,
                "garment_size": garment.size,
            },
            "cloth_type": normalized_cloth_type,
            "num_inference_steps": num_inference_steps,
            "guidance_scale": guidance_scale,
            "seed": seed,
        }
