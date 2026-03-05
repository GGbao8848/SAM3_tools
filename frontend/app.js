const { createApp, ref, computed, onMounted, onUnmounted, watch, nextTick } = Vue;

const LazyImage = {
    template: `
    <div ref="container" class="w-full flex items-center justify-center bg-slate-50/80 rounded overflow-hidden relative" :class="src ? 'h-auto mt-2' : 'min-h-[60px] border border-slate-100'">
      <div v-if="!path" class="text-[9.5px] text-slate-400 italic py-2 font-sans">暂无图像</div>
      <div v-else-if="loading" class="text-[10px] text-slate-400 py-2 font-sans flex items-center gap-1.5">
        <svg class="w-3 h-3 animate-spin text-slate-400" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg> Loading...
      </div>
      <div v-else-if="error" class="text-[9px] text-rose-400 py-2 font-sans">{{ error }}</div>
      <img v-else-if="src" :src="src" class="w-full h-auto max-h-[160px] object-contain rounded" />
    </div>
  `,
    props: ['path', 'baseDir'],
    setup(props) {
        const src = ref(null);
        const loading = ref(false);
        const error = ref('');
        const container = ref(null);
        let observer = null;
        let url = null;

        const fetchImage = async () => {
            if (!props.path) return;
            loading.value = true;
            try {
                let apiUrl = '/api/files/image?path=' + encodeURIComponent(props.path);
                if (props.baseDir) apiUrl += '&base_dir=' + encodeURIComponent(props.baseDir);
                const headers = {};
                const authUser = window.localStorage.getItem('sam3_auth_user');
                if (authUser) headers['X-Auth-User'] = authUser;
                const res = await fetch(apiUrl, { headers });
                if (!res.ok) throw new Error('Failed');
                const blob = await res.blob();
                url = URL.createObjectURL(blob);
                src.value = url;
            } catch (err) {
                error.value = '加载失败';
            } finally {
                loading.value = false;
            }
        };

        onMounted(() => {
            observer = new IntersectionObserver((entries) => {
                if (entries[0].isIntersecting) {
                    observer.disconnect();
                    fetchImage();
                }
            }, { rootMargin: '100px' });
            if (container.value) observer.observe(container.value);
        });

        onUnmounted(() => {
            if (observer) observer.disconnect();
            if (url) URL.revokeObjectURL(url);
        });

        return { container, src, loading, error };
    }
};

const i18nStrings = {
    zh: {
        // Nav
        usernamePlaceholder: '用户名 (e.g. sk)',
        login: '登录',
        loggedOut: '未登录',
        // Sidebar
        datasets: '数据集',
        refresh: '刷新',
        uploadZip: '上传 ZIP 或拖拽到此处',
        noDatasets: '未找到数据集',
        noImages: '无可用图像',
        loading: '加载中...',
        referenceList: '参考图列表',
        uploadRefImage: '上传目标参考图',
        patchAssets: 'Patch Assets',
        selected: '已选',
        uploadPatch: '上传裁剪/Patch 图像',
        // Advanced Settings
        advSettings: '高级设置',
        confidence: '置信度',
        label: '标签',
        templatePromptMode: '模板提示模式',
        modePaste: '贴图模式',
        modeStitch: '拼图模式（默认，上下拼接）',
        pasteFilterIou: '过滤 IoU',
        patchPrefix: 'Patch 前缀',
        refPreviewEnabled: '画框后自动预览',
        autoSimilar: '自动分割相似示例',
        slidingWindow: '滑窗标注',
        saveVisualization: '保存贴图中间结果',
        saveResultVis: '保存预测结果图像',
        excludePaste: '过滤贴图本体',
        recursive: '递归子目录',
        slidingWindowMode: '滑窗模式',
        modeStrip: '横向长条图',
        modeLarge: '大图（自定义窗口）',
        mergeIou: '合并去重 IoU',
        overlapRatio: '横向重叠比例',
        windowW: '窗口宽',
        windowH: '窗口高',
        overlapX: '横向重叠',
        overlapY: '纵向重叠',
        // Canvas
        uploadSourceHint: '上传图像以绘制目标框',
        selectRefHint: '从左侧面板选择参考图以绘制边界框',
        previewing: '预览中',
        updatePreview: '更新预览',
        saveToPatch: '保存到 Patch Assets',
        reset: '重置',
        // Bottom bar
        uploadSource: '上传源图像',
        datasetsTarget: '个数据集已选',
        targetRequired: '请选择数据集',
        run: '运行',
        // Text mode
        textPromptLabel: '文本提示词（逗号分隔）',
        textPromptPlaceholder: 'person, helmet, car',
        // Right sidebar
        systemMonitor: '系统监控',
        modelStatus: '模型状态',
        modelNotLoaded: '模型未加载',
        modelLoading: '模型加载中',
        modelLoaded: '模型已加载',
        stop: '停止',
        stopping: '停止中...',
        waitingStream: '等待流...',
        noActiveProcess: '无活动进程',
        jobHistory: '任务历史',
        selectAll: '全选',
        deselectAll: '取消全选',
        batchDelete: '批量删除',
        empty: '暂无记录',
        stopJob: '停止任务',
        downloadZip: '下载 ZIP',
        deleteRecord: '删除记录',
        pastedPreview: '中间贴图',
        predictionResult: '预测结果',
        processing: '处理中...',
        noResults: '暂无结果',
    },
    en: {
        // Nav
        usernamePlaceholder: 'Username (e.g. sk)',
        login: 'Login',
        loggedOut: 'Logged Out',
        // Sidebar
        datasets: 'Datasets',
        refresh: 'Refresh',
        uploadZip: 'Upload ZIP or drag here',
        noDatasets: 'No datasets found',
        noImages: 'No images available',
        loading: 'Loading...',
        referenceList: 'Reference List',
        uploadRefImage: 'Upload Target Image',
        patchAssets: 'Patch Assets',
        selected: 'Selected',
        uploadPatch: 'Upload Crop/Patch Image',
        // Advanced Settings
        advSettings: 'Adv. Settings',
        confidence: 'Confidence',
        label: 'Label',
        templatePromptMode: 'Template Prompt Mode',
        modePaste: 'Paste Mode',
        modeStitch: 'Stitch Mode (default, stack images)',
        pasteFilterIou: 'Paste Filter IoU',
        patchPrefix: 'Patch Prefix',
        refPreviewEnabled: 'Auto preview on draw',
        autoSimilar: 'Auto segment similar',
        slidingWindow: 'Sliding Window',
        saveVisualization: 'Save paste preview',
        saveResultVis: 'Save prediction image',
        excludePaste: 'Exclude paste instance',
        recursive: 'Recursive Subdirs',
        slidingWindowMode: 'Sliding Window Mode',
        modeStrip: 'Strip (width=height)',
        modeLarge: 'Large (custom window)',
        mergeIou: 'Merge IoU',
        overlapRatio: 'Overlap Ratio',
        windowW: 'Window W',
        windowH: 'Window H',
        overlapX: 'Overlap X',
        overlapY: 'Overlap Y',
        // Canvas
        uploadSourceHint: 'Upload an image below to draw target boxes',
        selectRefHint: 'Select a Reference Asset from the left panel to draw bounding boxes.',
        previewing: 'Previewing',
        updatePreview: 'Update Preview',
        saveToPatch: 'Save to Patch Assets',
        reset: 'Reset',
        // Bottom bar
        uploadSource: 'Upload Source Image',
        datasetsTarget: 'Dataset(s) Target',
        targetRequired: 'Target Required',
        run: 'Run',
        // Text mode
        textPromptLabel: 'Text Prompts (Comma Separated)',
        textPromptPlaceholder: 'person, helmet, car',
        // Right sidebar
        systemMonitor: 'System Monitor',
        modelStatus: 'Model Status',
        modelNotLoaded: 'Model Not Loaded',
        modelLoading: 'Model Loading',
        modelLoaded: 'Model Loaded',
        stop: 'Stop',
        stopping: 'Stopping...',
        waitingStream: 'Waiting for stream...',
        noActiveProcess: 'No active processes',
        jobHistory: 'Job History',
        selectAll: 'Select All',
        deselectAll: 'Deselect All',
        batchDelete: 'Batch Delete',
        empty: 'Empty',
        stopJob: 'Stop Job',
        downloadZip: 'Download ZIP',
        deleteRecord: 'Delete Record',
        pastedPreview: 'Pasted Preview',
        predictionResult: 'Prediction',
        processing: 'Processing...',
        noResults: 'No results yet',
    }
};

