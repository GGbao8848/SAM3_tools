from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np
from PIL import Image

from backend.schemas import PointPrompt, PointsBatchRequest, TemplateVisualBatchRequest, TextBatchRequest
from sam3_api import SAM3SegmentationAPI

DEFAULT_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


class JobCancelledError(RuntimeError):
    """Raised when a running batch job is cancelled by user request."""


def _raise_if_cancelled(should_stop: Callable[[], bool] | None) -> None:
    if should_stop is not None and should_stop():
        raise JobCancelledError("Job cancelled by user")


def collect_images(image_dir: str | Path, recursive: bool, image_extensions: list[str] | None = None) -> list[Path]:
    image_dir = Path(image_dir)
    if not image_dir.exists():
        raise FileNotFoundError(f"Image directory does not exist: {image_dir}")
    if not image_dir.is_dir():
        raise NotADirectoryError(f"Image directory is not a folder: {image_dir}")

    exts = _normalize_extensions(image_extensions)
    pattern = "**/*" if recursive else "*"

    images: list[Path] = []
    for path in image_dir.glob(pattern):
        if path.is_file() and path.suffix.lower() in exts:
            images.append(path)
    images.sort()
    return images


def process_text_batch(
    request: TextBatchRequest,
    images: list[Path],
    model_path: Path,
    on_progress: Callable[..., None],
    on_result: Callable[[dict[str, Any]], None],
    should_stop: Callable[[], bool] | None = None,
) -> None:
    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=request.output_dir,
        conf=request.conf,
        half=request.half,
        save_visualization=request.save_visualization,
    )
    prompts = [request.prompt] if isinstance(request.prompt, str) else list(request.prompt)
    if not prompts:
        raise ValueError("prompt must not be empty")
    prompt_label = (request.prompt_label or "").strip()
    default_label = prompt_label or (prompts[0] if len(prompts) == 1 else "object")
    prediction_preview_dir = Path(request.output_dir) / "_template_prediction_preview"

    total = len(images)
    processed = skipped = failed = 0
    for idx, image_path in enumerate(images, start=1):
        _raise_if_cancelled(should_stop)
        try:
            on_progress(
                current_image=image_path.name,
                processed_images=processed,
                skipped_images=skipped,
                failed_images=failed,
                progress=((idx - 1) / total) * 100.0 if total else 0.0,
                message=f"Running text prompt on {image_path.name}",
            )
            results = api.predict_by_text(source=image_path, text=prompts)
            saved_items = api.save_annotations(
                results=results,
                source=image_path,
                default_label=default_label,
                force_default_label=True,
                output_stem=image_path.stem,
                meta={"prompt_type": "text", "prompts": prompts},
            )
            image_bgr = cv2.imread(str(image_path)) if request.save_result_visualization else None
            for result_idx, item in enumerate(saved_items):
                payload = {
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "xml_path": str(item.xml_path),
                    "json_path": str(item.json_path),
                    "num_instances": item.num_instances,
                    "prompt_type": "text",
                }
                if image_bgr is not None and result_idx < len(results):
                    prediction_preview_dir.mkdir(parents=True, exist_ok=True)
                    pred_path = prediction_preview_dir / f"{item.json_path.stem}{image_path.suffix}"
                    pred_img = _render_prediction_preview(image_bgr.copy(), results[result_idx])
                    if cv2.imwrite(str(pred_path), pred_img):
                        payload["prediction_preview_path"] = str(pred_path)
                on_result(payload)
            processed += 1
        except JobCancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            failed += 1
            on_result(
                {
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "error": str(exc),
                    "prompt_type": "text",
                }
            )
        finally:
            on_progress(
                current_image=image_path.name,
                processed_images=processed,
                skipped_images=skipped,
                failed_images=failed,
                progress=(idx / total) * 100.0 if total else 0.0,
                message=f"Processed {idx}/{total} images",
            )


def process_points_batch(
    request: PointsBatchRequest,
    images: list[Path],
    model_path: Path,
    on_progress: Callable[..., None],
    on_result: Callable[[dict[str, Any]], None],
    should_stop: Callable[[], bool] | None = None,
) -> None:
    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=request.output_dir,
        conf=request.conf,
        half=request.half,
        save_visualization=request.save_visualization,
    )
    points_resolver = PointsResolver.from_request(request)
    prediction_preview_dir = Path(request.output_dir) / "_template_prediction_preview"

    total = len(images)
    processed = skipped = failed = 0
    for idx, image_path in enumerate(images, start=1):
        _raise_if_cancelled(should_stop)
        try:
            on_progress(
                current_image=image_path.name,
                processed_images=processed,
                skipped_images=skipped,
                failed_images=failed,
                progress=((idx - 1) / total) * 100.0 if total else 0.0,
                message=f"Running point prompt on {image_path.name}",
            )
            point_items = points_resolver.resolve(image_path)
            image_bgr = cv2.imread(str(image_path)) if request.save_result_visualization else None
            if not point_items:
                if request.allow_default_points:
                    skipped += 1
                    on_result(
                        {
                            "image_name": image_path.name,
                            "image_path": str(image_path),
                            "skipped": True,
                            "reason": "No point prompts found for this image",
                            "prompt_type": "points",
                        }
                    )
                    continue
                raise ValueError(f"No point prompts found for image: {image_path.name}")

            grouped = _group_points_by_target(point_items)
            for target_id, prompts in grouped.items():
                _raise_if_cancelled(should_stop)
                points = [[p["x"], p["y"]] for p in prompts]
                labels = [p["label"] for p in prompts]
                results = api.predict_by_points(source=image_path, points=points, labels=labels)
                output_stem = f"{image_path.stem}_target_{target_id}"
                prompt_label = (request.prompt_label or "").strip()
                default_label = prompt_label or f"target_{target_id}"
                saved_items = api.save_annotations(
                    results=results,
                    source=image_path,
                    default_label=default_label,
                    force_default_label=True,
                    output_stem=output_stem,
                    meta={
                        "prompt_type": "points",
                        "target_id": target_id,
                        "points": points,
                        "labels": labels,
                    },
                )
                for result_idx, item in enumerate(saved_items):
                    payload = {
                        "image_name": image_path.name,
                        "image_path": str(image_path),
                        "target_id": target_id,
                        "xml_path": str(item.xml_path),
                        "json_path": str(item.json_path),
                        "num_instances": item.num_instances,
                        "prompt_type": "points",
                    }
                    if image_bgr is not None and result_idx < len(results):
                        prediction_preview_dir.mkdir(parents=True, exist_ok=True)
                        pred_path = prediction_preview_dir / f"{item.json_path.stem}{image_path.suffix}"
                        pred_img = _render_prediction_preview(image_bgr.copy(), results[result_idx])
                        if cv2.imwrite(str(pred_path), pred_img):
                            payload["prediction_preview_path"] = str(pred_path)
                    on_result(payload)

            processed += 1
        except JobCancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            failed += 1
            on_result(
                {
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "error": str(exc),
                    "prompt_type": "points",
                }
            )
        finally:
            on_progress(
                current_image=image_path.name,
                processed_images=processed,
                skipped_images=skipped,
                failed_images=failed,
                progress=(idx / total) * 100.0 if total else 0.0,
                message=f"Processed {idx}/{total} images",
            )


