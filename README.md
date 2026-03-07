# SAM3_tools 批量标注服务

## 功能
- 单图示例框找同类：上传一张图，在画布框一个示例目标，自动分割整图同类目标。
- 模板贴图批量自动标注：在示例图框出目标后自动抠图，贴到每张图固定位置触发同类分割，并导出标注。
- 文本提示批量预测：选择已上传数据集 + 提示词 + `conf`。
- 点提示批量预测：
  - 统一点位：所有图像使用同一组点。
  - 每图配置文件：一个 JSON 里写每张图点位。
  - 每图独立文件：`points_dir` 目录中每张图一个 `.json`。
- 输出标注：
  - `bbox` -> Pascal VOC `xml`
  - 分割轮廓 -> `json`（兼容 Labelme：包含 `shapes/imagePath/imageWidth/imageHeight`，并保留本项目 `annotations` 字段）
- 前端门户：创建任务、查看实时进度（WebSocket）、查看历史任务、预览结果、下载结果 ZIP。
- 用户工作区隔离：每个用户独立 `workspaces/<username>/`。
- 数据资产复用：历史数据集/示例图/扣图可复用，也可删除。
- 多任务提交：允许同时提交，系统按提交顺序排队，任一时刻只运行 1 个任务。

---

## 目录结构
```text
SAM3_tools/
  backend/
    app.py
    batch_runner.py
    job_manager.py
    schemas.py
  frontend/
    index.html
  models/
    sam3.pt
  sam3_api.py
  test.py
  requirements.txt
```

---

## 启动
```bash
conda activate v11_sk
pip install -r requirements.txt
cd /media/qzq/4t/AAA_myproject/SAM3_tools
# 可选：用户配置文件路径（默认 ./config/auth_users.json）
export SAM3_AUTH_FILE="/media/qzq/4t/AAA_myproject/SAM3_tools/config/auth_users.json"
# 可选：用户工作区根目录（默认 ./workspaces）
export SAM3_WORK_ROOT="/media/qzq/4t/AAA_myproject/SAM3_tools/workspaces"
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

打开浏览器：
`http://127.0.0.1:8000`

其他电脑（含 Windows）访问：
`http://<服务器IP>:8000`

模型固定路径：
`/media/qzq/4t/AAA_myproject/SAM3_tools/models/sam3.pt`

用户配置文件示例（默认 `config/auth_users.json`，已预置 `sk`/`lsl`）：
```json
{
  "users": [
    {"username": "sk", "token": "sk-token"},
    {"username": "lsl", "token": "lsl-token"}
  ]
}
```

---

## API 概览

鉴权：
- 前端只需输入用户名（如 `sk` / `lsl`）。
- 前端请求头使用：`X-Auth-User: <username>`
- 后端用户配置来自 `config/auth_users.json`（可通过 `SAM3_AUTH_FILE` 指定）。
- 服务启动后会在运行中自动重载配置文件变更（按文件修改时间检测）。
- 用户数据隔离在各自工作区：`$SAM3_WORK_ROOT/<username>/...`
- 批量任务若未勾选递归且顶层无图像，后端会自动切换为递归扫描（避免 ZIP 包含子目录时任务失败）。
- 前端任务区不再要求手填路径；只需先在“数据资产”中选择数据集并点击“使用”。

### 简化使用流程（推荐）
1. 前端输入用户名（如 `sk` / `lsl`），点击“保存用户”。
2. 在“数据资产”上传 ZIP（只需一次），或直接选择历史数据集并点击“使用”。
3. 模板任务可拖拽上传“示例图/扣图”，也可从历史资产下拉选择。
4. 提交任务后在“最近任务”中点击任务查看提交/开始/结束时间与结果预览。
5. 选择已完成任务，点击“下载选中任务结果 ZIP”。

### 0) 用户信息（鉴权验证）
`GET /api/auth/me`

示例：
```bash
curl -H "X-Auth-User: sk" \
  "http://127.0.0.1:8000/api/auth/me"
```

---

### 0.1) 上传数据集 ZIP（批量上传）
`POST /api/datasets/upload_zip`

`multipart/form-data` 字段：
- `dataset_zip`: `.zip` 文件
- `dataset_name`: 可选

返回：
- `dataset_id`
- `image_dir`（可直接用于批量任务的 `image_dir`，例如 `datasets/xxx/files` 或 `datasets/xxx/files/crops`）
- `total_images`

示例：
```bash
curl -X POST "http://127.0.0.1:8000/api/datasets/upload_zip" \
  -H "X-Auth-User: sk" \
  -F "dataset_name=myset" \
  -F "dataset_zip=@/path/to/images.zip"
```

---

### 0.2) 数据资产管理（复用/删除）
- `GET /api/storage/datasets`：列出当前用户历史数据集。
- `DELETE /api/storage/datasets/{dataset_id}`：删除某个历史数据集。
- `GET /api/storage/assets?category=template_reference`：列出历史示例图。
- `GET /api/storage/assets?category=template_patch`：列出历史扣图。
- `DELETE /api/storage/assets?path=<relative_path>`：删除历史示例图/扣图（仅限 `tmp/uploads`）。

---

### 1) 单图示例框找同类
`POST /api/oneshot/visual`

`multipart/form-data` 字段：
- `image`: 图像文件
- `x1,y1,x2,y2`: 示例框坐标（像素）
- `conf`: 置信阈值（可选，默认 0.25）
- `output_dir`: 已由系统自动分配（用户可不传）
- `prompt_label`: 写入标注文件的标签名（可选，默认 `object`）

