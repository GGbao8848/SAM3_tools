from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

import cv2
import numpy as np
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from backend.batch_runner import (
    DEFAULT_IMAGE_EXTENSIONS,
    JobCancelledError,
    collect_images,
    process_points_batch,
    process_template_visual_batch,
    process_text_batch,
)
from backend.job_manager import JobManager
from backend.schemas import (
    AuthInfoResponse,
    DatasetUploadResponse,
    JobBatchDeleteRequest,
    JobBatchDeleteResponse,
    JobCreateResponse,
    JobRefreshCleanRequest,
    JobStateResponse,
    ManualAnnotationTaskCreateRequest,
    ManualAnnotationTaskCreateResponse,
    ManualAnnotationTaskProgressRequest,
    ManualAnnotationTaskStateResponse,
    ManualAnnotationSaveRequest,
    ManualAnnotationSaveResponse,
    ManualImageItem,
    ManualImageListResponse,
    ManualResultLoadRequest,
    ManualResultLoadResponse,
    ManualSegmentAllRequest,
    ManualVisualSegmentRequest,
    ManualVisualSegmentResponse,
    ModelStatusResponse,
    OneShotVisualResponse,
    PointsBatchRequest,
    ReferencePreviewRequest,
    ReferencePreviewResponse,
    StoredAssetResponse,
    StoredDatasetResponse,
    TemplateVisualBatchRequest,
    TextBatchRequest,
    UploadedImageResponse,
)
from sam3_api import SAM3SegmentationAPI

PROJECT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
MODEL_DIR = PROJECT_DIR / "models"
DEFAULT_MODEL_PATH = MODEL_DIR / "sam3.pt"
MODEL_IDLE_SECONDS = float(os.getenv("SAM3_MODEL_IDLE_SECONDS", "600"))
MODEL_IDLE_CHECK_SECONDS = float(os.getenv("SAM3_MODEL_IDLE_CHECK_SECONDS", "30"))
logger = logging.getLogger(__name__)