def process_template_visual_batch(
    request: TemplateVisualBatchRequest,
    images: list[Path],
    model_path: Path,
    on_progress: Callable[..., None],
    on_result: Callable[[dict[str, Any]], None],
    should_stop: Callable[[], bool] | None = None,
) -> None:
    # Keep model-side save disabled in this mode; visualization outputs are controlled explicitly below.
    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=request.output_dir,
        conf=request.conf,
        half=request.half,
        save_visualization=False,
    )
    prompt_mode = str(request.template_prompt_mode or "stitch").strip().lower()
    if prompt_mode not in {"paste", "stitch"}:
        prompt_mode = "stitch"

    template_rgba_list: list[np.ndarray] = []
    stitch_reference_rgb: np.ndarray | None = None
    stitch_reference_bbox: list[int] | None = None
    stitch_ratio: float | None = None

    if prompt_mode == "stitch":
        reference_path = _resolve_reference_image(request.reference_image or "", request.image_dir)
        example_bbox = [float(v) for v in (request.example_bbox or [])]
        stitch_reference_rgb, stitch_reference_bbox = _load_stitch_reference(reference_path, example_bbox)
        rh, rw = stitch_reference_rgb.shape[:2]
        stitch_ratio = float(rw) / float(max(1, rh))
        template_meta = {
            "template_mode": "stitch_reference",
            "template_prompt_mode": "stitch",
            "reference_image": str(reference_path),
            "reference_example_bbox_xyxy": stitch_reference_bbox,
            "reference_image_size": [int(rw), int(rh)],
        }
    else:
        template_images = [str(v).strip() for v in (request.template_images or []) if str(v).strip()]
        has_template_image = bool((request.template_image or "").strip())
        if template_images:
            template_paths = [_resolve_template_image(v, request.image_dir) for v in template_images]
            loaded_templates = []
            for template_path in template_paths:
                rgba, bbox = _load_template_rgba(template_path)
                loaded_templates.append(
                    {
                        "path": str(template_path),
                        "rgba": rgba,
                        "bbox": bbox,
                    }
                )
            template_rgba_list = [item["rgba"] for item in loaded_templates]
            template_meta = {
                "template_mode": "template_images",
                "template_prompt_mode": "paste",
                "template_images": [item["path"] for item in loaded_templates],
                "template_bboxes_xyxy": [item["bbox"] for item in loaded_templates],
                "template_count": len(loaded_templates),
            }
        elif has_template_image:
            template_path = _resolve_template_image(request.template_image or "", request.image_dir)
            template_rgba, template_bbox = _load_template_rgba(template_path)
            template_rgba_list = [template_rgba]
            template_meta = {
                "template_mode": "template_image",
                "template_prompt_mode": "paste",
                "template_image": str(template_path),
                "template_images": [str(template_path)],
                "template_bbox_xyxy": template_bbox,
                "template_count": 1,
            }
        else:
            reference_path = _resolve_reference_image(request.reference_image or "", request.image_dir)
            example_bbox = [float(v) for v in (request.example_bbox or [])]
            template_rgba, template_bbox = _extract_template_rgba(api, reference_path, example_bbox)
            template_rgba_list = [template_rgba]
            template_meta = {
                "template_mode": "reference_bbox",
                "template_prompt_mode": "paste",
                "reference_image": str(reference_path),
                "reference_example_bbox_xyxy": example_bbox,
                "template_bbox_xyxy": template_bbox,
                "template_count": 1,
            }
    prompt_label = (request.prompt_label or "").strip()
    default_label = prompt_label or "object"
    prompt_type_tag = "template_visual_stitch" if prompt_mode == "stitch" else "template_visual_paste"

    pasted_preview_dir = Path(request.output_dir) / "_template_pasted_preview"
    if request.save_visualization:
        pasted_preview_dir.mkdir(parents=True, exist_ok=True)

    prediction_preview_dir = Path(request.output_dir) / "_template_prediction_preview"

    total = len(images)
    processed = skipped = failed = 0
    for idx, image_path in enumerate(images, start=1):
        _raise_if_cancelled(should_stop)
        try:
            on_progress(
                current_image=image_path.name,
                processed_images=processed,
                skipped_images=skipped,
                failed_images=failed,
                progress=((idx - 1) / total) * 100.0 if total else 0.0,
                message=f"Running template visual prompt on {image_path.name}",
            )
            image = _read_image_with_pillow(image_path) if prompt_mode == "stitch" else cv2.imread(str(image_path))
            if image is None:
                raise ValueError(f"Failed to read image: {image_path}")

            if prompt_mode == "stitch":
                result, pasted_preview_img, extra_meta = _predict_template_visual_stitch(
                    api=api,
                    image=image,
                    image_path=image_path,
                    request=request,
                    reference_rgb=stitch_reference_rgb,
                    reference_bbox=stitch_reference_bbox,
                    aspect_ratio=stitch_ratio,
                    should_stop=should_stop,
                )
            else:
                if request.sliding_window_enabled:
                    result, pasted_preview_img, extra_meta = _predict_template_visual_sliding(
                        api=api,
                        image=image,
                        image_path=image_path,
                        template_rgba_list=template_rgba_list,
                        request=request,
                        should_stop=should_stop,
                    )
                else:
                    result, pasted_preview_img, extra_meta = _predict_template_visual_single(
                        api=api,
                        image=image,
                        template_rgba_list=template_rgba_list,
                        request=request,
                    )

            num_instances = _result_instance_count(result) if result is not None else 0
            if num_instances <= 0:
                pasted_preview_path = None
                if request.save_visualization and pasted_preview_img is not None:
                    preview_path = pasted_preview_dir / f"{image_path.stem}_pasted{image_path.suffix}"
                    cv2.imwrite(str(preview_path), pasted_preview_img)
                    pasted_preview_path = str(preview_path)

                skipped += 1
                payload = {
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "skipped": True,
                    "reason": "No target predicted on this image",
                    "prompt_type": prompt_type_tag,
                }
                if pasted_preview_path is not None:
                    payload["pasted_preview_path"] = pasted_preview_path
                on_result(payload)
                continue

            output_stem = image_path.stem
            saved_items = api.save_annotations(
                results=[result],
                source=image_path,
                default_label=default_label,
                force_default_label=True,
                output_stem=output_stem,
                meta={
                    "prompt_type": prompt_type_tag,
                    **template_meta,
                    **extra_meta,
                },
            )
            pasted_preview_path = None
            if request.save_visualization and pasted_preview_img is not None:
                preview_path = pasted_preview_dir / f"{image_path.stem}_pasted{image_path.suffix}"
                cv2.imwrite(str(preview_path), pasted_preview_img)
                pasted_preview_path = str(preview_path)

            prediction_preview_path = None
            if request.save_result_visualization:
                prediction_preview_dir.mkdir(parents=True, exist_ok=True)
                pred_path = prediction_preview_dir / image_path.name
                pred_img = _render_prediction_preview(image.copy(), result)
                cv2.imwrite(str(pred_path), pred_img)
                prediction_preview_path = str(pred_path)

            for item in saved_items:
                payload = {
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "xml_path": str(item.xml_path),
                    "json_path": str(item.json_path),
                    "num_instances": item.num_instances,
                    "prompt_type": prompt_type_tag,
                }
                if pasted_preview_path is not None:
                    payload["pasted_preview_path"] = pasted_preview_path
                if prediction_preview_path is not None:
                    payload["prediction_preview_path"] = prediction_preview_path
                on_result(
                    payload
                )
            processed += 1
        except JobCancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            failed += 1
            on_result(
                {
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "error": str(exc),
                    "prompt_type": prompt_type_tag,
                }
            )
        finally:
            on_progress(
                current_image=image_path.name,
                processed_images=processed,
                skipped_images=skipped,
                failed_images=failed,
                progress=(idx / total) * 100.0 if total else 0.0,
                message=f"Processed {idx}/{total} images",
            )


