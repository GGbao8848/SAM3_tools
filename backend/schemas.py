from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class PointPrompt(BaseModel):
    x: float
    y: float
    label: int = 1
    target_id: int = 0


class TextBatchRequest(BaseModel):
    image_dir: str
    output_dir: str | None = None
    prompt: str | list[str]
    conf: float = Field(default=0.25, ge=0.0, le=1.0)
    half: bool = True
    recursive: bool = False
    save_visualization: bool = False
    save_result_visualization: bool = False
    image_extensions: list[str] | None = None
    prompt_label: str | None = None


class PointsBatchRequest(BaseModel):
    image_dir: str
    output_dir: str | None = None
    conf: float = Field(default=0.25, ge=0.0, le=1.0)
    half: bool = True
    recursive: bool = False
    save_visualization: bool = False
    save_result_visualization: bool = False
    image_extensions: list[str] | None = None
    global_points: list[PointPrompt] | None = None
    points_file: str | None = None
    points_dir: str | None = None
    allow_default_points: bool = True
    prompt_label: str | None = None


class TemplateVisualBatchRequest(BaseModel):
    template_prompt_mode: str = "stitch"  # paste | stitch
    image_dir: str
    output_dir: str | None = None
    template_image: str | None = None
    template_images: list[str] | None = None
    reference_image: str | None = None
    example_bbox: list[float] | None = None
    paste_x: int = 8
    paste_y: int = 8
    conf: float = Field(default=0.25, ge=0.0, le=1.0)
    half: bool = True
    recursive: bool = False
    save_visualization: bool = False
    save_result_visualization: bool = False
    image_extensions: list[str] | None = None
    prompt_label: str | None = None
    exclude_paste_instance: bool = True
    paste_filter_iou: float = Field(default=0.6, ge=0.0, le=1.0)
    sliding_window_enabled: bool = True
    sliding_window_mode: str = "strip"  # strip | large
    strip_overlap_ratio: float = Field(default=0.3, ge=0.0, le=0.95)
    large_window_width: int = Field(default=1024, ge=64, le=8192)
    large_window_height: int = Field(default=1024, ge=64, le=8192)
    large_overlap_x_ratio: float = Field(default=0.3, ge=0.0, le=0.95)
    large_overlap_y_ratio: float = Field(default=0.3, ge=0.0, le=0.95)
    merge_iou: float = Field(default=0.3, ge=0.0, le=1.0)


class ReferencePreviewRequest(BaseModel):
    reference_image: str
    example_bbox: list[float]
    conf: float = Field(default=0.25, ge=0.0, le=1.0)
    half: bool = True
    generation_scope: str = "selected"  # selected | all
    save_to_patch_assets: bool = False
    patch_prefix: str = "patch"
    max_instances: int = Field(default=64, ge=1, le=512)


class ReferencePreviewResponse(BaseModel):
    reference_image: str
    reference_path: str
    example_bbox_xyxy: list[float]
    generation_scope: str
    num_instances: int
    instances: list[dict[str, Any]] = Field(default_factory=list)
    saved_patch_assets: list[str] = Field(default_factory=list)


class OneShotVisualResponse(BaseModel):
    source_image: str
    source_path: str
    output_dir: str
    example_bbox_xyxy: list[float]
    num_instances: int
    xml_path: str
    json_path: str
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    image_width: int = 0
    image_height: int = 0


class ManualImageItem(BaseModel):
    path: str
    filename: str


class ManualImageListResponse(BaseModel):
    image_dir: str
    total_images: int = 0
    images: list[ManualImageItem] = Field(default_factory=list)


class ManualVisualSegmentRequest(BaseModel):
    image_path: str
    example_bbox: list[float] | None = None
    points: list[list[float]] | None = None
    labels: list[int] | None = None
    conf: float = Field(default=0.25, ge=0.0, le=1.0)
    half: bool = True
    save_visualization: bool = False
    prompt_label: str = "object"
    output_dir: str | None = None
    json_path: str | None = None