def _init_workspace_root() -> Path:
    raw = os.getenv("SAM3_WORK_ROOT", "workspaces").strip() or "workspaces"
    root = Path(raw).expanduser()
    if not root.is_absolute():
        root = (PROJECT_DIR / root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _init_auth_file() -> Path:
    raw = os.getenv("SAM3_AUTH_FILE", "config/auth_users.json").strip() or "config/auth_users.json"
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = (PROJECT_DIR / path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        default = {
            "users": [
                {"username": "sk", "token": "sk-token"},
                {"username": "lsl", "token": "lsl-token"},
            ]
        }
        path.write_text(json.dumps(default, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


class AuthRegistry:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = Lock()
        self._mtime_ns: int | None = None
        self._user_to_token: dict[str, str] = {}
        self._token_to_user: dict[str, str] = {}
        self.reload_if_needed(force=True)

    def _parse_users_payload(self, payload: Any) -> list[dict[str, str]]:
        if isinstance(payload, dict) and isinstance(payload.get("users"), list):
            users = payload.get("users") or []
            parsed: list[dict[str, str]] = []
            for item in users:
                if not isinstance(item, dict):
                    continue
                username = str(item.get("username") or "").strip()
                token = str(item.get("token") or "").strip()
                if username and token:
                    parsed.append({"username": username, "token": token})
            return parsed

        if isinstance(payload, dict):
            parsed = []
            for username, token in payload.items():
                u = str(username).strip()
                t = str(token).strip()
                if u and t:
                    parsed.append({"username": u, "token": t})
            return parsed

        return []

    def _load_locked(self) -> None:
        raw_text = self.path.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
        users = self._parse_users_payload(payload)
        if not users:
            raise ValueError(f"No valid users in auth file: {self.path}")

        user_to_token: dict[str, str] = {}
        token_to_user: dict[str, str] = {}
        for item in users:
            username = item["username"]
            token = item["token"]
            user_to_token[username] = token
            token_to_user[token] = username

        self._user_to_token = user_to_token
        self._token_to_user = token_to_user
        self._mtime_ns = self.path.stat().st_mtime_ns

    def reload_if_needed(self, force: bool = False) -> None:
        with self._lock:
            if not self.path.exists():
                raise RuntimeError(f"Auth file not found: {self.path}")
            current_mtime = self.path.stat().st_mtime_ns
            if not force and self._mtime_ns == current_mtime:
                return
            self._load_locked()

    def has_user(self, username: str) -> bool:
        self.reload_if_needed()
        return username in self._user_to_token

    def resolve_token(self, token: str) -> str | None:
        self.reload_if_needed()
        return self._token_to_user.get(token)

    def list_users(self) -> list[str]:
        self.reload_if_needed()
        return sorted(self._user_to_token.keys())


WORKSPACE_ROOT = _init_workspace_root()
AUTH_FILE_PATH = _init_auth_file()
AUTH_REGISTRY = AuthRegistry(AUTH_FILE_PATH)

app = FastAPI(title="SAM3 Batch Portal API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

job_manager = JobManager()
job_semaphore = asyncio.Semaphore(1)
job_queue: asyncio.Queue[tuple[str, str, Any]] = asyncio.Queue()
job_worker_task: asyncio.Task | None = None
model_idle_task: asyncio.Task | None = None
model_preload_task: asyncio.Task | None = None
job_history_lock = Lock()


async def _job_worker_loop() -> None:
    while True:
        job_id, job_type, request = await job_queue.get()
        try:
            job = job_manager.get_job(job_id)
            if job is None:
                continue
            if job.status == "cancelled":
                _persist_job_snapshot(job_id)
                continue
            if job_type == "text":
                await _run_text_job(job_id, request)
            elif job_type == "points":
                await _run_points_job(job_id, request)
            elif job_type == "template_visual":
                await _run_template_visual_job(job_id, request)
            elif job_type == "manual_segment_all":
                await _run_manual_segment_all_job(job_id, request)
            else:
                job_manager.mark_failed(job_id, f"Unknown job_type: {job_type}")
                _persist_job_snapshot(job_id)
        except JobCancelledError:
            job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            _persist_job_snapshot(job_id)
        except Exception as exc:  # noqa: BLE001
            job = job_manager.get_job(job_id)
            if job is not None and job.status == "cancelled":
                _persist_job_snapshot(job_id)
            else:
                job_manager.mark_failed(job_id, str(exc))
                _persist_job_snapshot(job_id)
        finally:
            job_queue.task_done()


async def _model_idle_reaper_loop() -> None:
    interval = max(5.0, MODEL_IDLE_CHECK_SECONDS)
    idle_limit = max(60.0, MODEL_IDLE_SECONDS)
    while True:
        await asyncio.sleep(interval)
        try:
            released = await asyncio.to_thread(SAM3SegmentationAPI.release_shared_model_if_idle, idle_limit)
            if released:
                logger.info("SAM3 model released after %.1f seconds idle", idle_limit)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("SAM3 idle reaper failed: %s", exc)


async def _model_preload_loop() -> None:
    try:
        await asyncio.to_thread(SAM3SegmentationAPI.preload_shared_model, DEFAULT_MODEL_PATH)
        logger.info("SAM3 model preloaded in background: %s", DEFAULT_MODEL_PATH)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("SAM3 model preload failed: %s", exc)


@app.on_event("startup")
async def _startup_job_worker() -> None:
    global job_worker_task, model_idle_task, model_preload_task
    if job_worker_task is None or job_worker_task.done():
        job_worker_task = asyncio.create_task(_job_worker_loop(), name="sam3-job-worker")
    if model_idle_task is None or model_idle_task.done():
        model_idle_task = asyncio.create_task(_model_idle_reaper_loop(), name="sam3-model-idle-reaper")

    if DEFAULT_MODEL_PATH.exists():
        if model_preload_task is None or model_preload_task.done():
            model_preload_task = asyncio.create_task(_model_preload_loop(), name="sam3-model-preload")
            logger.info("SAM3 model preload scheduled in background: %s", DEFAULT_MODEL_PATH)
    else:
        logger.warning("SAM3 model path does not exist at startup: %s", DEFAULT_MODEL_PATH)


@app.on_event("shutdown")
async def _shutdown_job_worker() -> None:
    global job_worker_task, model_idle_task, model_preload_task
    if model_preload_task is not None:
        model_preload_task.cancel()
        try:
            await model_preload_task
        except asyncio.CancelledError:
            pass
        model_preload_task = None

    if model_idle_task is not None:
        model_idle_task.cancel()
        try:
            await model_idle_task
        except asyncio.CancelledError:
            pass
        model_idle_task = None

    if job_worker_task is not None:
        job_worker_task.cancel()
        try:
            await job_worker_task
        except asyncio.CancelledError:
            pass
        job_worker_task = None

    await asyncio.to_thread(SAM3SegmentationAPI.force_release_shared_model)


def _parse_bearer_token(authorization: str | None, x_api_key: str | None = None) -> str | None:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if not authorization:
        return None
    auth = authorization.strip()
    if not auth:
        return None
    if " " not in auth:
        return auth
    scheme, token = auth.split(" ", 1)
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return None


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())
    slug = slug.strip("_")
    return slug[:48] if slug else "dataset"


def _user_root(username: str) -> Path:
    root = (WORKSPACE_ROOT / username).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for child in ("datasets", "outputs", "bundles", "tmp"):
        (root / child).mkdir(parents=True, exist_ok=True)
    return root


def _resolve_user_path(
    username: str,
    raw_path: str,
    *,
    base_dir: Path | None = None,
    must_exist: bool = False,
    expect_dir: bool | None = None,
    create_dir: bool = False,
) -> Path:
    text = str(raw_path or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Path must not be empty")

    user_root = _user_root(username)
    base = base_dir if base_dir is not None else user_root
    in_path = Path(text).expanduser()
    candidate = in_path if in_path.is_absolute() else (base / in_path)
    resolved = candidate.resolve(strict=False)

    if not _is_within(resolved, user_root):
        raise HTTPException(status_code=403, detail=f"Path is outside user workspace: {text}")

    if must_exist and not resolved.exists():
        raise HTTPException(status_code=404, detail=f"Path not found: {text}")

    if expect_dir is True and resolved.exists() and not resolved.is_dir():
        raise HTTPException(status_code=400, detail=f"Expected folder path: {text}")
    if expect_dir is False and resolved.exists() and not resolved.is_file():
        raise HTTPException(status_code=400, detail=f"Expected file path: {text}")

    if create_dir:
        resolved.mkdir(parents=True, exist_ok=True)

    return resolved


def _resolve_optional_existing_file(username: str, raw_path: str | None, *, primary_base: Path | None = None) -> str | None:
    text = str(raw_path or "").strip()
    if not text:
        return None

    user_root = _user_root(username)
    raw = Path(text).expanduser()
    if raw.is_absolute():
        resolved = raw.resolve(strict=False)
        if not _is_within(resolved, user_root):
            raise HTTPException(status_code=403, detail=f"Path is outside user workspace: {text}")
        if not resolved.exists() or not resolved.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {text}")
        return str(resolved)

    candidates: list[Path] = []
    if primary_base is not None:
        candidates.append((primary_base / raw).resolve(strict=False))
    candidates.append((user_root / raw).resolve(strict=False))

    for candidate in candidates:
        if not _is_within(candidate, user_root):
            continue
        if candidate.exists() and candidate.is_file():
            return str(candidate)

    raise HTTPException(status_code=404, detail=f"File not found: {text}")


def _resolve_optional_existing_dir(username: str, raw_path: str | None, *, primary_base: Path | None = None) -> str | None:
    text = str(raw_path or "").strip()
    if not text:
        return None

    user_root = _user_root(username)
    raw = Path(text).expanduser()
    if raw.is_absolute():
        resolved = raw.resolve(strict=False)
        if not _is_within(resolved, user_root):
            raise HTTPException(status_code=403, detail=f"Path is outside user workspace: {text}")
        if not resolved.exists() or not resolved.is_dir():
            raise HTTPException(status_code=404, detail=f"Folder not found: {text}")
        return str(resolved)

    candidates: list[Path] = []
    if primary_base is not None:
        candidates.append((primary_base / raw).resolve(strict=False))
    candidates.append((user_root / raw).resolve(strict=False))

    for candidate in candidates:
        if not _is_within(candidate, user_root):
            continue
        if candidate.exists() and candidate.is_dir():
            return str(candidate)

    raise HTTPException(status_code=404, detail=f"Folder not found: {text}")


def _resolve_input_image_dir(username: str, raw_path: str) -> Path:
    return _resolve_user_path(username, raw_path, must_exist=True, expect_dir=True)


def _resolve_output_dir(username: str, raw_path: str | None, fallback_name: str) -> Path:
    # Output directory is always system-managed to keep UX simple and consistent.
    return _resolve_user_path(username, f"outputs/{fallback_name}", expect_dir=True, create_dir=True)


def _reload_auth_or_raise() -> None:
    try:
        AUTH_REGISTRY.reload_if_needed()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to load auth config: {exc}") from exc


def get_current_user(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    x_auth_user: str | None = Header(default=None, alias="X-Auth-User"),
) -> str:
    _reload_auth_or_raise()

    username_hint = str(x_auth_user or "").strip()
    if username_hint:
        if AUTH_REGISTRY.has_user(username_hint):
            return username_hint
        raise HTTPException(status_code=401, detail=f"Unknown user: {username_hint}")

    token = _parse_bearer_token(authorization, x_api_key)
    if not token:
        raise HTTPException(status_code=401, detail="Missing auth user or API token")
    username = AUTH_REGISTRY.resolve_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid API token")
    return username


def _get_ws_user(websocket: WebSocket) -> str | None:
    try:
        AUTH_REGISTRY.reload_if_needed()
    except Exception:
        return None

    username_hint = str(websocket.query_params.get("user") or "").strip()
    if not username_hint:
        username_hint = str(websocket.headers.get("x-auth-user") or "").strip()
    if username_hint:
        if AUTH_REGISTRY.has_user(username_hint):
            return username_hint
        return None

    token = websocket.query_params.get("token")
    if not token:
        auth = websocket.headers.get("authorization")
        token = _parse_bearer_token(auth)
    if not token:
        return None
    return AUTH_REGISTRY.resolve_token(token)


def _job_response(job_id: str, username: str) -> JobStateResponse:
    _backfill_job_history_from_outputs(username)

    job = job_manager.get_job(job_id, owner=username)
    if job is not None:
        payload = job.to_dict()
        payload, previews_updated = _ensure_job_payload_result_previews(username, payload)
        if previews_updated:
            job.results = payload.get("results") if isinstance(payload.get("results"), list) else job.results
            _upsert_job_history_payload(username, payload)
        parsed = _job_payload_to_response(payload)
        if parsed is not None:
            return parsed

    history_payload = _get_job_history_payload(username, job_id)
    if history_payload is not None:
        payload, previews_updated = _ensure_job_payload_result_previews(username, history_payload)
        if previews_updated:
            _upsert_job_history_payload(username, payload)
        history_item = _job_payload_to_response(payload)
        if history_item is not None:
            return history_item

    raise HTTPException(status_code=404, detail=f"job not found: {job_id}")


def _parse_bool_form(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _normalize_text_request(username: str, request: TextBatchRequest) -> TextBatchRequest:
    image_dir = _resolve_input_image_dir(username, request.image_dir)
    output_dir = _resolve_output_dir(username, None, fallback_name=f"text_{uuid4().hex[:8]}")
    request.image_dir = str(image_dir)
    request.output_dir = str(output_dir)
    return request


def _normalize_points_request(username: str, request: PointsBatchRequest) -> PointsBatchRequest:
    image_dir = _resolve_input_image_dir(username, request.image_dir)
    output_dir = _resolve_output_dir(username, None, fallback_name=f"points_{uuid4().hex[:8]}")
    request.image_dir = str(image_dir)
    request.output_dir = str(output_dir)
    request.points_file = _resolve_optional_existing_file(username, request.points_file, primary_base=image_dir)
    request.points_dir = _resolve_optional_existing_dir(username, request.points_dir, primary_base=image_dir)
    return request


def _normalize_template_request(username: str, request: TemplateVisualBatchRequest) -> TemplateVisualBatchRequest:
    image_dir = _resolve_input_image_dir(username, request.image_dir)
    output_dir = _resolve_output_dir(username, None, fallback_name=f"template_{uuid4().hex[:8]}")
    request.image_dir = str(image_dir)
    request.output_dir = str(output_dir)
    request.template_image = _resolve_optional_existing_file(username, request.template_image, primary_base=image_dir)
    resolved_template_images: list[str] = []
    for p in (request.template_images or []):
        text = str(p or "").strip()
        if not text:
            continue
        resolved = _resolve_optional_existing_file(username, text, primary_base=image_dir)
        if resolved:
            resolved_template_images.append(resolved)
    request.template_images = resolved_template_images or None
    request.reference_image = _resolve_optional_existing_file(username, request.reference_image, primary_base=image_dir)
    return request


def _normalize_manual_segment_all_request(username: str, request: ManualSegmentAllRequest) -> ManualSegmentAllRequest:
    source_path = _resolve_user_path(username, request.image_path, must_exist=True, expect_dir=False)
    if source_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {source_path.suffix.lower()}")
    if request.image_dir and str(request.image_dir).strip():
        image_dir = _resolve_input_image_dir(username, str(request.image_dir).strip())
    else:
        image_dir = source_path.parent
    output_dir = _resolve_manual_output_dir(username, request.output_dir)
    request.image_path = str(source_path)
    request.image_dir = str(image_dir)
    request.output_dir = str(output_dir)
    return request


def _manual_segment_all_sync_for_path(
    username: str,
    source_path: Path,
    request: ManualSegmentAllRequest,
    *,
    preferred_json_path: str | None = None,
) -> dict[str, Any]:
    model_path = DEFAULT_MODEL_PATH
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}. Put model at models/sam3.pt")
    if source_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {source_path.suffix.lower()}")

    image_bgr = cv2.imread(str(source_path))
    if image_bgr is None:
        raise HTTPException(status_code=400, detail=f"Failed to read image: {source_path}")
    ih, iw = image_bgr.shape[:2]
    if iw <= 1 or ih <= 1:
        raise HTTPException(status_code=400, detail="Invalid source image size")

    target_output_dir = _resolve_manual_output_dir(username, request.output_dir)
    default_label = str(request.prompt_label or "object").strip() or "object"

    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=target_output_dir,
        conf=float(request.conf),
        half=bool(request.half),
        save_visualization=bool(request.save_visualization),
    )
    results = api.predict(source=source_path)

    raw_instances = _extract_instances_from_result(results[0] if results else None)
    seeded_instances = [{**inst, "label": default_label} for inst in raw_instances]
    annotations = _sanitize_manual_annotations(seeded_instances, iw, ih, default_label=default_label)

    xml_path, json_path = _write_manual_annotation_files(
        username,
        source_path=source_path,
        output_dir=target_output_dir,
        image_width=iw,
        image_height=ih,
        annotations=annotations,
        meta={
            "prompt_type": "manual_segment_all",
            "edited": True,
            "conf": float(request.conf),
        },
        preferred_json_path=preferred_json_path,
    )

    return {
        "image_path": source_path,
        "image_name": source_path.name,
        "output_dir": target_output_dir,
        "num_instances": len(annotations),
        "xml_path": xml_path,
        "json_path": json_path,
        "annotations": annotations,
        "image_width": int(iw),
        "image_height": int(ih),
    }


def _manual_segment_all_sync(username: str, request: ManualSegmentAllRequest) -> dict[str, Any]:
    source_path = _resolve_user_path(username, request.image_path, must_exist=True, expect_dir=False)
    return _manual_segment_all_sync_for_path(
        username,
        source_path,
        request,
        preferred_json_path=request.json_path,
    )


async def _run_text_job(job_id: str, request: TextBatchRequest) -> None:
    async with job_semaphore:
        should_stop = lambda: job_manager.is_cancel_requested(job_id)
        try:
            images, used_recursive = await asyncio.to_thread(
                _collect_images_with_fallback,
                request.image_dir,
                request.recursive,
                request.image_extensions,
            )
            if not images:
                raise ValueError("No images found in image_dir")

            model_path = DEFAULT_MODEL_PATH
            if not model_path.exists():
                raise FileNotFoundError(f"Model not found: {model_path}. Put model at models/sam3.pt")

            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled before start")
                _persist_job_snapshot(job_id)
                return

            job_manager.mark_running(job_id, total_images=len(images))
            _persist_job_snapshot(job_id)
            if used_recursive and not request.recursive:
                request.recursive = True
                job_manager.update_job(job_id, message="No top-level images found; switched to recursive scan")
                _persist_job_snapshot(job_id)

            def on_progress(**kwargs):
                job_manager.update_job(job_id, **kwargs)

            def on_result(item):
                job_manager.add_result(job_id, item)

            await asyncio.to_thread(process_text_batch, request, images, model_path, on_progress, on_result, should_stop)
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
                _persist_job_snapshot(job_id)
                return
            job = job_manager.get_job(job_id)
            if job and job.failed_images:
                message = f"Job completed with {job.failed_images} failed images"
            else:
                message = "Job completed"
            job_manager.mark_completed(job_id, message=message)
            _persist_job_snapshot(job_id)
        except JobCancelledError:
            job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            _persist_job_snapshot(job_id)
        except Exception as exc:  # noqa: BLE001
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            else:
                job_manager.mark_failed(job_id, str(exc))
            _persist_job_snapshot(job_id)


async def _run_points_job(job_id: str, request: PointsBatchRequest) -> None:
    async with job_semaphore:
        should_stop = lambda: job_manager.is_cancel_requested(job_id)
        try:
            images, used_recursive = await asyncio.to_thread(
                _collect_images_with_fallback,
                request.image_dir,
                request.recursive,
                request.image_extensions,
            )
            if not images:
                raise ValueError("No images found in image_dir")

            model_path = DEFAULT_MODEL_PATH
            if not model_path.exists():
                raise FileNotFoundError(f"Model not found: {model_path}. Put model at models/sam3.pt")

            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled before start")
                _persist_job_snapshot(job_id)
                return

            job_manager.mark_running(job_id, total_images=len(images))
            _persist_job_snapshot(job_id)
            if used_recursive and not request.recursive:
                request.recursive = True
                job_manager.update_job(job_id, message="No top-level images found; switched to recursive scan")
                _persist_job_snapshot(job_id)

            def on_progress(**kwargs):
                job_manager.update_job(job_id, **kwargs)

            def on_result(item):
                job_manager.add_result(job_id, item)

            await asyncio.to_thread(process_points_batch, request, images, model_path, on_progress, on_result, should_stop)
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
                _persist_job_snapshot(job_id)
                return
            job = job_manager.get_job(job_id)
            if job and job.failed_images:
                message = f"Job completed with {job.failed_images} failed images"
            else:
                message = "Job completed"
            job_manager.mark_completed(job_id, message=message)
            _persist_job_snapshot(job_id)
        except JobCancelledError:
            job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            _persist_job_snapshot(job_id)
        except Exception as exc:  # noqa: BLE001
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            else:
                job_manager.mark_failed(job_id, str(exc))
            _persist_job_snapshot(job_id)


async def _run_template_visual_job(job_id: str, request: TemplateVisualBatchRequest) -> None:
    async with job_semaphore:
        should_stop = lambda: job_manager.is_cancel_requested(job_id)
        try:
            images, used_recursive = await asyncio.to_thread(
                _collect_images_with_fallback,
                request.image_dir,
                request.recursive,
                request.image_extensions,
            )
            if not images:
                raise ValueError("No images found in image_dir")

            model_path = DEFAULT_MODEL_PATH
            if not model_path.exists():
                raise FileNotFoundError(f"Model not found: {model_path}. Put model at models/sam3.pt")

            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled before start")
                _persist_job_snapshot(job_id)
                return

            job_manager.mark_running(job_id, total_images=len(images))
            _persist_job_snapshot(job_id)
            if used_recursive and not request.recursive:
                request.recursive = True
                job_manager.update_job(job_id, message="No top-level images found; switched to recursive scan")
                _persist_job_snapshot(job_id)

            def on_progress(**kwargs):
                job_manager.update_job(job_id, **kwargs)

            def on_result(item):
                job_manager.add_result(job_id, item)

            await asyncio.to_thread(
                process_template_visual_batch,
                request,
                images,
                model_path,
                on_progress,
                on_result,
                should_stop,
            )
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
                _persist_job_snapshot(job_id)
                return
            job = job_manager.get_job(job_id)
            if job and job.failed_images:
                message = f"Job completed with {job.failed_images} failed images"
            else:
                message = "Job completed"
            job_manager.mark_completed(job_id, message=message)
            _persist_job_snapshot(job_id)
        except JobCancelledError:
            job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            _persist_job_snapshot(job_id)
        except Exception as exc:  # noqa: BLE001
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            else:
                job_manager.mark_failed(job_id, str(exc))
            _persist_job_snapshot(job_id)


async def _run_manual_segment_all_job(job_id: str, request: ManualSegmentAllRequest) -> None:
    async with job_semaphore:
        should_stop = lambda: job_manager.is_cancel_requested(job_id)
        try:
            job = job_manager.get_job(job_id)
            if job is None:
                return
            owner = job.owner
            source_path = _resolve_user_path(owner, request.image_path, must_exist=True, expect_dir=False)
            source_name = source_path.name or "manual_image"
            image_dir_text = str(request.image_dir or "").strip()
            base_dir = _resolve_input_image_dir(owner, image_dir_text) if image_dir_text else None
            output_dir = _resolve_manual_output_dir(owner, request.output_dir)
            output_dir_rel = _relative_user_path(owner, output_dir)

            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled before start")
                _persist_job_snapshot(job_id)
                return

            images: list[Path] = []
            used_recursive = bool(request.recursive)
            if base_dir is not None:
                images, used_recursive = await asyncio.to_thread(
                    _collect_images_with_fallback,
                    base_dir,
                    bool(request.recursive),
                    None,
                )
            if not images:
                images = [source_path]
            else:
                source_resolved = source_path.resolve(strict=False)
                for i, img_path in enumerate(images):
                    if img_path.resolve(strict=False) == source_resolved:
                        if i > 0:
                            images = [images[i], *images[:i], *images[i + 1 :]]
                        break

            total = len(images)
            job_manager.mark_running(job_id, total_images=total)
            if used_recursive and not request.recursive:
                request.recursive = True
                job_manager.update_job(job_id, message="No top-level images found; switched to recursive scan")
            _persist_job_snapshot(job_id)

            processed = 0
            failed = 0
            for idx, image_path in enumerate(images, start=1):
                if should_stop():
                    job_manager.mark_cancelled(job_id, message="Job cancelled by user")
                    _persist_job_snapshot(job_id)
                    return

                image_name = image_path.name
                job_manager.update_job(
                    job_id,
                    current_image=image_name,
                    processed_images=processed,
                    failed_images=failed,
                    progress=((idx - 1) / total) * 100.0 if total else 0.0,
                    message=f"Running manual full-image segmentation on {image_name}",
                )
                _persist_job_snapshot(job_id)

                try:
                    preferred_json_path = None
                    if total == 1 and image_path.resolve(strict=False) == source_path.resolve(strict=False):
                        preferred_json_path = request.json_path

                    result = await asyncio.to_thread(
                        _manual_segment_all_sync_for_path,
                        owner,
                        image_path,
                        request,
                        preferred_json_path=preferred_json_path,
                    )
                    result_payload = {
                        "image_name": result["image_name"],
                        "image_path": _relative_user_path(owner, result["image_path"]),
                        "xml_path": _relative_user_path(owner, result["xml_path"]),
                        "json_path": _relative_user_path(owner, result["json_path"]),
                        "num_instances": int(result["num_instances"]),
                        "prompt_type": "manual_segment_all",
                        "output_dir": _relative_user_path(owner, result["output_dir"]),
                    }
                    job_manager.add_result(job_id, result_payload)
                    processed += 1
                except HTTPException as exc:
                    failed += 1
                    job_manager.add_result(
                        job_id,
                        {
                            "image_name": image_name,
                            "image_path": _relative_user_path(owner, image_path),
                            "error": str(exc.detail or exc),
                            "prompt_type": "manual_segment_all",
                            "output_dir": output_dir_rel,
                        },
                    )
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    job_manager.add_result(
                        job_id,
                        {
                            "image_name": image_name,
                            "image_path": _relative_user_path(owner, image_path),
                            "error": str(exc),
                            "prompt_type": "manual_segment_all",
                            "output_dir": output_dir_rel,
                        },
                    )
                finally:
                    job_manager.update_job(
                        job_id,
                        current_image=image_name,
                        processed_images=processed,
                        failed_images=failed,
                        progress=(idx / total) * 100.0 if total else 100.0,
                        message=f"Processed {idx}/{total} images",
                    )
                    _persist_job_snapshot(job_id)

            if failed > 0:
                job_manager.mark_completed(job_id, message=f"Manual job completed with {failed} failed images")
            else:
                job_manager.mark_completed(job_id, message="Manual job completed")
            _persist_job_snapshot(job_id)
        except HTTPException as exc:
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            else:
                job_manager.mark_failed(job_id, str(exc.detail or exc))
            _persist_job_snapshot(job_id)
        except Exception as exc:  # noqa: BLE001
            if should_stop():
                job_manager.mark_cancelled(job_id, message="Job cancelled by user")
            else:
                job_manager.mark_failed(job_id, str(exc))
            _persist_job_snapshot(job_id)


def _extract_zip_safely(zip_path: Path, extract_dir: Path) -> None:
    extract_root = extract_dir.resolve(strict=False)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            member = Path(info.filename)
            if info.is_dir():
                continue
            if member.is_absolute() or ".." in member.parts:
                raise ValueError(f"Unsafe zip entry: {info.filename}")

            target = (extract_root / member).resolve(strict=False)
            if not _is_within(target, extract_root):
                raise ValueError(f"Unsafe zip entry: {info.filename}")

            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def _zip_directory(source_dir: Path, bundle_path: Path) -> int:
    source = source_dir.resolve(strict=False)
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    file_count = 0
    with zipfile.ZipFile(bundle_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(source.rglob("*")):
            if not path.is_file():
                continue
            arcname = path.relative_to(source)
            zf.write(path, arcname=str(arcname))
            file_count += 1
    return file_count


def _zip_selected_files(bundle_path: Path, file_pairs: list[tuple[Path, str]]) -> int:
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    file_count = 0
    with zipfile.ZipFile(bundle_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, arcname in file_pairs:
            if not path.exists() or not path.is_file():
                continue
            if path.suffix.lower() == ".json":
                normalized = _build_labelme_bundle_json(path)
                if normalized is None:
                    continue
                zf.writestr(arcname, json.dumps(normalized, ensure_ascii=False, indent=2))
                file_count += 1
                continue
            zf.write(path, arcname=arcname)
            file_count += 1
    return file_count


def _relative_user_path(username: str, path: Path) -> str:
    user_root = _user_root(username)
    resolved = path.resolve(strict=False)
    if not _is_within(resolved, user_root):
        raise HTTPException(status_code=403, detail="Path is outside user workspace")
    return str(resolved.relative_to(user_root))


def _safe_remove_file(path: Path) -> None:
    try:
        if path.exists() and path.is_file():
            path.unlink()
    except Exception:
        return


def _to_numpy_array(data: Any) -> np.ndarray:
    if data is None:
        return np.zeros((0,), dtype=np.float32)
    if hasattr(data, "detach"):
        data = data.detach()
    if hasattr(data, "cpu"):
        data = data.cpu()
    if hasattr(data, "numpy"):
        return data.numpy()
    return np.asarray(data)


def _bbox_iou_value(a: list[float], b: list[float]) -> float:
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
    return float(inter / union) if union > 0 else 0.0


def _extract_instances_from_result(result: Any) -> list[dict[str, Any]]:
    if result is None:
        return []

    orig_shape = getattr(result, "orig_shape", None)
    image_height = int(orig_shape[0]) if isinstance(orig_shape, (list, tuple)) and len(orig_shape) >= 2 else None
    image_width = int(orig_shape[1]) if isinstance(orig_shape, (list, tuple)) and len(orig_shape) >= 2 else None

    boxes = getattr(result, "boxes", None)
    masks = getattr(result, "masks", None)
    xyxy = _to_numpy_array(getattr(boxes, "xyxy", None))
    conf = _to_numpy_array(getattr(boxes, "conf", None))
    masks_xy = getattr(masks, "xy", None) or []

    instances: list[dict[str, Any]] = []
    box_list: list[list[float]] = []
    if isinstance(xyxy, np.ndarray) and xyxy.ndim == 2:
        box_list = [[float(v) for v in row[:4]] for row in xyxy]

    score_list: list[float] = []
    if isinstance(conf, np.ndarray) and conf.ndim == 1:
        score_list = [float(v) for v in conf]

    polygons: list[list[list[float]]] = []
    for contour in masks_xy:
        pts = contour.tolist() if hasattr(contour, "tolist") else list(contour)
        polygons.append(
            _clean_polygon_outliers(
                [[float(x), float(y)] for x, y in pts],
                image_width=image_width,
                image_height=image_height,
            )
        )

    num_instances = max(len(box_list), len(polygons))
    for i in range(num_instances):
        seg = polygons[i] if i < len(polygons) else []
        if i < len(box_list):
            bbox = box_list[i]
        elif seg:
            xs = [p[0] for p in seg]
            ys = [p[1] for p in seg]
            bbox = [float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))]
        else:
            continue
        score = score_list[i] if i < len(score_list) else 0.0
        instances.append(
            {
                "id": i,
                "bbox_xyxy": bbox,
                "score": float(score),
                "segmentation": seg,
            }
        )
    return instances


def _clip_bbox_to_image(bbox: list[float], width: int, height: int) -> list[float]:
    x1, y1, x2, y2 = [float(v) for v in bbox]
    max_x = float(max(0, width - 1))
    max_y = float(max(0, height - 1))
    x1 = float(np.clip(min(x1, x2), 0.0, max_x))
    y1 = float(np.clip(min(y1, y2), 0.0, max_y))
    x2 = float(np.clip(max(x1, x2), 0.0, float(width)))
    y2 = float(np.clip(max(y1, y2), 0.0, float(height)))
    return [x1, y1, x2, y2]


def _polygon_area(points: list[list[float]]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    for i in range(len(points)):
        x1, y1 = float(points[i][0]), float(points[i][1])
        x2, y2 = float(points[(i + 1) % len(points)][0]), float(points[(i + 1) % len(points)][1])
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def _clean_polygon_outliers(
    points: list[list[float]],
    image_width: int | None = None,
    image_height: int | None = None,
) -> list[list[float]]:
    if len(points) < 3:
        return points

    max_x = float(max(0, (image_width or 1) - 1)) if image_width is not None else None
    max_y = float(max(0, (image_height or 1) - 1)) if image_height is not None else None

    clipped: list[list[float]] = []
    for pt in points:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            continue
        x = float(pt[0])
        y = float(pt[1])
        if max_x is not None:
            x = float(np.clip(x, 0.0, max_x))
        if max_y is not None:
            y = float(np.clip(y, 0.0, max_y))
        if clipped:
            px, py = clipped[-1]
            if abs(px - x) < 0.5 and abs(py - y) < 0.5:
                continue
        clipped.append([x, y])

    if len(clipped) >= 2:
        fx, fy = clipped[0]
        lx, ly = clipped[-1]
        if abs(fx - lx) < 0.5 and abs(fy - ly) < 0.5:
            clipped.pop()

    if len(clipped) < 3:
        return clipped

    cleaned = clipped[:]
    max_iterations = min(16, max(1, len(cleaned) // 8))
    for _ in range(max_iterations):
        if len(cleaned) < 4:
            break

        pts_np = np.asarray(cleaned, dtype=np.float32)
        diffs = pts_np - np.roll(pts_np, -1, axis=0)
        edge_lengths = np.sqrt(np.sum(diffs * diffs, axis=1))
        valid_lengths = edge_lengths[np.isfinite(edge_lengths) & (edge_lengths > 0)]
        if valid_lengths.size < 3:
            break

        median_len = float(np.median(valid_lengths))
        if median_len <= 0:
            break

        remove_idx = -1
        best_score = 0.0
        spike_threshold = median_len * 4.0

        for idx in range(len(cleaned)):
            prev_idx = (idx - 1) % len(cleaned)
            next_idx = (idx + 1) % len(cleaned)

            prev_dist = float(np.linalg.norm(pts_np[idx] - pts_np[prev_idx]))
            next_dist = float(np.linalg.norm(pts_np[next_idx] - pts_np[idx]))
            shortcut = float(np.linalg.norm(pts_np[next_idx] - pts_np[prev_idx]))

            # Only drop an isolated spike point when both adjacent edges are abnormally long,
            # but connecting its neighbors directly is much shorter.
            if prev_dist < spike_threshold or next_dist < spike_threshold:
                continue
            if shortcut <= 0:
                continue

            detour = prev_dist + next_dist
            if detour < shortcut * 2.5:
                continue
            if shortcut > max(median_len * 2.5, min(prev_dist, next_dist) * 0.35):
                continue

            score = detour / max(shortcut, 1e-6)
            if score > best_score:
                best_score = score
                remove_idx = idx

        if remove_idx < 0:
            break

        candidate = cleaned[:remove_idx] + cleaned[remove_idx + 1 :]
        if len(candidate) < 3:
            break
        if _polygon_area(candidate) < _polygon_area(cleaned) * 0.6:
            break
        cleaned = candidate

    return cleaned


def _select_preview_instances(
    instances: list[dict[str, Any]],
    prompt_bbox: list[float],
    generation_scope: str,
    max_instances: int,
) -> list[dict[str, Any]]:
    if not instances:
        return []
    max_instances = max(1, int(max_instances))
    sorted_items = sorted(instances, key=lambda it: float(it.get("score") or 0.0), reverse=True)

    if generation_scope == "all":
        return sorted_items[:max_instances]

    best_item: dict[str, Any] | None = None
    best_key = (-1.0, -1.0)
    px1, py1, px2, py2 = [float(v) for v in prompt_bbox]
    pcx = (px1 + px2) / 2.0
    pcy = (py1 + py2) / 2.0
    diag = max(1.0, ((px2 - px1) ** 2 + (py2 - py1) ** 2) ** 0.5)

    for item in sorted_items:
        bbox = [float(v) for v in item.get("bbox_xyxy", [])[:4]]
        if len(bbox) != 4:
            continue
        iou = _bbox_iou_value(bbox, prompt_bbox)
        bx1, by1, bx2, by2 = bbox
        bcx = (bx1 + bx2) / 2.0
        bcy = (by1 + by2) / 2.0
        dist = ((bcx - pcx) ** 2 + (bcy - pcy) ** 2) ** 0.5
        center_score = max(0.0, 1.0 - dist / diag)
        key = (0.85 * iou + 0.15 * center_score, float(item.get("score") or 0.0))
        if key > best_key:
            best_key = key
            best_item = item

    return [best_item] if best_item is not None else []


def _point_in_polygon(point: list[float], polygon: list[list[float]]) -> bool:
    if len(point) < 2 or len(polygon) < 3:
        return False
    x = float(point[0])
    y = float(point[1])
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi = float(polygon[i][0])
        yi = float(polygon[i][1])
        xj = float(polygon[j][0])
        yj = float(polygon[j][1])
        intersects = ((yi > y) != (yj > y)) and (
            x < ((xj - xi) * (y - yi)) / ((yj - yi) or 1e-6) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _instance_contains_point(instance: dict[str, Any], point: list[float]) -> bool:
    polygon = [
        [float(p[0]), float(p[1])]
        for p in (instance.get("segmentation") or [])
        if isinstance(p, (list, tuple)) and len(p) >= 2
    ]
    if len(polygon) >= 3:
        return _point_in_polygon(point, polygon)

    bbox = [float(v) for v in (instance.get("bbox_xyxy") or [])[:4]]
    if len(bbox) != 4:
        return False
    x, y = float(point[0]), float(point[1])
    return bbox[0] <= x <= bbox[2] and bbox[1] <= y <= bbox[3]


def _select_point_prompt_instances(
    instances: list[dict[str, Any]],
    prompt_points: list[list[float]],
    prompt_labels: list[int],
    max_instances: int = 1,
) -> list[dict[str, Any]]:
    if not instances:
        return []

    positives = [
        [float(pt[0]), float(pt[1])]
        for pt, label in zip(prompt_points, prompt_labels)
        if int(label) == 1 and len(pt) >= 2
    ]
    negatives = [
        [float(pt[0]), float(pt[1])]
        for pt, label in zip(prompt_points, prompt_labels)
        if int(label) == 0 and len(pt) >= 2
    ]

    ranked: list[tuple[tuple[float, float, float], dict[str, Any]]] = []
    for item in instances:
        pos_hits = sum(1 for pt in positives if _instance_contains_point(item, pt))
        neg_hits = sum(1 for pt in negatives if _instance_contains_point(item, pt))
        score = float(item.get("score") or 0.0)
        key = (float(pos_hits), float(-neg_hits), score)
        ranked.append((key, item))

    ranked.sort(key=lambda row: row[0], reverse=True)
    selected = [item for _key, item in ranked[: max(1, int(max_instances))]]
    return selected


def _build_patch_rgba_from_instance(image_bgr: np.ndarray, instance: dict[str, Any]) -> np.ndarray | None:
    ih, iw = image_bgr.shape[:2]
    bbox = _clip_bbox_to_image(instance.get("bbox_xyxy") or [0, 0, 0, 0], iw, ih)
    x1, y1, x2, y2 = [int(round(v)) for v in bbox]
    x1 = max(0, min(iw - 1, x1))
    y1 = max(0, min(ih - 1, y1))
    x2 = max(0, min(iw, x2))
    y2 = max(0, min(ih, y2))
    if x2 <= x1 or y2 <= y1:
        return None

    crop_bgr = image_bgr[y1:y2, x1:x2]
    if crop_bgr.size == 0:
        return None

    alpha = np.full((crop_bgr.shape[0], crop_bgr.shape[1]), 255, dtype=np.uint8)
    polygon = instance.get("segmentation") or []
    if polygon and len(polygon) >= 3:
        mask = np.zeros((ih, iw), dtype=np.uint8)
        pts = np.asarray([[float(p[0]), float(p[1])] for p in polygon], dtype=np.float32)
        pts = np.round(pts).astype(np.int32).reshape(-1, 1, 2)
        cv2.fillPoly(mask, [pts], 255)
        alpha = mask[y1:y2, x1:x2]
        if alpha.size == 0 or np.max(alpha) <= 0:
            alpha = np.full((crop_bgr.shape[0], crop_bgr.shape[1]), 255, dtype=np.uint8)

    return np.dstack([crop_bgr, alpha])


def _save_instances_to_patch_assets(
    username: str,
    reference_path: Path,
    image_bgr: np.ndarray,
    instances: list[dict[str, Any]],
    prefix: str,
) -> list[str]:
    patch_dir = _resolve_user_path(username, "tmp/uploads/template_patch", expect_dir=True, create_dir=True)
    stem = _safe_slug(reference_path.stem)[:24]
    prefix_slug = _safe_slug(prefix or "patch")
    saved_paths: list[str] = []

    for idx, inst in enumerate(instances, start=1):
        rgba = _build_patch_rgba_from_instance(image_bgr, inst)
        if rgba is None:
            continue
        score = float(inst.get("score") or 0.0)
        score_tag = int(round(score * 1000))
        out_name = f"{prefix_slug}_{stem}_{idx:03d}_{score_tag:03d}_{uuid4().hex[:8]}.png"
        out_path = patch_dir / out_name
        cv2.imwrite(str(out_path), rgba)
        saved_paths.append(_relative_user_path(username, out_path))
    return saved_paths


def _resolve_manual_output_dir(username: str, raw_output_dir: str | None) -> Path:
    if raw_output_dir and str(raw_output_dir).strip():
        return _resolve_user_path(
            username,
            str(raw_output_dir).strip(),
            expect_dir=True,
            create_dir=True,
        )
    return _resolve_user_path(username, "outputs/manual_annotations", expect_dir=True, create_dir=True)


def _manual_task_state_path(output_dir: Path) -> Path:
    return output_dir / "_manual_task_state.json"


def _write_manual_task_state(output_dir: Path, payload: dict[str, Any]) -> None:
    state_path = _manual_task_state_path(output_dir)
    state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_manual_task_state(output_dir: Path) -> dict[str, Any]:
    state_path = _manual_task_state_path(output_dir)
    if not state_path.exists() or not state_path.is_file():
        raise HTTPException(status_code=404, detail="Manual task state not found")
    try:
        payload = json.loads(state_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to read manual task state: {exc}") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="Invalid manual task state payload")
    return payload


def _normalize_path_text(value: str | None) -> str:
    return str(value or "").replace("\\", "/").strip()


def _collect_manual_task_images(
    username: str,
    image_dirs: list[str],
    recursive: bool,
) -> tuple[list[ManualImageItem], list[str]]:
    ordered_dirs: list[str] = []
    seen_dirs: set[str] = set()
    for raw_dir in image_dirs:
        resolved_dir = _resolve_input_image_dir(username, raw_dir)
        rel_dir = _relative_user_path(username, resolved_dir)
        if rel_dir in seen_dirs:
            continue
        seen_dirs.add(rel_dir)
        ordered_dirs.append(rel_dir)

    items: list[ManualImageItem] = []
    seen_images: set[str] = set()
    for rel_dir in ordered_dirs:
        abs_dir = _resolve_input_image_dir(username, rel_dir)
        images, _used_recursive = _collect_images_with_fallback(abs_dir, bool(recursive), None)
        for image_path in images:
            rel_path = _relative_user_path(username, image_path)
            if rel_path in seen_images:
                continue
            seen_images.add(rel_path)
            items.append(ManualImageItem(path=rel_path, filename=image_path.name))

    return items, ordered_dirs


def _legacy_manual_output_stem(username: str, source_path: Path) -> str:
    user_root = _user_root(username)
    resolved = source_path.resolve(strict=False)
    try:
        rel = resolved.relative_to(user_root)
    except ValueError:
        rel = Path(source_path.name)
    rel_no_suffix = rel.with_suffix("")
    rel_token = str(rel_no_suffix).replace("\\", "/").strip("/")
    slug = _safe_slug(rel_token.replace("/", "_"))[:40]
    digest = hashlib.md5(str(rel).encode("utf-8")).hexdigest()[:8]
    return f"{slug}_{digest}"


def _manual_output_name_stem(source_path: Path) -> str:
    stem = str(source_path.stem or "").strip()
    if stem in {"", ".", ".."}:
        return _safe_slug(source_path.name or "annotation")
    return stem


def _manual_output_digest_stem(username: str, source_path: Path) -> str:
    base_stem = _manual_output_name_stem(source_path)
    user_root = _user_root(username)
    resolved = source_path.resolve(strict=False)
    try:
        rel = resolved.relative_to(user_root)
    except ValueError:
        rel = Path(source_path.name)
    digest = hashlib.md5(str(rel).encode("utf-8")).hexdigest()[:8]
    return f"{base_stem}_{digest}"


def _annotation_json_matches_source_path(json_path: Path, source_path: Path) -> bool:
    try:
        parsed = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if not isinstance(parsed, dict):
        return False

    image_meta = parsed.get("image") if isinstance(parsed.get("image"), dict) else {}
    image_path = str(image_meta.get("path") or "").strip()
    if image_path:
        try:
            return Path(image_path).resolve(strict=False) == source_path.resolve(strict=False)
        except Exception:
            return False

    image_name = str(parsed.get("imagePath") or image_meta.get("file_name") or "").strip()
    return bool(image_name) and image_name == source_path.name


def _find_existing_manual_annotation_json(
    username: str,
    source_path: Path,
    output_dir: Path,
    preferred_json_path: str | None = None,
) -> Path | None:
    preferred = str(preferred_json_path or "").strip()
    if preferred:
        try:
            preferred_path = _resolve_user_path(
                username,
                preferred,
                base_dir=output_dir if (not Path(preferred).expanduser().is_absolute() and Path(preferred).expanduser().parent == Path(".")) else None,
                must_exist=False,
                expect_dir=False,
            )
        except HTTPException:
            preferred_path = None
        if preferred_path is not None and preferred_path.suffix.lower() == ".json" and preferred_path.exists() and preferred_path.is_file():
            return preferred_path

    candidates = [
        output_dir / f"{_manual_output_name_stem(source_path)}.json",
        output_dir / f"{_manual_output_digest_stem(username, source_path)}.json",
        output_dir / f"{_legacy_manual_output_stem(username, source_path)}.json",
    ]
    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _resolve_canonical_manual_annotation_stem(
    username: str,
    source_path: Path,
    output_dir: Path,
) -> Path:
    preferred_stem = output_dir / _manual_output_name_stem(source_path)
    preferred_json = preferred_stem.with_suffix(".json")
    if not preferred_json.exists():
        return preferred_stem
    if _annotation_json_matches_source_path(preferred_json, source_path):
        return preferred_stem
    return output_dir / _manual_output_digest_stem(username, source_path)


def _resolve_manual_annotation_paths(
    username: str,
    source_path: Path,
    output_dir: Path,
    *,
    preferred_json_path: str | None = None,
) -> tuple[Path, Path]:
    preferred = str(preferred_json_path or "").strip()
    canonical_stem = _resolve_canonical_manual_annotation_stem(username, source_path, output_dir)
    if preferred:
        preferred_raw = Path(preferred).expanduser()
        preferred_base_dir = output_dir if (not preferred_raw.is_absolute() and preferred_raw.parent == Path(".")) else None
        json_path = _resolve_user_path(
            username,
            preferred,
            base_dir=preferred_base_dir,
            must_exist=False,
            expect_dir=False,
        )
        if json_path.suffix.lower() != ".json":
            raise HTTPException(status_code=400, detail=f"Expected json annotation file: {json_path.name}")
        try:
            if json_path.resolve(strict=False).parent == output_dir.resolve(strict=False):
                stem_path = canonical_stem
            else:
                stem_path = json_path.with_suffix("")
        except Exception:
            stem_path = canonical_stem
    else:
        stem_path = canonical_stem
    xml_path = stem_path.with_suffix(".xml")
    json_path = stem_path.with_suffix(".json")
    return xml_path, json_path


def _cleanup_legacy_manual_annotation_files(
    username: str,
    source_path: Path,
    output_dir: Path,
    current_json_path: Path,
    preferred_json_path: str | None = None,
) -> None:
    current_json_resolved = current_json_path.resolve(strict=False)
    stale_json_paths: list[Path] = []

    for stem in (
        output_dir / _legacy_manual_output_stem(username, source_path),
        output_dir / _manual_output_digest_stem(username, source_path),
    ):
        stale_json_paths.append(stem.with_suffix(".json"))

    preferred = str(preferred_json_path or "").strip()
    if preferred:
        preferred_raw = Path(preferred).expanduser()
        preferred_base_dir = output_dir if (not preferred_raw.is_absolute() and preferred_raw.parent == Path(".")) else None
        try:
            preferred_path = _resolve_user_path(
                username,
                preferred,
                base_dir=preferred_base_dir,
                must_exist=False,
                expect_dir=False,
            )
        except HTTPException:
            preferred_path = None
        if preferred_path is not None and preferred_path.suffix.lower() == ".json":
            stale_json_paths.append(preferred_path)

    seen: set[Path] = set()
    for json_path in stale_json_paths:
        resolved = json_path.resolve(strict=False)
        if resolved in seen or resolved == current_json_resolved:
            continue
        seen.add(resolved)
        _safe_remove_file(json_path)
        _safe_remove_file(json_path.with_suffix(".xml"))


def _sanitize_manual_annotations(
    annotations: list[dict[str, Any]] | None,
    image_width: int,
    image_height: int,
    default_label: str,
) -> list[dict[str, Any]]:
    max_x = float(max(0, image_width - 1))
    max_y = float(max(0, image_height - 1))
    cleaned: list[dict[str, Any]] = []
    for idx, raw in enumerate(annotations or []):
        if not isinstance(raw, dict):
            continue
        bbox_raw = raw.get("bbox_xyxy")
        if not isinstance(bbox_raw, (list, tuple)) or len(bbox_raw) < 4:
            continue
        try:
            bbox = _clip_bbox_to_image([float(bbox_raw[0]), float(bbox_raw[1]), float(bbox_raw[2]), float(bbox_raw[3])], image_width, image_height)
        except Exception:
            continue
        if (bbox[2] - bbox[0]) < 1.0 or (bbox[3] - bbox[1]) < 1.0:
            continue

        seg_clean: list[list[float]] = []
        seg_raw = raw.get("segmentation")
        if isinstance(seg_raw, list):
            for pt in seg_raw:
                if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                    continue
                try:
                    x = float(pt[0])
                    y = float(pt[1])
                except Exception:
                    continue
                seg_clean.append([float(np.clip(x, 0.0, max_x)), float(np.clip(y, 0.0, max_y))])
        seg_clean = _clean_polygon_outliers(seg_clean, image_width=image_width, image_height=image_height)
        if len(seg_clean) >= 3:
            xs = [pt[0] for pt in seg_clean]
            ys = [pt[1] for pt in seg_clean]
            bbox = _clip_bbox_to_image([float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))], image_width, image_height)

        score_val = raw.get("score")
        try:
            score = float(score_val) if score_val is not None else None
        except Exception:
            score = None
        label = str(raw.get("label") or default_label or "object").strip() or "object"
        cleaned.append(
            {
                "id": idx,
                "label": label,
                "score": score,
                "bbox_xyxy": bbox,
                "segmentation": seg_clean,
            }
        )
    return cleaned


def _parse_score_from_description(text: Any) -> float | None:
    if not isinstance(text, str):
        return None
    match = re.search(r"score\s*[:=]\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)", text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except Exception:
        return None


def _labelme_shapes_to_annotations(shapes: Any) -> list[dict[str, Any]]:
    if not isinstance(shapes, list):
        return []
    annotations: list[dict[str, Any]] = []
    for idx, shape in enumerate(shapes):
        if not isinstance(shape, dict):
            continue
        raw_points = shape.get("points")
        if not isinstance(raw_points, list):
            continue
        points: list[list[float]] = []
        for pt in raw_points:
            if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                continue
            try:
                points.append([float(pt[0]), float(pt[1])])
            except Exception:
                continue
        if len(points) < 2:
            continue

        shape_type = str(shape.get("shape_type") or "").strip().lower()
        segmentation: list[list[float]] = []
        if shape_type == "polygon" and len(points) >= 3:
            segmentation = points
        elif shape_type not in {"rectangle", "polygon"} and len(points) >= 3:
            # Gracefully accept other labelme shape types by preserving polygon-like points.
            segmentation = points

        if segmentation:
            xs = [pt[0] for pt in segmentation]
            ys = [pt[1] for pt in segmentation]
        else:
            xs = [pt[0] for pt in points]
            ys = [pt[1] for pt in points]

        bbox = [float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))]
        label = str(shape.get("label") or "object").strip() or "object"
        score = _parse_score_from_description(shape.get("description"))

        annotations.append(
            {
                "id": idx,
                "label": label,
                "score": score,
                "bbox_xyxy": bbox,
                "segmentation": segmentation,
            }
        )
    return annotations


def _extract_annotations_from_json_payload(parsed: Any) -> list[dict[str, Any]]:
    if not isinstance(parsed, dict):
        return []
    raw_annotations = parsed.get("annotations")
    if isinstance(raw_annotations, list):
        return raw_annotations
    return _labelme_shapes_to_annotations(parsed.get("shapes"))


def _annotation_instances_to_labelme_shapes(instances: list[dict[str, Any]]) -> list[dict[str, Any]]:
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
    return labelme_shapes


def _build_labelme_bundle_json(json_path: Path) -> dict[str, Any] | None:
    try:
        parsed = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(parsed, dict):
        return None

    image_meta = parsed.get("image") if isinstance(parsed.get("image"), dict) else {}
    image_name = str(parsed.get("imagePath") or image_meta.get("file_name") or json_path.with_suffix("").name).strip()
    width_raw = parsed.get("imageWidth")
    height_raw = parsed.get("imageHeight")
    if width_raw in (None, ""):
        width_raw = image_meta.get("width")
    if height_raw in (None, ""):
        height_raw = image_meta.get("height")

    try:
        image_width = int(width_raw or 0)
    except Exception:
        image_width = 0
    try:
        image_height = int(height_raw or 0)
    except Exception:
        image_height = 0

    if isinstance(parsed.get("shapes"), list):
        payload = dict(parsed)
        payload["version"] = str(payload.get("version") or "5.0.1")
        payload["flags"] = payload.get("flags") if isinstance(payload.get("flags"), dict) else {}
        payload["shapes"] = payload.get("shapes") if isinstance(payload.get("shapes"), list) else []
        payload["imagePath"] = image_name
        payload["imageData"] = None
        payload["imageWidth"] = image_width
        payload["imageHeight"] = image_height
        return payload

    instances = _extract_annotations_from_json_payload(parsed)
    if not instances:
        return None

    return {
        "version": "5.0.1",
        "flags": {},
        "shapes": _annotation_instances_to_labelme_shapes(instances),
        "imagePath": image_name,
        "imageData": None,
        "imageHeight": image_height,
        "imageWidth": image_width,
    }


def _write_manual_annotation_files(
    username: str,
    source_path: Path,
    output_dir: Path,
    image_width: int,
    image_height: int,
    annotations: list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
    preferred_json_path: str | None = None,
) -> tuple[Path, Path]:
    xml_path, json_path = _resolve_manual_annotation_paths(
        username,
        source_path,
        output_dir,
        preferred_json_path=preferred_json_path,
    )
    SAM3SegmentationAPI._write_bbox_xml(xml_path, source_path, image_width, image_height, annotations)
    SAM3SegmentationAPI._write_segmentation_json(json_path, source_path, image_width, image_height, annotations, meta=meta)
    _cleanup_legacy_manual_annotation_files(
        username,
        source_path,
        output_dir,
        json_path,
        preferred_json_path=preferred_json_path,
    )
    return xml_path, json_path


def _preview_color_by_index(index: int) -> tuple[int, int, int]:
    palette = [
        (56, 189, 248),   # sky
        (34, 197, 94),    # green
        (251, 146, 60),   # orange
        (167, 139, 250),  # violet
        (244, 114, 182),  # pink
        (250, 204, 21),   # yellow
        (45, 212, 191),   # teal
        (248, 113, 113),  # rose
    ]
    return palette[int(index) % len(palette)]


def _render_prediction_preview_from_annotations(
    image_bgr: np.ndarray,
    annotations: list[dict[str, Any]],
) -> np.ndarray:
    canvas = image_bgr.copy()
    overlay = canvas.copy()
    has_fill = False

    # Pass 1: polygon fill on overlay
    for idx, ann in enumerate(annotations):
        seg = ann.get("segmentation")
        if not isinstance(seg, list) or len(seg) < 3:
            continue
        pts: list[list[int]] = []
        for pt in seg:
            if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                continue
            try:
                pts.append([int(round(float(pt[0]))), int(round(float(pt[1])))])
            except Exception:
                continue
        if len(pts) < 3:
            continue
        color = _preview_color_by_index(idx)
        contour = np.asarray(pts, dtype=np.int32).reshape(-1, 1, 2)
        cv2.fillPoly(overlay, [contour], color)
        has_fill = True

    if has_fill:
        canvas = cv2.addWeighted(overlay, 0.28, canvas, 0.72, 0.0)

    # Pass 2: bbox + polygon edge + text
    for idx, ann in enumerate(annotations):
        color = _preview_color_by_index(idx)

        seg = ann.get("segmentation")
        if isinstance(seg, list) and len(seg) >= 3:
            pts: list[list[int]] = []
            for pt in seg:
                if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                    continue
                try:
                    pts.append([int(round(float(pt[0]))), int(round(float(pt[1])))])
                except Exception:
                    continue
            if len(pts) >= 3:
                contour = np.asarray(pts, dtype=np.int32).reshape(-1, 1, 2)
                cv2.polylines(canvas, [contour], True, color, 1, cv2.LINE_AA)

        bbox = ann.get("bbox_xyxy")
        if not isinstance(bbox, (list, tuple)) or len(bbox) < 4:
            continue
        try:
            x1, y1, x2, y2 = [int(round(float(v))) for v in bbox[:4]]
        except Exception:
            continue
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

        score_val = ann.get("score")
        try:
            score_txt = f"{float(score_val):.2f}"
        except Exception:
            score_txt = "-"
        text = f"#{idx + 1} {score_txt}"
        text_y = y1 - 6 if y1 > 18 else y1 + 14
        cv2.putText(
            canvas,
            text,
            (x1, text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            color,
            1,
            cv2.LINE_AA,
        )

    return canvas


def _refresh_single_job_result_preview(
    username: str,
    output_dir: Path,
    raw_item: dict[str, Any],
    *,
    preview_version: int | None = None,
) -> tuple[dict[str, Any], bool]:
    item = dict(raw_item) if isinstance(raw_item, dict) else {}
    image_path_raw = str(item.get("image_path") or "").strip()
    if not image_path_raw:
        return item, False

    try:
        source_path = _resolve_user_path(username, image_path_raw, must_exist=True, expect_dir=False)
    except HTTPException:
        return item, False

    image_bgr = cv2.imread(str(source_path))
    if image_bgr is None or image_bgr.size == 0:
        return item, False
    ih, iw = image_bgr.shape[:2]

    json_path: Path | None = None
    raw_json_path = str(item.get("json_path") or "").strip()
    if raw_json_path:
        try:
            json_path = _resolve_user_path(username, raw_json_path, must_exist=True, expect_dir=False)
        except HTTPException:
            json_path = None
    if json_path is None:
        json_path = _find_existing_manual_annotation_json(username, source_path, output_dir)
    if json_path is None:
        return item, False

    try:
        parsed = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return item, False
    raw_annotations = _extract_annotations_from_json_payload(parsed)
    annotations = _sanitize_manual_annotations(raw_annotations, iw, ih, default_label="object")

    default_preview_dir = output_dir / "_template_prediction_preview"
    preview_path: Path | None = None
    raw_preview_path = str(item.get("prediction_preview_path") or "").strip()
    if raw_preview_path:
        try:
            preview_path = _resolve_user_path(username, raw_preview_path, must_exist=False, expect_dir=False)
        except HTTPException:
            preview_path = None
    if preview_path is None:
        default_preview_dir.mkdir(parents=True, exist_ok=True)
        preview_path = default_preview_dir / source_path.name
    else:
        preview_path.parent.mkdir(parents=True, exist_ok=True)

    preview_img = _render_prediction_preview_from_annotations(image_bgr, annotations)
    if not cv2.imwrite(str(preview_path), preview_img):
        return item, False

    item["prediction_preview_path"] = _relative_user_path(username, preview_path)
    item["num_instances"] = len(annotations)
    item["preview_version"] = int(preview_version) if preview_version is not None else int(datetime.utcnow().timestamp() * 1000)
    if not str(item.get("json_path") or "").strip():
        item["json_path"] = _relative_user_path(username, json_path)
    if not str(item.get("image_name") or "").strip():
        item["image_name"] = source_path.name
    return item, True


def _refresh_job_prediction_previews(
    username: str,
    output_dir: Path,
    results: list[dict[str, Any]],
) -> int:
    refreshed = 0
    preview_version = int(datetime.utcnow().timestamp() * 1000)
    for idx, raw_item in enumerate(results):
        if not isinstance(raw_item, dict):
            continue
        item, ok = _refresh_single_job_result_preview(
            username,
            output_dir,
            raw_item,
            preview_version=preview_version,
        )
        results[idx] = item
        if ok:
            refreshed += 1
    return refreshed


def _collect_job_bundle_files(
    username: str,
    output_dir: Path,
    raw_results: Any,
) -> list[tuple[Path, str]]:
    if not isinstance(raw_results, list):
        return []

    output_root = output_dir.resolve(strict=False)
    seen_arcnames: set[str] = set()
    collected: list[tuple[Path, str]] = []

    def is_preview_artifact(path: Path) -> bool:
        try:
            rel = path.resolve(strict=False).relative_to(output_root)
        except Exception:
            return False
        return bool(rel.parts) and rel.parts[0] in {"_template_prediction_preview", "_template_pasted_preview"}

    def annotation_arcname(path: Path) -> str | None:
        suffix = path.suffix.lower()
        if suffix == ".json":
            return f"json/{path.name}"
        if suffix == ".xml":
            return f"xml/{path.name}"
        return None

    def add_path(path: Path) -> None:
        resolved = path.resolve(strict=False)
        if not resolved.exists() or not resolved.is_file():
            return
        if not _is_within(resolved, output_root):
            return
        arcname = annotation_arcname(resolved)
        if not arcname or arcname in seen_arcnames:
            return
        seen_arcnames.add(arcname)
        collected.append((resolved, arcname))

    def resolve_result_file(raw_path: str) -> Path | None:
        text = str(raw_path or "").strip()
        if not text:
            return None
        try:
            return _resolve_user_path(username, text, must_exist=True, expect_dir=False)
        except HTTPException:
            return None

    for item in raw_results:
        if not isinstance(item, dict):
            continue
        for key in ("json_path", "xml_path"):
            resolved = resolve_result_file(str(item.get(key) or ""))
            if resolved is None:
                continue
            if is_preview_artifact(resolved):
                remapped = output_root / resolved.name
                if remapped.exists() and remapped.is_file():
                    resolved = remapped
                else:
                    continue
            add_path(resolved)
            if resolved.suffix.lower() == ".json":
                add_path(resolved.with_suffix(".xml"))
            elif resolved.suffix.lower() == ".xml":
                add_path(resolved.with_suffix(".json"))

    return collected


def _collect_output_dir_bundle_files(output_dir: Path) -> list[tuple[Path, str]]:
    output_root = output_dir.resolve(strict=False)
    collected: list[tuple[Path, str]] = []
    seen_arcnames: set[str] = set()

    def annotation_arcname(path: Path) -> str | None:
        suffix = path.suffix.lower()
        if suffix == ".json":
            return f"json/{path.name}"
        if suffix == ".xml":
            return f"xml/{path.name}"
        return None

    def add_if_file(path: Path) -> None:
        resolved = path.resolve(strict=False)
        if not resolved.exists() or not resolved.is_file():
            return
        if not _is_within(resolved, output_root):
            return
        arcname = annotation_arcname(resolved)
        if not arcname or arcname in seen_arcnames:
            return
        seen_arcnames.add(arcname)
        collected.append((resolved, arcname))

    for path in sorted(output_root.iterdir()):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".json", ".xml"}:
            add_if_file(path)

    return collected


def _job_history_file(username: str) -> Path:
    jobs_root = _resolve_user_path(username, "jobs", expect_dir=True, create_dir=True)
    return jobs_root / "history.json"


def _job_history_backfill_marker(username: str) -> Path:
    jobs_root = _resolve_user_path(username, "jobs", expect_dir=True, create_dir=True)
    return jobs_root / ".history_backfilled_v1"


def _infer_job_type_from_output_dir(output_dir_name: str) -> str:
    name = str(output_dir_name or "").strip().lower()
    if name.startswith("template_"):
        return "template_visual"
    if name.startswith("text_"):
        return "text"
    if name.startswith("points_"):
        return "points"
    if name.startswith("oneshot_"):
        return "visual_oneshot"
    return "unknown"


def _count_root_annotation_stems(output_dir: Path) -> int:
    stems: set[str] = set()
    try:
        for file_path in output_dir.iterdir():
            if not file_path.is_file():
                continue
            suffix = file_path.suffix.lower()
            if suffix in {".xml", ".json"}:
                stems.add(file_path.stem)
    except Exception:
        return 0
    return len(stems)


def _read_output_result_json_meta(json_path: Path) -> tuple[str, str]:
    try:
        parsed = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return json_path.stem, ""

    image_meta = parsed.get("image") if isinstance(parsed.get("image"), dict) else {}
    image_name = str(parsed.get("imagePath") or image_meta.get("file_name") or json_path.stem).strip() or json_path.stem
    image_path = str(image_meta.get("path") or "").strip()
    return image_name, image_path


def _discover_output_results(username: str, output_dir: Path) -> list[dict[str, Any]]:
    pasted_dir = output_dir / "_template_pasted_preview"
    prediction_dir = output_dir / "_template_prediction_preview"

    root_map: dict[str, dict[str, Any]] = {}
    try:
        for file_path in sorted([p for p in output_dir.iterdir() if p.is_file()]):
            suffix = file_path.suffix.lower()
            if suffix not in {".json", ".xml"}:
                continue
            row = root_map.setdefault(file_path.stem, {})
            row[f"{suffix[1:]}_path"] = _relative_user_path(username, file_path)
            if suffix == ".json":
                image_name, image_path = _read_output_result_json_meta(file_path)
                row["image_name"] = image_name
                if image_path:
                    row["image_path"] = image_path
    except Exception:
        root_map = {}

    pasted_map: dict[str, tuple[str | None, str | None]] = {}
    prediction_map: dict[str, tuple[str | None, str | None]] = {}

    if pasted_dir.exists() and pasted_dir.is_dir():
        for file_path in sorted([p for p in pasted_dir.iterdir() if p.is_file()]):
            if file_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
                continue
            pasted_map[file_path.stem] = (file_path.name, _relative_user_path(username, file_path))

    if prediction_dir.exists() and prediction_dir.is_dir():
        for file_path in sorted([p for p in prediction_dir.iterdir() if p.is_file()]):
            if file_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
                continue
            prediction_map[file_path.stem] = (file_path.name, _relative_user_path(username, file_path))

    if not root_map and not pasted_map and not prediction_map:
        return []

    results: list[dict[str, Any]] = []
    all_stems = sorted(set(root_map.keys()) | set(pasted_map.keys()) | set(prediction_map.keys()))
    for stem in all_stems:
        base = dict(root_map.get(stem) or {})
        pasted_name, pasted_rel = pasted_map.get(stem, (None, None))
        pred_name, pred_rel = prediction_map.get(stem, (None, None))
        image_name = str(base.get("image_name") or pasted_name or pred_name or stem).strip() or stem
        item = {
            **base,
            "image_name": image_name,
        }
        if pasted_rel:
            item["pasted_preview_path"] = pasted_rel
        if pred_rel:
            item["prediction_preview_path"] = pred_rel
        results.append(item)
    return results


def _build_legacy_job_payload(username: str, output_dir: Path) -> dict[str, Any] | None:
    if not output_dir.exists() or not output_dir.is_dir():
        return None

    has_any_file = any(p.is_file() for p in output_dir.rglob("*"))
    if not has_any_file:
        return None

    job_type = _infer_job_type_from_output_dir(output_dir.name)
    processed_images = _count_root_annotation_stems(output_dir)
    results = _discover_output_results(username, output_dir)
    if processed_images <= 0 and results:
        processed_images = len(results)
    if processed_images <= 0:
        processed_images = sum(1 for p in output_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".xml", ".json"})

    created_dt = _mtime_to_datetime(output_dir) or datetime.utcnow()
    return {
        "job_id": f"legacy_{output_dir.name}",
        "job_type": job_type,
        "owner": username,
        "image_dir": None,
        "conf": None,
        "status": "completed",
        "message": "Recovered from existing output directory",
        "progress": 100.0,
        "total_images": processed_images,
        "processed_images": processed_images,
        "skipped_images": 0,
        "failed_images": 0,
        "current_image": None,
        "output_dir": _relative_user_path(username, output_dir),
        "created_at": created_dt,
        "started_at": created_dt,
        "finished_at": created_dt,
        "error": None,
        "last_event_id": 1,
        "results": results,
    }


def _discover_legacy_job_payloads(username: str, existing_ids: set[str]) -> dict[str, dict[str, Any]]:
    outputs_root = _resolve_user_path(username, "outputs", must_exist=False, expect_dir=True)
    if not outputs_root.exists() or not outputs_root.is_dir():
        return {}

    payloads: dict[str, dict[str, Any]] = {}
    output_dirs = sorted(
        [p for p in outputs_root.iterdir() if p.is_dir()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for output_dir in output_dirs:
        legacy_id = f"legacy_{output_dir.name}"
        if legacy_id in existing_ids:
            continue
        payload = _build_legacy_job_payload(username, output_dir)
        if payload is None:
            continue
        payloads[legacy_id] = payload
    return payloads


def _repair_stale_history_payloads(username: str, items: dict[str, dict[str, Any]]) -> bool:
    changed = False
    interrupted_at = datetime.utcnow()
    transitional_statuses = {"queued", "running", "cancelling", "cleaning"}

    for job_id, raw_item in items.items():
        if not isinstance(raw_item, dict):
            continue
        if job_manager.get_job(job_id, owner=username) is not None:
            continue

        status = str(raw_item.get("status") or "").strip().lower()
        if status not in transitional_statuses:
            continue

        processed = max(0, int(raw_item.get("processed_images") or 0))
        total = max(0, int(raw_item.get("total_images") or 0))
        progress = float(raw_item.get("progress") or 0.0)
        if total > 0:
            progress = max(progress, min(100.0, (processed / total) * 100.0))

        if status == "queued":
            message = "Queued job was lost after server restart"
        elif status == "cleaning":
            message = "Preview refresh interrupted by server restart"
        else:
            message = "Job interrupted by server restart"

        raw_item["status"] = "failed"
        raw_item["message"] = message
        raw_item["progress"] = max(0.0, min(100.0, progress))
        raw_item["current_image"] = None
        raw_item["cancel_requested"] = False
        raw_item["finished_at"] = raw_item.get("finished_at") or interrupted_at
        raw_item["error"] = str(raw_item.get("error") or message)
        changed = True

    return changed


def _backfill_job_history_from_outputs(username: str) -> None:
    marker = _job_history_backfill_marker(username)
    with job_history_lock:
        items = _load_job_history_map(username)
        changed = _repair_stale_history_payloads(username, items)

        if not marker.exists():
            discovered = _discover_legacy_job_payloads(username, set(items.keys()))
            if discovered:
                items.update(discovered)
                changed = True
            marker.write_text("ok\n", encoding="utf-8")

        if changed:
            _save_job_history_map(username, items)


def _parse_datetime_value(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = f"{text[:-1]}+00:00"
        try:
            parsed = datetime.fromisoformat(text)
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
        except ValueError:
            return None
    return None


def _load_job_history_map(username: str) -> dict[str, dict[str, Any]]:
    history_file = _job_history_file(username)
    if not history_file.exists():
        return {}
    try:
        payload = json.loads(history_file.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(payload, list):
        return {}

    items: dict[str, dict[str, Any]] = {}
    for raw in payload:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        job_id = str(item.get("job_id") or "").strip()
        if not job_id:
            continue
        owner = str(item.get("owner") or "").strip() or username
        if owner != username:
            continue
        item["owner"] = username
        items[job_id] = item
    return items


def _history_sort_key(item: dict[str, Any]) -> str:
    value = item.get("created_at")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return ""


def _save_job_history_map(username: str, items: dict[str, dict[str, Any]]) -> None:
    history_file = _job_history_file(username)
    serializable = [jsonable_encoder(item) for item in items.values()]
    serializable.sort(key=_history_sort_key, reverse=True)
    history_file.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")


def _upsert_job_history_payload(username: str, payload: dict[str, Any]) -> None:
    job_id = str(payload.get("job_id") or "").strip()
    if not job_id:
        return
    with job_history_lock:
        items = _load_job_history_map(username)
        items[job_id] = jsonable_encoder(payload)
        _save_job_history_map(username, items)


def _remove_job_history_payload(username: str, job_id: str) -> dict[str, Any] | None:
    with job_history_lock:
        items = _load_job_history_map(username)
        removed = items.pop(job_id, None)
        if removed is None:
            return None
        _save_job_history_map(username, items)
        return removed


def _get_job_history_payload(username: str, job_id: str) -> dict[str, Any] | None:
    with job_history_lock:
        return _load_job_history_map(username).get(job_id)


def _list_job_history_payloads(username: str) -> list[dict[str, Any]]:
    with job_history_lock:
        items = list(_load_job_history_map(username).values())
    items.sort(key=_history_sort_key, reverse=True)
    return items


def _ensure_job_payload_result_previews(username: str, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    data = dict(payload) if isinstance(payload, dict) else {}
    results = data.get("results")
    if not isinstance(results, list) or not results:
        return data, False

    output_dir_raw = str(data.get("output_dir") or "").strip()
    if not output_dir_raw:
        return data, False

    try:
        output_dir = _resolve_user_path(username, output_dir_raw, must_exist=True, expect_dir=True)
    except HTTPException:
        return data, False

    updated_results = list(results)
    preview_version = int(datetime.utcnow().timestamp() * 1000)
    changed = False
    for idx, raw_item in enumerate(updated_results):
        if not isinstance(raw_item, dict):
            continue

        has_preview = False
        raw_preview_path = str(raw_item.get("prediction_preview_path") or "").strip()
        if raw_preview_path:
            try:
                preview_path = _resolve_user_path(username, raw_preview_path, must_exist=True, expect_dir=False)
                has_preview = preview_path.exists() and preview_path.is_file()
            except HTTPException:
                has_preview = False
        if has_preview:
            continue

        item, ok = _refresh_single_job_result_preview(
            username,
            output_dir,
            raw_item,
            preview_version=preview_version,
        )
        updated_results[idx] = item
        if ok:
            changed = True

    if changed:
        data["results"] = updated_results
    return data, changed


def _job_payload_to_response(payload: dict[str, Any]) -> JobStateResponse | None:
    try:
        data = dict(payload)
        data["job_id"] = str(data.get("job_id") or "").strip()
        data["job_type"] = str(data.get("job_type") or "unknown").strip() or "unknown"
        data["owner"] = str(data.get("owner") or "").strip()
        image_dir_value = data.get("image_dir")
        data["image_dir"] = str(image_dir_value).strip() if image_dir_value is not None and image_dir_value != "" else None
        conf_value = data.get("conf")
        try:
            data["conf"] = float(conf_value) if conf_value is not None and conf_value != "" else None
        except (TypeError, ValueError):
            data["conf"] = None
        data["status"] = str(data.get("status") or "queued").strip() or "queued"
        data["message"] = str(data.get("message") or "").strip() or "Job queued"
        data["progress"] = float(data.get("progress") or 0.0)
        data["total_images"] = int(data.get("total_images") or 0)
        data["processed_images"] = int(data.get("processed_images") or 0)
        data["skipped_images"] = int(data.get("skipped_images") or 0)
        data["failed_images"] = int(data.get("failed_images") or 0)
        data["last_event_id"] = int(data.get("last_event_id") or 0)
        data["current_image"] = data.get("current_image")
        data["output_dir"] = data.get("output_dir")
        data["error"] = data.get("error")
        data["results"] = data.get("results") if isinstance(data.get("results"), list) else []
        data["created_at"] = _parse_datetime_value(data.get("created_at")) or datetime.utcnow()
        data["started_at"] = _parse_datetime_value(data.get("started_at"))
        data["finished_at"] = _parse_datetime_value(data.get("finished_at"))

        if not data["job_id"] or not data["owner"]:
            return None
        return JobStateResponse(**data)
    except Exception:
        return None


def _persist_job_snapshot(job_id: str) -> None:
    job = job_manager.get_job(job_id)
    if job is None:
        return
    _upsert_job_history_payload(job.owner, job.to_dict())


_JOB_FIELD_MISSING = object()


def _set_job_fields(
    username: str,
    job_id: str,
    *,
    status: Any = _JOB_FIELD_MISSING,
    message: Any = _JOB_FIELD_MISSING,
    current_image: Any = _JOB_FIELD_MISSING,
    processed_images: Any = _JOB_FIELD_MISSING,
    total_images: Any = _JOB_FIELD_MISSING,
    skipped_images: Any = _JOB_FIELD_MISSING,
    failed_images: Any = _JOB_FIELD_MISSING,
    progress: Any = _JOB_FIELD_MISSING,
    error: Any = _JOB_FIELD_MISSING,
    finished_at: Any = _JOB_FIELD_MISSING,
    started_at: Any = _JOB_FIELD_MISSING,
    cancel_requested: Any = _JOB_FIELD_MISSING,
) -> JobStateResponse:
    runtime_job = job_manager.get_job(job_id, owner=username)
    update_kwargs = {}
    payload_updates = {}
    for key, value in {
        "status": status,
        "message": message,
        "current_image": current_image,
        "processed_images": processed_images,
        "total_images": total_images,
        "skipped_images": skipped_images,
        "failed_images": failed_images,
        "progress": progress,
        "error": error,
        "finished_at": finished_at,
        "started_at": started_at,
        "cancel_requested": cancel_requested,
    }.items():
        if value is _JOB_FIELD_MISSING:
            continue
        update_kwargs[key] = value
        payload_updates[key] = value

    if runtime_job is not None:
        job_manager.update_job(job_id, **update_kwargs)
        _persist_job_snapshot(job_id)
        return _job_response(job_id, username)

    history_payload = _get_job_history_payload(username, job_id)
    if history_payload is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}")

    next_payload = dict(history_payload)
    next_payload.update(payload_updates)
    _upsert_job_history_payload(username, next_payload)
    return _job_response(job_id, username)


def _manual_task_job_state(job_id: str, username: str) -> tuple[JobStateResponse, Path, dict[str, Any]]:
    job = _job_response(job_id, username)
    if job.job_type != "manual_annotation":
        raise HTTPException(status_code=400, detail="Job is not a manual annotation task")
    if not job.output_dir:
        raise HTTPException(status_code=400, detail="Manual annotation task has no output directory")
    output_dir = _resolve_user_path(username, job.output_dir, must_exist=True, expect_dir=True)
    session = _read_manual_task_state(output_dir)
    return job, output_dir, session


def _find_active_manual_annotation_task(username: str) -> JobStateResponse | None:
    merged: dict[str, dict[str, Any]] = {}
    for item in _list_job_history_payloads(username):
        job_id = str(item.get("job_id") or "").strip()
        if job_id:
            merged[job_id] = item
    for item in job_manager.list_jobs(owner=username):
        job_id = str(item.get("job_id") or "").strip()
        if job_id:
            merged[job_id] = item

    candidates: list[JobStateResponse] = []
    for payload in merged.values():
        parsed = _job_payload_to_response(payload)
        if parsed is None:
            continue
        if parsed.job_type != "manual_annotation" or parsed.status != "annotating":
            continue
        candidates.append(parsed)
    if not candidates:
        return None
    candidates.sort(key=lambda item: item.created_at, reverse=True)
    return candidates[0]


def _collect_images_with_fallback(
    image_dir: str | Path,
    recursive: bool,
    image_extensions: list[str] | None,
) -> tuple[list[Path], bool]:
    images = collect_images(image_dir, recursive, image_extensions)
    used_recursive = bool(recursive)
    if not images and not recursive:
        images = collect_images(image_dir, True, image_extensions)
        used_recursive = True
    return images, used_recursive


def _pick_default_uploaded_image_dir(extract_dir: Path) -> Path:
    # Prefer top-level files. If zip wraps everything in one folder, return that child folder.
    top_level_images = collect_images(extract_dir, False, None)
    if top_level_images:
        return extract_dir

    child_dirs = sorted([p for p in extract_dir.iterdir() if p.is_dir()])
    if len(child_dirs) == 1 and collect_images(child_dirs[0], True, None):
        return child_dirs[0]
    return extract_dir


def _mtime_to_datetime(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime)
    except Exception:
        return None


def _is_safe_resource_name(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+", name))


def _list_user_datasets(username: str) -> list[StoredDatasetResponse]:
    datasets_root = _resolve_user_path(username, "datasets", must_exist=True, expect_dir=True)
    items: list[StoredDatasetResponse] = []
    for dataset_dir in sorted([p for p in datasets_root.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True):
        files_dir = dataset_dir / "files"
        if not files_dir.exists() or not files_dir.is_dir():
            continue
        try:
            preferred_dir = _pick_default_uploaded_image_dir(files_dir)
            total_images = len(collect_images(files_dir, True, None))
            rel_image_dir = _relative_user_path(username, preferred_dir)
        except Exception:
            continue
        items.append(
            StoredDatasetResponse(
                dataset_id=dataset_dir.name,
                image_dir=rel_image_dir,
                total_images=total_images,
                uploaded_at=_mtime_to_datetime(dataset_dir),
                has_source_zip=(dataset_dir / "source.zip").exists(),
            )
        )
    return items


def _list_user_assets(username: str, category: str | None = None) -> list[StoredAssetResponse]:
    uploads_root = _resolve_user_path(username, "tmp/uploads", expect_dir=True, create_dir=True)
    categories = [category] if category else ["template_reference", "template_patch"]
    items: list[StoredAssetResponse] = []
    for cat in categories:
        cat_slug = _safe_slug(cat or "")
        cat_dir = uploads_root / cat_slug
        if not cat_dir.exists() or not cat_dir.is_dir():
            continue
        for file_path in sorted([p for p in cat_dir.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True):
            if file_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
                continue
            items.append(
                StoredAssetResponse(
                    category=cat_slug,
                    path=_relative_user_path(username, file_path),
                    filename=file_path.name,
                    uploaded_at=_mtime_to_datetime(file_path),
                )
            )
    return items


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/model/status", response_model=ModelStatusResponse)
def model_status(_current_user: str = Depends(get_current_user)) -> ModelStatusResponse:
    status = SAM3SegmentationAPI.get_shared_model_status(DEFAULT_MODEL_PATH)
    return ModelStatusResponse(**status)


@app.get("/api/auth/me", response_model=AuthInfoResponse)
def auth_me(current_user: str = Depends(get_current_user)) -> AuthInfoResponse:
    return AuthInfoResponse(username=current_user)


@app.get("/api/storage/datasets", response_model=list[StoredDatasetResponse])
def list_storage_datasets(current_user: str = Depends(get_current_user)) -> list[StoredDatasetResponse]:
    return _list_user_datasets(current_user)


@app.delete("/api/storage/datasets/{dataset_id}")
def delete_storage_dataset(dataset_id: str, current_user: str = Depends(get_current_user)) -> dict[str, str]:
    dataset_name = str(dataset_id or "").strip()
    if not _is_safe_resource_name(dataset_name):
        raise HTTPException(status_code=400, detail=f"Invalid dataset_id: {dataset_id}")
    dataset_dir = _resolve_user_path(current_user, f"datasets/{dataset_name}", must_exist=True, expect_dir=True)
    shutil.rmtree(dataset_dir, ignore_errors=True)
    return {"status": "ok", "dataset_id": dataset_name}


@app.get("/api/storage/datasets/{dataset_id}/images")
def list_dataset_images(
    dataset_id: str,
    recursive: bool = True,
    limit: int = 50,
    current_user: str = Depends(get_current_user),
) -> list[dict[str, str]]:
    dataset_name = str(dataset_id or "").strip()
    if not _is_safe_resource_name(dataset_name):
        raise HTTPException(status_code=400, detail=f"Invalid dataset_id: {dataset_id}")
    try:
        dataset_dir = _resolve_user_path(current_user, f"datasets/{dataset_name}", must_exist=True, expect_dir=True)
        files_dir = dataset_dir / "files"
        if not files_dir.exists() or not files_dir.is_dir():
            return []

        preferred_dir = _pick_default_uploaded_image_dir(files_dir)
        images = collect_images(preferred_dir, bool(recursive), None)

        max_count = 50 if limit is None else int(limit)
        if max_count > 0:
            images = images[:max_count]

        results = []
        for p in images:
            results.append({
                "filename": p.name,
                "path": _relative_user_path(current_user, p)
            })
        return results
    except HTTPException:
        return []


@app.get("/api/manual/images", response_model=ManualImageListResponse)
def list_manual_images(
    image_dir: str,
    recursive: bool = True,
    current_user: str = Depends(get_current_user),
) -> ManualImageListResponse:
    resolved_dir = _resolve_input_image_dir(current_user, image_dir)
    images = collect_images(resolved_dir, bool(recursive), None)
    items = [
        ManualImageItem(
            path=_relative_user_path(current_user, p),
            filename=p.name,
        )
        for p in images
    ]
    return ManualImageListResponse(
        image_dir=_relative_user_path(current_user, resolved_dir),
        total_images=len(items),
        images=items,
    )


@app.get("/api/storage/assets", response_model=list[StoredAssetResponse])
def list_storage_assets(
    category: str | None = None,
    current_user: str = Depends(get_current_user),
) -> list[StoredAssetResponse]:
    return _list_user_assets(current_user, category=category)


@app.delete("/api/storage/assets")
def delete_storage_asset(path: str, current_user: str = Depends(get_current_user)) -> dict[str, str]:
    uploads_root = _resolve_user_path(current_user, "tmp/uploads", expect_dir=True, create_dir=True)
    target = _resolve_user_path(current_user, path, must_exist=True, expect_dir=False)
    if not _is_within(target, uploads_root):
        raise HTTPException(status_code=403, detail="Only uploaded assets in tmp/uploads can be deleted")
    if target.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"unsupported image extension: {target.suffix.lower()}")
    _safe_remove_file(target)
    return {"status": "ok", "path": path}


@app.post("/api/datasets/upload_zip", response_model=DatasetUploadResponse)
async def upload_dataset_zip(
    dataset_zip: UploadFile = File(...),
    dataset_name: str | None = Form(None),
    current_user: str = Depends(get_current_user),
) -> DatasetUploadResponse:
    filename = dataset_zip.filename or "dataset.zip"
    if Path(filename).suffix.lower() != ".zip":
        raise HTTPException(status_code=400, detail="Only .zip files are supported")

    user_root = _user_root(current_user)
    prefix = _safe_slug(dataset_name or Path(filename).stem)
    dataset_id = f"{prefix}_{uuid4().hex[:8]}"
    dataset_root = (user_root / "datasets" / dataset_id).resolve()
    extract_dir = dataset_root / "files"
    zip_path = dataset_root / "source.zip"

    extract_dir.mkdir(parents=True, exist_ok=True)

    with open(zip_path, "wb") as f:
        while True:
            chunk = await dataset_zip.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)

    try:
        await asyncio.to_thread(_extract_zip_safely, zip_path, extract_dir)
        images = await asyncio.to_thread(collect_images, extract_dir, True, None)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Zip extraction failed: {exc}") from exc

    if not images:
        raise HTTPException(status_code=400, detail="No supported images found in uploaded zip")

    preferred_dir = await asyncio.to_thread(_pick_default_uploaded_image_dir, extract_dir)
    rel_image_dir = _relative_user_path(current_user, preferred_dir)
    return DatasetUploadResponse(
        dataset_id=dataset_id,
        image_dir=rel_image_dir,
        extracted_dir=str(extract_dir),
        total_images=len(images),
    )


@app.post("/api/files/upload_image", response_model=UploadedImageResponse)
async def upload_image_file(
    image: UploadFile = File(...),
    category: str = Form("generic"),
    current_user: str = Depends(get_current_user),
) -> UploadedImageResponse:
    filename = image.filename or "upload.png"
    suffix = Path(filename).suffix.lower()
    if suffix not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {suffix}")

    category_slug = _safe_slug(category or "generic")
    upload_dir = _resolve_user_path(current_user, f"tmp/uploads/{category_slug}", expect_dir=True, create_dir=True)
    stem = _safe_slug(Path(filename).stem or "upload")
    saved_name = f"{stem}_{uuid4().hex[:8]}{suffix}"
    target = upload_dir / saved_name

    with open(target, "wb") as f:
        while True:
            chunk = await image.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)

    return UploadedImageResponse(
        path=_relative_user_path(current_user, target),
        absolute_path=str(target),
        filename=saved_name,
    )


@app.post("/api/jobs/manual-annotation", response_model=ManualAnnotationTaskCreateResponse)
async def create_manual_annotation_task(
    request: ManualAnnotationTaskCreateRequest,
    current_user: str = Depends(get_current_user),
) -> ManualAnnotationTaskCreateResponse:
    active_task = _find_active_manual_annotation_task(current_user)
    if active_task is not None:
        raise HTTPException(status_code=400, detail=f"Active manual annotation task exists: {active_task.job_id}")

    raw_dirs = [str(item or "").strip() for item in request.image_dirs]
    image_dirs = [item for item in raw_dirs if item]
    if not image_dirs:
        raise HTTPException(status_code=400, detail="image_dirs must not be empty")

    images, ordered_dirs = _collect_manual_task_images(current_user, image_dirs, bool(request.recursive))
    if not images:
        raise HTTPException(status_code=400, detail="No images found in selected datasets")

    output_dir = _resolve_output_dir(current_user, None, fallback_name=f"manual_annotation_{uuid4().hex[:8]}")
    output_dir_rel = _relative_user_path(current_user, output_dir)
    primary_dir = ordered_dirs[0] if ordered_dirs else None
    job = job_manager.create_job(
        job_type="manual_annotation",
        output_dir=output_dir_rel,
        owner=current_user,
        image_dir=primary_dir,
        conf=None,
    )
    first_image_name = images[0].filename if images else None
    job_manager.mark_annotating(
        job.job_id,
        total_images=len(images),
        processed_images=0,
        progress=0.0,
        message=f"Annotating 0/{len(images)} images",
        current_image=first_image_name,
    )
    _write_manual_task_state(
        output_dir,
        {
            "job_id": job.job_id,
            "image_dirs": ordered_dirs,
            "recursive": bool(request.recursive),
            "images": [item.dict() for item in images],
            "completed_images": [],
        },
    )
    _persist_job_snapshot(job.job_id)
    return ManualAnnotationTaskCreateResponse(
        job_id=job.job_id,
        status="annotating",
        output_dir=output_dir_rel,
        total_images=len(images),
        images=images,
    )


@app.get("/api/jobs/{job_id}/manual-state", response_model=ManualAnnotationTaskStateResponse)
def get_manual_annotation_task_state(job_id: str, current_user: str = Depends(get_current_user)) -> ManualAnnotationTaskStateResponse:
    job, _output_dir, session = _manual_task_job_state(job_id, current_user)
    images = [ManualImageItem(**item) for item in session.get("images") or [] if isinstance(item, dict)]
    image_dirs = [_normalize_path_text(item) for item in (session.get("image_dirs") or []) if _normalize_path_text(item)]
    completed_images = [
        _normalize_path_text(item)
        for item in (session.get("completed_images") or [])
        if _normalize_path_text(item)
    ]
    return ManualAnnotationTaskStateResponse(job=job, image_dirs=image_dirs, images=images, completed_images=completed_images)


@app.post("/api/jobs/{job_id}/manual-progress", response_model=JobStateResponse)
def sync_manual_annotation_task_progress(
    job_id: str,
    request: ManualAnnotationTaskProgressRequest,
    current_user: str = Depends(get_current_user),
) -> JobStateResponse:
    job, output_dir, session = _manual_task_job_state(job_id, current_user)
    if job.status != "annotating":
        return job

    image_path = _normalize_path_text(request.image_path)
    if not image_path:
        raise HTTPException(status_code=400, detail="image_path must not be empty")

    valid_images = {
        _normalize_path_text(item.get("path"))
        for item in (session.get("images") or [])
        if isinstance(item, dict)
    }
    if image_path not in valid_images:
        raise HTTPException(status_code=400, detail="image_path is not in this manual task")

    completed = {
        _normalize_path_text(item)
        for item in (session.get("completed_images") or [])
        if _normalize_path_text(item)
    }
    completed.add(image_path)
    session["completed_images"] = sorted(completed)
    _write_manual_task_state(output_dir, session)

    total = len(valid_images)
    processed = len(completed)
    progress = (processed * 100.0 / total) if total else 0.0
    current_image = Path(image_path).name
    return _set_job_fields(
        current_user,
        job_id,
        status="annotating",
        message=f"Annotating {processed}/{total} images",
        current_image=current_image,
        processed_images=processed,
        total_images=total,
        progress=progress,
        error=None,
        cancel_requested=False,
    )


@app.post("/api/jobs/{job_id}/manual-complete", response_model=JobStateResponse)
def complete_manual_annotation_task(job_id: str, current_user: str = Depends(get_current_user)) -> JobStateResponse:
    _job, output_dir, session = _manual_task_job_state(job_id, current_user)
    valid_images = {
        _normalize_path_text(item.get("path"))
        for item in (session.get("images") or [])
        if isinstance(item, dict)
    }
    completed = {
        _normalize_path_text(item)
        for item in (session.get("completed_images") or [])
        if _normalize_path_text(item)
    }
    session["completed_images"] = sorted(completed)
    _write_manual_task_state(output_dir, session)

    total = len(valid_images)
    processed = len(completed)
    return _set_job_fields(
        current_user,
        job_id,
        status="completed",
        message=f"Manual annotation completed ({processed}/{total})",
        current_image=None,
        processed_images=processed,
        total_images=total,
        progress=100.0,
        error=None,
        cancel_requested=False,
        finished_at=datetime.utcnow(),
    )


@app.post("/api/jobs/text", response_model=JobCreateResponse)
async def create_text_job(request: TextBatchRequest, current_user: str = Depends(get_current_user)) -> JobCreateResponse:
    request = _normalize_text_request(current_user, request)
    job = job_manager.create_job(
        job_type="text",
        output_dir=request.output_dir,
        owner=current_user,
        image_dir=request.image_dir,
        conf=float(request.conf),
    )
    await job_queue.put((job.job_id, "text", request))
    job_manager.update_job(job.job_id, message=f"Job queued (position: {job_queue.qsize()})")
    _persist_job_snapshot(job.job_id)
    return JobCreateResponse(job_id=job.job_id, status=job.status)


@app.post("/api/jobs/points", response_model=JobCreateResponse)
async def create_points_job(request: PointsBatchRequest, current_user: str = Depends(get_current_user)) -> JobCreateResponse:
    if not request.global_points and not request.points_file and not request.points_dir:
        raise HTTPException(
            status_code=400,
            detail="Provide one of: global_points, points_file, points_dir",
        )
    request = _normalize_points_request(current_user, request)
    job = job_manager.create_job(
        job_type="points",
        output_dir=request.output_dir,
        owner=current_user,
        image_dir=request.image_dir,
        conf=float(request.conf),
    )
    await job_queue.put((job.job_id, "points", request))
    job_manager.update_job(job.job_id, message=f"Job queued (position: {job_queue.qsize()})")
    _persist_job_snapshot(job.job_id)
    return JobCreateResponse(job_id=job.job_id, status=job.status)


@app.post("/api/jobs/template_visual", response_model=JobCreateResponse)
async def create_template_visual_job(
    request: TemplateVisualBatchRequest,
    current_user: str = Depends(get_current_user),
) -> JobCreateResponse:
    prompt_mode = str(request.template_prompt_mode or "stitch").strip().lower()
    if prompt_mode not in {"paste", "stitch"}:
        raise HTTPException(status_code=400, detail="template_prompt_mode must be one of: paste, stitch")
    request.template_prompt_mode = prompt_mode

    template_images = [str(v).strip() for v in (request.template_images or []) if str(v).strip()]
    request.template_images = template_images or None
    has_template_image = bool((request.template_image or "").strip())
    has_template_images = bool(template_images)
    has_reference = bool((request.reference_image or "").strip())
    has_bbox = request.example_bbox is not None

    if prompt_mode == "stitch":
        if not has_reference or not has_bbox:
            raise HTTPException(
                status_code=400,
                detail="stitch mode requires both reference_image and example_bbox",
            )
        if len(request.example_bbox or []) != 4:
            raise HTTPException(status_code=400, detail="example_bbox must contain 4 numbers: [x1, y1, x2, y2]")
    else:
        if not has_template_images and not has_template_image:
            if not has_reference or not has_bbox:
                raise HTTPException(
                    status_code=400,
                    detail="Provide template_image/template_images, or provide both reference_image and example_bbox",
                )
            if len(request.example_bbox or []) != 4:
                raise HTTPException(status_code=400, detail="example_bbox must contain 4 numbers: [x1, y1, x2, y2]")
        elif has_bbox and len(request.example_bbox or []) != 4:
            raise HTTPException(status_code=400, detail="example_bbox must contain 4 numbers: [x1, y1, x2, y2]")

    if request.paste_filter_iou < 0.0 or request.paste_filter_iou > 1.0:
        raise HTTPException(status_code=400, detail="paste_filter_iou must be in [0, 1]")

    request = _normalize_template_request(current_user, request)
    job = job_manager.create_job(
        job_type="template_visual",
        output_dir=request.output_dir,
        owner=current_user,
        image_dir=request.image_dir,
        conf=float(request.conf),
    )
    await job_queue.put((job.job_id, "template_visual", request))
    job_manager.update_job(job.job_id, message=f"Job queued (position: {job_queue.qsize()})")
    _persist_job_snapshot(job.job_id)
    return JobCreateResponse(job_id=job.job_id, status=job.status)


@app.post("/api/jobs/manual-segment-all", response_model=JobCreateResponse)
async def create_manual_segment_all_job(
    request: ManualSegmentAllRequest,
    current_user: str = Depends(get_current_user),
) -> JobCreateResponse:
    request = _normalize_manual_segment_all_request(current_user, request)
    source_path = Path(request.image_path)
    job = job_manager.create_job(
        job_type="manual_segment_all",
        output_dir=request.output_dir,
        owner=current_user,
        image_dir=str(request.image_dir or source_path.parent),
        conf=float(request.conf),
    )
    await job_queue.put((job.job_id, "manual_segment_all", request))
    job_manager.update_job(job.job_id, message=f"Job queued (position: {job_queue.qsize()})")
    _persist_job_snapshot(job.job_id)
    return JobCreateResponse(job_id=job.job_id, status=job.status)


@app.post("/api/oneshot/reference_preview", response_model=ReferencePreviewResponse)
async def oneshot_reference_preview(
    request: ReferencePreviewRequest,
    current_user: str = Depends(get_current_user),
) -> ReferencePreviewResponse:
    model_path = DEFAULT_MODEL_PATH
    if not model_path.exists():
        raise HTTPException(status_code=500, detail=f"Model not found: {model_path}. Put model at models/sam3.pt")

    generation_scope = str(request.generation_scope or "selected").strip().lower()
    if generation_scope not in {"selected", "all"}:
        raise HTTPException(status_code=400, detail="generation_scope must be one of: selected, all")

    reference_path = _resolve_user_path(current_user, request.reference_image, must_exist=True, expect_dir=False)
    if reference_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"unsupported image extension: {reference_path.suffix.lower()}")

    image_bgr = await asyncio.to_thread(cv2.imread, str(reference_path))
    if image_bgr is None:
        raise HTTPException(status_code=400, detail=f"Failed to read image: {reference_path}")
    ih, iw = image_bgr.shape[:2]
    if iw <= 1 or ih <= 1:
        raise HTTPException(status_code=400, detail="Invalid reference image size")

    if len(request.example_bbox or []) != 4:
        raise HTTPException(status_code=400, detail="example_bbox must contain 4 numbers: [x1, y1, x2, y2]")
    prompt_bbox = _clip_bbox_to_image([float(v) for v in (request.example_bbox or [])], iw, ih)
    if (prompt_bbox[2] - prompt_bbox[0]) < 2.0 or (prompt_bbox[3] - prompt_bbox[1]) < 2.0:
        raise HTTPException(status_code=400, detail="Bounding box is too small")

    preview_output = _resolve_user_path(current_user, "tmp/reference_preview", expect_dir=True, create_dir=True)
    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=preview_output,
        conf=float(request.conf),
        half=bool(request.half),
        save_visualization=False,
    )

    try:
        results = await asyncio.to_thread(api.predict_by_visual_example, source=reference_path, bbox=prompt_bbox)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    raw_instances = _extract_instances_from_result(results[0] if results else None)
    selected_instances = _select_preview_instances(
        raw_instances,
        prompt_bbox=prompt_bbox,
        generation_scope=generation_scope,
        max_instances=int(request.max_instances),
    )

    clipped_instances: list[dict[str, Any]] = []
    for inst in selected_instances:
        clipped_bbox = _clip_bbox_to_image([float(v) for v in inst.get("bbox_xyxy", [])[:4]], iw, ih)
        clipped_instances.append(
            {
                "id": int(inst.get("id") or 0),
                "bbox_xyxy": clipped_bbox,
                "score": float(inst.get("score") or 0.0),
                "segmentation": inst.get("segmentation") or [],
            }
        )

    saved_patch_assets: list[str] = []
    if request.save_to_patch_assets and clipped_instances:
        saved_patch_assets = await asyncio.to_thread(
            _save_instances_to_patch_assets,
            current_user,
            reference_path,
            image_bgr,
            clipped_instances,
            request.patch_prefix,
        )

    return ReferencePreviewResponse(
        reference_image=request.reference_image,
        reference_path=_relative_user_path(current_user, reference_path),
        example_bbox_xyxy=prompt_bbox,
        generation_scope=generation_scope,
        num_instances=len(clipped_instances),
        instances=clipped_instances,
        saved_patch_assets=saved_patch_assets,
    )


@app.post("/api/oneshot/visual", response_model=OneShotVisualResponse)
async def oneshot_visual_prompt(
    image: UploadFile = File(...),
    x1: float = Form(...),
    y1: float = Form(...),
    x2: float = Form(...),
    y2: float = Form(...),
    output_dir: str | None = Form(None),
    conf: float = Form(0.25),
    half: str | bool = Form(True),
    save_visualization: str | bool = Form(False),
    prompt_label: str = Form("object"),
    current_user: str = Depends(get_current_user),
) -> OneShotVisualResponse:
    model_path = DEFAULT_MODEL_PATH
    if not model_path.exists():
        raise HTTPException(status_code=500, detail=f"Model not found: {model_path}. Put model at models/sam3.pt")

    suffix = Path(image.filename or "upload.png").suffix.lower()
    if not suffix:
        suffix = ".png"
    if suffix not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {suffix}")

    file_bytes = await image.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image is empty")

    bbox = [float(min(x1, x2)), float(min(y1, y2)), float(max(x1, x2)), float(max(y1, y2))]
    if bbox[2] - bbox[0] < 2 or bbox[3] - bbox[1] < 2:
        raise HTTPException(status_code=400, detail="Bounding box is too small")
    if not 0.0 <= conf <= 1.0:
        raise HTTPException(status_code=400, detail="conf must be in [0, 1]")

    target_output_dir = _resolve_output_dir(current_user, None, fallback_name=f"oneshot_{uuid4().hex[:8]}")
    upload_dir = target_output_dir / "_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    file_stem = Path(image.filename or "upload").stem
    unique_name = f"{file_stem}_{uuid4().hex[:8]}{suffix}"
    source_path = upload_dir / unique_name
    await asyncio.to_thread(source_path.write_bytes, file_bytes)

    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=target_output_dir,
        conf=float(conf),
        half=_parse_bool_form(half),
        save_visualization=_parse_bool_form(save_visualization),
    )

    def _run_visual_prompt() -> tuple[list, list, dict]:
        results = api.predict_by_visual_example(source=source_path, bbox=bbox)
        if not results:
            raise ValueError("No instances found. Try lowering conf or drawing a tighter example box.")
        saved_items = api.save_annotations(
            results=results,
            source=source_path,
            default_label=prompt_label or "object",
            force_default_label=True,
            output_stem=f"{Path(unique_name).stem}_visual",
            meta={
                "prompt_type": "visual_example_bbox",
                "example_bbox_xyxy": bbox,
            },
        )
        if not saved_items:
            raise ValueError("Failed to save annotations")
        with open(saved_items[0].json_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        return results, saved_items, payload

    try:
        _, saved_items, payload = await asyncio.to_thread(_run_visual_prompt)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    saved = saved_items[0]
    image_info = payload.get("image", {})
    annotations = payload.get("annotations", [])
    return OneShotVisualResponse(
        source_image=Path(source_path).name,
        source_path=str(source_path),
        output_dir=str(target_output_dir),
        example_bbox_xyxy=bbox,
        num_instances=len(annotations),
        xml_path=str(saved.xml_path),
        json_path=str(saved.json_path),
        annotations=annotations,
        image_width=int(image_info.get("width") or 0),
        image_height=int(image_info.get("height") or 0),
    )


@app.post("/api/manual/visual-segment", response_model=ManualVisualSegmentResponse)
async def manual_visual_segment(
    request: ManualVisualSegmentRequest,
    current_user: str = Depends(get_current_user),
) -> ManualVisualSegmentResponse:
    model_path = DEFAULT_MODEL_PATH
    if not model_path.exists():
        raise HTTPException(status_code=500, detail=f"Model not found: {model_path}. Put model at models/sam3.pt")

    source_path = _resolve_user_path(current_user, request.image_path, must_exist=True, expect_dir=False)
    if source_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {source_path.suffix.lower()}")

    image_bgr = await asyncio.to_thread(cv2.imread, str(source_path))
    if image_bgr is None:
        raise HTTPException(status_code=400, detail=f"Failed to read image: {source_path}")
    ih, iw = image_bgr.shape[:2]
    if iw <= 1 or ih <= 1:
        raise HTTPException(status_code=400, detail="Invalid source image size")

    has_bbox = len(request.example_bbox or []) == 4
    has_points = bool(request.points)
    if not has_bbox and not has_points:
        raise HTTPException(status_code=400, detail="Provide either example_bbox or points")

    prompt_bbox: list[float] = []
    prompt_points: list[list[float]] = []
    prompt_labels: list[int] = []

    if has_bbox:
        prompt_bbox = _clip_bbox_to_image([float(v) for v in (request.example_bbox or [])], iw, ih)
        if (prompt_bbox[2] - prompt_bbox[0]) < 2.0 or (prompt_bbox[3] - prompt_bbox[1]) < 2.0:
            raise HTTPException(status_code=400, detail="Bounding box is too small")

    if has_points:
        raw_points = request.points or []
        for point in raw_points:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                raise HTTPException(status_code=400, detail="Each point must be [x, y]")
            x = min(max(float(point[0]), 0.0), float(max(iw - 1, 0)))
            y = min(max(float(point[1]), 0.0), float(max(ih - 1, 0)))
            prompt_points.append([x, y])
        prompt_labels = [int(v) for v in (request.labels or [])]
        if prompt_labels and len(prompt_labels) != len(prompt_points):
            raise HTTPException(status_code=400, detail="labels length must match points length")
        if not prompt_labels:
            prompt_labels = [1] * len(prompt_points)
        if any(v not in (0, 1) for v in prompt_labels):
            raise HTTPException(status_code=400, detail="Point labels must be 0 or 1")

    target_output_dir = _resolve_manual_output_dir(current_user, request.output_dir)
    default_label = str(request.prompt_label or "object").strip() or "object"

    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=target_output_dir,
        conf=float(request.conf),
        half=bool(request.half),
        save_visualization=bool(request.save_visualization),
    )
    try:
        if prompt_points:
            results = await asyncio.to_thread(
                api.predict_by_points,
                source=source_path,
                points=prompt_points,
                labels=prompt_labels,
            )
        else:
            # Manual bbox mode must segment only the boxed target, not similar objects across image.
            results = await asyncio.to_thread(api.predict_by_bboxes, source=source_path, bboxes=prompt_bbox)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    raw_instances = _extract_instances_from_result(results[0] if results else None)
    if prompt_points:
        selected_instances = _select_point_prompt_instances(
            raw_instances,
            prompt_points=prompt_points,
            prompt_labels=prompt_labels,
            max_instances=1,
        )
    elif prompt_bbox:
        selected_instances = _select_preview_instances(
            raw_instances,
            prompt_bbox=prompt_bbox,
            generation_scope="selected",
            max_instances=1,
        )
    else:
        selected_instances = sorted(raw_instances, key=lambda it: float(it.get("score") or 0.0), reverse=True)[:1]
    if not selected_instances and raw_instances:
        selected_instances = sorted(raw_instances, key=lambda it: float(it.get("score") or 0.0), reverse=True)[:1]
    seeded_instances = [{**inst, "label": default_label} for inst in selected_instances]
    annotations = _sanitize_manual_annotations(seeded_instances, iw, ih, default_label=default_label)
    annotations = annotations[:1]

    xml_path, json_path = _write_manual_annotation_files(
        current_user,
        source_path=source_path,
        output_dir=target_output_dir,
        image_width=iw,
        image_height=ih,
        annotations=annotations,
        meta={
            "prompt_type": "manual_points" if prompt_points else "manual_single_bbox",
            "example_bbox_xyxy": prompt_bbox,
            "prompt_points": prompt_points,
            "prompt_labels": prompt_labels,
            "conf": float(request.conf),
        },
        preferred_json_path=request.json_path,
    )

    return ManualVisualSegmentResponse(
        image_path=_relative_user_path(current_user, source_path),
        image_name=source_path.name,
        output_dir=_relative_user_path(current_user, target_output_dir),
        example_bbox_xyxy=prompt_bbox,
        prompt_points=prompt_points,
        prompt_labels=prompt_labels,
        num_instances=len(annotations),
        xml_path=_relative_user_path(current_user, xml_path),
        json_path=_relative_user_path(current_user, json_path),
        annotations=annotations,
        image_width=int(iw),
        image_height=int(ih),
    )


@app.post("/api/manual/segment-all", response_model=ManualAnnotationSaveResponse)
async def manual_segment_all(
    request: ManualSegmentAllRequest,
    current_user: str = Depends(get_current_user),
) -> ManualAnnotationSaveResponse:
    try:
        result = await asyncio.to_thread(_manual_segment_all_sync, current_user, request)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return ManualAnnotationSaveResponse(
        image_path=_relative_user_path(current_user, result["image_path"]),
        image_name=result["image_name"],
        output_dir=_relative_user_path(current_user, result["output_dir"]),
        num_instances=int(result["num_instances"]),
        xml_path=_relative_user_path(current_user, result["xml_path"]),
        json_path=_relative_user_path(current_user, result["json_path"]),
        annotations=result["annotations"],
        image_width=int(result["image_width"]),
        image_height=int(result["image_height"]),
    )


@app.post("/api/manual/load-result", response_model=ManualResultLoadResponse)
async def manual_load_result(
    request: ManualResultLoadRequest,
    current_user: str = Depends(get_current_user),
) -> ManualResultLoadResponse:
    source_path = _resolve_user_path(current_user, request.image_path, must_exist=True, expect_dir=False)
    if source_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {source_path.suffix.lower()}")

    image_bgr = await asyncio.to_thread(cv2.imread, str(source_path))
    if image_bgr is None:
        raise HTTPException(status_code=400, detail=f"Failed to read image: {source_path}")
    ih, iw = image_bgr.shape[:2]
    if iw <= 1 or ih <= 1:
        raise HTTPException(status_code=400, detail="Invalid source image size")

    target_output_dir = _resolve_manual_output_dir(current_user, request.output_dir)
    default_label = str(request.prompt_label or "object").strip() or "object"

    raw_annotations: list[dict[str, Any]] = []
    json_candidate = _find_existing_manual_annotation_json(
        current_user,
        source_path,
        target_output_dir,
        preferred_json_path=request.json_path,
    )

    response_xml_path: Path | None = None
    response_json_path: Path | None = None
    if json_candidate is not None:
        if json_candidate.suffix.lower() != ".json":
            raise HTTPException(status_code=400, detail=f"Expected json annotation file: {json_candidate.name}")
        try:
            raw = await asyncio.to_thread(json_candidate.read_text, encoding="utf-8")
            parsed = json.loads(raw)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Failed to read annotation json: {exc}") from exc
        raw_annotations = _extract_annotations_from_json_payload(parsed)
        response_json_path = json_candidate
        response_xml_path = json_candidate.with_suffix(".xml")
    else:
        response_xml_path, response_json_path = _resolve_manual_annotation_paths(
            current_user,
            source_path,
            target_output_dir,
            preferred_json_path=request.json_path,
        )

    annotations = _sanitize_manual_annotations(raw_annotations, iw, ih, default_label=default_label)

    return ManualResultLoadResponse(
        image_path=_relative_user_path(current_user, source_path),
        image_name=source_path.name,
        output_dir=_relative_user_path(current_user, target_output_dir),
        num_instances=len(annotations),
        xml_path=_relative_user_path(current_user, response_xml_path) if response_xml_path is not None else None,
        json_path=_relative_user_path(current_user, response_json_path) if response_json_path is not None else None,
        annotations=annotations,
        image_width=int(iw),
        image_height=int(ih),
    )


@app.post("/api/manual/save-annotations", response_model=ManualAnnotationSaveResponse)
async def manual_save_annotations(
    request: ManualAnnotationSaveRequest,
    current_user: str = Depends(get_current_user),
) -> ManualAnnotationSaveResponse:
    source_path = _resolve_user_path(current_user, request.image_path, must_exist=True, expect_dir=False)
    if source_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported image extension: {source_path.suffix.lower()}")

    image_bgr = await asyncio.to_thread(cv2.imread, str(source_path))
    if image_bgr is None:
        raise HTTPException(status_code=400, detail=f"Failed to read image: {source_path}")
    ih, iw = image_bgr.shape[:2]
    if iw <= 1 or ih <= 1:
        raise HTTPException(status_code=400, detail="Invalid source image size")

    target_output_dir = _resolve_manual_output_dir(current_user, request.output_dir)
    default_label = str(request.prompt_label or "object").strip() or "object"
    annotations = _sanitize_manual_annotations(request.annotations, iw, ih, default_label=default_label)

    xml_path, json_path = _write_manual_annotation_files(
        current_user,
        source_path=source_path,
        output_dir=target_output_dir,
        image_width=iw,
        image_height=ih,
        annotations=annotations,
        meta={
            "prompt_type": "manual_visual_bbox",
            "edited": True,
        },
        preferred_json_path=request.json_path,
    )

    return ManualAnnotationSaveResponse(
        image_path=_relative_user_path(current_user, source_path),
        image_name=source_path.name,
        output_dir=_relative_user_path(current_user, target_output_dir),
        num_instances=len(annotations),
        xml_path=_relative_user_path(current_user, xml_path),
        json_path=_relative_user_path(current_user, json_path),
        annotations=annotations,
        image_width=int(iw),
        image_height=int(ih),
    )


@app.post("/api/jobs/{job_id}/refresh-cleaned", response_model=JobStateResponse)
async def refresh_job_cleaned_previews(
    job_id: str,
    request: JobRefreshCleanRequest | None = None,
    current_user: str = Depends(get_current_user),
) -> JobStateResponse:
    _backfill_job_history_from_outputs(current_user)

    runtime_job = job_manager.get_job(job_id, owner=current_user)
    if runtime_job is not None:
        payload: dict[str, Any] = runtime_job.to_dict()
    else:
        history_payload = _get_job_history_payload(current_user, job_id)
        if history_payload is None:
            raise HTTPException(status_code=404, detail=f"job not found: {job_id}")
        payload = dict(history_payload)

    status = str(payload.get("status") or "").strip().lower()
    if status in {"queued", "running", "cancelling"}:
        raise HTTPException(status_code=400, detail="Job is still running")
    if status not in {"completed", "cleaned", "cleaning"}:
        raise HTTPException(status_code=400, detail=f"Job status '{status or 'unknown'}' cannot be cleaned")

    output_dir_raw = str(payload.get("output_dir") or "").strip()
    if not output_dir_raw:
        raise HTTPException(status_code=400, detail="Job output directory is empty")
    output_dir = _resolve_user_path(current_user, output_dir_raw, must_exist=True, expect_dir=True)

    raw_results = payload.get("results")
    if not isinstance(raw_results, list) or not raw_results:
        raise HTTPException(status_code=400, detail="No job results to refresh")
    mutable_results: list[dict[str, Any]] = [dict(item) if isinstance(item, dict) else {} for item in raw_results]
    if not any(isinstance(item, dict) and item for item in mutable_results):
        raise HTTPException(status_code=400, detail="No valid job results to refresh")

    req = request or JobRefreshCleanRequest()
    refreshed_count = 0
    skipped_count = 0
    if req.result_index is not None:
        idx = int(req.result_index)
        if idx < 0 or idx >= len(mutable_results):
            raise HTTPException(status_code=400, detail="result_index out of range")
        refreshed_item, ok = await asyncio.to_thread(
            _refresh_single_job_result_preview,
            current_user,
            output_dir,
            mutable_results[idx],
            preview_version=int(datetime.utcnow().timestamp() * 1000),
        )
        mutable_results[idx] = refreshed_item
        refreshed_count = 1 if ok else 0
        skipped_count = 0 if ok else 1
    else:
        refreshed_count = await asyncio.to_thread(
            _refresh_job_prediction_previews,
            current_user,
            output_dir,
            mutable_results,
        )
        skipped_count = max(0, len(mutable_results) - refreshed_count)

    if refreshed_count <= 0 and req.result_index is None:
        raise HTTPException(status_code=400, detail="No refreshable result previews found")

    total = int(req.total) if req.total is not None else len(mutable_results)
    total = max(1, total)
    default_processed = int(req.result_index + 1) if req.result_index is not None else refreshed_count
    processed = int(req.processed) if req.processed is not None else default_processed
    processed = max(0, min(total, processed))

    if req.finalize is not None:
        should_finalize = bool(req.finalize)
    elif req.result_index is None:
        should_finalize = True
    else:
        should_finalize = processed >= total

    progress = 100.0 if should_finalize else max(0.0, min(99.0, float(processed) * 100.0 / float(total)))
    if should_finalize:
        if skipped_count > 0:
            message = f"Job cleaned ({processed}/{total} results processed, {skipped_count} skipped)"
        else:
            message = f"Job cleaned ({processed}/{total} results processed)"
        next_status = "cleaned"
    else:
        if skipped_count > 0:
            message = f"Refreshing previews {processed}/{total} ({skipped_count} skipped)"
        else:
            message = f"Refreshing previews {processed}/{total}"
        next_status = "cleaning"

    if runtime_job is not None:
        if should_finalize:
            job_manager.mark_cleaned(
                job_id,
                message=message,
                results=mutable_results,
                processed_images=processed,
                total_images=total,
            )
        else:
            job_manager.mark_cleaning(
                job_id,
                message=message,
                progress=progress,
                results=mutable_results,
                processed_images=processed,
                total_images=total,
            )
        _persist_job_snapshot(job_id)
        return _job_response(job_id, current_user)

    payload["results"] = mutable_results
    payload["status"] = next_status
    payload["message"] = message
    payload["progress"] = progress
    payload["processed_images"] = processed
    payload["total_images"] = total
    payload["finished_at"] = datetime.utcnow() if should_finalize else None
    payload["current_image"] = None
    payload["error"] = None
    payload["last_event_id"] = int(payload.get("last_event_id") or 0) + 1
    _upsert_job_history_payload(current_user, payload)

    parsed = _job_payload_to_response(payload)
    if parsed is None:
        raise HTTPException(status_code=500, detail="Failed to persist cleaned job state")
    return parsed


@app.get("/api/files/image")
@app.get("/api/files/image/")
def preview_local_image(
    path: str,
    base_dir: str | None = None,
    current_user: str = Depends(get_current_user),
) -> FileResponse:
    base = None
    if base_dir:
        try:
            base = _resolve_user_path(current_user, base_dir, must_exist=True, expect_dir=True)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            base = None

    if base is not None:
        try:
            image_path = _resolve_user_path(current_user, path, base_dir=base, must_exist=True, expect_dir=False)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            image_path = _resolve_user_path(current_user, path, must_exist=True, expect_dir=False)
    else:
        image_path = _resolve_user_path(current_user, path, must_exist=True, expect_dir=False)

    if image_path.suffix.lower() not in DEFAULT_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"unsupported image extension: {image_path.suffix.lower()}")
    return FileResponse(image_path)


@app.get("/api/jobs/{job_id}", response_model=JobStateResponse)
def get_job(job_id: str, current_user: str = Depends(get_current_user)) -> JobStateResponse:
    return _job_response(job_id, current_user)


@app.post("/api/jobs/{job_id}/stop", response_model=JobStateResponse)
def stop_job(job_id: str, current_user: str = Depends(get_current_user)) -> JobStateResponse:
    job = job_manager.get_job(job_id, owner=current_user)
    if job is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}")

    if job.status not in {"queued", "running", "cancelling"}:
        raise HTTPException(status_code=400, detail=f"Job status '{job.status}' cannot be stopped")

    if not job_manager.request_cancel(job_id, owner=current_user):
        raise HTTPException(status_code=400, detail=f"Job status '{job.status}' cannot be stopped")

    _persist_job_snapshot(job_id)
    return _job_response(job_id, current_user)


@app.get("/api/jobs", response_model=list[JobStateResponse])
def list_jobs(current_user: str = Depends(get_current_user)) -> list[JobStateResponse]:
    _backfill_job_history_from_outputs(current_user)

    merged: dict[str, dict[str, Any]] = {}

    for item in _list_job_history_payloads(current_user):
        job_id = str(item.get("job_id") or "").strip()
        if job_id:
            merged[job_id] = item

    for item in job_manager.list_jobs(owner=current_user):
        job_id = str(item.get("job_id") or "").strip()
        if job_id:
            merged[job_id] = item

    responses: list[JobStateResponse] = []
    for payload in merged.values():
        parsed = _job_payload_to_response(payload)
        if parsed is not None:
            summary_payload = parsed.dict()
            summary_payload["results"] = []
            responses.append(JobStateResponse(**summary_payload))
    responses.sort(key=lambda x: x.created_at, reverse=True)
    return responses


@app.get("/api/jobs/{job_id}/result.zip")
async def download_job_result_zip(job_id: str, current_user: str = Depends(get_current_user)) -> FileResponse:
    _backfill_job_history_from_outputs(current_user)

    status = ""
    output_dir_raw: str | None = None
    raw_results: Any = []

    job = job_manager.get_job(job_id, owner=current_user)
    if job is not None:
        status = job.status
        output_dir_raw = job.output_dir
        raw_results = job.results
    else:
        history_payload = _get_job_history_payload(current_user, job_id)
        if history_payload is None:
            raise HTTPException(status_code=404, detail=f"job not found: {job_id}")
        status = str(history_payload.get("status") or "").strip()
        output_dir_raw = str(history_payload.get("output_dir") or "").strip() or None
        raw_results = history_payload.get("results")

    if status not in {"completed", "cleaned"}:
        raise HTTPException(status_code=400, detail="Job is not completed/cleaned yet")
    if not output_dir_raw:
        raise HTTPException(status_code=400, detail="Job output directory is empty")

    output_dir = _resolve_user_path(current_user, output_dir_raw, must_exist=True, expect_dir=True)
    bundle_path = _resolve_user_path(
        current_user,
        f"tmp/downloads/{job_id}_{uuid4().hex[:10]}.zip",
        must_exist=False,
        expect_dir=False,
    )

    bundle_files = _collect_job_bundle_files(current_user, output_dir, raw_results)
    if bundle_files:
        file_count = await asyncio.to_thread(_zip_selected_files, bundle_path, bundle_files)
    else:
        fallback_files = _collect_output_dir_bundle_files(output_dir)
        if fallback_files:
            file_count = await asyncio.to_thread(_zip_selected_files, bundle_path, fallback_files)
        else:
            file_count = 0
    if file_count <= 0:
        raise HTTPException(status_code=400, detail="Output directory has no annotation files to bundle")

    return FileResponse(
        bundle_path,
        media_type="application/zip",
        filename=f"{job_id}_result.zip",
        background=BackgroundTask(_safe_remove_file, bundle_path),
    )


@app.delete("/api/jobs/{job_id}")
def delete_job(
    job_id: str,
    delete_output: bool = False,
    current_user: str = Depends(get_current_user),
) -> dict[str, Any]:
    _backfill_job_history_from_outputs(current_user)

    runtime_job = job_manager.get_job(job_id, owner=current_user)
    if runtime_job is not None and runtime_job.status in {"running", "cancelling", "annotating"}:
        raise HTTPException(status_code=400, detail="Running job cannot be deleted")

    output_dir_raw = runtime_job.output_dir if runtime_job is not None else None
    removed_runtime = job_manager.delete_job(job_id, owner=current_user) if runtime_job is not None else False
    removed_history = _remove_job_history_payload(current_user, job_id)

    if removed_history is not None and not output_dir_raw:
        output_dir_raw = str(removed_history.get("output_dir") or "").strip() or None

    if not removed_runtime and removed_history is None:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}")

    deleted_output = False
    if delete_output and output_dir_raw:
        output_dir = _resolve_user_path(current_user, output_dir_raw, must_exist=False, expect_dir=True)
        if output_dir.exists() and output_dir.is_dir():
            shutil.rmtree(output_dir, ignore_errors=True)
            deleted_output = True

    return {
        "status": "ok",
        "job_id": job_id,
        "deleted_output": deleted_output,
    }


@app.post("/api/jobs/batch-delete", response_model=JobBatchDeleteResponse)
def batch_delete_jobs(
    request: JobBatchDeleteRequest,
    current_user: str = Depends(get_current_user),
) -> JobBatchDeleteResponse:
    _backfill_job_history_from_outputs(current_user)

    raw_ids = [str(job_id or "").strip() for job_id in request.job_ids]
    job_ids: list[str] = []
    seen: set[str] = set()
    for job_id in raw_ids:
        if not job_id or job_id in seen:
            continue
        seen.add(job_id)
        job_ids.append(job_id)

    if not job_ids:
        raise HTTPException(status_code=400, detail="job_ids must not be empty")

    deleted_job_ids: list[str] = []
    blocked_job_ids: list[str] = []
    not_found_job_ids: list[str] = []
    deleted_output_count = 0

    for job_id in job_ids:
        runtime_job = job_manager.get_job(job_id, owner=current_user)
        if runtime_job is not None and runtime_job.status in {"running", "cancelling", "annotating"}:
            blocked_job_ids.append(job_id)
            continue

        output_dir_raw = runtime_job.output_dir if runtime_job is not None else None
        removed_runtime = job_manager.delete_job(job_id, owner=current_user) if runtime_job is not None else False
        removed_history = _remove_job_history_payload(current_user, job_id)

        if removed_history is not None and not output_dir_raw:
            output_dir_raw = str(removed_history.get("output_dir") or "").strip() or None

        if not removed_runtime and removed_history is None:
            not_found_job_ids.append(job_id)
            continue

        if request.delete_output and output_dir_raw:
            output_dir = _resolve_user_path(current_user, output_dir_raw, must_exist=False, expect_dir=True)
            if output_dir.exists() and output_dir.is_dir():
                shutil.rmtree(output_dir, ignore_errors=True)
                deleted_output_count += 1

        deleted_job_ids.append(job_id)

    return JobBatchDeleteResponse(
        deleted_job_ids=deleted_job_ids,
        blocked_job_ids=blocked_job_ids,
        not_found_job_ids=not_found_job_ids,
        deleted_output_count=deleted_output_count,
    )


@app.websocket("/ws/jobs/{job_id}")
async def ws_job_progress(websocket: WebSocket, job_id: str) -> None:
    username = _get_ws_user(websocket)
    if not username:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    last_event_id = -1
    try:
        while True:
            job = job_manager.get_job(job_id, owner=username)
            if job is None:
                await websocket.send_json({"error": f"job not found: {job_id}"})
                await websocket.close(code=1008)
                return

            if job.last_event_id != last_event_id:
                payload = JobStateResponse(**job.to_dict())
                await websocket.send_json(jsonable_encoder(payload))
                last_event_id = job.last_event_id

            if job.status in {"completed", "cleaned", "failed", "cancelled"}:
                await websocket.close(code=1000)
                return

            await asyncio.sleep(0.4)
    except WebSocketDisconnect:
        return


@app.get("/")
def portal() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(index_path, headers={"Cache-Control": "no-store"})