def _predict_template_visual_single(
    api: SAM3SegmentationAPI,
    image: np.ndarray,
    template_rgba_list: list[np.ndarray],
    request: TemplateVisualBatchRequest,
) -> tuple[Any | None, np.ndarray, dict[str, Any]]:
    pasted_image, pasted_bboxes = _paste_rgba_sequence(image, template_rgba_list, request.paste_x, request.paste_y)
    prompt_bbox: list[int] | list[list[int]]
    if len(pasted_bboxes) == 1:
        prompt_bbox = pasted_bboxes[0]
    else:
        prompt_bbox = pasted_bboxes
    results = api.predict_by_visual_example(source=pasted_image, bbox=prompt_bbox)
    if not results:
        return None, pasted_image, {
            "sliding_window_enabled": False,
            "pasted_bboxes_xyxy": pasted_bboxes,
            "paste_xy": [int(request.paste_x), int(request.paste_y)],
            "template_count": len(pasted_bboxes),
            "exclude_paste_instance": bool(request.exclude_paste_instance),
            "paste_filter_iou": float(request.paste_filter_iou),
        }

    result = results[0]
    if request.exclude_paste_instance:
        result = _filter_pasted_instances_from_result(result, pasted_bboxes, request.paste_filter_iou)

    return result, pasted_image, {
        "sliding_window_enabled": False,
        "pasted_bboxes_xyxy": pasted_bboxes,
        "paste_xy": [int(request.paste_x), int(request.paste_y)],
        "template_count": len(pasted_bboxes),
        "exclude_paste_instance": bool(request.exclude_paste_instance),
        "paste_filter_iou": float(request.paste_filter_iou),
    }


def _read_image_with_pillow(image_path: Path) -> np.ndarray:
    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        rgb_np = np.asarray(rgb, dtype=np.uint8)
    return cv2.cvtColor(rgb_np, cv2.COLOR_RGB2BGR)


def _load_stitch_reference(reference_path: Path, example_bbox: list[float]) -> tuple[np.ndarray, list[int]]:
    with Image.open(reference_path) as img:
        rgb = img.convert("RGB")
        rgb_np = np.asarray(rgb, dtype=np.uint8)

    h, w = rgb_np.shape[:2]
    x1, y1, x2, y2 = [int(round(v)) for v in example_bbox]
    x1 = max(0, min(w - 1, x1))
    y1 = max(0, min(h - 1, y1))
    x2 = max(0, min(w - 1, x2))
    y2 = max(0, min(h - 1, y2))
    if x2 <= x1 or y2 <= y1:
        raise ValueError(f"Invalid example bbox for stitch mode: {example_bbox}")
    return rgb_np, [x1, y1, x2, y2]


def _build_stitch_canvas_with_pillow(reference_rgb: np.ndarray, crop_bgr: np.ndarray) -> tuple[np.ndarray, int]:
    ref_img = Image.fromarray(reference_rgb, mode="RGB")
    crop_rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    crop_img = Image.fromarray(crop_rgb, mode="RGB")

    width = max(ref_img.width, crop_img.width)
    height = ref_img.height + crop_img.height
    stitched = Image.new("RGB", (width, height), (0, 0, 0))
    stitched.paste(ref_img, (0, 0))
    stitched.paste(crop_img, (0, ref_img.height))

    stitched_rgb = np.asarray(stitched, dtype=np.uint8)
    stitched_bgr = cv2.cvtColor(stitched_rgb, cv2.COLOR_RGB2BGR)
    return stitched_bgr, ref_img.height


def _extract_instances_from_stitch_result(
    result: Any,
    target_offset_y: int,
    target_w: int,
    target_h: int,
) -> list[dict[str, Any]]:
    instances = _result_to_instances(result)
    if not instances:
        return []

    filtered: list[dict[str, Any]] = []
    for inst in instances:
        x1, y1, x2, y2 = [float(v) for v in inst["bbox_xyxy"]]
        if y2 <= float(target_offset_y):
            continue
        filtered.append(inst)

    return _shift_and_clip_instances(filtered, dx=0, dy=-int(target_offset_y), image_w=target_w, image_h=target_h)


