"""Tape-style measurements of an Anny body standing in its rest pose."""
import numpy as np
import torch
from anny.anthropometry import BASE_MESH_WAIST_VERTICES
from scipy.spatial import ConvexHull

# Body parts a torso tape would not go around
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
        self.torso_faces = faces[keep[faces].all(axis=1)]

        base = body_model.base_mesh_vertex_indices.cpu().numpy().tolist()
        self.waist_ids = [base.index(i) for i in BASE_MESH_WAIST_VERTICES]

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

    def __call__(self, phenotypes: dict) -> dict:
        identity = torch.eye(4)[None, None].repeat(1, self.body.bone_count, 1, 1)
        with torch.no_grad():
            out = self.body(pose_parameters=identity, phenotype_kwargs=phenotypes)
        vertices = out["rest_vertices"][0].cpu().numpy().astype(np.float64)
        joints = out["rest_bone_poses"][0][:, :3, 3].cpu().numpy().astype(np.float64)

        def joint(name):
            return joints[self.labels.index(name)]

        hip_z = (joint("upperleg01.L")[2] + joint("upperleg01.R")[2]) / 2
        shoulder_z = (joint("upperarm01.L")[2] + joint("upperarm01.R")[2]) / 2
        span = shoulder_z - hip_z

        def widest(low, high):
            levels = np.linspace(hip_z + low * span, hip_z + high * span, 25)
            return max(self._girth(vertices, z) for z in levels)

        waist = vertices[self.waist_ids]
        metres = {
            "shoulder_cm": np.linalg.norm(joint("upperarm01.L") - joint("upperarm01.R")),
            "chest_cm": widest(0.55, 0.80),
            "waist_cm": np.linalg.norm(waist - np.roll(waist, 1, axis=0), axis=1).sum(),
            "hip_cm": widest(-0.20, 0.20),
            "height_cm": vertices[:, 2].max() - vertices[:, 2].min(),
        }
        return {name: round(float(value) * 100, 1) for name, value in metres.items()}
