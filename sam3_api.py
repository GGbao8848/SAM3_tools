import json
import gc
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Iterable
import xml.etree.ElementTree as ET

import cv2
import numpy as np
from ultralytics import SAM
from ultralytics.models.sam import SAM3SemanticPredictor

try:
    import torch
except Exception:  # pragma: no cover
    torch = None  # type: ignore[assignment]


@dataclass
class SavedAnnotation:
    source_path: Path
    xml_path: Path
    json_path: Path
    num_instances: int


class SAM3SegmentationAPI:
    """Unified SAM3 API for prompt-based segmentation and annotation export."""
    _runtime_lock = Lock()
    _inference_lock = Lock()
    _shared_model: SAM | None = None
    _shared_model_path: Path | None = None
    _shared_semantic_predictor: SAM3SemanticPredictor | None = None
    _last_active_monotonic: float = 0.0
    _active_inference: int = 0
    _shared_model_loading: bool = False
    _last_load_error: str | None = None

    def __init__(
        self,
        model_path: str | Path,
        output_dir: str | Path,
        conf: float = 0.25,
        half: bool = True,
        save_visualization: bool = False,
        **predict_kwargs: Any,
    ) -> None:
        self.model_path = Path(model_path)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.__class__.preload_shared_model(self.model_path)
        self.model = self.__class__._shared_model
        self._semantic_predictor = None
        self.predict_defaults = {
            "conf": conf,
            "half": half,
            "save": save_visualization,
        }
        self.predict_defaults.update(predict_kwargs)

    @classmethod
    def _ensure_shared_model_loaded_locked(cls, model_path: Path) -> None:
        if cls._shared_model is not None and cls._shared_model_path == model_path:
            cls._touch_locked()
            return
        cls._release_shared_model_locked()
        cls._shared_model_loading = True
        cls._last_load_error = None
        try:
            cls._shared_model = SAM(str(model_path))
            cls._shared_model_path = model_path
            cls._touch_locked()
        except Exception as exc:
            cls._shared_model = None
            cls._shared_model_path = None
            cls._last_load_error = str(exc)
            raise
        finally:
            cls._shared_model_loading = False

    @classmethod
    def _release_shared_model_locked(cls) -> None:
        model = cls._shared_model
        predictor = cls._shared_semantic_predictor
        cls._shared_model = None
        cls._shared_model_path = None
        cls._shared_semantic_predictor = None
        cls._last_active_monotonic = 0.0
        cls._shared_model_loading = False
        del predictor
        del model
        gc.collect()
        if torch is not None and hasattr(torch, "cuda") and torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
                if hasattr(torch.cuda, "ipc_collect"):
                    torch.cuda.ipc_collect()
            except Exception:
                pass

    @classmethod
    def _touch_locked(cls) -> None:
        cls._last_active_monotonic = time.monotonic()

    @classmethod
    def preload_shared_model(cls, model_path: str | Path) -> None:
        model_path = Path(model_path)
        with cls._runtime_lock:
            cls._ensure_shared_model_loaded_locked(model_path)

    @classmethod
    def release_shared_model_if_idle(cls, idle_seconds: float = 600.0) -> bool:
        if idle_seconds <= 0:
            idle_seconds = 0.0
        with cls._runtime_lock:
            if cls._shared_model is None:
                return False
            if cls._active_inference > 0:
                return False
            idle_for = time.monotonic() - cls._last_active_monotonic
            if idle_for < idle_seconds:
                return False
            cls._release_shared_model_locked()
            return True

    @classmethod
    def force_release_shared_model(cls) -> None:
        with cls._runtime_lock:
            if cls._active_inference > 0:
                return
            cls._release_shared_model_locked()

    @classmethod
    def get_shared_model_status(cls, expected_model_path: str | Path | None = None) -> dict[str, Any]:
        expected_path = Path(expected_model_path) if expected_model_path is not None else None
        expected_exists = bool(expected_path.exists()) if expected_path is not None else False

        idle_seconds: float | None = None
        lock_acquired = cls._runtime_lock.acquire(blocking=False)
        if lock_acquired:
            try:
                loaded = cls._shared_model is not None
                loading = bool(cls._shared_model_loading)
                active_inference = int(cls._active_inference)
                loaded_path = str(cls._shared_model_path) if cls._shared_model_path is not None else None
                if loaded and cls._last_active_monotonic > 0.0:
                    idle_seconds = max(0.0, time.monotonic() - cls._last_active_monotonic)
                last_error = cls._last_load_error
            finally:
                cls._runtime_lock.release()
        else:
            loaded = cls._shared_model is not None
            loading = bool(cls._shared_model_loading)
            active_inference = int(cls._active_inference)
            loaded_path = str(cls._shared_model_path) if cls._shared_model_path is not None else None
            last_error = cls._last_load_error

        state = "loading" if loading else ("loaded" if loaded else "not_loaded")
        return {
            "state": state,
            "loaded": loaded,
            "loading": loading,
            "active_inference": active_inference,
            "model_path": loaded_path,
            "expected_model_path": str(expected_path) if expected_path is not None else "",
            "expected_model_exists": expected_exists,
            "idle_seconds": idle_seconds,
            "last_error": last_error,
        }

    @contextmanager
    def _inference_guard(self):
        cls = self.__class__
        with cls._inference_lock:
            with cls._runtime_lock:
                cls._ensure_shared_model_loaded_locked(self.model_path)
                cls._active_inference += 1
                cls._touch_locked()
                self.model = cls._shared_model
            try:
                yield
            finally:
                with cls._runtime_lock:
                    cls._active_inference = max(0, cls._active_inference - 1)
                    cls._touch_locked()

    def _get_semantic_predictor(self) -> SAM3SemanticPredictor:
        cls = self.__class__
        with cls._runtime_lock:
            if cls._shared_semantic_predictor is None:
                overrides = dict(
                    conf=self.predict_defaults.get("conf", 0.25),
                    task="segment",
                    mode="predict",
                    model=str(self.model_path),
                    half=self.predict_defaults.get("half", True),
                    save=self.predict_defaults.get("save", False),
                )
                cls._shared_semantic_predictor = SAM3SemanticPredictor(overrides=overrides)

            predictor = cls._shared_semantic_predictor
            # Keep predictor runtime args aligned with current request-level defaults.
            if hasattr(predictor, "args"):
                predictor.args.conf = self.predict_defaults.get("conf", 0.25)
                predictor.args.half = self.predict_defaults.get("half", True)
                predictor.args.save = self.predict_defaults.get("save", False)
            return predictor

    def predict(
        self,
        source: str | Path,
        points: Iterable[Iterable[float]] | Iterable[float] | None = None,
        labels: Iterable[int] | int | None = None,
        bboxes: Iterable[Iterable[float]] | Iterable[float] | None = None,
        **kwargs: Any,
    ) -> list[Any]:
        source = str(source)
        params = dict(self.predict_defaults)
        params.update(kwargs)

        if points is not None:
            points = self._normalize_points(points)
            labels = self._normalize_labels(labels, len(points))
            params["points"] = points
            params["labels"] = labels

        if bboxes is not None:
            params["bboxes"] = self._normalize_bboxes(bboxes)

        with self._inference_guard():
            results = self.model.predict(source=source, **params)
        return list(results) if isinstance(results, (list, tuple)) else [results]

    def predict_by_points(
        self,
        source: str | Path,
        points: Iterable[Iterable[float]] | Iterable[float],
        labels: Iterable[int] | int | None = None,
        **kwargs: Any,
    ) -> list[Any]:
        return self.predict(source=source, points=points, labels=labels, **kwargs)

    def predict_by_bboxes(
        self,
        source: str | Path,
        bboxes: Iterable[Iterable[float]] | Iterable[float],
        **kwargs: Any,
    ) -> list[Any]:
        return self.predict(source=source, bboxes=bboxes, **kwargs)

    def predict_by_text(
        self,
        source: str | Path,
        text: str | list[str],
    ) -> list[Any]:
        source = str(source)
        text_prompts = [text] if isinstance(text, str) else list(text)
        with self._inference_guard():
            predictor = self._get_semantic_predictor()
            predictor.set_image(source)
            results = predictor(text=text_prompts)
        return list(results) if isinstance(results, (list, tuple)) else [results]

    def predict_by_visual_example(
        self,
        source: str | Path | np.ndarray,
        bbox: Iterable[float] | Iterable[Iterable[float]],
        text: str | list[str] | None = None,
    ) -> list[Any]:
        """Use one visual example box to discover and segment same-type targets on the whole image."""
        bboxes = self._normalize_bboxes(bbox)
        text_prompts = None if text is None else ([text] if isinstance(text, str) else list(text))

        source_path: str | None = None
        with self._inference_guard():
            predictor = self._get_semantic_predictor()
            if isinstance(source, (str, Path)):
                source_path = str(source)
                image = cv2.imread(source_path)
                if image is None:
                    raise ValueError(f"Failed to read image: {source_path}")
                predictor.set_image(source_path)
            elif isinstance(source, np.ndarray):
                image = source
                predictor.set_image(image)
            else:
                raise TypeError(f"Unsupported source type for visual prompt: {type(source)}")

            src_shape = image.shape[:2]
            masks, boxes = predictor.inference_features(
                predictor.features,
                src_shape=src_shape,
                bboxes=bboxes,
                text=text_prompts,
            )

        if masks is None:
            return []

        names = predictor.model.names if getattr(predictor.model, "names", None) else {0: "object"}
        result = type("VisualPromptResult", (), {})()
        result.path = source_path
        result.orig_shape = src_shape
        result.names = names
        result.masks = type("MaskData", (), {"xy": []})()
        result.boxes = type(
            "BoxData",
            (),
            {
                "xyxy": boxes[:, :4],
                "conf": boxes[:, 4],
                "cls": boxes[:, 5],
            },
        )()

        contours: list[Any] = []
        masks_np = masks.detach().cpu().numpy()
        for mask in masks_np:
            mask_u8 = (mask.astype("uint8")) * 255
            found, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not found:
                contours.append([])
                continue
            largest = max(found, key=cv2.contourArea)
            contours.append(largest.reshape(-1, 2))
        result.masks.xy = contours
        return [result]

    def save_annotations(
        self,
        results: list[Any] | Any,
        source: str | Path | None = None,
        default_label: str = "object",
        force_default_label: bool = False,
        output_stem: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> list[SavedAnnotation]:
        if not isinstance(results, (list, tuple)):
            results = [results]

        source_path_fallback = Path(source) if source else None
        saved_items: list[SavedAnnotation] = []

        for idx, result in enumerate(results):
            result_path = Path(getattr(result, "path", "")) if getattr(result, "path", None) else None
            source_path = result_path or source_path_fallback or Path(f"result_{idx}.jpg")

            stem = output_stem if output_stem else source_path.stem
            if len(results) > 1:
                stem = f"{stem}_{idx}"

            height, width = self._extract_size(result)
            instances = self._build_instances(
                result,
                default_label=default_label,
                force_default_label=force_default_label,
            )

            xml_path = self.output_dir / f"{stem}.xml"
            json_path = self.output_dir / f"{stem}.json"

            self._write_bbox_xml(xml_path, source_path, width, height, instances)
            self._write_segmentation_json(json_path, source_path, width, height, instances, meta=meta)

            saved_items.append(
                SavedAnnotation(
                    source_path=source_path,
                    xml_path=xml_path,
                    json_path=json_path,
                    num_instances=len(instances),
                )
            )

        return saved_items

    @staticmethod
    def _tensor_like_to_list(data: Any) -> list[Any]:
        if data is None:
            return []
        if hasattr(data, "detach"):
            data = data.detach()
        if hasattr(data, "cpu"):
            data = data.cpu()
        if hasattr(data, "numpy"):
            data = data.numpy()
        if hasattr(data, "tolist"):
            return data.tolist()
        return list(data)

    @staticmethod
    def _polygon_bbox(polygon: list[list[float]]) -> list[float]:
        xs = [pt[0] for pt in polygon]
        ys = [pt[1] for pt in polygon]
        return [min(xs), min(ys), max(xs), max(ys)]

    @staticmethod
    def _resolve_label(names: Any, cls_id: int | None, default_label: str) -> str:
        if cls_id is None:
            return default_label
        resolved = None
        if isinstance(names, dict):
            resolved = names.get(cls_id, default_label)
        elif isinstance(names, (list, tuple)) and 0 <= cls_id < len(names):
            resolved = names[cls_id]

        if resolved is None:
            return default_label
        resolved = str(resolved)
        if resolved.strip().isdigit():
            return default_label
        return resolved

    def _extract_size(self, result: Any) -> tuple[int, int]:
        orig_shape = getattr(result, "orig_shape", None)
        if orig_shape and len(orig_shape) >= 2:
            return int(orig_shape[0]), int(orig_shape[1])
        return 0, 0

    def _build_instances(
        self,
        result: Any,
        default_label: str,
        force_default_label: bool = False,
    ) -> list[dict[str, Any]]:
        boxes = getattr(result, "boxes", None)
        masks = getattr(result, "masks", None)

        xyxy = self._tensor_like_to_list(getattr(boxes, "xyxy", None))
        cls_ids = [int(v) for v in self._tensor_like_to_list(getattr(boxes, "cls", None))]
        confs = [float(v) for v in self._tensor_like_to_list(getattr(boxes, "conf", None))]

        polygons: list[list[list[float]]] = []
        if masks is not None and getattr(masks, "xy", None) is not None:
            for contour in masks.xy:
                points = contour.tolist() if hasattr(contour, "tolist") else list(contour)
                polygons.append([[float(x), float(y)] for x, y in points])

        names = getattr(result, "names", {}) or {}
        num_instances = max(len(xyxy), len(polygons))
        instances: list[dict[str, Any]] = []

        for idx in range(num_instances):
            polygon = polygons[idx] if idx < len(polygons) else []

            if polygon:
                bbox = [float(v) for v in self._polygon_bbox(polygon)]
            elif idx < len(xyxy):
                bbox = [float(v) for v in xyxy[idx]]
            else:
                continue

            cls_id = cls_ids[idx] if idx < len(cls_ids) else None
            label = default_label if force_default_label else self._resolve_label(names, cls_id, default_label)
            score = confs[idx] if idx < len(confs) else None

            instances.append(
                {
                    "id": idx,
                    "label": label,
                    "score": score,
                    "bbox_xyxy": bbox,
                    "segmentation": polygon,
                }
            )

        return instances

    @staticmethod
    def _write_bbox_xml(
        xml_path: Path,
        image_path: Path,
        width: int,
        height: int,
        instances: list[dict[str, Any]],
    ) -> None:
        root = ET.Element("annotation")
        ET.SubElement(root, "filename").text = image_path.name
        ET.SubElement(root, "path").text = str(image_path)

        size = ET.SubElement(root, "size")
        ET.SubElement(size, "width").text = str(int(width))
        ET.SubElement(size, "height").text = str(int(height))
        ET.SubElement(size, "depth").text = "3"

        for inst in instances:
            xmin, ymin, xmax, ymax = inst["bbox_xyxy"]
            score = inst.get("score")
            obj = ET.SubElement(root, "object")
            ET.SubElement(obj, "name").text = inst["label"]
            ET.SubElement(obj, "pose").text = "Unspecified"
            ET.SubElement(obj, "truncated").text = "0"
            ET.SubElement(obj, "difficult").text = "0"
            ET.SubElement(obj, "confidence").text = f"{float(score):.6f}" if score is not None else "-1"
            bnd = ET.SubElement(obj, "bndbox")
            ET.SubElement(bnd, "xmin").text = str(int(round(xmin)))
            ET.SubElement(bnd, "ymin").text = str(int(round(ymin)))
            ET.SubElement(bnd, "xmax").text = str(int(round(xmax)))
            ET.SubElement(bnd, "ymax").text = str(int(round(ymax)))

        tree = ET.ElementTree(root)
        try:
            ET.indent(tree, space="  ")
        except AttributeError:
            pass
        tree.write(xml_path, encoding="utf-8", xml_declaration=True)

    @staticmethod
    def _write_segmentation_json(
        json_path: Path,
        image_path: Path,
        width: int,
        height: int,
        instances: list[dict[str, Any]],
        meta: dict[str, Any] | None = None,
    ) -> None:
        labelme_shapes: list[dict[str, Any]] = []
        for inst in instances:
            label = str(inst.get("label") or "object")
            score = inst.get("score")
            description = f"score={float(score):.6f}" if isinstance(score, (int, float)) else ""

            seg = inst.get("segmentation")
            points: list[list[float]] = []
            shape_type = "polygon"
            if isinstance(seg, list):
                points = [
                    [float(pt[0]), float(pt[1])]
                    for pt in seg
                    if isinstance(pt, (list, tuple)) and len(pt) >= 2
                ]

            if len(points) < 3:
                bbox = inst.get("bbox_xyxy")
                if isinstance(bbox, (list, tuple)) and len(bbox) >= 4:
                    x1, y1, x2, y2 = [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])]
                    points = [[x1, y1], [x2, y2]]
                    shape_type = "rectangle"
                else:
                    continue

            labelme_shapes.append(
                {
                    "label": label,
                    "points": points,
                    "group_id": None,
                    "description": description,
                    "shape_type": shape_type,
                    "flags": {},
                }
            )

        payload: dict[str, Any] = {
            # Labelme-compatible fields (retained alongside custom fields for backward compatibility).
            "version": "5.0.1",
            "flags": {},
            "shapes": labelme_shapes,
            "imagePath": image_path.name,
            "imageData": None,
            "imageHeight": int(height),
            "imageWidth": int(width),
            # Existing custom fields consumed by this project.
            "image": {
                "file_name": image_path.name,
                "path": str(image_path),
                "width": int(width),
                "height": int(height),
            },
            "annotations": instances,
        }
        if meta:
            payload["meta"] = meta
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _normalize_points(points: Iterable[Iterable[float]] | Iterable[float]) -> list[list[float]]:
        points = list(points)
        if len(points) == 2 and all(isinstance(v, (int, float)) for v in points):
            return [[float(points[0]), float(points[1])]]
        return [[float(p[0]), float(p[1])] for p in points]

    @staticmethod
    def _normalize_bboxes(bboxes: Iterable[Iterable[float]] | Iterable[float]) -> list[list[float]]:
        bboxes = list(bboxes)
        if len(bboxes) == 4 and all(isinstance(v, (int, float)) for v in bboxes):
            return [[float(bboxes[0]), float(bboxes[1]), float(bboxes[2]), float(bboxes[3])]]
        return [[float(b[0]), float(b[1]), float(b[2]), float(b[3])] for b in bboxes]

    @staticmethod
    def _normalize_labels(labels: Iterable[int] | int | None, num_points: int) -> list[int]:
        if labels is None:
            return [1] * num_points
        if isinstance(labels, int):
            labels = [labels]
        labels = [int(v) for v in labels]
        if len(labels) != num_points:
            raise ValueError(f"labels length ({len(labels)}) must match points length ({num_points}).")
        return labels