class ManualVisualSegmentResponse(BaseModel):
    image_path: str
    image_name: str
    output_dir: str
    example_bbox_xyxy: list[float] = Field(default_factory=list)
    prompt_points: list[list[float]] = Field(default_factory=list)
    prompt_labels: list[int] = Field(default_factory=list)
    num_instances: int
    xml_path: str
    json_path: str
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    image_width: int = 0
    image_height: int = 0


class ManualSegmentAllRequest(BaseModel):
    image_path: str
    image_dir: str | None = None
    recursive: bool = False
    conf: float = Field(default=0.25, ge=0.0, le=1.0)
    half: bool = True
    save_visualization: bool = False
    prompt_label: str = "object"
    output_dir: str | None = None
    json_path: str | None = None


class ManualAnnotationTaskCreateRequest(BaseModel):
    image_dirs: list[str] = Field(default_factory=list)
    recursive: bool = False


class ManualAnnotationTaskCreateResponse(BaseModel):
    job_id: str
    status: str
    output_dir: str
    total_images: int = 0
    images: list[ManualImageItem] = Field(default_factory=list)


class ManualAnnotationTaskStateResponse(BaseModel):
    job: "JobStateResponse"
    image_dirs: list[str] = Field(default_factory=list)
    images: list[ManualImageItem] = Field(default_factory=list)
    completed_images: list[str] = Field(default_factory=list)


class ManualAnnotationTaskProgressRequest(BaseModel):
    image_path: str


class ManualAnnotationSaveRequest(BaseModel):
    image_path: str
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    output_dir: str | None = None
    prompt_label: str = "object"
    json_path: str | None = None


class ManualAnnotationSaveResponse(BaseModel):
    image_path: str
    image_name: str
    output_dir: str
    num_instances: int
    xml_path: str
    json_path: str
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    image_width: int = 0
    image_height: int = 0


class ManualResultLoadRequest(BaseModel):
    image_path: str
    json_path: str | None = None
    output_dir: str | None = None
    prompt_label: str = "object"


class ManualResultLoadResponse(BaseModel):
    image_path: str
    image_name: str
    output_dir: str
    num_instances: int
    xml_path: str | None = None
    json_path: str | None = None
    annotations: list[dict[str, Any]] = Field(default_factory=list)
    image_width: int = 0
    image_height: int = 0


class JobCreateResponse(BaseModel):
    job_id: str
    status: str


class JobBatchDeleteRequest(BaseModel):
    job_ids: list[str]
    delete_output: bool = False


class JobBatchDeleteResponse(BaseModel):
    deleted_job_ids: list[str] = Field(default_factory=list)
    blocked_job_ids: list[str] = Field(default_factory=list)
    not_found_job_ids: list[str] = Field(default_factory=list)
    deleted_output_count: int = 0


class JobStateResponse(BaseModel):
    job_id: str
    job_type: str
    owner: str
    image_dir: str | None = None
    conf: float | None = None
    status: str
    message: str
    progress: float
    total_images: int
    processed_images: int
    skipped_images: int
    failed_images: int
    current_image: str | None = None
    output_dir: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    last_event_id: int = 0
    results: list[dict[str, Any]] = Field(default_factory=list)


class JobRefreshCleanRequest(BaseModel):
    result_index: int | None = Field(default=None, ge=0)
    processed: int | None = Field(default=None, ge=0)
    total: int | None = Field(default=None, ge=1)
    finalize: bool | None = None


class AuthInfoResponse(BaseModel):
    username: str


class ModelStatusResponse(BaseModel):
    state: str
    loaded: bool = False
    loading: bool = False
    active_inference: int = 0
    model_path: str | None = None
    expected_model_path: str = ""
    expected_model_exists: bool = False
    idle_seconds: float | None = None
    last_error: str | None = None


class DatasetUploadResponse(BaseModel):
    dataset_id: str
    image_dir: str
    extracted_dir: str
    total_images: int


class UploadedImageResponse(BaseModel):
    path: str
    absolute_path: str
    filename: str


class StoredDatasetResponse(BaseModel):
    dataset_id: str
    image_dir: str
    total_images: int
    uploaded_at: datetime | None = None
    has_source_zip: bool = False


class StoredAssetResponse(BaseModel):
    category: str
    path: str
    filename: str
    uploaded_at: datetime | None = None
