"""Tape-style measurements of an Anny body standing in its rest pose."""
import numpy as np
import torch
from scipy.spatial import ConvexHull

# Body parts a torso tape would not go around
_DENSITY = 980  # kg per cubic metre, as used by Anny
_ADULT_AGE = 0.67  # "young adult" on the body model's age scale
_EXCLUDED = ("upperarm", "lowerarm", "wrist", "finger", "metacarpal", "neck", "head")


class MeshMeasurer:
    def __init__(self, body_model):
        self.body = body_model
        self.labels = body_model.bone_labels

        faces = body_model.faces.cpu().numpy()
        if faces.shape[1] == 4:
            faces = np.concatenate([faces[:, [0, 1, 2]], faces[:, [0, 2, 3]]])

        weights = body_model.vertex_bone_weights.cpu().numpy()
        indices = body_model.vertex_bone_indices.cpu().numpy()
        main_bone = indices[np.arange(len(indices)), weights.argmax(axis=1)]
        keep = ~np.array([n.startswith(_EXCLUDED) for n in self.labels])[main_bone]
        self.faces = faces
        self.torso_faces = faces[keep[faces].all(axis=1)]

    def _girth(self, vertices, z):
        """Length of a tape pulled round the horizontal slice at height z."""
        a = vertices[self.torso_faces]
        b = np.roll(a, -1, axis=1)
        crossing = (a[..., 2] - z) * (b[..., 2] - z) < 0
        a, b = a[crossing], b[crossing]
        if len(a) < 3:
            return 0.0
        t = (z - a[:, 2]) / (b[:, 2] - a[:, 2])
        points = a[:, :2] + t[:, None] * (b[:, :2] - a[:, :2])
        return float(ConvexHull(points).area)  # in 2-D, "area" is the perimeter

    def _rest(self, phenotypes):
        identity = torch.eye(4)[None, None].repeat(1, self.body.bone_count, 1, 1)
        with torch.no_grad():
            return self.body(pose_parameters=identity, phenotype_kwargs=phenotypes)

    def _mass_at(self, phenotypes, height_m):
        """Weight in kg of this body, resized to the given height."""
        vertices = self._rest(phenotypes)["rest_vertices"][0].cpu().numpy().astype(np.float64)
        a, b, c = (vertices[self.faces[:, i]] for i in range(3))
        volume = abs(np.einsum("ij,ij->i", np.cross(a, b), c).sum()) / 6
        return volume * _DENSITY * (height_m / np.ptp(vertices[:, 2])) ** 3

    def fit_weight(self, phenotypes: dict, height_cm: float, weight_kg: float) -> dict:
        """Measure an adult body that has the shopper's real height and weight.

        A photo shows mass poorly, above all through loose clothes, so the
        model's build is replaced by the one that gives this weight. The rest
        of the shape still comes from the photo.
        """
        body = dict(phenotypes)
        body["age"] = body["age"].clamp(min=_ADULT_AGE)
        low, high = -0.7, 3.0  # beyond the model's usual 0 to 1, for all sizes
        extrapolate = self.body.extrapolate_phenotypes
        self.body.extrapolate_phenotypes = True
        try:
            for _ in range(14):
                middle = (low + high) / 2
                body["weight"] = torch.full_like(phenotypes["weight"], middle)
                if self._mass_at(body, height_cm / 100) < weight_kg:
                    low = middle
                else:
                    high = middle
            return self(body)
        finally:
            self.body.extrapolate_phenotypes = extrapolate

    def __call__(self, phenotypes: dict) -> dict:
        out = self._rest(phenotypes)
        vertices = out["rest_vertices"][0].cpu().numpy().astype(np.float64)
        joints = out["rest_bone_poses"][0][:, :3, 3].cpu().numpy().astype(np.float64)

        def joint(name):
            return joints[self.labels.index(name)]

        hip_z = (joint("upperleg01.L")[2] + joint("upperleg01.R")[2]) / 2
        shoulder_z = (joint("upperarm01.L")[2] + joint("upperarm01.R")[2]) / 2
        span = shoulder_z - hip_z

        def girths(low, high):
            levels = np.linspace(hip_z + low * span, hip_z + high * span, 25)
            return [self._girth(vertices, z) for z in levels]

        metres = {
            "shoulder_cm": np.linalg.norm(joint("upperarm01.L") - joint("upperarm01.R")),
            "chest_cm": max(girths(0.55, 0.80)),
            # Size charts mean the natural waist: the narrowest part of the torso
            "waist_cm": min(girths(0.25, 0.55)),
            "hip_cm": max(girths(-0.20, 0.20)),
            "height_cm": vertices[:, 2].max() - vertices[:, 2].min(),
        }
        return {name: round(float(value) * 100, 1) for name, value in metres.items()}