def _predict_template_visual_stitch(
    api: SAM3SegmentationAPI,
    image: np.ndarray,
    image_path: Path,
    request: TemplateVisualBatchRequest,
    reference_rgb: np.ndarray,
    reference_bbox: list[int],
    aspect_ratio: float | None,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[Any | None, np.ndarray, dict[str, Any]]:
    ih, iw = image.shape[:2]
    if request.sliding_window_enabled:
        windows, window_meta = _build_sliding_windows(iw=iw, ih=ih, request=request, aspect_ratio=aspect_ratio)
    else:
        windows = [(0, 0, iw, ih)]
        window_meta = {
            "mode": "full",
            "window_width": int(iw),
            "window_height": int(ih),
            "step_x": int(iw),
            "step_y": int(ih),
            "aspect_ratio_locked": bool(aspect_ratio),
        }

    preview_img = image.copy()
    all_instances: list[dict[str, Any]] = []

    for x, y, w, h in windows:
        _raise_if_cancelled(should_stop)
        crop = image[y:y + h, x:x + w]
        if crop.size == 0:
            continue

        stitched_bgr, target_offset_y = _build_stitch_canvas_with_pillow(reference_rgb, crop)
        results = api.predict_by_visual_example(source=stitched_bgr, bbox=reference_bbox)
        if not results:
            continue

        local_instances = _extract_instances_from_stitch_result(
            result=results[0],
            target_offset_y=target_offset_y,
            target_w=w,
            target_h=h,
        )
        if not local_instances:
            continue
        global_instances = _shift_and_clip_instances(local_instances, dx=x, dy=y, image_w=iw, image_h=ih)
        all_instances.extend(global_instances)

    merged_instances = _dedupe_instances_by_iou(all_instances, request.merge_iou)
    merged_result = _instances_to_result(merged_instances, image_path=image_path, image_shape=(ih, iw))

    meta = {
        "sliding_window_enabled": bool(request.sliding_window_enabled),
        "merge_iou": float(request.merge_iou),
        "stitch": {
            "enabled": True,
            "reference_bbox_xyxy": [int(v) for v in reference_bbox],
            "reference_image_size": [int(reference_rgb.shape[1]), int(reference_rgb.shape[0])],
            "window_count": len(windows),
            "raw_instances": len(all_instances),
            "merged_instances": len(merged_instances),
            "aspect_ratio_locked": bool(aspect_ratio),
            **window_meta,
        },
    }
    if not merged_instances:
        return None, preview_img, meta
    return merged_result, preview_img, meta


def _predict_template_visual_sliding(
    api: SAM3SegmentationAPI,
    image: np.ndarray,
    image_path: Path,
    template_rgba_list: list[np.ndarray],
    request: TemplateVisualBatchRequest,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[Any | None, np.ndarray, dict[str, Any]]:
    ih, iw = image.shape[:2]
    windows, window_meta = _build_sliding_windows(iw=iw, ih=ih, request=request, aspect_ratio=None)

    pasted_canvas = image.copy()
    all_instances: list[dict[str, Any]] = []

    for x, y, w, h in windows:
        _raise_if_cancelled(should_stop)
        crop = image[y:y + h, x:x + w]
        if crop.size == 0:
            continue

        pasted_crop, pasted_bboxes_local = _paste_rgba_sequence(crop, template_rgba_list, request.paste_x, request.paste_y)
        pasted_canvas[y:y + h, x:x + w] = pasted_crop

        prompt_bbox: list[int] | list[list[int]]
        if len(pasted_bboxes_local) == 1:
            prompt_bbox = pasted_bboxes_local[0]
        else:
            prompt_bbox = pasted_bboxes_local
        results = api.predict_by_visual_example(source=pasted_crop, bbox=prompt_bbox)
        if not results:
            continue

        result = results[0]
        if request.exclude_paste_instance:
            result = _filter_pasted_instances_from_result(result, pasted_bboxes_local, request.paste_filter_iou)

        local_instances = _result_to_instances(result)
        if not local_instances:
            continue
        global_instances = _shift_and_clip_instances(local_instances, dx=x, dy=y, image_w=iw, image_h=ih)
        all_instances.extend(global_instances)

    merged_instances = _dedupe_instances_by_iou(all_instances, request.merge_iou)
    merged_result = _instances_to_result(merged_instances, image_path=image_path, image_shape=(ih, iw))

    meta = {
        "sliding_window_enabled": True,
        "paste_xy": [int(request.paste_x), int(request.paste_y)],
        "template_count": len(template_rgba_list),
        "exclude_paste_instance": bool(request.exclude_paste_instance),
        "paste_filter_iou": float(request.paste_filter_iou),
        "merge_iou": float(request.merge_iou),
        "sliding": {
            **window_meta,
            "window_count": len(windows),
            "raw_instances": len(all_instances),
            "merged_instances": len(merged_instances),
        },
    }
    if not merged_instances:
        return None, pasted_canvas, meta
    return merged_result, pasted_canvas, meta


def _build_sliding_windows(
    iw: int,
    ih: int,
    request: TemplateVisualBatchRequest,
    aspect_ratio: float | None = None,
) -> tuple[list[tuple[int, int, int, int]], dict[str, Any]]:
    mode = str(request.sliding_window_mode or "strip").strip().lower()
    if mode not in {"strip", "large"}:
        mode = "strip"

    windows: list[tuple[int, int, int, int]] = []
    if mode == "strip":
        win_h = max(1, ih)
        if aspect_ratio and aspect_ratio > 0:
            win_w = max(1, min(int(round(win_h * aspect_ratio)), iw))
        else:
            win_w = max(1, min(ih, iw))
        xs, step_x = _axis_starts(total=iw, win=win_w, overlap_ratio=request.strip_overlap_ratio)
        for x in xs:
            windows.append((x, 0, win_w, win_h))
        meta = {
            "mode": "strip",
            "window_width": int(win_w),
            "window_height": int(win_h),
            "overlap_x_ratio": float(request.strip_overlap_ratio),
            "step_x": int(step_x),
            "step_y": int(win_h),
            "aspect_ratio_locked": bool(aspect_ratio),
        }
        return windows, meta

    req_w = max(1, min(int(request.large_window_width), iw))
    req_h = max(1, min(int(request.large_window_height), ih))
    if aspect_ratio and aspect_ratio > 0:
        win_w = req_w
        win_h = int(round(win_w / aspect_ratio))
        if win_h > req_h:
            win_h = req_h
            win_w = int(round(win_h * aspect_ratio))
        win_w = max(1, min(win_w, iw))
        win_h = max(1, min(win_h, ih))
    else:
        win_w = req_w
        win_h = req_h

    xs, step_x = _axis_starts(total=iw, win=win_w, overlap_ratio=request.large_overlap_x_ratio)
    ys, step_y = _axis_starts(total=ih, win=win_h, overlap_ratio=request.large_overlap_y_ratio)
    for y in ys:
        for x in xs:
            windows.append((x, y, win_w, win_h))
    meta = {
        "mode": "large",
        "window_width": int(win_w),
        "window_height": int(win_h),
        "overlap_x_ratio": float(request.large_overlap_x_ratio),
        "overlap_y_ratio": float(request.large_overlap_y_ratio),
        "step_x": int(step_x),
        "step_y": int(step_y),
        "aspect_ratio_locked": bool(aspect_ratio),
    }
    return windows, meta


def _axis_starts(total: int, win: int, overlap_ratio: float) -> tuple[list[int], int]:
    total = max(1, int(total))
    win = max(1, min(int(win), total))
    overlap_ratio = float(np.clip(overlap_ratio, 0.0, 0.95))
    step = max(1, int(round(win * (1.0 - overlap_ratio))))

    starts = [0]
    max_start = total - win
    cur = 0
    while cur < max_start:
        nxt = cur + step
        if nxt > max_start:
            nxt = max_start
        if nxt == cur:
            break
        starts.append(int(nxt))
        cur = int(nxt)
    return starts, step


def _polygon_bbox(polygon: list[list[float]]) -> list[float]:
    xs = [pt[0] for pt in polygon]
    ys = [pt[1] for pt in polygon]
    return [min(xs), min(ys), max(xs), max(ys)]


def _result_to_instances(result: Any) -> list[dict[str, Any]]:
    boxes = getattr(result, "boxes", None)
    masks = getattr(result, "masks", None)
    xyxy = _to_numpy(getattr(boxes, "xyxy", None))
    conf = _to_numpy(getattr(boxes, "conf", None))
    masks_xy = getattr(masks, "xy", None) or []

    box_list: list[list[float]] = []
    if isinstance(xyxy, np.ndarray) and xyxy.ndim == 2:
        box_list = [[float(v) for v in row[:4]] for row in xyxy]

    score_list: list[float] = []
    if isinstance(conf, np.ndarray) and conf.ndim == 1:
        score_list = [float(v) for v in conf]

    polygons: list[list[list[float]]] = []
    for contour in masks_xy:
        pts = contour.tolist() if hasattr(contour, "tolist") else list(contour)
        polygons.append([[float(x), float(y)] for x, y in pts])

    num_instances = max(len(box_list), len(polygons))
    instances: list[dict[str, Any]] = []
    for i in range(num_instances):
        polygon = polygons[i] if i < len(polygons) else []
        if polygon:
            bbox = _polygon_bbox(polygon)
        elif i < len(box_list):
            bbox = box_list[i]
        else:
            continue
        score = score_list[i] if i < len(score_list) else 0.0
        instances.append(
            {
                "bbox_xyxy": bbox,
                "score": float(score),
                "segmentation": polygon,
            }
        )
    return instances


def _shift_and_clip_instances(
    instances: list[dict[str, Any]],
    dx: int,
    dy: int,
    image_w: int,
    image_h: int,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    max_x = float(max(0, image_w - 1))
    max_y = float(max(0, image_h - 1))
    for inst in instances:
        x1, y1, x2, y2 = [float(v) for v in inst["bbox_xyxy"]]
        gx1 = float(np.clip(x1 + dx, 0.0, max_x))
        gy1 = float(np.clip(y1 + dy, 0.0, max_y))
        gx2 = float(np.clip(x2 + dx, 0.0, float(image_w)))
        gy2 = float(np.clip(y2 + dy, 0.0, float(image_h)))
        if gx2 <= gx1 or gy2 <= gy1:
            continue

        seg = inst.get("segmentation") or []
        global_seg: list[list[float]] = []
        for pt in seg:
            px = float(np.clip(float(pt[0]) + dx, 0.0, max_x))
            py = float(np.clip(float(pt[1]) + dy, 0.0, max_y))
            global_seg.append([px, py])

        out.append(
            {
                "bbox_xyxy": [gx1, gy1, gx2, gy2],
                "score": float(inst.get("score") or 0.0),
                "segmentation": global_seg,
            }
        )
    return out


def _dedupe_instances_by_iou(instances: list[dict[str, Any]], iou_thres: float) -> list[dict[str, Any]]:
    if not instances:
        return []
    iou_thres = float(np.clip(iou_thres, 0.0, 1.0))
    sorted_items = sorted(instances, key=lambda it: float(it.get("score") or 0.0), reverse=True)
    kept: list[dict[str, Any]] = []
    for cand in sorted_items:
        overlapped = False
        for exist in kept:
            if _bbox_iou(cand["bbox_xyxy"], exist["bbox_xyxy"]) >= iou_thres:
                overlapped = True
                break
        if not overlapped:
            kept.append(cand)
    return kept


def _instances_to_result(
    instances: list[dict[str, Any]],
    image_path: Path,
    image_shape: tuple[int, int],
) -> Any:
    result = type("VisualPromptResult", (), {})()
    result.path = str(image_path)
    result.orig_shape = image_shape
    result.names = {0: "object"}
    result.boxes = type("BoxData", (), {})()
    result.masks = type("MaskData", (), {})()

    if not instances:
        result.boxes.xyxy = np.zeros((0, 4), dtype=np.float32)
        result.boxes.conf = np.zeros((0,), dtype=np.float32)
        result.boxes.cls = np.zeros((0,), dtype=np.float32)
        result.masks.xy = []
        return result

    result.boxes.xyxy = np.asarray([it["bbox_xyxy"] for it in instances], dtype=np.float32)
    result.boxes.conf = np.asarray([float(it.get("score") or 0.0) for it in instances], dtype=np.float32)
    result.boxes.cls = np.zeros((len(instances),), dtype=np.float32)
    result.masks.xy = [np.asarray(it.get("segmentation") or [], dtype=np.float32) for it in instances]
    return result


def _resolve_reference_image(reference_image: str | Path, image_dir: str | Path) -> Path:
    ref = Path(reference_image).expanduser()
    candidates = [ref]
    if not ref.is_absolute():
        candidates.append(Path(image_dir) / ref)
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(f"reference image not found: {reference_image}")


def _resolve_template_image(template_image: str | Path, image_dir: str | Path) -> Path:
    template = Path(template_image).expanduser()
    candidates = [template]
    if not template.is_absolute():
        candidates.append(Path(image_dir) / template)
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(f"template image not found: {template_image}")


def _load_template_rgba(template_path: Path) -> tuple[np.ndarray, list[int]]:
    patch = cv2.imread(str(template_path), cv2.IMREAD_UNCHANGED)
    if patch is None:
        raise ValueError(f"Failed to read template image: {template_path}")

    if patch.ndim == 2:
        rgb = cv2.cvtColor(patch, cv2.COLOR_GRAY2BGR)
        alpha = np.full((patch.shape[0], patch.shape[1], 1), 255, dtype=np.uint8)
        rgba = np.concatenate([rgb, alpha], axis=2)
    elif patch.ndim == 3 and patch.shape[2] == 4:
        rgba = patch
    elif patch.ndim == 3 and patch.shape[2] == 3:
        alpha = np.full((patch.shape[0], patch.shape[1], 1), 255, dtype=np.uint8)
        rgba = np.concatenate([patch, alpha], axis=2)
    elif patch.ndim == 3 and patch.shape[2] == 1:
        rgb = cv2.cvtColor(patch[:, :, 0], cv2.COLOR_GRAY2BGR)
        alpha = np.full((patch.shape[0], patch.shape[1], 1), 255, dtype=np.uint8)
        rgba = np.concatenate([rgb, alpha], axis=2)
    else:
        raise ValueError(f"Unsupported template image shape: {patch.shape}")

    if rgba.dtype != np.uint8:
        rgba = np.clip(rgba, 0, 255).astype(np.uint8)
    h, w = rgba.shape[:2]
    if h <= 0 or w <= 0:
        raise ValueError(f"Invalid template image size: {template_path}")
    return rgba, [0, 0, int(w), int(h)]


def _to_numpy(data: Any) -> np.ndarray:
    if data is None:
        return np.zeros((0,), dtype=np.float32)
    if hasattr(data, "detach"):
        data = data.detach()
    if hasattr(data, "cpu"):
        data = data.cpu()
    if hasattr(data, "numpy"):
        return data.numpy()
    return np.asarray(data)


def _bbox_iou(a: list[float] | np.ndarray, b: list[float] | np.ndarray) -> float:
    ax1, ay1, ax2, ay2 = [float(v) for v in a]
    bx1, by1, bx2, by2 = [float(v) for v in b]
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter = inter_w * inter_h
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return (inter / union) if union > 0 else 0.0


def _extract_template_rgba(
    api: SAM3SegmentationAPI,
    reference_path: Path,
    example_bbox: list[float],
) -> tuple[np.ndarray, list[int]]:
    ref_image = cv2.imread(str(reference_path))
    if ref_image is None:
        raise ValueError(f"Failed to read reference image: {reference_path}")
    h, w = ref_image.shape[:2]
    x1, y1, x2, y2 = [int(round(v)) for v in example_bbox]
    x1 = max(0, min(w - 1, x1))
    y1 = max(0, min(h - 1, y1))
    x2 = max(0, min(w - 1, x2))
    y2 = max(0, min(h - 1, y2))
    if x2 <= x1 or y2 <= y1:
        raise ValueError(f"Invalid example bbox: {example_bbox}")

    results = api.predict_by_bboxes(source=reference_path, bboxes=[x1, y1, x2, y2])
    if not results:
        raise ValueError("No result when extracting template with bbox prompt")
    result = results[0]

    boxes_xyxy = _to_numpy(getattr(getattr(result, "boxes", None), "xyxy", None))
    confs = _to_numpy(getattr(getattr(result, "boxes", None), "conf", None))
    masks_data = _to_numpy(getattr(getattr(result, "masks", None), "data", None))

    if masks_data.ndim == 2:
        masks_data = masks_data[None, ...]
    if masks_data.ndim != 3 or masks_data.shape[0] == 0:
        # Fallback: use rectangular template if mask is unavailable.
        crop = ref_image[y1:y2, x1:x2]
        alpha = np.ones((crop.shape[0], crop.shape[1]), dtype=np.uint8) * 255
        rgba = np.dstack([crop, alpha])
        return rgba, [x1, y1, x2, y2]

    select_idx = 0
    prompt_box = [x1, y1, x2, y2]
    if boxes_xyxy.ndim == 2 and boxes_xyxy.shape[0] == masks_data.shape[0]:
        ious = np.array([_bbox_iou(boxes_xyxy[i], prompt_box) for i in range(boxes_xyxy.shape[0])], dtype=np.float32)
        if confs.ndim == 1 and confs.shape[0] == boxes_xyxy.shape[0]:
            score = 0.85 * ious + 0.15 * confs.astype(np.float32)
        else:
            score = ious
        select_idx = int(np.argmax(score))

    mask = masks_data[select_idx] > 0.5
    ys, xs = np.where(mask)
    if ys.size == 0 or xs.size == 0:
        crop = ref_image[y1:y2, x1:x2]
        alpha = np.ones((crop.shape[0], crop.shape[1]), dtype=np.uint8) * 255
        rgba = np.dstack([crop, alpha])
        return rgba, [x1, y1, x2, y2]

    tx1, ty1 = int(xs.min()), int(ys.min())
    tx2, ty2 = int(xs.max()) + 1, int(ys.max()) + 1
    crop_rgb = ref_image[ty1:ty2, tx1:tx2]
    crop_mask = mask[ty1:ty2, tx1:tx2].astype(np.uint8) * 255
    rgba = np.dstack([crop_rgb, crop_mask])
    return rgba, [tx1, ty1, tx2, ty2]


def _paste_rgba(image: np.ndarray, patch_rgba: np.ndarray, paste_x: int, paste_y: int) -> tuple[np.ndarray, list[int]]:
    out = image.copy()
    ih, iw = out.shape[:2]
    ph, pw = patch_rgba.shape[:2]
    x = int(round(paste_x))
    y = int(round(paste_y))
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(iw, x + pw)
    y2 = min(ih, y + ph)
    if x2 <= x1 or y2 <= y1:
        raise ValueError("Paste position is outside image")

    px1 = x1 - x
    py1 = y1 - y
    px2 = px1 + (x2 - x1)
    py2 = py1 + (y2 - y1)

    patch = patch_rgba[py1:py2, px1:px2]
    alpha = (patch[..., 3:4].astype(np.float32) / 255.0).clip(0.0, 1.0)
    base_roi = out[y1:y2, x1:x2].astype(np.float32)
    patch_rgb = patch[..., :3].astype(np.float32)
    blended = patch_rgb * alpha + base_roi * (1.0 - alpha)
    out[y1:y2, x1:x2] = blended.astype(np.uint8)
    return out, [x1, y1, x2, y2]


def _boxes_overlap(a: list[int], b: list[int]) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return (ax1 < bx2) and (ax2 > bx1) and (ay1 < by2) and (ay2 > by1)


def _paste_rgba_sequence(
    image: np.ndarray,
    patches_rgba: list[np.ndarray],
    paste_x: int,
    paste_y: int,
    gap: int = 4,
) -> tuple[np.ndarray, list[list[int]]]:
    if not patches_rgba:
        raise ValueError("No template patches available for paste mode")

    out = image.copy()
    ih, iw = out.shape[:2]
    x0 = max(0, int(round(paste_x)))
    y0 = max(0, int(round(paste_y)))
    cur_x = x0
    cur_y = y0
    row_h = 0
    placed_bboxes: list[list[int]] = []

    for idx, patch in enumerate(patches_rgba):
        if patch is None or patch.ndim < 3 or patch.shape[2] < 4:
            raise ValueError(f"Invalid template patch at index {idx}")

        ph, pw = patch.shape[:2]
        if ph <= 0 or pw <= 0:
            raise ValueError(f"Invalid template size at index {idx}: {pw}x{ph}")
        if pw > iw or ph > ih:
            raise ValueError(f"Template patch is larger than target image at index {idx}: {pw}x{ph}")

        if cur_x + pw > iw:
            cur_x = x0 if (x0 + pw <= iw) else 0
            cur_y += row_h + max(0, int(gap))
            row_h = 0

        if cur_x + pw > iw:
            raise ValueError("Insufficient horizontal space to paste template patch")
        if cur_y + ph > ih:
            raise ValueError("Insufficient space to paste all template patches without overlap")

        out, bbox = _paste_rgba(out, patch, cur_x, cur_y)
        for prev in placed_bboxes:
            if _boxes_overlap(prev, bbox):
                raise ValueError("Template patch overlap detected during auto layout")
        placed_bboxes.append(bbox)

        cur_x = bbox[2] + max(0, int(gap))
        row_h = max(row_h, bbox[3] - bbox[1])

    return out, placed_bboxes


def _slice_like(data: Any, indices: list[int]) -> Any:
    if data is None:
        return None
    try:
        return data[indices]
    except Exception:  # noqa: BLE001
        arr = _to_numpy(data)
        return arr[indices]


def _empty_like(data: Any) -> Any:
    if data is None:
        return None
    try:
        return data[:0]
    except Exception:  # noqa: BLE001
        arr = _to_numpy(data)
        return arr[:0]


def _filter_pasted_instances_from_result(result: Any, pasted_bboxes: list[list[int]], iou_thres: float) -> Any:
    if not pasted_bboxes:
        return result
    boxes = getattr(result, "boxes", None)
    masks = getattr(result, "masks", None)
    xyxy = getattr(boxes, "xyxy", None)
    conf = getattr(boxes, "conf", None)
    cls = getattr(boxes, "cls", None)

    xyxy_np = _to_numpy(xyxy)
    if xyxy_np.ndim != 2 or xyxy_np.shape[0] == 0:
        return result

    keep_indices: list[int] = []
    for idx, box in enumerate(xyxy_np):
        cx = float(box[0] + box[2]) / 2.0
        cy = float(box[1] + box[3]) / 2.0
        should_drop = False
        for pasted_bbox in pasted_bboxes:
            center_inside = pasted_bbox[0] <= cx <= pasted_bbox[2] and pasted_bbox[1] <= cy <= pasted_bbox[3]
            overlaps_paste = _bbox_iou(box, pasted_bbox) >= float(iou_thres)
            if center_inside or overlaps_paste:
                should_drop = True
                break
        if should_drop:
            continue
        keep_indices.append(idx)

    if len(keep_indices) == xyxy_np.shape[0]:
        return result

    new_result = type("VisualPromptResult", (), {})()
    new_result.path = getattr(result, "path", None)
    new_result.orig_shape = getattr(result, "orig_shape", None)
    new_result.names = getattr(result, "names", {})
    new_result.boxes = type("BoxData", (), {})()
    new_result.masks = type("MaskData", (), {"xy": []})()

    if keep_indices:
        new_result.boxes.xyxy = _slice_like(xyxy, keep_indices)
        new_result.boxes.conf = _slice_like(conf, keep_indices)
        new_result.boxes.cls = _slice_like(cls, keep_indices)
        masks_xy = getattr(masks, "xy", None) if masks is not None else None
        if masks_xy is not None:
            new_result.masks.xy = [masks_xy[i] for i in keep_indices if i < len(masks_xy)]
    else:
        new_result.boxes.xyxy = _empty_like(xyxy)
        new_result.boxes.conf = _empty_like(conf)
        new_result.boxes.cls = _empty_like(cls)
        new_result.masks.xy = []
    return new_result


def _filter_pasted_instance_from_result(result: Any, pasted_bbox: list[int], iou_thres: float) -> Any:
    return _filter_pasted_instances_from_result(result, [pasted_bbox], iou_thres)


def _index_color(i: int) -> tuple[int, int, int]:
    palette = [
        (34, 139, 230),
        (46, 204, 113),
        (255, 191, 0),
        (231, 76, 60),
        (155, 89, 182),
        (26, 188, 156),
        (241, 196, 15),
        (52, 152, 219),
    ]
    return palette[i % len(palette)]


def _render_prediction_preview(image: np.ndarray, result: Any) -> np.ndarray:
    rendered = image.copy()
    overlay = image.copy()

    masks_xy = getattr(getattr(result, "masks", None), "xy", None) or []
    for idx, contour in enumerate(masks_xy):
        pts = np.asarray(contour, dtype=np.int32)
        if pts.ndim == 2 and pts.shape[0] >= 3:
            pts = pts.reshape(-1, 1, 2)
            color = _index_color(idx)
            cv2.fillPoly(overlay, [pts], color)
            cv2.polylines(rendered, [pts], True, color, 2, lineType=cv2.LINE_AA)

    rendered = cv2.addWeighted(overlay, 0.30, rendered, 0.70, 0)

    xyxy = _to_numpy(getattr(getattr(result, "boxes", None), "xyxy", None))
    conf = _to_numpy(getattr(getattr(result, "boxes", None), "conf", None))

    # Prefer mask-derived boxes so preview aligns with exported bbox annotations.
    box_source: list[list[float]] = []
    if masks_xy:
        for contour in masks_xy:
            pts = np.asarray(contour, dtype=np.float32)
            if pts.ndim == 2 and pts.shape[0] >= 1:
                box_source.append(_polygon_bbox([[float(p[0]), float(p[1])] for p in pts]))

    if not box_source and xyxy.ndim == 2:
        box_source = [[float(v) for v in box[:4]] for box in xyxy]

    if box_source:
        for idx, box in enumerate(box_source):
            x1, y1, x2, y2 = [int(round(v)) for v in box[:4]]
            color = _index_color(idx)
            cv2.rectangle(rendered, (x1, y1), (x2, y2), color, 2, lineType=cv2.LINE_AA)
            if conf.ndim == 1 and idx < conf.shape[0]:
                text = f"{float(conf[idx]):.3f}"
                cv2.putText(
                    rendered,
                    text,
                    (x1, max(14, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    color,
                    1,
                    lineType=cv2.LINE_AA,
                )
    return rendered


def _result_instance_count(result: Any) -> int:
    xyxy = _to_numpy(getattr(getattr(result, "boxes", None), "xyxy", None))
    if xyxy.ndim == 2:
        return int(xyxy.shape[0])

    masks_xy = getattr(getattr(result, "masks", None), "xy", None)
    if masks_xy is None:
        return 0
    try:
        return int(len(masks_xy))
    except TypeError:
        return 0


def _normalize_extensions(image_extensions: list[str] | None) -> set[str]:
    if not image_extensions:
        return DEFAULT_IMAGE_EXTENSIONS
    normalized = set()
    for ext in image_extensions:
        ext = ext.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = f".{ext}"
        normalized.add(ext)
    return normalized or DEFAULT_IMAGE_EXTENSIONS


def _group_points_by_target(point_items: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for item in point_items:
        target_id = int(item.get("target_id", 0))
        grouped[target_id].append(item)
    return grouped


def _normalize_point_item(raw: Any) -> dict[str, Any]:
    if isinstance(raw, PointPrompt):
        data = raw.model_dump() if hasattr(raw, "model_dump") else raw.dict()
    elif isinstance(raw, dict):
        if "x" in raw and "y" in raw:
            data = raw
        else:
            raise ValueError(f"Invalid point item: {raw}")
    elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
        data = {
            "x": raw[0],
            "y": raw[1],
            "label": raw[2] if len(raw) >= 3 else 1,
            "target_id": raw[3] if len(raw) >= 4 else 0,
        }
    else:
        raise ValueError(f"Invalid point item: {raw}")

    return {
        "x": float(data["x"]),
        "y": float(data["y"]),
        "label": int(data.get("label", 1)),
        "target_id": int(data.get("target_id", 0)),
    }


class PointsResolver:
    def __init__(
        self,
        *,
        global_points: list[dict[str, Any]] | None,
        points_map: dict[str, list[dict[str, Any]]] | None,
        default_points: list[dict[str, Any]] | None,
    ) -> None:
        self.global_points = global_points or []
        self.points_map = points_map or {}
        self.default_points = default_points or []

    @classmethod
    def from_request(cls, request: PointsBatchRequest) -> "PointsResolver":
        global_points = None
        if request.global_points:
            global_points = [_normalize_point_item(p) for p in request.global_points]

        points_map = {}
        default_points = []

        if request.points_file:
            file_map, file_default = _load_points_file(Path(request.points_file))
            points_map.update(file_map)
            default_points.extend(file_default)

        if request.points_dir:
            dir_map = _load_points_dir(Path(request.points_dir))
            points_map.update(dir_map)

        return cls(global_points=global_points, points_map=points_map, default_points=default_points)

    def resolve(self, image_path: Path) -> list[dict[str, Any]]:
        if self.global_points:
            return self.global_points

        keys = [image_path.name, image_path.stem]
        for key in keys:
            if key in self.points_map:
                return self.points_map[key]

        if self.default_points:
            return self.default_points
        return []


def _load_points_file(points_file: Path) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    if not points_file.exists():
        raise FileNotFoundError(f"points_file does not exist: {points_file}")
    with open(points_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    points_map: dict[str, list[dict[str, Any]]] = {}
    default_points: list[dict[str, Any]] = []

    if isinstance(data, list):
        default_points = [_normalize_point_item(item) for item in data]
        return points_map, default_points

    if not isinstance(data, dict):
        raise ValueError("points_file JSON must be a dict or list")

    images_section = data.get("images")
    if isinstance(images_section, dict):
        for key, value in images_section.items():
            points_map[str(key)] = [_normalize_point_item(item) for item in value]
    else:
        for key, value in data.items():
            if key == "default":
                continue
            if isinstance(value, list):
                points_map[str(key)] = [_normalize_point_item(item) for item in value]

    if "default" in data and isinstance(data["default"], list):
        default_points = [_normalize_point_item(item) for item in data["default"]]

    return points_map, default_points


def _load_points_dir(points_dir: Path) -> dict[str, list[dict[str, Any]]]:
    if not points_dir.exists():
        raise FileNotFoundError(f"points_dir does not exist: {points_dir}")
    if not points_dir.is_dir():
        raise NotADirectoryError(f"points_dir is not a folder: {points_dir}")

    mapping: dict[str, list[dict[str, Any]]] = {}
    for json_file in sorted(points_dir.glob("*.json")):
        with open(json_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError(f"Per-image point json must be list: {json_file}")
        normalized = [_normalize_point_item(item) for item in data]
        mapping[json_file.stem] = normalized
        mapping[json_file.name] = normalized
    return mapping