const app = createApp({
    setup() {
        // i18n
        const locale = ref(localStorage.getItem('sam3_locale') || 'zh');
        const t = (key) => (i18nStrings[locale.value] || i18nStrings.zh)[key] || key;
        const toggleLocale = () => {
            locale.value = locale.value === 'zh' ? 'en' : 'zh';
            localStorage.setItem('sam3_locale', locale.value);
            document.documentElement.lang = locale.value;
        };
        // Set initial lang attribute
        document.documentElement.lang = locale.value;

        // Advanced Settings panel open state
        const advSettingsOpen = ref(false);

        // Auth & Basic State
        const authUsername = ref(localStorage.getItem('sam3_auth_user') || '');
        const loggedInUser = ref('');
        const autoLogs = ref([]);
        const tabs = [
            { id: 'template', label: 'Template Patch' },
            { id: 'visual', label: 'Single Prompt' },
            { id: 'text', label: 'Text Prompt' },
            { id: 'points', label: 'Points Matrix' }
        ];
        const activeTab = ref('template');

        // Config values
        // Left Sidebar accordion state
        const isDatasetsOpen = ref(true);
        const isReferenceOpen = ref(true);
        const isPatchOpen = ref(true);

        const config = ref({
            conf: 0.4,
            prompt_label: 'object',
            template_prompt_mode: 'stitch', // paste | stitch
            paste_x: 8,
            paste_y: 8,
            paste_filter_iou: 0.60,
            sliding_window_enabled: true,
            sliding_window_mode: 'strip', // strip | large
            strip_overlap_ratio: 0.30,
            large_window_width: 1024,
            large_window_height: 1024,
            large_overlap_x_ratio: 0.30,
            large_overlap_y_ratio: 0.30,
            merge_iou: 0.30,
            recursive: true,
            save_visualization: true,
            save_result_visualization: true,
            exclude_paste_instance: true,
            reference_preview_enabled: true,
            auto_similar_examples: true, // true->all, false->selected
            example_patch_prefix: 'patch',
            prompt: '' // For text mode
        });

        // Storage assets
        const datasets = ref([]);
        const selectedDatasets = ref([]);
        const expandedDatasets = ref({});
        const referenceAssets = ref([]);
        const selectedReference = ref('');
        const templateAssets = ref([]);
        const selectedTemplates = ref([]);

        // Jobs
        const jobs = ref([]);
        const activeJob = ref(null);
        const resultViewTab = ref('pasted');
        const isDownloading = ref(false);
        const deletingJobId = ref('');
        const isBatchDeleting = ref(false);
        const selectedJobIds = ref([]);
        const stoppingJobId = ref('');
        const modelStatus = ref({
            state: 'not_loaded',
            loaded: false,
            loading: false,
            active_inference: 0,
            model_path: null,
            expected_model_path: '',
            expected_model_exists: false,
            idle_seconds: null,
            last_error: null
        });
        let pollTimer = null;
        let ws = null;
        const intervalIds = [];

        // Canvas State
        const mainCanvas = ref(null);
        const canvasWrapper = ref(null);
        const singleImageUpload = ref(null);
        const canvasImageLoaded = ref(false);
        const previewInstances = ref([]);
        const previewBusy = ref(false);
        const canvasPasteArmed = ref(false);
        const isCanvasDragActive = ref(false);
        const handledPasteEvents = new WeakSet();

        // Internal state for canvas drawing
        let imageObj = null;
        let canvasScale = { x: 1, y: 1 };
        const isDrawing = ref(false);
        const startPoint = ref({ x: 0, y: 0 });
        const activeBox = ref(null); // {x1, y1, x2, y2}
        const canvasZoom = ref(1);
        const canvasBaseSize = ref({ width: 1, height: 1 });
        const CANVAS_ZOOM_MIN = 0.25;
        const CANVAS_ZOOM_MAX = 6;
        const CANVAS_ZOOM_STEP = 1.1;

        const clamp = (v, min, max) => Math.min(max, Math.max(min, v));

        // Computed properties
        const activeTabLabel = computed(() => tabs.find(t => t.id === activeTab.value)?.label || '');
        const currentBoxStr = computed(() => {
            if (!activeBox.value) return { min: '-,-', max: '-,-' };
            return {
                min: `${Math.round(activeBox.value.x1 * canvasScale.x)}, ${Math.round(activeBox.value.y1 * canvasScale.y)}`,
                max: `${Math.round(activeBox.value.x2 * canvasScale.x)}, ${Math.round(activeBox.value.y2 * canvasScale.y)}`
            };
        });
        const canvasStyle = computed(() => ({
            width: `${Math.max(1, Math.round(canvasBaseSize.value.width * canvasZoom.value))}px`,
            height: `${Math.max(1, Math.round(canvasBaseSize.value.height * canvasZoom.value))}px`
        }));
        const canvasZoomPercent = computed(() => `${Math.round(canvasZoom.value * 100)}%`);
        const canSubmit = computed(() => {
            if (activeTab.value === 'visual') return canvasImageLoaded.value && activeBox.value;
            if (!selectedDatasets.value.length) return false;
            if (activeTab.value === 'template') {
                if (config.value.template_prompt_mode === 'stitch') {
                    return selectedReference.value && activeBox.value;
                }
                return selectedTemplates.value.length > 0 || (selectedReference.value && activeBox.value);
            }
            if (activeTab.value === 'text') return config.value.prompt.trim().length > 0;
            return true; // For points
        });
        const selectedJobCount = computed(() => selectedJobIds.value.length);
        const selectableJobIds = computed(() => jobs.value
            .filter(j => j && j.job_id && j.status !== 'running' && j.status !== 'cancelling')
            .map(j => j.job_id));
        const allSelectableSelected = computed(() => {
            if (!selectableJobIds.value.length) return false;
            return selectableJobIds.value.every(id => selectedJobIds.value.includes(id));
        });
        const modelStatusText = computed(() => {
            const state = String(modelStatus.value?.state || '').toLowerCase();
            if (state === 'loaded') return t('modelLoaded');
            if (state === 'loading') return t('modelLoading');
            return t('modelNotLoaded');
        });
        const modelStatusPillClass = computed(() => {
            const state = String(modelStatus.value?.state || '').toLowerCase();
            if (state === 'loaded') return 'text-emerald-300 border-emerald-300/40 bg-emerald-500/15';
            if (state === 'loading') return 'text-amber-300 border-amber-300/40 bg-amber-500/15';
            return 'text-rose-300 border-rose-300/40 bg-rose-500/15';
        });
        const modelStatusDotClass = computed(() => {
            const state = String(modelStatus.value?.state || '').toLowerCase();
            if (state === 'loaded') return 'bg-emerald-400';
            if (state === 'loading') return 'bg-amber-400 animate-pulse';
            return 'bg-rose-400';
        });
        const modelStatusTitle = computed(() => {
            const lines = [];
            if (modelStatus.value.model_path) {
                lines.push(`model: ${modelStatus.value.model_path}`);
            } else if (modelStatus.value.expected_model_path) {
                lines.push(`model: ${modelStatus.value.expected_model_path}`);
            }
            if (Number(modelStatus.value.active_inference || 0) > 0) {
                lines.push(`active_inference: ${modelStatus.value.active_inference}`);
            }
            if (modelStatus.value.last_error) {
                lines.push(`error: ${modelStatus.value.last_error}`);
            }
            return lines.join('\n');
        });

        // Helpers
        const formatTimeShort = (isoString) => {
            if (!isoString) return '-';
            const d = new Date(isoString);
            return d.toLocaleDateString() + ' ' + d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        };

        const appendLog = (msg, type = 'info') => {
            autoLogs.value.unshift({
                time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
                msg, type
            });
            if (autoLogs.value.length > 50) autoLogs.value.pop();
        };

        const buildAuthHeaders = (extra = {}) => {
            const headers = { ...extra };
            if (loggedInUser.value) headers['X-Auth-User'] = loggedInUser.value;
            return headers;
        };

        const fetchJson = async (url, opts = {}) => {
            opts.headers = buildAuthHeaders(opts.headers);
            const res = await fetch(url, opts);
            if (!res.ok) {
                let msg = `HTTP ${res.status}`;
                try { const j = await res.json(); msg = j.detail || j.error || msg; } catch (e) { }
                throw new Error(msg);
            }
            return res.json();
        };

        const resetModelStatus = () => {
            modelStatus.value = {
                state: 'not_loaded',
                loaded: false,
                loading: false,
                active_inference: 0,
                model_path: null,
                expected_model_path: '',
                expected_model_exists: false,
                idle_seconds: null,
                last_error: null
            };
        };

        const refreshModelStatus = async (silent = true) => {
            if (!loggedInUser.value) {
                resetModelStatus();
                return;
            }
            try {
                const res = await fetchJson('/api/model/status');
                if (res && typeof res === 'object') {
                    modelStatus.value = {
                        ...modelStatus.value,
                        ...res,
                        state: String(res.state || 'not_loaded').toLowerCase(),
                    };
                } else {
                    resetModelStatus();
                }
            } catch (err) {
                modelStatus.value = {
                    ...modelStatus.value,
                    state: 'not_loaded',
                    loaded: false,
                    loading: false,
                    last_error: err.message || 'unknown error'
                };
                if (!silent) appendLog(`Model status refresh failed: ${err.message}`, 'warn');
            }
        };

        // Auth actions
        const saveAuth = async () => {
            const u = authUsername.value.trim();
            if (u) localStorage.setItem('sam3_auth_user', u);
            else {
                localStorage.removeItem('sam3_auth_user');
                loggedInUser.value = '';
                jobs.value = [];
                resetModelStatus();
                appendLog('Logged out');
                return;
            }

            try {
                const res = await fetchJson('/api/auth/me', {
                    headers: { 'X-Auth-User': u }
                });
                loggedInUser.value = res.username || '';
                appendLog(`Logged in as ${loggedInUser.value}`, 'ok');
                refreshStorage();
                refreshJobsList();
                refreshModelStatus(true);
            } catch (err) {
                loggedInUser.value = '';
                resetModelStatus();
                appendLog(err.message, 'err');
            }
        };

        // Storage Actions
        const refreshStorage = async () => {
            if (!loggedInUser.value) return;
            try {
                const [ds, refs, tpls] = await Promise.all([
                    fetchJson('/api/storage/datasets'),
                    fetchJson('/api/storage/assets?category=template_reference'),
                    fetchJson('/api/storage/assets?category=template_patch')
                ]);
                datasets.value = Array.isArray(ds) ? ds : [];
                referenceAssets.value = Array.isArray(refs) ? refs : [];
                templateAssets.value = Array.isArray(tpls) ? tpls : [];

                // Restore selections if valid
                selectedDatasets.value = selectedDatasets.value.filter(d => datasets.value.some(x => x.image_dir === d));
                if (selectedReference.value && !referenceAssets.value.some(x => x.path === selectedReference.value)) {
                    selectedReference.value = '';
                    canvasImageLoaded.value = false;
                    activeBox.value = null;
                    canvasZoom.value = 1;
                }
                selectedTemplates.value = selectedTemplates.value.filter(p => templateAssets.value.some(x => x.path === p));
            } catch (err) {
                appendLog(`Storage refresh failed: ${err.message}`, 'err');
            }
        };

        const toggleDatasetSelection = (dir) => {
            if (selectedDatasets.value.includes(dir)) {
                selectedDatasets.value = selectedDatasets.value.filter(d => d !== dir);
            } else {
                selectedDatasets.value.push(dir);
            }
        };

        const toggleDatasetExpand = async (id) => {
            if (expandedDatasets.value[id]) {
                delete expandedDatasets.value[id];
                return;
            }
            expandedDatasets.value[id] = { loading: true, images: [] };
            try {
                const fetched = await fetchJson(`/api/storage/datasets/${encodeURIComponent(id)}/images`);
                expandedDatasets.value[id] = { loading: false, images: fetched || [] };
            } catch (err) {
                expandedDatasets.value[id] = { loading: false, images: [], error: err.message };
            }
        };

        const selectReference = async (path, options = {}) => {
            const allowToggle = options.toggle !== false;
            if (allowToggle && selectedReference.value === path) {
                selectedReference.value = '';
                canvasImageLoaded.value = false;
                activeBox.value = null;
                previewInstances.value = [];
                canvasZoom.value = 1;
                redrawCanvas();
                return;
            }
            activeTab.value = 'template';
            selectedReference.value = path;
            activeBox.value = null;
            previewInstances.value = [];
            try {
                const baseDir = selectedDatasets.value[0] || '';
                let url = `/api/files/image?path=${encodeURIComponent(path)}`;
                if (baseDir) url += `&base_dir=${encodeURIComponent(baseDir)}`;

                const res = await fetch(url, { headers: buildAuthHeaders() });
                if (!res.ok) throw new Error('Preview fetch failed');
                const blob = await res.blob();
                await loadBlobIntoCanvas(blob);
            } catch (err) {
                appendLog(`Failed to load reference image: ${err.message}`, 'err');
            }
        };

        const buildClipboardFileName = (fileOrBlob) => {
            const mime = String(fileOrBlob?.type || '').toLowerCase();
            const extMap = {
                'image/png': 'png',
                'image/jpeg': 'jpg',
                'image/jpg': 'jpg',
                'image/webp': 'webp',
                'image/gif': 'gif',
                'image/bmp': 'bmp'
            };
            const ext = extMap[mime] || 'png';
            return `clipboard-${Date.now()}.${ext}`;
        };

        const normalizeImageFile = (fileOrBlob) => {
            if (!fileOrBlob) return null;
            const type = String(fileOrBlob.type || '').toLowerCase();
            if (!type.startsWith('image/')) return null;
            if (fileOrBlob instanceof File && fileOrBlob.name) return fileOrBlob;
            return new File(
                [fileOrBlob],
                buildClipboardFileName(fileOrBlob),
                { type: type || 'image/png', lastModified: Date.now() }
            );
        };

        const uploadAssetFile = async (file, category) => {
            const normalized = normalizeImageFile(file);
            if (!normalized) throw new Error('Invalid image file');

            const form = new FormData();
            form.set('image', normalized, normalized.name || buildClipboardFileName(normalized));
            form.set('category', category === 'reference' ? 'template_reference' : 'template_patch');
            appendLog(`Uploading asset ${normalized.name || 'clipboard-image'}...`);

            const res = await fetchJson('/api/files/upload_image', { method: 'POST', body: form });
            await refreshStorage();

            if (category === 'reference') {
                await selectReference(res.path || '');
            } else {
                const path = res.path || '';
                if (path && !selectedTemplates.value.includes(path)) {
                    selectedTemplates.value = [...selectedTemplates.value, path];
                }
            }
            appendLog(`Asset uploaded`, 'ok');
            return res;
        };

        const toggleTemplateSelection = (path) => {
            if (!path) return;
            if (selectedTemplates.value.includes(path)) {
                selectedTemplates.value = selectedTemplates.value.filter(p => p !== path);
            } else {
                selectedTemplates.value = [...selectedTemplates.value, path];
            }
        };

        const getCurrentExampleBox = () => {
            if (!activeBox.value) return null;
            const x1 = Math.round(activeBox.value.x1 * canvasScale.x);
            const y1 = Math.round(activeBox.value.y1 * canvasScale.y);
            const x2 = Math.round(activeBox.value.x2 * canvasScale.x);
            const y2 = Math.round(activeBox.value.y2 * canvasScale.y);
            if ((x2 - x1) < 2 || (y2 - y1) < 2) return null;
            return [x1, y1, x2, y2];
        };

        const requestReferencePreview = async (saveToPatchAssets = false, silent = false) => {
            if (previewBusy.value) return null;
            if (activeTab.value !== 'template') return null;
            if (!selectedReference.value) return null;
            const bbox = getCurrentExampleBox();
            if (!bbox) return null;

            previewBusy.value = true;
            try {
                const payload = {
                    reference_image: selectedReference.value,
                    example_bbox: bbox,
                    conf: Number(config.value.conf || 0.25),
                    half: true,
                    generation_scope: config.value.auto_similar_examples ? 'all' : 'selected',
                    save_to_patch_assets: !!saveToPatchAssets,
                    patch_prefix: String(config.value.example_patch_prefix || 'patch'),
                    max_instances: 128
                };
                const res = await fetchJson('/api/oneshot/reference_preview', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                previewInstances.value = Array.isArray(res.instances) ? res.instances : [];
                if (saveToPatchAssets) {
                    const saved = Array.isArray(res.saved_patch_assets) ? res.saved_patch_assets : [];
                    if (saved.length) {
                        const merged = [...selectedTemplates.value];
                        for (const p of saved) {
                            if (p && !merged.includes(p)) merged.push(p);
                        }
                        selectedTemplates.value = merged;
                    }
                    await refreshStorage();
                    if (!silent) appendLog(`Saved ${saved.length} patch asset(s)`, saved.length ? 'ok' : 'warn');
                } else {
                    if (!silent) appendLog(`Preview ready: ${previewInstances.value.length} instance(s)`, 'ok');
                }
                redrawCanvas();
                return res;
            } catch (err) {
                if (!silent) appendLog(`Preview failed: ${err.message}`, 'err');
                return null;
            } finally {
                previewBusy.value = false;
            }
        };

        // Upload Handlers
        const handleDatasetUpload = async (input) => {
            const file = input.files && input.files[0];
            if (!file) return;
            input.value = ''; // reset
            try {
                const form = new FormData();
                form.set('dataset_zip', file);
                form.set('dataset_name', file.name.replace(/\.zip$/i, ''));
                appendLog(`Uploading dataset ${file.name}...`);

                const res = await fetchJson('/api/datasets/upload_zip', { method: 'POST', body: form });
                await refreshStorage();
                if (res.image_dir && !selectedDatasets.value.includes(res.image_dir)) {
                    selectedDatasets.value.push(res.image_dir);
                }
                appendLog(`Dataset uploaded: ${res.total_images} images`, 'ok');
            } catch (err) {
                appendLog(`Upload failed: ${err.message}`, 'err');
            }
        };

        const handleAssetUpload = async (input, category) => {
            const file = input.files && input.files[0];
            if (!file) return;
            input.value = ''; // reset
            try {
                await uploadAssetFile(file, category);
            } catch (err) {
                appendLog(`Upload failed: ${err.message}`, 'err');
            }
        };

        const deleteDataset = async (id) => {
            if (!confirm(`Delete dataset ${id}?`)) return;
            try {
                await fetchJson(`/api/storage/datasets/${encodeURIComponent(id)}`, { method: 'DELETE' });
                await refreshStorage();
                appendLog(`Dataset deleted: ${id}`, 'ok');
            } catch (err) {
                appendLog(err.message, 'err');
            }
        };

        const deleteAsset = async (path) => {
            if (!confirm(`Delete asset?`)) return;
            try {
                await fetchJson(`/api/storage/assets?path=${encodeURIComponent(path)}`, { method: 'DELETE' });
                selectedTemplates.value = selectedTemplates.value.filter(p => p !== path);
                await refreshStorage();
                appendLog(`Asset deleted`, 'ok');
            } catch (err) {
                appendLog(err.message, 'err');
            }
        };

        // Canvas Logic
        const resetCanvasViewport = () => {
            canvasZoom.value = 1;
            if (canvasWrapper.value) {
                canvasWrapper.value.scrollLeft = 0;
                canvasWrapper.value.scrollTop = 0;
            }
        };

        const loadBlobIntoCanvas = (blob) => {
            return new Promise((resolve, reject) => {
                const url = URL.createObjectURL(blob);
                const img = new Image();
                img.onload = () => {
                    imageObj = img;
                    canvasImageLoaded.value = true;
                    resetCanvasViewport();
                    fitCanvas();
                    redrawCanvas();
                    URL.revokeObjectURL(url);
                    resolve();
                };
                img.onerror = () => {
                    URL.revokeObjectURL(url);
                    reject(new Error('Image decode failed'));
                };
                img.src = url;
            });
        };

        const loadSingleVisualImage = async (input) => {
            const file = input.files && input.files[0];
            if (!file) return;
            try {
                await loadBlobIntoCanvas(file);
                activeBox.value = null;
                previewInstances.value = [];
                redrawCanvas();
            } catch (err) {
                appendLog(err.message, 'err');
            }
        };

        const fitCanvas = () => {
            if (!imageObj || !mainCanvas.value || !canvasWrapper.value) return;
            const wrap = canvasWrapper.value;
            const rw = Math.max(wrap.clientWidth - 4, 300);
            const rh = Math.max(wrap.clientHeight - 4, 200);
            const ratio = Math.min(rw / imageObj.naturalWidth, rh / imageObj.naturalHeight, 1);

            mainCanvas.value.width = Math.max(1, Math.round(imageObj.naturalWidth * ratio));
            mainCanvas.value.height = Math.max(1, Math.round(imageObj.naturalHeight * ratio));
            canvasBaseSize.value = {
                width: mainCanvas.value.width,
                height: mainCanvas.value.height
            };

            canvasScale.x = imageObj.naturalWidth / mainCanvas.value.width;
            canvasScale.y = imageObj.naturalHeight / mainCanvas.value.height;
        };

        const redrawCanvas = () => {
            const ctx = mainCanvas.value?.getContext('2d');
            if (!ctx) return;
            ctx.clearRect(0, 0, mainCanvas.value.width, mainCanvas.value.height);
            if (imageObj) {
                ctx.drawImage(imageObj, 0, 0, mainCanvas.value.width, mainCanvas.value.height);
            }
            if (previewInstances.value.length) {
                const palette = [
                    [34, 139, 230],
                    [46, 204, 113],
                    [255, 191, 0],
                    [231, 76, 60],
                    [155, 89, 182],
                    [26, 188, 156],
                ];
                for (let i = 0; i < previewInstances.value.length; i++) {
                    const inst = previewInstances.value[i] || {};
                    const color = palette[i % palette.length];
                    const stroke = `rgb(${color[0]}, ${color[1]}, ${color[2]})`;
                    const fill = `rgba(${color[0]}, ${color[1]}, ${color[2]}, 0.22)`;
                    const seg = Array.isArray(inst.segmentation) ? inst.segmentation : [];
                    if (seg.length >= 3) {
                        ctx.beginPath();
                        for (let j = 0; j < seg.length; j++) {
                            const pt = seg[j];
                            const cx = Number(pt[0] || 0) / canvasScale.x;
                            const cy = Number(pt[1] || 0) / canvasScale.y;
                            if (j === 0) ctx.moveTo(cx, cy);
                            else ctx.lineTo(cx, cy);
                        }
                        ctx.closePath();
                        ctx.fillStyle = fill;
                        ctx.fill();
                        ctx.strokeStyle = stroke;
                        ctx.lineWidth = 1.5;
                        ctx.stroke();
                    }

                    const box = Array.isArray(inst.bbox_xyxy) ? inst.bbox_xyxy : [];
                    if (box.length === 4) {
                        const x1 = Number(box[0]) / canvasScale.x;
                        const y1 = Number(box[1]) / canvasScale.y;
                        const x2 = Number(box[2]) / canvasScale.x;
                        const y2 = Number(box[3]) / canvasScale.y;
                        ctx.strokeStyle = stroke;
                        ctx.lineWidth = 1.5;
                        ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
                        const score = Number(inst.score || 0);
                        const text = score > 0 ? score.toFixed(3) : '';
                        if (text) {
                            ctx.font = '11px monospace';
                            const tw = ctx.measureText(text).width + 8;
                            const tx = x1;
                            const ty = Math.max(0, y1 - 16);
                            ctx.fillStyle = fill;
                            ctx.fillRect(tx, ty, tw, 14);
                            ctx.fillStyle = '#0f172a';
                            ctx.fillText(text, tx + 4, ty + 11);
                        }
                    }
                }
            }
            if (activeBox.value) {
                ctx.strokeStyle = '#ef4444'; // rose-500
                ctx.lineWidth = 2;
                ctx.strokeRect(
                    activeBox.value.x1, activeBox.value.y1,
                    activeBox.value.x2 - activeBox.value.x1,
                    activeBox.value.y2 - activeBox.value.y1
                );
            }
        };

        const getPointerPos = (e) => {
            const rect = mainCanvas.value.getBoundingClientRect();
            const px = (e.clientX - rect.left) * (mainCanvas.value.width / Math.max(1, rect.width));
            const py = (e.clientY - rect.top) * (mainCanvas.value.height / Math.max(1, rect.height));
            return {
                x: Math.max(0, Math.min(mainCanvas.value.width, px)),
                y: Math.max(0, Math.min(mainCanvas.value.height, py))
            };
        };

        const onCanvasWheel = (e) => {
            if (!canvasImageLoaded.value || !canvasWrapper.value) return;
            // 防止页面跟随滚动
            if (e.cancelable) {
                e.preventDefault();
            }
            e.stopPropagation();
            const oldZoom = canvasZoom.value;
            const nextZoom = clamp(
                e.deltaY < 0 ? oldZoom * CANVAS_ZOOM_STEP : oldZoom / CANVAS_ZOOM_STEP,
                CANVAS_ZOOM_MIN,
                CANVAS_ZOOM_MAX
            );
            if (Math.abs(nextZoom - oldZoom) < 0.0001) return;

            const wrap = canvasWrapper.value;
            const wrapRect = wrap.getBoundingClientRect();
            const pointerX = e.clientX - wrapRect.left;
            const pointerY = e.clientY - wrapRect.top;
            const imgX = (wrap.scrollLeft + pointerX) / oldZoom;
            const imgY = (wrap.scrollTop + pointerY) / oldZoom;

            canvasZoom.value = Number(nextZoom.toFixed(4));

            nextTick(() => {
                const desiredLeft = imgX * canvasZoom.value - pointerX;
                const desiredTop = imgY * canvasZoom.value - pointerY;
                const maxLeft = Math.max(0, wrap.scrollWidth - wrap.clientWidth);
                const maxTop = Math.max(0, wrap.scrollHeight - wrap.clientHeight);
                wrap.scrollLeft = clamp(desiredLeft, 0, maxLeft);
                wrap.scrollTop = clamp(desiredTop, 0, maxTop);
            });
        };

        const onCanvasDown = (e) => {
            canvasPasteArmed.value = true;
            if (!canvasImageLoaded.value) return;
            isDrawing.value = true;
            startPoint.value = getPointerPos(e);
            activeBox.value = { ...startPoint.value, x2: startPoint.value.x, y2: startPoint.value.y };
            previewInstances.value = [];
            mainCanvas.value.setPointerCapture(e.pointerId);
            redrawCanvas();
        };

        const onCanvasMove = (e) => {
            if (!isDrawing.value) return;
            const p = getPointerPos(e);
            activeBox.value = {
                x1: Math.min(startPoint.value.x, p.x),
                y1: Math.min(startPoint.value.y, p.y),
                x2: Math.max(startPoint.value.x, p.x),
                y2: Math.max(startPoint.value.y, p.y)
            };
            redrawCanvas();
        };

        const onCanvasUp = (e) => {
            if (!isDrawing.value) return;
            isDrawing.value = false;
            redrawCanvas();
            if (
                activeTab.value === 'template' &&
                config.value.reference_preview_enabled &&
                selectedReference.value &&
                activeBox.value
            ) {
                requestReferencePreview(false, true);
            }
        };

        const clearBox = () => {
            activeBox.value = null;
            previewInstances.value = [];
            redrawCanvas();
        };

        const activateCanvasPaste = () => {
            canvasPasteArmed.value = true;
            nextTick(() => {
                try {
                    canvasWrapper.value?.focus({ preventScroll: true });
                } catch (err) {
                    // ignore focus failures on older browsers
                }
            });
        };

        const handleGlobalPointerDown = (e) => {
            const wrap = canvasWrapper.value;
            if (!wrap) {
                canvasPasteArmed.value = false;
                return;
            }
            canvasPasteArmed.value = wrap.contains(e.target);
        };

        const getClipboardImageFile = (clipboardData) => {
            if (!clipboardData || !clipboardData.items) return null;
            for (const item of clipboardData.items) {
                if (!item || item.kind !== 'file') continue;
                const file = item.getAsFile ? item.getAsFile() : null;
                const normalized = normalizeImageFile(file);
                if (normalized) return normalized;
            }
            return null;
        };

        const dataUrlToFile = (dataUrl) => {
            const text = String(dataUrl || '');
            const match = text.match(/^data:(image\/[a-zA-Z0-9.+-]+);base64,(.+)$/);
            if (!match) return null;
            const mime = String(match[1] || '').toLowerCase();
            const b64 = String(match[2] || '');
            const bin = atob(b64);
            const bytes = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
            const blob = new Blob([bytes], { type: mime || 'image/png' });
            return normalizeImageFile(blob);
        };

        const getClipboardImageFromHtml = (clipboardData) => {
            if (!clipboardData || typeof clipboardData.getData !== 'function') return null;
            const html = String(clipboardData.getData('text/html') || '').trim();
            if (!html) return null;
            try {
                const doc = new DOMParser().parseFromString(html, 'text/html');
                const img = doc.querySelector('img[src^="data:image/"]');
                const src = String(img?.getAttribute('src') || '');
                return dataUrlToFile(src);
            } catch (err) {
                return null;
            }
        };

        const getClipboardImageFromText = (clipboardData) => {
            if (!clipboardData || typeof clipboardData.getData !== 'function') return null;
            const text = String(clipboardData.getData('text/plain') || '').trim();
            if (!text.startsWith('data:image/')) return null;
            return dataUrlToFile(text);
        };

        const readClipboardImageViaNavigator = async () => {
            if (!navigator?.clipboard?.read) return null;
            try {
                const items = await navigator.clipboard.read();
                for (const item of items || []) {
                    const imageType = Array.isArray(item.types)
                        ? item.types.find(type => String(type || '').toLowerCase().startsWith('image/'))
                        : '';
                    if (!imageType) continue;
                    const blob = await item.getType(imageType);
                    const normalized = normalizeImageFile(blob);
                    if (normalized) return normalized;
                }
                return null;
            } catch (err) {
                return null;
            }
        };

        const resolveClipboardImageFile = async (clipboardData) => {
            const directFile = getClipboardImageFile(clipboardData);
            if (directFile) return directFile;
            const htmlFile = getClipboardImageFromHtml(clipboardData);
            if (htmlFile) return htmlFile;
            const textFile = getClipboardImageFromText(clipboardData);
            if (textFile) return textFile;
            return await readClipboardImageViaNavigator();
        };

        const processPasteEvent = async (e) => {
            if (!e || typeof e !== 'object') return;
            if (handledPasteEvents.has(e)) return;
            handledPasteEvents.add(e);
            if (!canvasPasteArmed.value) return;
            if (activeTab.value !== 'template' && activeTab.value !== 'visual') return;
            const imageFile = await resolveClipboardImageFile(e.clipboardData);
            if (!imageFile) return;
            if (e.cancelable) e.preventDefault();
            try {
                await uploadAssetFile(imageFile, 'reference');
                appendLog('Clipboard image pasted to Reference List', 'ok');
            } catch (err) {
                appendLog(`Paste failed: ${err.message}`, 'err');
            }
        };

        const getDataTransferImageFile = (dataTransfer) => {
            if (!dataTransfer) return null;
            const items = Array.from(dataTransfer.items || []);
            for (const item of items) {
                if (!item || item.kind !== 'file') continue;
                const file = item.getAsFile ? item.getAsFile() : null;
                const normalized = normalizeImageFile(file);
                if (normalized) return normalized;
            }
            const files = Array.from(dataTransfer.files || []);
            for (const file of files) {
                const normalized = normalizeImageFile(file);
                if (normalized) return normalized;
            }
            return null;
        };

        const handleCanvasDragEnter = (e) => {
            const imageFile = getDataTransferImageFile(e?.dataTransfer);
            if (!imageFile) return;
            isCanvasDragActive.value = true;
            canvasPasteArmed.value = true;
        };

        const handleCanvasDragOver = (e) => {
            const imageFile = getDataTransferImageFile(e?.dataTransfer);
            if (!imageFile) return;
            isCanvasDragActive.value = true;
            canvasPasteArmed.value = true;
            if (e?.dataTransfer) e.dataTransfer.dropEffect = 'copy';
        };

        const handleCanvasDragLeave = (e) => {
            const current = e?.currentTarget;
            const related = e?.relatedTarget;
            if (current && related && current.contains(related)) return;
            isCanvasDragActive.value = false;
        };

        const handleCanvasDrop = async (e) => {
            isCanvasDragActive.value = false;
            canvasPasteArmed.value = true;
            const imageFile = getDataTransferImageFile(e?.dataTransfer);
            if (!imageFile) return;
            try {
                await uploadAssetFile(imageFile, 'reference');
                appendLog('Dropped image imported to Reference List', 'ok');
            } catch (err) {
                appendLog(`Drop import failed: ${err.message}`, 'err');
            }
        };

        const handleCanvasPaste = async (e) => {
            if (e && typeof e.stopPropagation === 'function') e.stopPropagation();
            await processPasteEvent(e);
        };

        const handleGlobalPaste = async (e) => {
            await processPasteEvent(e);
        };

        // Resize observer for canvas
        onMounted(() => {
            const observer = new ResizeObserver(() => {
                if (canvasImageLoaded.value) {
                    fitCanvas();
                    redrawCanvas();
                }
            });
            if (canvasWrapper.value) observer.observe(canvasWrapper.value);
            window.addEventListener('paste', handleGlobalPaste);
            window.addEventListener('pointerdown', handleGlobalPointerDown, true);

            // Initial checks
            if (authUsername.value) saveAuth();
            else refreshJobsList(); // to show empty state

            intervalIds.push(setInterval(refreshJobsList, 5000));
            intervalIds.push(setInterval(() => refreshModelStatus(true), 3000));
            intervalIds.push(setInterval(() => {
                if (typeof lucide !== 'undefined') lucide.createIcons();
            }, 1000));

            onUnmounted(() => {
                observer.disconnect();
                window.removeEventListener('paste', handleGlobalPaste);
                window.removeEventListener('pointerdown', handleGlobalPointerDown, true);
                for (const id of intervalIds) clearInterval(id);
                if (ws) ws.close();
            });
        });

        // Jobs Logic
        const refreshJobsList = async () => {
            if (!loggedInUser.value) {
                jobs.value = [];
                activeJob.value = null;
                return;
            }
            try {
                const activeJobId = activeJob.value?.job_id || '';
                const fetched = await fetchJson('/api/jobs');
                jobs.value = Array.isArray(fetched) ? fetched : [];
                const validIds = new Set(jobs.value.map(j => j.job_id));
                selectedJobIds.value = selectedJobIds.value.filter(id => validIds.has(id));
                if (activeJobId) {
                    if (!jobs.value.some(j => j.job_id === activeJobId)) {
                        activeJob.value = null;
                    }
                }
            } catch (err) {
                console.warn('Jobs logic refresh warn:', err);
            }
        };

        const toggleJob = async (job) => {
            if (!job || !job.job_id) return;
            if (activeJob.value && activeJob.value.job_id === job.job_id) {
                activeJob.value = null;
                return;
            }
            try {
                const fulJob = await fetchJson(`/api/jobs/${job.job_id}`);
                activeJob.value = fulJob;
                nextTick(() => {
                    if (typeof lucide !== 'undefined') lucide.createIcons();
                });
            } catch (err) {
                appendLog(`Expand failed: ${err.message}`, 'err');
            }
        };

        const _watchJobSocket = (jobId) => {
            if (ws) ws.close();
            if (!loggedInUser.value) return;
            let protocol = location.protocol === "https:" ? "wss" : "ws";
            ws = new WebSocket(`${protocol}://${location.host}/ws/jobs/${jobId}?user=${encodeURIComponent(loggedInUser.value)}`);
            ws.onmessage = (e) => {
                const data = JSON.parse(e.data);
                if (data && data.job_id) {
                    activeJob.value = data;
                    if (data.status === 'completed' || data.status === 'failed' || data.status === 'cancelled') {
                        const logType = data.status === 'completed' ? 'ok' : (data.status === 'cancelled' ? 'warn' : 'err');
                        appendLog(`Job ${data.job_id} -> ${data.status}`, logType);
                        refreshJobsList();
                        ws.close();
                    }
                }
            };
            ws.onerror = () => appendLog('Socket disconnected', 'warn');
        }

        const downloadJobResult = async (job) => {
            if (isDownloading.value) return;
            if (!job || job.status !== 'completed' || !job.job_id) return;
            try {
                isDownloading.value = true;
                const res = await fetch(`/api/jobs/${encodeURIComponent(job.job_id)}/result.zip`, { headers: buildAuthHeaders() });
                if (!res.ok) throw new Error(await res.text());
                const blob = await res.blob();
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `${job.job_id}_result.zip`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
            } catch (err) {
                appendLog(`Download failed: ${err.message}`, 'err');
            } finally {
                isDownloading.value = false;
            }
        };

        const downloadResult = async () => {
            await downloadJobResult(activeJob.value);
        };

        const deleteJob = async (job) => {
            if (!job || !job.job_id) return;
            if (job.status === 'running' || job.status === 'cancelling') {
                appendLog('Running job cannot be deleted', 'warn');
                return;
            }
            if (!confirm(`Delete job record ${job.job_id.slice(0, 8)}? (output files will be kept)`)) return;

            try {
                deletingJobId.value = job.job_id;
                await fetchJson(`/api/jobs/${encodeURIComponent(job.job_id)}?delete_output=false`, { method: 'DELETE' });
                selectedJobIds.value = selectedJobIds.value.filter(id => id !== job.job_id);
                if (activeJob.value && activeJob.value.job_id === job.job_id) {
                    activeJob.value = null;
                }
                await refreshJobsList();
                appendLog(`Job deleted: ${job.job_id.slice(0, 8)}`, 'ok');
            } catch (err) {
                appendLog(`Delete failed: ${err.message}`, 'err');
            } finally {
                deletingJobId.value = '';
            }
        };

        const isJobSelected = (jobId) => selectedJobIds.value.includes(jobId);

        const toggleJobSelection = (job) => {
            if (!job || !job.job_id) return;
            if (job.status === 'running' || job.status === 'cancelling') return;
            if (isJobSelected(job.job_id)) {
                selectedJobIds.value = selectedJobIds.value.filter(id => id !== job.job_id);
            } else {
                selectedJobIds.value = [...selectedJobIds.value, job.job_id];
            }
        };

        const toggleSelectAllJobs = () => {
            if (allSelectableSelected.value) {
                selectedJobIds.value = [];
                return;
            }
            selectedJobIds.value = [...selectableJobIds.value];
        };

        const batchDeleteSelectedJobs = async () => {
            if (!selectedJobIds.value.length || isBatchDeleting.value) return;
            if (!confirm(`Delete ${selectedJobIds.value.length} selected job records? (output files will be kept)`)) return;

            try {
                isBatchDeleting.value = true;
                const payload = {
                    job_ids: selectedJobIds.value,
                    delete_output: false
                };
                const res = await fetchJson('/api/jobs/batch-delete', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });

                const deleted = Array.isArray(res.deleted_job_ids) ? res.deleted_job_ids : [];
                const blocked = Array.isArray(res.blocked_job_ids) ? res.blocked_job_ids : [];
                const notFound = Array.isArray(res.not_found_job_ids) ? res.not_found_job_ids : [];

                selectedJobIds.value = selectedJobIds.value.filter(id => !deleted.includes(id));
                if (activeJob.value && deleted.includes(activeJob.value.job_id)) {
                    activeJob.value = null;
                }
                await refreshJobsList();

                appendLog(`Batch delete done: deleted ${deleted.length}`, deleted.length ? 'ok' : 'warn');
                if (blocked.length) appendLog(`Blocked running jobs: ${blocked.length}`, 'warn');
                if (notFound.length) appendLog(`Not found jobs: ${notFound.length}`, 'warn');
            } catch (err) {
                appendLog(`Batch delete failed: ${err.message}`, 'err');
            } finally {
                isBatchDeleting.value = false;
            }
        };

        const _dirnameFromPath = (filePath) => {
            const text = String(filePath || '').trim();
            if (!text) return '';
            const normalized = text.replace(/\\/g, '/');
            const idx = normalized.lastIndexOf('/');
            if (idx <= 0) return normalized;
            return normalized.slice(0, idx);
        };

        const buildExternalViewerUrl = (imagePath) => {
            const dirPath = _dirnameFromPath(imagePath);
            if (!dirPath) return '';
            const host = window.location.hostname || '127.0.0.1';
            return `http://${host}:8080/image-viewer?path=${encodeURIComponent(dirPath)}`;
        };

        const getResultImagePath = (res) => {
            if (!res) return '';
            if (resultViewTab.value === 'pasted' && res.pasted_preview_path) {
                return String(res.pasted_preview_path);
            }
            if (resultViewTab.value === 'prediction' && res.prediction_preview_path) {
                return String(res.prediction_preview_path);
            }
            return String(res.image_path || '');
        };

        const openExternalViewer = (res) => {
            const targetPath = getResultImagePath(res);
            const url = buildExternalViewerUrl(targetPath);
            if (!url) {
                appendLog('No image path found for external viewer', 'warn');
                return;
            }
            window.open(url, '_blank', 'noopener');
        };

        const stopJob = async (job) => {
            if (!job || !job.job_id) return;
            if (job.status !== 'running' && job.status !== 'cancelling' && job.status !== 'queued') return;
            if (!confirm(`Stop job ${job.job_id.slice(0, 8)}?`)) return;

            try {
                stoppingJobId.value = job.job_id;
                const updated = await fetchJson(`/api/jobs/${encodeURIComponent(job.job_id)}/stop`, { method: 'POST' });
                if (activeJob.value && activeJob.value.job_id === job.job_id) {
                    activeJob.value = updated;
                }
                await refreshJobsList();
                appendLog(`Stop requested: ${job.job_id.slice(0, 8)}`, 'warn');
            } catch (err) {
                appendLog(`Stop failed: ${err.message}`, 'err');
            } finally {
                stoppingJobId.value = '';
            }
        };

        // Submissions
        const submitTask = async () => {
            const mode = activeTab.value;
            let latestJobId = null;

            try {
                // Visual OneShot
                if (mode === 'visual') {
                    const file = singleImageUpload.value?.files[0];
                    if (!file) throw new Error("Upload source image first");
                    if (!activeBox.value) throw new Error("Draw bounding box first");
                    const x1 = Math.round(activeBox.value.x1 * canvasScale.x);
                    const y1 = Math.round(activeBox.value.y1 * canvasScale.y);
                    const x2 = Math.round(activeBox.value.x2 * canvasScale.x);
                    const y2 = Math.round(activeBox.value.y2 * canvasScale.y);
                    if ((x2 - x1) < 2 || (y2 - y1) < 2) throw new Error("Box too small");

                    const form = new FormData();
                    form.set('image', file);
                    form.set('x1', x1); form.set('y1', y1); form.set('x2', x2); form.set('y2', y2);
                    form.set('conf', config.value.conf);
                    form.set('prompt_label', config.value.prompt_label);

                    appendLog('Running OneShot Visual task...');
                    const res = await fetchJson('/api/oneshot/visual', { method: 'POST', body: form });
                    appendLog(`Visual Task Done: ${res.num_instances} instances found`, 'ok');
                    return;
                }

                // Batch tasks require selected datasets
                if (!selectedDatasets.value.length) throw new Error("Select dataset(s) first");

                for (const imageDir of selectedDatasets.value) {
                    const payload = {
                        image_dir: imageDir,
                        conf: config.value.conf,
                        recursive: config.value.recursive,
                        save_visualization: config.value.save_visualization,
                        prompt_label: config.value.prompt_label
                    };

                    let endpoint = '';
                    if (mode === 'template') {
                        payload.template_prompt_mode = config.value.template_prompt_mode;
                        if (config.value.template_prompt_mode === 'stitch') {
                            if (!selectedReference.value || !activeBox.value) throw new Error("Stitch mode requires reference image with bounding box");
                            const x1 = Math.round(activeBox.value.x1 * canvasScale.x);
                            const y1 = Math.round(activeBox.value.y1 * canvasScale.y);
                            const x2 = Math.round(activeBox.value.x2 * canvasScale.x);
                            const y2 = Math.round(activeBox.value.y2 * canvasScale.y);
                            payload.reference_image = selectedReference.value;
                            payload.example_bbox = [x1, y1, x2, y2];
                        } else if (selectedTemplates.value.length) {
                            payload.template_images = [...selectedTemplates.value];
                        } else {
                            if (!selectedReference.value || !activeBox.value) throw new Error("Need template image, OR reference image with bounding box");
                            const x1 = Math.round(activeBox.value.x1 * canvasScale.x);
                            const y1 = Math.round(activeBox.value.y1 * canvasScale.y);
                            const x2 = Math.round(activeBox.value.x2 * canvasScale.x);
                            const y2 = Math.round(activeBox.value.y2 * canvasScale.y);
                            payload.reference_image = selectedReference.value;
                            payload.example_bbox = [x1, y1, x2, y2];
                        }
                        payload.paste_x = config.value.paste_x;
                        payload.paste_y = config.value.paste_y;
                        payload.paste_filter_iou = config.value.paste_filter_iou;
                        payload.save_result_visualization = config.value.save_result_visualization;
                        payload.exclude_paste_instance = config.value.exclude_paste_instance;
                        payload.sliding_window_enabled = config.value.sliding_window_enabled;
                        payload.sliding_window_mode = config.value.sliding_window_mode;
                        payload.strip_overlap_ratio = config.value.strip_overlap_ratio;
                        payload.large_window_width = config.value.large_window_width;
                        payload.large_window_height = config.value.large_window_height;
                        payload.large_overlap_x_ratio = config.value.large_overlap_x_ratio;
                        payload.large_overlap_y_ratio = config.value.large_overlap_y_ratio;
                        payload.merge_iou = config.value.merge_iou;
                        endpoint = '/api/jobs/template_visual';
                    }
                    else if (mode === 'text') {
                        const prompts = config.value.prompt.split(',').map(s => s.trim()).filter(Boolean);
                        if (!prompts.length) throw new Error("Enter valid text prompt");
                        payload.prompt = prompts;
                        endpoint = '/api/jobs/text';
                    }
                    else if (mode === 'points') {
                        // Simplified points submission (assume global by default for this new clean UI)
                        payload.global_points = config.value.global_points || [];
                        payload.allow_default_points = true;
                        endpoint = '/api/jobs/points';
                    }

                    appendLog(`Queueing ${mode} job on ${imageDir}...`);
                    const res = await fetchJson(endpoint, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                    });
                    latestJobId = res.job_id;
                }

                if (latestJobId) _watchJobSocket(latestJobId);
                await refreshJobsList();

            } catch (err) {
                appendLog(err.message, 'err');
            }
        };

        // Tab switching fix for canvas bounding box
        watch(activeTab, (newTab) => {
            activeBox.value = null; // Clear box on tab switch
            previewInstances.value = [];
            // Clear box if switching to visual -> template or vice versa and source changed
            if (newTab === 'visual') {
                selectedReference.value = ''; // Detach template ref
                imageObj = null; canvasImageLoaded.value = false; redrawCanvas();
                resetCanvasViewport();
                if (singleImageUpload.value && singleImageUpload.value.files[0]) {
                    loadBlobIntoCanvas(singleImageUpload.value.files[0]);
                }
            } else if (newTab === 'template') {
                imageObj = null; canvasImageLoaded.value = false; redrawCanvas();
                resetCanvasViewport();
                if (selectedReference.value) {
                    selectReference(selectedReference.value, { toggle: false }); // Trigger reload
                }
            }
        });

        return {
            locale, t, toggleLocale,
            advSettingsOpen,
            isDatasetsOpen, isReferenceOpen, isPatchOpen,
            authUsername, loggedInUser, saveAuth,
            tabs, activeTab, activeTabLabel,
            datasets, selectedDatasets, expandedDatasets, handleDatasetUpload, toggleDatasetSelection, toggleDatasetExpand, deleteDataset, refreshStorage,
            referenceAssets, selectedReference, selectReference, handleAssetUpload, deleteAsset,
            templateAssets, selectedTemplates, toggleTemplateSelection,
            config,
            jobs, activeJob, resultViewTab, toggleJob, downloadResult, downloadJobResult, deleteJob, stopJob, isDownloading, deletingJobId, stoppingJobId,
            selectedJobIds, selectedJobCount, isBatchDeleting, allSelectableSelected, isJobSelected, toggleJobSelection, toggleSelectAllJobs, batchDeleteSelectedJobs,
            modelStatus, modelStatusText, modelStatusPillClass, modelStatusDotClass, modelStatusTitle,
            buildExternalViewerUrl, getResultImagePath, openExternalViewer,
            autoLogs, formatTimeShort,
            mainCanvas, canvasWrapper, canvasImageLoaded, canvasStyle, onCanvasWheel, onCanvasDown, onCanvasMove, onCanvasUp, activeBox, clearBox, currentBoxStr, canvasZoomPercent,
            activateCanvasPaste,
            handleCanvasPaste,
            isCanvasDragActive, handleCanvasDragEnter, handleCanvasDragOver, handleCanvasDragLeave, handleCanvasDrop,
            singleImageUpload, loadSingleVisualImage,
            previewInstances, previewBusy, requestReferencePreview,
            canSubmit, submitTask
        };
    }
});

app.component('lazy-image', LazyImage);
app.mount('#app');