`curl` 示例：
```bash
curl -X POST "http://127.0.0.1:8000/api/oneshot/visual" \
  -H "X-Auth-User: sk" \
  -F "image=@/data/img001.jpg" \
  -F "x1=120" -F "y1=80" -F "x2=260" -F "y2=340" \
  -F "conf=0.25"
```

### 1.1) Reference 示例预览与一键保存 Patch
`POST /api/oneshot/reference_preview`

请求示例：
```json
{
  "reference_image": "tmp/uploads/template_reference/example_xxx.jpg",
  "example_bbox": [120, 80, 260, 340],
  "conf": 0.25,
  "generation_scope": "selected",
  "save_to_patch_assets": true,
  "patch_prefix": "patch"
}
```

说明：
- `generation_scope=selected`：仅生成与示例框最匹配的单个实例。
- `generation_scope=all`：生成当前阈值下全部实例。
- `save_to_patch_assets=true` 时会直接写入 `tmp/uploads/template_patch/`，前端会自动刷新并可直接多选用于模板任务。

---

### 2) 文本提示批量任务
`POST /api/jobs/text`

请求示例：
```json
{
  "image_dir": "datasets/myset_xxx/files",
  "prompt": "person",
  "conf": 0.25,
  "recursive": false,
  "save_visualization": false
}
```

---

### 3) 模板贴图批量任务
`POST /api/jobs/template_visual`

请求示例：
```json
{
  "image_dir": "datasets/myset_xxx/files",
  "template_images": [
    "tmp/uploads/template_patch/patch_a.png",
    "tmp/uploads/template_patch/patch_b.png"
  ],
  "reference_image": "datasets/myset_xxx/files/example.jpg",
  "example_bbox": [120, 80, 260, 340],
  "paste_x": 8,
  "paste_y": 8,
  "conf": 0.25,
  "exclude_paste_instance": true,
  "paste_filter_iou": 0.6,
  "save_visualization": true,
  "save_result_visualization": true
}
```

说明：
- `template_images`（新）可选。可一次传入多个 Patch Assets，后端会自动布局并确保素材之间不重叠。
- `template_image` 仍可用（单素材）。`template_images` 与 `template_image` 都为空时，才会回退用 `reference_image/example_bbox` 生成模板。
- `reference_image` 可写绝对路径，或相对 `image_dir` 的文件名。
- 模板任务输出目录由系统自动分配并托管，用户无需填写。
- 前端模板页支持“示例图/扣图”拖拽上传，上传后会自动回填路径并显示预览（示例图会自动加载到画布）。
- `example_bbox` 是在示例图上框选的目标框；仅在未提供 `template_image` 时必填。
- `paste_x/paste_y` 是贴图左上角固定位置。
- `exclude_paste_instance=true` 时会自动过滤掉贴图本体实例，避免误标。
- `save_visualization=true` 时会额外保存贴图预览到 `output_dir/_template_pasted_preview/`。
- `save_result_visualization=true` 且图像存在预测目标时，会保存预测结果图像到 `output_dir/_template_prediction_preview/`；若无目标则不生成结果图与标注文件。
- 模板贴图批量导出的 XML/JSON 文件名与原图同名（不再追加 `_template_visual`）。

---

### 4) 点提示批量任务
`POST /api/jobs/points`

#### 4.1 统一点位（所有图像同一组点）
```json
{
  "image_dir": "datasets/myset_xxx/files",
  "conf": 0.25,
  "global_points": [
    {"x": 900, "y": 370, "label": 1, "target_id": 0},
    {"x": 800, "y": 360, "label": 1, "target_id": 1}
  ]
}
```

#### 4.2 每图配置文件（一个 JSON 管所有图）
```json
{
  "image_dir": "datasets/myset_xxx/files",
  "points_file": "datasets/myset_xxx/files/points_map.json"
}
```

`points_map.json` 示例：
```json
{
  "default": [
    {"x": 900, "y": 370, "label": 1, "target_id": 0}
  ],
  "images": {
    "img001.jpg": [
      {"x": 200, "y": 100, "label": 1, "target_id": 0},
      {"x": 500, "y": 300, "label": 1, "target_id": 1}
    ],
    "img002.png": [
      {"x": 120, "y": 80, "label": 1, "target_id": 0}
    ]
  }
}
```

#### 4.3 每图一个文件（目录模式）
```json
{
  "image_dir": "datasets/myset_xxx/files",
  "points_dir": "datasets/myset_xxx/files/points_dir"
}
```

`points_dir` 中每个 JSON 文件名与图像名（或 stem）对应，例如 `img001.json`：
```json
[
  {"x": 320, "y": 220, "label": 1, "target_id": 0},
  {"x": 640, "y": 200, "label": 1, "target_id": 1}
]
```

---

## 任务进度
- `GET /api/jobs/{job_id}`：查询任务状态。
- `GET /api/jobs`：查看任务列表。
- `WS /ws/jobs/{job_id}`：实时推送进度。
- `GET /api/jobs/{job_id}/result.zip`：打包并下载该任务输出目录。
- 若勾选“保存贴图预览图/保存预测结果图像”，这些中间结果会与标注结果一起进入该 ZIP。
- 任务列表提供 `created_at / started_at / finished_at`。
- 运行中的任务在前端“最近任务”中使用绿色显示。
- 前端做了下载按钮防重复点击，后端也使用唯一临时 ZIP 文件，避免并发下载冲突。

任务状态：`queued` -> `running` -> `completed/failed`。

结果下载示例：
```bash
curl -L "http://127.0.0.1:8000/api/jobs/<job_id>/result.zip" \
  -H "X-Auth-User: sk" \
  -o result.zip
```
