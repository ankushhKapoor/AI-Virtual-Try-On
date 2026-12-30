"""Estimate body measurements from one photo with Multi-HMR 2 and Anny (NAVER).

Licence of the Multi-HMR 2 code and weights: NON-COMMERCIAL use only.
Heavy imports happen on first use, so the backend starts quickly.
"""
import argparse
import io
import math
import os
import threading
from pathlib import Path

CHECKPOINT = Path(os.getenv(
    "SIZE_MODEL_PATH",
    Path(__file__).resolve().parents[2] / "models" / "size" / "multihmr2.pt"))

# Joints that must be inside the picture, so that the whole body was seen
_REQUIRED = {
    "head": ["head"],
    "arms": ["upperarm01.L", "upperarm01.R", "wrist.L", "wrist.R"],
    "legs": ["lowerleg01.L", "lowerleg01.R"],
    "feet": ["foot.L", "foot.R"],
}
_MARGIN = 0.02


class PhotoError(ValueError):
    """The photo cannot be used to estimate a size."""


class ModelUnavailable(RuntimeError):
    """The size model is not installed."""


class SizeEngine:
    def __init__(self):
        self._lock = threading.Lock()
        self._model = None
        self._measure = None
        self._preprocess = None

    def _load(self):
        if self._model is not None:
            return
        if not CHECKPOINT.is_file():
            raise ModelUnavailable(
                "Size model not installed. Run: python scripts/download_size_model.py")
        import torch
        from multihmr2.datasets.itw_image import ImagePreproc
        from multihmr2.models.detr_root_relative.multi_hmr import DETR_Root_Relative, DETRConfig
        from .measure import MeshMeasurer

        # weights_only=True: the file cannot run code while loading.
        # argparse.Namespace only holds the training settings stored in it.
        with torch.serialization.safe_globals([argparse.Namespace]):
            state = torch.load(CHECKPOINT, map_location="cpu", weights_only=True,
                               mmap=True)["model_state_dict"]
        model = DETR_Root_Relative(DETRConfig())
        wanted = model.state_dict()
        result = model.load_state_dict(
            {k: v for k, v in state.items() if k in wanted}, strict=False)
        if any(k in result.missing_keys for k, _ in model.named_parameters()):
            raise ModelUnavailable("The size model file is incomplete. Download it again.")
        model.eval()

        # CPU on purpose: leaves the GPU memory to the try-on model
        self._measure = MeshMeasurer(model.full_body_decoder.body_model)
        self._preprocess = ImagePreproc(model.img_size, model.patch_size)
        self._model = model

    @staticmethod
    def _open(data: bytes):
        from PIL import Image, ImageOps
        try:
            image = Image.open(io.BytesIO(data))
            return ImageOps.exif_transpose(image).convert("RGB")
        except Exception as error:
            raise PhotoError("The file is not a readable image.") from error

    def _check_full_body(self, joints, image):
        """Reject the photo if the model places body parts outside the picture."""
        scale = self._model.img_size / max(image.size)
        width, height = (round(side * scale) for side in image.size)
        patch = self._model.patch_size
        left = (math.ceil(width / patch) * patch - width) // 2
        top = (math.ceil(height / patch) * patch - height) // 2
        labels = self._model.full_body_decoder.body_model.bone_labels

        def inside(name):
            x, y = joints[labels.index(name)].tolist()
            return (-_MARGIN <= (x - left) / width <= 1 + _MARGIN
                    and -_MARGIN <= (y - top) / height <= 1 + _MARGIN)

        missing = [part for part, names in _REQUIRED.items()
                   if not all(inside(n) for n in names)]
        if missing:
            raise PhotoError(
                f"Not fully visible: {', '.join(missing)}. A size needs a photo "
                "of your whole body, from head to feet.")

    def measure(self, data: bytes, height_cm: float | None = None,
                weight_kg: float | None = None):
        """Return the measurements and which size chart fits the body."""
        image = self._open(data)
        with self._lock:
            self._load()
            import numpy as np
            import torch

            with torch.inference_mode():
                people = self._model(self._preprocess(np.asarray(image)).unsqueeze(0))[0]
            if len(people) == 0:
                raise PhotoError("No person found in the photo.")

            boxes = people.persons.j2d
            main = int((boxes.amax(dim=1) - boxes.amin(dim=1)).prod(dim=-1).argmax())
            self._check_full_body(people.persons.j2d[main], image)

            shape = people.persons.shape[main].float()
            labels = self._model.full_body_decoder.body_model.phenotype_labels
            phenotypes = {k: shape[i:i + 1] for i, k in enumerate(labels)}
            # The body model's gender scale runs from 0 (male) to 1 (female).
            # It decides which size chart fits the body in the photo.
            chart = "women" if float(phenotypes["gender"]) >= 0.5 else "men"
            if height_cm and weight_kg:
                return self._measure.fit_weight(phenotypes, height_cm, weight_kg), chart
            return self._measure(phenotypes), chart


engine = SizeEngine()
