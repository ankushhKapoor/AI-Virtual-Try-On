from __future__ import annotations

from dataclasses import dataclass, field

SUPPORTED_CLOTH_TYPES = ("upper", "lower", "overall", "inner", "outer")
DEFAULT_CLOTH_TYPE = "upper"
SUPPORTED_MIXED_PRECISION = ("no", "fp16", "bf16")


@dataclass(slots=True)
class CatVTONSettings:
    """Runtime configuration for the FASHN VTON v1.5 service."""

    weights_dir: str = "~/.cache/huggingface/hub/fashn-vton-1.5"
    width: int = 576
    height: int = 864
    mixed_precision: str = "bf16"
    device: str = "cuda"
    num_inference_steps: int = 30
    guidance_scale: float = 1.5
    seed: int = 42
    supported_cloth_types: tuple[str, ...] = field(default_factory=lambda: SUPPORTED_CLOTH_TYPES)

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("FASHN VTON width and height must be positive integers.")
        if self.mixed_precision not in SUPPORTED_MIXED_PRECISION:
            raise ValueError(
                f"Unsupported mixed_precision '{self.mixed_precision}'. "
                f"Expected one of: {', '.join(SUPPORTED_MIXED_PRECISION)}."
            )
        if not self.device:
            raise ValueError("FASHN VTON device cannot be empty.")
        normalized = self.device.lower()
        if normalized.startswith("cuda") or normalized == "cpu":
            self.device = normalized
        else:
            self.device = "cpu"



DEFAULT_SETTINGS = CatVTONSettings()
