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
        uploadAction: '上传',
        previewAction: '预览',
        selectAction: '选择',
        deselectAction: '取消选择',
        uploadZip: '上传 ZIP 或拖拽到此处',
        datasetsAreaHint: '拖拽 ZIP 到列表或使用上传按钮',
        referenceAreaHint: '拖拽图像到列表或使用上传按钮',
        patchAreaHint: '拖拽图像到列表或使用上传按钮',
        dropToUploadZip: '释放以上传 ZIP',
        dropToUploadImage: '释放以上传图像',
        noDatasets: '未找到数据集',
        noImages: '无可用图像',
        loading: '加载中...',
        referenceList: '参考图列表',
        uploadRefImage: '上传目标参考图',
        patchAssets: '扣图素材',
        selected: '已选',
        uploadPatch: '上传扣图素材',
        uploadDatasetMonitor: '数据集上传',
        uploadReferenceMonitor: '参考图上传',
        uploadPatchMonitor: '扣图素材上传',
        uploadingShort: '上传中',
        uploadDone: '完成',
        uploadFailed: '失败',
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
        saveToPatch: '保存到扣图素材',
        reset: '重置',
        // Bottom bar
        uploadSource: '上传源图像',
        datasetsTarget: '个数据集已选',
        targetRequired: '请选择数据集',
        run: '运行',
        runCurrent: '分割当前图像',
        manualMode: '手动标注',
        manualLoadingImages: '加载图像列表中...',
        manualNoImages: '当前任务或所选数据集中无图像',
        manualDrawHint: 'Q 键框选，W 键进入点提示；点模式下每次加点都会自动分割，再按一次 W 结束当前目标并开始下一个；F/G 切换前景/背景，E 创建或完成任务；鼠标拖拽可平移',
        manualPrev: '上一张',
        manualNext: '下一张',
        manualResultList: '分割结果',
        manualAutoSegmenting: '自动分割中...',
        manualCreatingTask: '创建任务中...',
        manualFinishingTask: '完成标注中...',
        manualCreateTask: '创建手动标注任务',
        manualFinishTask: '完成标注',
        manualResumeTask: '继续标注',
        manualQuickConf: '快速阈值',
        manualShortcutHint: 'Q 框 | W 点/完成当前目标 | F/G 前景/背景 | C 清点 | E 创建/完成 | R 刷新 | 拖拽平移',
        manualPanMode: '平移',
        manualSingleMode: '单目标',
        manualPointMode: '点提示',
        manualDelete: '删除',
        manualReplace: '改',
        manualReplaceCancel: '取消改',
        manualReplaceHint: '已选择替换目标，框选后将替换该实例',
        manualDatasetHint: '手动标注任务支持当前选中的一个或多个数据集',
        manualDropHint: '可将任务历史结果拖拽到画布继续编辑',
        manualImport: '导入清洗',
        manualImportAll: '导入全部',
        manualImporting: '导入中...',
        manualImportHint: '导入到 Manual Annotate 做补漏/删误标',
        manualImportAllHint: '将该任务全部结果导入 Manual Annotate 清洗',
        manualRefreshResults: '更新标注/预测',
        manualRefreshingResults: '更新中...',
        manualRefreshResultsHint: '将清洗标注回写任务并刷新预测结果图',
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
        annotating: '标注中',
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
        uploadAction: 'Upload',
        previewAction: 'Preview',
        selectAction: 'Select',
        deselectAction: 'Deselect',
        uploadZip: 'Upload ZIP or drag here',
        datasetsAreaHint: 'Drop ZIP files into the list or use the upload button',
        referenceAreaHint: 'Drop images into the list or use the upload button',
        patchAreaHint: 'Drop images into the list or use the upload button',
        dropToUploadZip: 'Release to upload ZIP',
        dropToUploadImage: 'Release to upload image',
        noDatasets: 'No datasets found',
        noImages: 'No images available',
        loading: 'Loading...',
        referenceList: 'Reference List',
        uploadRefImage: 'Upload Target Image',
        patchAssets: 'Patch Assets',
        selected: 'Selected',
        uploadPatch: 'Upload Crop/Patch Image',
        uploadDatasetMonitor: 'Dataset Upload',
        uploadReferenceMonitor: 'Reference Upload',
        uploadPatchMonitor: 'Patch Upload',
        uploadingShort: 'Uploading',
        uploadDone: 'Done',
        uploadFailed: 'Failed',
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
        runCurrent: 'Segment Current',
        manualMode: 'Manual Annotate',
        manualLoadingImages: 'Loading image list...',
        manualNoImages: 'No images in current task or selected datasets',
        manualDrawHint: 'Press Q for box prompt, W for point prompt; in point mode each click auto-segments, press W again to finish the current target and start the next; F/G switch fg/bg, E creates or finishes the task; drag mouse to pan',
        manualPrev: 'Prev',
        manualNext: 'Next',
        manualResultList: 'Results',
        manualAutoSegmenting: 'Auto segmenting...',
        manualCreatingTask: 'Creating task...',
        manualFinishingTask: 'Finishing...',
        manualCreateTask: 'Create Manual Task',
        manualFinishTask: 'Finish Annotation',
        manualResumeTask: 'Resume',
        manualQuickConf: 'Quick Conf',
        manualShortcutHint: 'Q Box | W Point/Finish Target | F/G Fg/Bg | C Clear Points | E Create/Finish | R Refresh | Drag to Pan',
        manualPanMode: 'Pan',
        manualSingleMode: 'Single',
        manualPointMode: 'Point',
        manualDelete: 'Delete',
        manualReplace: 'Replace',
        manualReplaceCancel: 'Cancel',
        manualReplaceHint: 'Replace target selected, draw a box to update it',
        manualDatasetHint: 'Manual annotation tasks support one or more selected datasets',
        manualDropHint: 'Drag completed result to canvas for editing',
        manualImport: 'Import',
        manualImportAll: 'Import All',
        manualImporting: 'Importing...',
        manualImportHint: 'Import to Manual Annotate for cleanup',
        manualImportAllHint: 'Import all job results into Manual Annotate for cleanup',
        manualRefreshResults: 'Sync Cleaned',
        manualRefreshingResults: 'Syncing...',
        manualRefreshResultsHint: 'Write cleaned annotations back and refresh prediction previews',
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
        annotating: 'Annotating',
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
            { id: 'manual', label: 'Manual Annotate' },
            { id: 'text', label: 'Text Prompt' }
        ];
        const activeTab = ref('template');

        // Config values
        // Left Sidebar accordion state
        const isDatasetsOpen = ref(true);
        const isReferenceOpen = ref(true);
        const isPatchOpen = ref(true);
        const datasetPanelRef = ref(null);
        const referencePanelRef = ref(null);
        const patchPanelRef = ref(null);
        const sidebarSectionWeights = ref({
            dataset: 1,
            reference: 1,
            template: 1
        });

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
        const datasetExpandRequestSeq = ref({});
        const datasetUploadInput = ref(null);
        const referenceUploadInput = ref(null);
        const patchUploadInput = ref(null);
        const sidebarDropTarget = ref('');
        const referenceAssets = ref([]);
        const selectedReference = ref('');
        const templateAssets = ref([]);
        const selectedTemplates = ref([]);
        const canvasPreviewKind = ref('');
        const canvasPreviewPath = ref('');
        const templatePendingPreviewPath = ref('');

        // Jobs
        const jobs = ref([]);
        const activeJob = ref(null);
        const resultViewTab = ref('prediction');
        const isDownloading = ref(false);
        const deletingJobId = ref('');
        const isBatchDeleting = ref(false);
        const selectedJobIds = ref([]);
        const showJobSelection = ref(false);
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
        let uploadStatusClearTimer = null;

        const uploadStatus = ref({
            visible: false,
            active: false,
            scope: '',
            fileName: '',
            progress: 0,
            stage: 'idle',
            error: ''
        });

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
        const manualImages = ref([]);
        const manualImageIndex = ref(-1);
        const manualImageLoading = ref(false);
        const manualSegBusy = ref(false);
        const manualCreateJobBusy = ref(false);
        const manualSaveBusy = ref(false);
        const manualAnnotations = ref([]);
        const manualReplaceIndex = ref(-1);
        const manualSelectionMode = ref('pan'); // pan | box | point
        const manualPointLabel = ref(1); // 1 foreground, 0 background
        const manualPromptPoints = ref([]);
        const manualPointSessionIndex = ref(-1);
        const manualPointSegDirty = ref(false);
        const canvasBoxDrawArmed = ref(false); // template/visual: draw only when armed
        const canvasBoxDrawScope = ref('selected'); // selected | all
        const manualDatasetDir = ref('');
        const manualActiveImagePath = ref('');
        const manualActiveImageName = ref('');
        const manualOutputDir = ref('');
        const manualAnnotationCache = ref({});
        const manualAnnotationFileCache = ref({});
        const manualImageLoadSeq = ref(0);
        const manualImportingFromDrop = ref(false);
        const manualImportedJobId = ref('');
        const manualTaskJobId = ref('');
        const manualTaskImageDirs = ref([]);
        const manualTaskCompletedImages = ref([]);
        const manualPendingPreferredPath = ref('');
        const manualRefreshBusy = ref(false);
        const manualAutoSyncBusy = ref(false);
        const templatePreviewInstances = ref([]);
        const templatePreviewCache = ref({});
        const hoveredCanvasAnnotationIndex = ref(-1);

        // Internal state for canvas drawing
        let imageObj = null;
        let canvasScale = { x: 1, y: 1 };
        let sidebarResizeState = null;
        const isDrawing = ref(false);
        const isPanningCanvas = ref(false);
        const panStartPoint = ref({ x: 0, y: 0, left: 0, top: 0 });
        const startPoint = ref({ x: 0, y: 0 });
        const activeBox = ref(null); // {x1, y1, x2, y2}
        const canvasZoom = ref(1);
        const canvasBaseSize = ref({ width: 1, height: 1 });
        const CANVAS_ZOOM_MIN = 0.02;
        const CANVAS_ZOOM_MAX = 6;
        const CANVAS_ZOOM_STEP = 1.1;
        const SIDEBAR_MIN_SECTION_HEIGHT = 112;

        const clamp = (v, min, max) => Math.min(max, Math.max(min, v));

        const getSidebarSectionOpen = (key) => {
            if (key === 'dataset') return !!isDatasetsOpen.value;
            if (key === 'reference') return !!isReferenceOpen.value;
            if (key === 'template') return !!isPatchOpen.value;
            return false;
        };

        const getSidebarSectionPanel = (key) => {
            if (key === 'dataset') return datasetPanelRef.value;
            if (key === 'reference') return referencePanelRef.value;
            if (key === 'template') return patchPanelRef.value;
            return null;
        };

        const getSidebarSectionWeight = (key) => Math.max(0.05, Number(sidebarSectionWeights.value?.[key]) || 1);

        const getSidebarSectionStyle = (key) => {
            if (!getSidebarSectionOpen(key)) return {};
            return {
                flex: `${getSidebarSectionWeight(key)} 1 0%`
            };
        };

        const stopSidebarResize = () => {
            if (!sidebarResizeState) return;
            sidebarResizeState = null;
            window.removeEventListener('pointermove', handleSidebarResizeMove);
            window.removeEventListener('pointerup', stopSidebarResize);
            document.body.style.cursor = '';
            document.body.style.userSelect = '';
        };

        const handleSidebarResizeMove = (e) => {
            if (!sidebarResizeState) return;
            const deltaY = Number(e?.clientY || 0) - sidebarResizeState.startY;
            const combinedHeight = Math.max(1, sidebarResizeState.startUpperHeight + sidebarResizeState.startLowerHeight);
            const minSection = Math.min(SIDEBAR_MIN_SECTION_HEIGHT, Math.max(52, Math.floor((combinedHeight - 16) / 2)));
            const nextUpperHeight = clamp(
                sidebarResizeState.startUpperHeight + deltaY,
                minSection,
                combinedHeight - minSection
            );
            const nextLowerHeight = combinedHeight - nextUpperHeight;
            const upperWeight = sidebarResizeState.combinedWeight * (nextUpperHeight / combinedHeight);
            const lowerWeight = sidebarResizeState.combinedWeight * (nextLowerHeight / combinedHeight);

            sidebarSectionWeights.value = {
                ...sidebarSectionWeights.value,
                [sidebarResizeState.upperKey]: upperWeight,
                [sidebarResizeState.lowerKey]: lowerWeight
            };
        };

        const startSidebarResize = (upperKey, lowerKey, e) => {
            if (!getSidebarSectionOpen(upperKey) || !getSidebarSectionOpen(lowerKey)) return;
            const upperPanel = getSidebarSectionPanel(upperKey);
            const lowerPanel = getSidebarSectionPanel(lowerKey);
            if (!upperPanel || !lowerPanel) return;

            const upperRect = upperPanel.getBoundingClientRect();
            const lowerRect = lowerPanel.getBoundingClientRect();
            const combinedWeight = getSidebarSectionWeight(upperKey) + getSidebarSectionWeight(lowerKey);

            sidebarResizeState = {
                upperKey,
                lowerKey,
                startY: Number(e?.clientY || 0),
                startUpperHeight: upperRect.height,
                startLowerHeight: lowerRect.height,
                combinedWeight
            };

            window.addEventListener('pointermove', handleSidebarResizeMove);
            window.addEventListener('pointerup', stopSidebarResize);
            document.body.style.cursor = 'row-resize';
            document.body.style.userSelect = 'none';

            if (e?.preventDefault) e.preventDefault();
        };

        const toggleSidebarSection = (key) => {
            stopSidebarResize();
            if (key === 'dataset') {
                isDatasetsOpen.value = !isDatasetsOpen.value;
                return;
            }
            if (key === 'reference') {
                isReferenceOpen.value = !isReferenceOpen.value;
                return;
            }
            if (key === 'template') {
                isPatchOpen.value = !isPatchOpen.value;
            }
        };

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
        const canvasCursorClass = computed(() => {
            if (isPanningCanvas.value) return 'cursor-grabbing';
            if (activeTab.value === 'manual') {
                if (manualSelectionMode.value === 'box' || manualSelectionMode.value === 'point') return 'cursor-crosshair';
                if (hoveredCanvasAnnotationIndex.value >= 0) return 'cursor-pointer';
                return canvasImageLoaded.value ? 'cursor-grab' : 'cursor-default';
            }
            if (activeTab.value === 'template' || activeTab.value === 'visual') {
                if (canvasBoxDrawArmed.value) return 'cursor-crosshair';
                if (activeTab.value === 'template' && hoveredCanvasAnnotationIndex.value >= 0) return 'cursor-pointer';
                return canvasImageLoaded.value ? 'cursor-grab' : 'cursor-default';
            }
            return 'cursor-crosshair';
        });
        const canSubmit = computed(() => {
            if (activeTab.value === 'manual') return false;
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
        const manualTotalImages = computed(() => manualImages.value.length);
        const manualHasPrev = computed(() => manualImageIndex.value > 0);
        const manualHasNext = computed(() => (
            manualImageIndex.value >= 0 &&
            manualImageIndex.value < manualImages.value.length - 1
        ));
        const manualTaskCompletedCount = computed(() => manualTaskCompletedImages.value.length);
        const manualPointStats = computed(() => {
            const points = Array.isArray(manualPromptPoints.value) ? manualPromptPoints.value : [];
            let fg = 0;
            let bg = 0;
            for (const item of points) {
                if (Number(item?.label) === 0) bg += 1;
                else fg += 1;
            }
            return { total: points.length, fg, bg };
        });
        const activeManualAnnotationJobId = computed(() => {
            const loadedJobId = String(manualTaskJobId.value || '').trim();
            if (loadedJobId) {
                const loadedJob = jobs.value.find(job => String(job?.job_id || '').trim() === loadedJobId);
                if (
                    loadedJob &&
                    String(loadedJob.job_type || '').trim().toLowerCase() === 'manual_annotation' &&
                    String(loadedJob.status || '').trim().toLowerCase() === 'annotating'
                ) {
                    return loadedJobId;
                }
            }
            const activeJob = jobs.value.find((job) => (
                String(job?.job_type || '').trim().toLowerCase() === 'manual_annotation' &&
                String(job?.status || '').trim().toLowerCase() === 'annotating'
            ));
            return String(activeJob?.job_id || '').trim();
        });
        const manualTaskInProgress = computed(() => !!activeManualAnnotationJobId.value);
        const selectedJobCount = computed(() => selectedJobIds.value.length);
        const showJobCheckboxes = computed(() => showJobSelection.value || selectedJobCount.value > 0);
        const selectableJobIds = computed(() => jobs.value
            .filter(j => j && j.job_id && j.status !== 'running' && j.status !== 'cancelling' && j.status !== 'annotating')
            .map(j => j.job_id));
        const allSelectableSelected = computed(() => {
            if (!selectableJobIds.value.length) return false;
            return selectableJobIds.value.every(id => selectedJobIds.value.includes(id));
        });
        const uploadMonitorVisible = computed(() => !!uploadStatus.value.visible);
        const uploadMonitorProgress = computed(() => Math.max(0, Math.min(100, Math.round(uploadStatus.value.progress || 0))));
        const uploadMonitorScopeText = computed(() => {
            const scope = String(uploadStatus.value.scope || '').trim();
            if (scope === 'dataset') return t('uploadDatasetMonitor');
            if (scope === 'reference') return t('uploadReferenceMonitor');
            if (scope === 'template') return t('uploadPatchMonitor');
            return t('uploadAction');
        });
        const uploadMonitorStateText = computed(() => {
            const stage = String(uploadStatus.value.stage || '').trim();
            if (stage === 'done') return t('uploadDone');
            if (stage === 'error') return t('uploadFailed');
            return t('uploadingShort');
        });
        const uploadMonitorBarClass = computed(() => {
            const stage = String(uploadStatus.value.stage || '').trim();
            const scope = String(uploadStatus.value.scope || '').trim();
            if (stage === 'error') return 'bg-rose-500';
            if (scope === 'dataset') return 'bg-sky-400 shadow-[0_0_10px_rgba(56,189,248,0.45)]';
            if (scope === 'reference') return 'bg-emerald-400 shadow-[0_0_10px_rgba(52,211,153,0.45)]';
            return 'bg-amber-400 shadow-[0_0_10px_rgba(251,191,36,0.45)]';
        });
        const uploadMonitorPillClass = computed(() => {
            const stage = String(uploadStatus.value.stage || '').trim();
            const scope = String(uploadStatus.value.scope || '').trim();
            if (stage === 'done') return 'text-emerald-200 border-emerald-300/30 bg-emerald-500/15';
            if (stage === 'error') return 'text-rose-200 border-rose-300/30 bg-rose-500/15';
            if (scope === 'dataset') return 'text-sky-200 border-sky-300/30 bg-sky-500/15';
            if (scope === 'reference') return 'text-emerald-200 border-emerald-300/30 bg-emerald-500/15';
            return 'text-amber-200 border-amber-300/30 bg-amber-500/15';
        });
        const monitorJobStatuses = new Set(['queued', 'running', 'cancelling', 'cleaning', 'annotating']);
        const monitorJobs = computed(() => {
            const merged = new Map();
            const pushIfActive = (job) => {
                const jobId = String(job?.job_id || '').trim();
                if (!jobId) return;
                const status = String(job?.status || '').trim().toLowerCase();
                if (!monitorJobStatuses.has(status)) return;
                merged.set(jobId, job);
            };
            for (const job of jobs.value) pushIfActive(job);
            pushIfActive(activeJob.value);
            return [...merged.values()]
                .sort((a, b) => {
                    const ta = new Date(a?.created_at || 0).getTime();
                    const tb = new Date(b?.created_at || 0).getTime();
                    return tb - ta;
                })
                .slice(0, 4);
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

        const formatTimeCompact = (isoString) => {
            if (!isoString) return '-';
            const d = new Date(isoString);
            const now = new Date();
            const sameDay = (
                d.getFullYear() === now.getFullYear() &&
                d.getMonth() === now.getMonth() &&
                d.getDate() === now.getDate()
            );
            const hhmm = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            if (sameDay) return hhmm;
            const mm = String(d.getMonth() + 1).padStart(2, '0');
            const dd = String(d.getDate()).padStart(2, '0');
            return `${mm}-${dd} ${hhmm}`;
        };

        const inferProjectNameFromImageDir = (imageDir) => {
            const normalized = String(imageDir || '').replace(/\\/g, '/').replace(/\/+$/, '');
            if (!normalized) return '';
            const datasetMatch = normalized.match(/\/datasets\/([^/]+)/);
            if (datasetMatch && datasetMatch[1]) return datasetMatch[1];
            const parts = normalized.split('/').filter(Boolean);
            if (!parts.length) return '';
            const last = parts[parts.length - 1];
            if (last.toLowerCase() === 'files' && parts.length >= 2) {
                return parts[parts.length - 2];
            }
            return last;
        };

        const formatJobTitle = (job) => {
            const shortId = String(job?.job_id || '').slice(0, 8) || '-';
            const projectName = inferProjectNameFromImageDir(job?.image_dir);
            const confNum = Number(job?.conf);
            const confText = Number.isFinite(confNum) ? `conf=${confNum.toFixed(2)}` : '';
            if (projectName && confText) return `${confText} ${projectName}`;
            if (projectName) return projectName;
            if (confText) return `${confText} Job ${shortId}`;
            return shortId;
        };

        const formatJobTypeCompact = (jobType) => {
            const key = String(jobType || '').trim().toLowerCase();
            const mapZh = {
                template_visual: '模板',
                text: '文本',
                points: '点位',
                manual_annotation: '手标',
                manual_segment_all: '手动',
                visual_oneshot: '单图',
                unknown: '任务'
            };
            const mapEn = {
                template_visual: 'Template',
                text: 'Text',
                points: 'Points',
                manual_annotation: 'Manual',
                manual_segment_all: 'Manual',
                visual_oneshot: 'OneShot',
                unknown: 'Task'
            };
            const table = locale.value === 'zh' ? mapZh : mapEn;
            return table[key] || (locale.value === 'zh' ? '任务' : 'Task');
        };

        const formatJobStatusCompact = (status) => {
            const key = String(status || '').trim().toLowerCase();
            const mapZh = {
                completed: '完成',
                cleaned: '已清洗',
                cleaning: '清洗中',
                annotating: '标注中',
                running: '运行',
                queued: '排队',
                cancelling: '停止中',
                cancelled: '已停',
                failed: '失败'
            };
            const mapEn = {
                completed: 'Done',
                cleaned: 'Clean',
                cleaning: 'Cing',
                annotating: 'Annot',
                running: 'Run',
                queued: 'Queue',
                cancelling: 'Stop',
                cancelled: 'Cncl',
                failed: 'Fail'
            };
            const table = locale.value === 'zh' ? mapZh : mapEn;
            return table[key] || (locale.value === 'zh' ? '未知' : 'N/A');
        };

        const getJobStatusBadgeClass = (status) => {
            const key = String(status || '').trim().toLowerCase();
            if (key === 'completed') return 'text-emerald-700 border-emerald-300 bg-emerald-100';
            if (key === 'cleaned') return 'text-cyan-700 border-cyan-300 bg-cyan-100';
            if (key === 'cleaning') return 'text-sky-700 border-sky-300 bg-sky-100';
            if (key === 'annotating') return 'text-violet-700 border-violet-300 bg-violet-100';
            if (key === 'running') return 'text-amber-700 border-amber-300 bg-amber-100';
            if (key === 'queued') return 'text-sky-700 border-sky-300 bg-sky-100';
            if (key === 'cancelling') return 'text-orange-700 border-orange-300 bg-orange-100';
            if (key === 'cancelled') return 'text-slate-600 border-slate-300 bg-slate-100';
            if (key === 'failed') return 'text-rose-700 border-rose-300 bg-rose-100';
            return 'text-slate-600 border-slate-300 bg-slate-100';
        };
        const getMonitorJobPillClass = (status) => {
            const key = String(status || '').trim().toLowerCase();
            if (key === 'completed') return 'text-cta-300 border-cta-400/30';
            if (key === 'cleaned') return 'text-cyan-300 border-cyan-400/30';
            if (key === 'cleaning') return 'text-sky-300 border-sky-400/30';
            if (key === 'annotating') return 'text-violet-300 border-violet-400/30';
            if (key === 'running' || key === 'queued' || key === 'cancelling') return 'text-amber-300 border-amber-400/30';
            if (key === 'cancelled') return 'text-slate-300 border-slate-300/30';
            if (key === 'failed') return 'text-rose-300 border-rose-400/30';
            return 'text-slate-300 border-slate-300/30';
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

        const setCanvasPreviewSource = (kind = '', path = '') => {
            canvasPreviewKind.value = String(kind || '').trim();
            canvasPreviewPath.value = String(path || '').trim();
        };

        const fetchImageBlobByPath = async (path, options = {}) => {
            const assetPath = String(path || '').trim();
            if (!assetPath) throw new Error('Image path is required');

            let url = `/api/files/image?path=${encodeURIComponent(assetPath)}`;
            const baseDir = String(options.baseDir || '').trim();
            if (baseDir) url += `&base_dir=${encodeURIComponent(baseDir)}`;

            const res = await fetch(url, { headers: buildAuthHeaders() });
            if (!res.ok) throw new Error(`Preview fetch failed: HTTP ${res.status}`);
            return res.blob();
        };

        const clearUploadStatus = () => {
            if (uploadStatusClearTimer) {
                clearTimeout(uploadStatusClearTimer);
                uploadStatusClearTimer = null;
            }
            uploadStatus.value = {
                visible: false,
                active: false,
                scope: '',
                fileName: '',
                progress: 0,
                stage: 'idle',
                error: ''
            };
        };

        const scheduleUploadStatusClear = (delay = 1600) => {
            if (uploadStatusClearTimer) clearTimeout(uploadStatusClearTimer);
            uploadStatusClearTimer = setTimeout(() => {
                clearUploadStatus();
            }, delay);
        };

        const setUploadStatus = (scope, fileName, progress, stage = 'uploading', error = '') => {
            if (uploadStatusClearTimer) {
                clearTimeout(uploadStatusClearTimer);
                uploadStatusClearTimer = null;
            }
            uploadStatus.value = {
                visible: true,
                active: stage === 'uploading',
                scope: String(scope || ''),
                fileName: String(fileName || ''),
                progress: Math.max(0, Math.min(100, Number(progress || 0))),
                stage,
                error: String(error || '')
            };
        };

        const uploadJsonWithProgress = (url, form, monitor = {}) => new Promise((resolve, reject) => {
            const scope = String(monitor.scope || '').trim();
            const fileName = String(monitor.fileName || '').trim();
            setUploadStatus(scope, fileName, 0, 'uploading');

            const xhr = new XMLHttpRequest();
            xhr.open('POST', url, true);
            const headers = buildAuthHeaders();
            Object.entries(headers).forEach(([key, value]) => {
                if (value !== undefined && value !== null && value !== '') xhr.setRequestHeader(key, value);
            });

            xhr.upload.onprogress = (event) => {
                if (!event.lengthComputable) return;
                const percent = event.total > 0 ? (event.loaded / event.total) * 100 : 0;
                setUploadStatus(scope, fileName, percent, 'uploading');
            };

            xhr.onload = () => {
                let payload = null;
                try {
                    payload = xhr.responseText ? JSON.parse(xhr.responseText) : {};
                } catch (err) {
                    payload = null;
                }

                if (xhr.status >= 200 && xhr.status < 300) {
                    setUploadStatus(scope, fileName, 100, 'done');
                    scheduleUploadStatusClear();
                    resolve(payload || {});
                    return;
                }

                const message = payload?.detail || payload?.error || `HTTP ${xhr.status}`;
                setUploadStatus(scope, fileName, uploadStatus.value.progress || 0, 'error', message);
                scheduleUploadStatusClear(3200);
                reject(new Error(message));
            };

            xhr.onerror = () => {
                const message = 'Network error';
                setUploadStatus(scope, fileName, uploadStatus.value.progress || 0, 'error', message);
                scheduleUploadStatusClear(3200);
                reject(new Error(message));
            };

            xhr.onabort = () => {
                const message = 'Upload aborted';
                setUploadStatus(scope, fileName, uploadStatus.value.progress || 0, 'error', message);
                scheduleUploadStatusClear(3200);
                reject(new Error(message));
            };

            xhr.send(form);
        });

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
                    setCanvasPreviewSource('', '');
                    canvasImageLoaded.value = false;
                    activeBox.value = null;
                    templatePreviewInstances.value = [];
                    previewInstances.value = [];
                    hoveredCanvasAnnotationIndex.value = -1;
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
                datasetExpandRequestSeq.value[id] = (datasetExpandRequestSeq.value[id] || 0) + 1;
                return;
            }
            const requestSeq = (datasetExpandRequestSeq.value[id] || 0) + 1;
            datasetExpandRequestSeq.value[id] = requestSeq;
            expandedDatasets.value[id] = { loading: true, images: [] };
            try {
                const fetched = await fetchJson(`/api/storage/datasets/${encodeURIComponent(id)}/images`);
                if (datasetExpandRequestSeq.value[id] !== requestSeq || !expandedDatasets.value[id]) return;
                expandedDatasets.value[id] = { loading: false, images: Array.isArray(fetched) ? fetched : [] };
            } catch (err) {
                if (datasetExpandRequestSeq.value[id] !== requestSeq || !expandedDatasets.value[id]) return;
                expandedDatasets.value[id] = { loading: false, images: [], error: err.message };
            }
        };

        const selectReference = async (path, options = {}) => {
            const allowToggle = options.toggle !== false;
            const isShowingSameReference = (
                canvasPreviewKind.value === 'reference' &&
                canvasPreviewPath.value === String(path || '').trim()
            );
            if (allowToggle && selectedReference.value === path && isShowingSameReference) {
                selectedReference.value = '';
                setCanvasPreviewSource('', '');
                canvasImageLoaded.value = false;
                activeBox.value = null;
                templatePreviewInstances.value = [];
                previewInstances.value = [];
                hoveredCanvasAnnotationIndex.value = -1;
                canvasZoom.value = 1;
                redrawCanvas();
                return;
            }
            activeTab.value = 'template';
            selectedReference.value = path;
            setCanvasPreviewSource('', '');
            activeBox.value = null;
            const cached = templatePreviewCache.value[path] || [];
            applyTemplatePreviewInstances(cached, path, { updateCache: false });
            try {
                const blob = await fetchImageBlobByPath(path, {
                    baseDir: selectedDatasets.value[0] || ''
                });
                await loadBlobIntoCanvas(blob);
                setCanvasPreviewSource('reference', path);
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

        const normalizeZipFile = (file) => {
            if (!(file instanceof File)) return null;
            const name = String(file.name || '').trim();
            const type = String(file.type || '').toLowerCase();
            if (/\.zip$/i.test(name) || type.includes('zip')) return file;
            return null;
        };

        const uploadAssetFile = async (file, category) => {
            const normalized = normalizeImageFile(file);
            if (!normalized) throw new Error('Invalid image file');

            const form = new FormData();
            form.set('image', normalized, normalized.name || buildClipboardFileName(normalized));
            form.set('category', category === 'reference' ? 'template_reference' : 'template_patch');
            appendLog(`Uploading asset ${normalized.name || 'clipboard-image'}...`);

            const res = await uploadJsonWithProgress('/api/files/upload_image', form, {
                scope: category === 'reference' ? 'reference' : 'template',
                fileName: normalized.name || buildClipboardFileName(normalized)
            });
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

        const uploadDatasetZipFile = async (file) => {
            const normalized = normalizeZipFile(file);
            if (!normalized) throw new Error('Invalid ZIP file');

            const form = new FormData();
            form.set('dataset_zip', normalized);
            form.set('dataset_name', normalized.name.replace(/\.zip$/i, ''));
            appendLog(`Uploading dataset ${normalized.name}...`);

            const res = await uploadJsonWithProgress('/api/datasets/upload_zip', form, {
                scope: 'dataset',
                fileName: normalized.name
            });
            await refreshStorage();
            if (res.image_dir && !selectedDatasets.value.includes(res.image_dir)) {
                selectedDatasets.value.push(res.image_dir);
            }
            appendLog(`Dataset uploaded: ${res.total_images} images`, 'ok');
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

        const loadTemplateAssetPreview = async (assetPath) => {
            activeBox.value = null;
            previewInstances.value = [];
            templatePreviewInstances.value = [];
            hoveredCanvasAnnotationIndex.value = -1;
            canvasBoxDrawArmed.value = false;

            try {
                const blob = await fetchImageBlobByPath(assetPath);
                await loadBlobIntoCanvas(blob);
                setCanvasPreviewSource('template', assetPath);
            } catch (err) {
                appendLog(`Patch preview failed: ${err.message}`, 'err');
            }
        };

        const previewTemplateAsset = async (path) => {
            const assetPath = String(path || '').trim();
            if (!assetPath) return;

            if (activeTab.value !== 'template') {
                templatePendingPreviewPath.value = assetPath;
                activeTab.value = 'template';
                return;
            }

            await loadTemplateAssetPreview(assetPath);
        };

        const resolveDatasetIdFromImageDir = (datasetDir) => {
            const dir = String(datasetDir || '').trim();
            if (!dir) return '';
            const matched = datasets.value.find(ds => String(ds?.image_dir || '') === dir);
            if (matched?.dataset_id) return String(matched.dataset_id);
            const normalized = dir.replace(/\\/g, '/');
            const hit = normalized.match(/(?:^|\/)datasets\/([^/]+)/);
            return hit && hit[1] ? String(hit[1]) : '';
        };

        const fetchManualImagesForDataset = async (datasetDir) => {
            const dir = String(datasetDir || '').trim();
            if (!dir) return [];
            try {
                const res = await fetchJson(`/api/manual/images?image_dir=${encodeURIComponent(dir)}&recursive=${config.value.recursive ? 'true' : 'false'}`);
                return Array.isArray(res?.images) ? res.images : [];
            } catch (err) {
                const msg = String(err?.message || '');
                if (!/not found|http 404/i.test(msg)) throw err;
                const datasetId = resolveDatasetIdFromImageDir(dir);
                if (!datasetId) throw err;
                const legacy = await fetchJson(`/api/storage/datasets/${encodeURIComponent(datasetId)}/images?recursive=${config.value.recursive ? 'true' : 'false'}&limit=0`);
                return Array.isArray(legacy) ? legacy : [];
            }
        };

        const isManualAnnotationJob = (job) => String(job?.job_type || '').trim().toLowerCase() === 'manual_annotation';

        const previewDatasetImage = async (datasetDir, imagePath) => {
            const nextDir = String(datasetDir || '').trim();
            const nextPath = String(imagePath || '').trim();
            if (!nextDir || !nextPath) return;
            if (manualImageLoading.value || manualSegBusy.value || manualSaveBusy.value) return;

            const activeTaskId = String(activeManualAnnotationJobId.value || '').trim();
            if (activeTaskId) {
                const taskImage = manualImages.value.find(item => String(item?.path || '').trim() === nextPath);
                if (manualImages.value.length && !taskImage) {
                    appendLog('Finish current manual annotation task before switching datasets', 'warn');
                    return;
                }
                if (activeTab.value !== 'manual') {
                    activeTab.value = 'manual';
                    manualPendingPreferredPath.value = nextPath;
                    return;
                }
                await loadManualAnnotationTask(activeTaskId, {
                    preferredPath: nextPath,
                    keepCurrent: false,
                    silent: true
                });
                return;
            }

            manualImportedJobId.value = '';
            manualPendingPreferredPath.value = nextPath;

            const nextSelection = selectedDatasets.value.includes(nextDir)
                ? [...selectedDatasets.value]
                : [...selectedDatasets.value, nextDir];
            const sameSelection = (
                nextSelection.length === selectedDatasets.value.length &&
                nextSelection.every((dir, idx) => dir === selectedDatasets.value[idx])
            );

            if (!sameSelection) {
                selectedDatasets.value = nextSelection;
            }

            if (activeTab.value !== 'manual') {
                activeTab.value = 'manual';
                return;
            }

            if (!sameSelection) return;
            await loadManualImages({ keepCurrent: false, preferredPath: nextPath });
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

        const requestReferencePreview = async (saveToPatchAssets = false, silent = false, generationScopeOverride = null) => {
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
                    generation_scope: generationScopeOverride === 'all' || generationScopeOverride === 'selected'
                        ? generationScopeOverride
                        : (config.value.auto_similar_examples ? 'all' : 'selected'),
                    save_to_patch_assets: !!saveToPatchAssets,
                    patch_prefix: String(config.value.example_patch_prefix || 'patch'),
                    max_instances: 128
                };
                const res = await fetchJson('/api/oneshot/reference_preview', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                const incoming = normalizeTemplateInstanceList(res.instances || []);
                const merged = mergeTemplatePreviewInstances(incoming, selectedReference.value);
                if (saveToPatchAssets) {
                    const saved = Array.isArray(res.saved_patch_assets) ? res.saved_patch_assets : [];
                    if (saved.length) {
                        const mergedTemplates = [...selectedTemplates.value];
                        for (const p of saved) {
                            if (p && !mergedTemplates.includes(p)) mergedTemplates.push(p);
                        }
                        selectedTemplates.value = mergedTemplates;
                    }
                    await refreshStorage();
                    if (!silent) appendLog(`Saved ${saved.length} patch asset(s)`, saved.length ? 'ok' : 'warn');
                } else {
                    if (!silent) appendLog(`Preview ready: +${incoming.length}, total ${merged.length}`, 'ok');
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
                await uploadDatasetZipFile(file);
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

        const openSidebarUploadDialog = (kind) => {
            const mapping = {
                dataset: datasetUploadInput.value,
                reference: referenceUploadInput.value,
                template: patchUploadInput.value
            };
            const input = mapping[String(kind || '').trim()];
            if (input && typeof input.click === 'function') input.click();
        };

        const getSidebarDropFile = (kind, dataTransfer) => {
            const scope = String(kind || '').trim();
            if (scope === 'dataset') return getDataTransferZipFile(dataTransfer);
            if (scope === 'reference' || scope === 'template') return getDataTransferImageFile(dataTransfer);
            return null;
        };

        const handleSidebarListDragEnter = (kind, e) => {
            const file = getSidebarDropFile(kind, e?.dataTransfer);
            if (!file) return;
            sidebarDropTarget.value = String(kind || '');
            if (e?.dataTransfer) e.dataTransfer.dropEffect = 'copy';
        };

        const handleSidebarListDragOver = (kind, e) => {
            const file = getSidebarDropFile(kind, e?.dataTransfer);
            if (!file) return;
            sidebarDropTarget.value = String(kind || '');
            if (e?.dataTransfer) e.dataTransfer.dropEffect = 'copy';
        };

        const handleSidebarListDragLeave = (kind, e) => {
            const current = e?.currentTarget;
            const related = e?.relatedTarget;
            if (current && related && current.contains(related)) return;
            if (sidebarDropTarget.value === String(kind || '')) sidebarDropTarget.value = '';
        };

        const handleSidebarListDrop = async (kind, e) => {
            sidebarDropTarget.value = '';
            const scope = String(kind || '').trim();
            const file = getSidebarDropFile(scope, e?.dataTransfer);
            if (!file) return;
            try {
                if (scope === 'dataset') {
                    await uploadDatasetZipFile(file);
                    appendLog(`Dropped ZIP uploaded: ${file.name}`, 'ok');
                    return;
                }
                const category = scope === 'reference' ? 'reference' : 'template';
                await uploadAssetFile(file, category);
                appendLog(`Dropped image uploaded: ${file.name}`, 'ok');
            } catch (err) {
                appendLog(`Drop upload failed: ${err.message}`, 'err');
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

        const normalizeTemplateInstanceList = (items) => {
            if (!Array.isArray(items)) return [];
            const normalized = [];
            for (const raw of items) {
                if (!raw || typeof raw !== 'object') continue;
                const bboxRaw = Array.isArray(raw.bbox_xyxy) ? raw.bbox_xyxy : [];
                if (bboxRaw.length < 4) continue;
                const bbox = bboxRaw.slice(0, 4).map(v => Number(v || 0));
                if ((bbox[2] - bbox[0]) < 1 || (bbox[3] - bbox[1]) < 1) continue;
                const seg = Array.isArray(raw.segmentation)
                    ? raw.segmentation
                        .filter(pt => Array.isArray(pt) && pt.length >= 2)
                        .map(pt => [Number(pt[0] || 0), Number(pt[1] || 0)])
                    : [];
                const scoreNum = Number(raw.score);
                normalized.push({
                    id: normalized.length,
                    score: Number.isFinite(scoreNum) ? scoreNum : null,
                    bbox_xyxy: bbox,
                    segmentation: seg
                });
            }
            return normalized;
        };

        const cloneTemplateInstances = (items) => normalizeTemplateInstanceList(items).map((inst, idx) => ({
            id: idx,
            score: inst.score,
            bbox_xyxy: [...inst.bbox_xyxy],
            segmentation: Array.isArray(inst.segmentation) ? inst.segmentation.map(pt => [pt[0], pt[1]]) : []
        }));

        const templateBoxIou = (a, b) => {
            if (!Array.isArray(a) || !Array.isArray(b) || a.length < 4 || b.length < 4) return 0;
            const x1 = Math.max(Number(a[0] || 0), Number(b[0] || 0));
            const y1 = Math.max(Number(a[1] || 0), Number(b[1] || 0));
            const x2 = Math.min(Number(a[2] || 0), Number(b[2] || 0));
            const y2 = Math.min(Number(a[3] || 0), Number(b[3] || 0));
            const iw = Math.max(0, x2 - x1);
            const ih = Math.max(0, y2 - y1);
            const inter = iw * ih;
            if (inter <= 0) return 0;
            const areaA = Math.max(0, Number(a[2] || 0) - Number(a[0] || 0)) * Math.max(0, Number(a[3] || 0) - Number(a[1] || 0));
            const areaB = Math.max(0, Number(b[2] || 0) - Number(b[0] || 0)) * Math.max(0, Number(b[3] || 0) - Number(b[1] || 0));
            const union = areaA + areaB - inter;
            return union > 0 ? inter / union : 0;
        };

        const applyTemplatePreviewInstances = (items, referencePath, options = {}) => {
            const normalized = normalizeTemplateInstanceList(items);
            templatePreviewInstances.value = normalized;
            if (hoveredCanvasAnnotationIndex.value >= normalized.length) {
                hoveredCanvasAnnotationIndex.value = -1;
            }
            const path = String(referencePath || selectedReference.value || '');
            if (options.updateCache !== false && path) {
                templatePreviewCache.value = {
                    ...templatePreviewCache.value,
                    [path]: normalized
                };
            }
            if (activeTab.value === 'template') {
                previewInstances.value = cloneTemplateInstances(normalized);
                redrawCanvas();
            }
            return normalized;
        };

        const mergeTemplatePreviewInstances = (items, referencePath) => {
            const incoming = normalizeTemplateInstanceList(items);
            if (!incoming.length) return templatePreviewInstances.value;

            const merged = normalizeTemplateInstanceList(templatePreviewInstances.value);
            for (const cand of incoming) {
                let duplicateIdx = -1;
                for (let i = 0; i < merged.length; i++) {
                    if (templateBoxIou(cand.bbox_xyxy, merged[i].bbox_xyxy) >= 0.92) {
                        duplicateIdx = i;
                        break;
                    }
                }
                if (duplicateIdx >= 0) merged.splice(duplicateIdx, 1, cand);
                else merged.push(cand);
            }
            return applyTemplatePreviewInstances(merged, referencePath, { updateCache: true });
        };

        const deleteTemplatePreviewAnnotation = (idx) => {
            if (previewBusy.value) return;
            if (activeTab.value !== 'template') return;
            if (!Number.isInteger(idx) || idx < 0 || idx >= templatePreviewInstances.value.length) return;
            const next = normalizeTemplateInstanceList(templatePreviewInstances.value);
            next.splice(idx, 1);
            hoveredCanvasAnnotationIndex.value = -1;
            applyTemplatePreviewInstances(next, selectedReference.value, { updateCache: true });
            appendLog(`Template result deleted: #${idx + 1}`, 'ok');
        };

        const normalizeManualAnnotationList = (items, fallbackLabel = '') => {
            if (!Array.isArray(items)) return [];
            const labelDefault = String(fallbackLabel || config.value.prompt_label || 'object').trim() || 'object';
            const normalized = [];
            for (const raw of items) {
                if (!raw || typeof raw !== 'object') continue;
                const bboxRaw = Array.isArray(raw.bbox_xyxy) ? raw.bbox_xyxy : [];
                if (bboxRaw.length < 4) continue;
                const bbox = bboxRaw.slice(0, 4).map(v => Number(v || 0));
                if ((bbox[2] - bbox[0]) < 1 || (bbox[3] - bbox[1]) < 1) continue;
                const seg = Array.isArray(raw.segmentation)
                    ? raw.segmentation
                        .filter(pt => Array.isArray(pt) && pt.length >= 2)
                        .map(pt => [Number(pt[0] || 0), Number(pt[1] || 0)])
                    : [];
                const scoreNum = Number(raw.score);
                normalized.push({
                    id: normalized.length,
                    label: String(raw.label || labelDefault),
                    score: Number.isFinite(scoreNum) ? scoreNum : null,
                    bbox_xyxy: bbox,
                    segmentation: seg
                });
            }
            return normalized;
        };

        const getManualAnnotationFileMeta = (imagePath) => {
            const key = String(imagePath || '').trim();
            if (!key) return null;
            const cached = manualAnnotationFileCache.value[key];
            return cached && typeof cached === 'object' ? cached : null;
        };

        const syncManualAnnotationFileMeta = (imagePath, payload = {}) => {
            const key = String(imagePath || payload?.image_path || '').trim();
            if (!key) return;
            const jsonPath = String(payload?.json_path || '').trim();
            const xmlPath = String(payload?.xml_path || '').trim();
            if (!jsonPath && !xmlPath) return;
            manualAnnotationFileCache.value = {
                ...manualAnnotationFileCache.value,
                [key]: {
                    json_path: jsonPath,
                    xml_path: xmlPath
                }
            };
        };

        const applyManualAnnotations = (items, imagePath, options = {}) => {
            const normalized = normalizeManualAnnotationList(items);
            manualAnnotations.value = normalized;
            previewInstances.value = normalized.map(inst => ({
                id: inst.id,
                bbox_xyxy: Array.isArray(inst.bbox_xyxy) ? [...inst.bbox_xyxy] : [],
                score: inst.score,
                segmentation: Array.isArray(inst.segmentation) ? inst.segmentation.map(pt => [pt[0], pt[1]]) : []
            }));
            if (options.updateCache !== false && imagePath) {
                manualAnnotationCache.value = {
                    ...manualAnnotationCache.value,
                    [imagePath]: normalized
                };
            }
            if (manualReplaceIndex.value >= normalized.length) {
                manualReplaceIndex.value = -1;
            }
            if (hoveredCanvasAnnotationIndex.value >= normalized.length) {
                hoveredCanvasAnnotationIndex.value = -1;
            }
            redrawCanvas();
        };

        const clearManualImageState = () => {
            manualImageIndex.value = -1;
            manualActiveImagePath.value = '';
            manualActiveImageName.value = '';
            manualAnnotations.value = [];
            manualReplaceIndex.value = -1;
            manualSelectionMode.value = 'pan';
            manualPointLabel.value = 1;
            manualPromptPoints.value = [];
            manualPointSessionIndex.value = -1;
            manualPointSegDirty.value = false;
            previewInstances.value = [];
            activeBox.value = null;
            hoveredCanvasAnnotationIndex.value = -1;
            setCanvasPreviewSource('', '');
            imageObj = null;
            canvasImageLoaded.value = false;
            redrawCanvas();
            resetCanvasViewport();
        };

        const loadManualSavedAnnotations = async (imagePath, options = {}) => {
            const targetPath = String(imagePath || '').trim();
            if (!targetPath) return [];

            const cached = manualAnnotationCache.value[targetPath];
            const fallbackAnnotations = Array.isArray(cached) ? normalizeManualAnnotationList(cached) : [];
            const fileMeta = getManualAnnotationFileMeta(targetPath);
            const hasStoredSource = !!String(manualOutputDir.value || '').trim() || !!String(fileMeta?.json_path || '').trim();
            if (!hasStoredSource) {
                if (options.applyToCanvas !== false && manualActiveImagePath.value === targetPath) {
                    applyManualAnnotations(fallbackAnnotations, targetPath, { updateCache: false });
                }
                return fallbackAnnotations;
            }

            try {
                const res = await fetchJson('/api/manual/load-result', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        image_path: targetPath,
                        json_path: String(fileMeta?.json_path || '').trim() || null,
                        output_dir: manualOutputDir.value || null,
                        prompt_label: String(config.value.prompt_label || 'object')
                    })
                });
                const loadedAnnotations = normalizeManualAnnotationList(res.annotations || []);
                syncManualAnnotationFileMeta(targetPath, res);
                if (options.applyToCanvas !== false && manualActiveImagePath.value === targetPath) {
                    applyManualAnnotations(loadedAnnotations, targetPath, { updateCache: true });
                }
                return loadedAnnotations;
            } catch (err) {
                if (!options.silent) appendLog(`Manual annotation load failed: ${err.message}`, 'warn');
                if (options.applyToCanvas !== false && manualActiveImagePath.value === targetPath) {
                    applyManualAnnotations(fallbackAnnotations, targetPath, { updateCache: false });
                }
                return fallbackAnnotations;
            }
        };

        const loadManualImageAtIndex = async (nextIndex, options = {}) => {
            if (!manualImages.value.length) {
                clearManualImageState();
                return;
            }
            const idx = Math.max(0, Math.min(manualImages.value.length - 1, Number(nextIndex)));
            const item = manualImages.value[idx];
            if (!item || !item.path) return;

            const seq = manualImageLoadSeq.value + 1;
            manualImageLoadSeq.value = seq;
            manualImageLoading.value = true;
            try {
                const blob = await fetchImageBlobByPath(item.path);
                await loadBlobIntoCanvas(blob);
                if (manualImageLoadSeq.value !== seq) return;

                manualImageIndex.value = idx;
                manualActiveImagePath.value = item.path;
                manualActiveImageName.value = item.filename || '';
                setCanvasPreviewSource('dataset', item.path);
                manualReplaceIndex.value = -1;
                manualSelectionMode.value = 'pan';
                manualPromptPoints.value = [];
                manualPointSessionIndex.value = -1;
                manualPointSegDirty.value = false;
                activeBox.value = null;
                if (options.loadSaved !== false) {
                    await loadManualSavedAnnotations(item.path, { silent: true, applyToCanvas: true });
                } else {
                    const cached = manualAnnotationCache.value[item.path];
                    applyManualAnnotations(Array.isArray(cached) ? cached : [], item.path, { updateCache: false });
                }
            } catch (err) {
                if (manualImageLoadSeq.value === seq) {
                    appendLog(`Manual image load failed: ${err.message}`, 'err');
                }
            } finally {
                if (manualImageLoadSeq.value === seq) {
                    manualImageLoading.value = false;
                }
            }
        };

        const loadManualImages = async (options = {}) => {
            const preferredPath = String(options.preferredPath || manualPendingPreferredPath.value || '').trim();
            manualPendingPreferredPath.value = '';
            const keepCurrent = options.keepCurrent !== false && !preferredPath;
            const activeTaskId = options.ignoreTaskState ? '' : String(activeManualAnnotationJobId.value || '').trim();
            if (activeTaskId) {
                await loadManualAnnotationTask(activeTaskId, {
                    preferredPath,
                    keepCurrent,
                    silent: !!options.silent
                });
                return;
            }

            const datasetDirs = [...new Set(
                selectedDatasets.value
                    .map(item => String(item || '').trim())
                    .filter(Boolean)
            )];
            if (!datasetDirs.length) {
                manualImages.value = [];
                manualDatasetDir.value = '';
                manualTaskJobId.value = '';
                manualTaskImageDirs.value = [];
                manualTaskCompletedImages.value = [];
                manualOutputDir.value = '';
                manualAnnotationCache.value = {};
                manualAnnotationFileCache.value = {};
                clearManualImageState();
                return;
            }
            const datasetSignature = `${datasetDirs.join('||')}::${config.value.recursive ? '1' : '0'}`;
            const datasetChanged = manualDatasetDir.value !== datasetSignature;
            const previousPath = keepCurrent ? manualActiveImagePath.value : '';
            manualTaskJobId.value = '';
            manualTaskImageDirs.value = [];
            manualTaskCompletedImages.value = [];
            try {
                manualImageLoading.value = true;
                const mergedImages = [];
                const seenPaths = new Set();
                for (const datasetDir of datasetDirs) {
                    const rows = await fetchManualImagesForDataset(datasetDir);
                    for (const row of rows) {
                        const path = String(row?.path || '').trim();
                        if (!path || seenPaths.has(path)) continue;
                        seenPaths.add(path);
                        mergedImages.push({
                            path,
                            filename: String(row?.filename || '').trim()
                        });
                    }
                }
                manualImages.value = mergedImages;
                manualDatasetDir.value = datasetSignature;
                if (datasetChanged) {
                    manualOutputDir.value = '';
                    manualAnnotationCache.value = {};
                    manualAnnotationFileCache.value = {};
                }

                if (!manualImages.value.length) {
                    clearManualImageState();
                    return;
                }

                let targetIndex = 0;
                if (preferredPath) {
                    const found = manualImages.value.findIndex(it => it.path === preferredPath);
                    if (found >= 0) targetIndex = found;
                } else if (!datasetChanged && previousPath) {
                    const found = manualImages.value.findIndex(it => it.path === previousPath);
                    if (found >= 0) targetIndex = found;
                }
                await loadManualImageAtIndex(targetIndex, { loadSaved: false });
            } catch (err) {
                appendLog(`Manual list load failed: ${err.message}`, 'err');
            } finally {
                manualImageLoading.value = false;
            }
        };

        const loadManualAnnotationTask = async (jobId, options = {}) => {
            const targetJobId = String(jobId || activeManualAnnotationJobId.value || '').trim();
            if (!targetJobId) return false;

            const preferredPath = String(options.preferredPath || manualPendingPreferredPath.value || '').trim();
            manualPendingPreferredPath.value = '';
            const keepCurrent = options.keepCurrent !== false && !preferredPath;
            const previousPath = keepCurrent ? manualActiveImagePath.value : '';
            const switchingTask = String(manualTaskJobId.value || '').trim() !== targetJobId;

            try {
                manualImageLoading.value = true;
                const state = await fetchJson(`/api/jobs/${encodeURIComponent(targetJobId)}/manual-state`);
                const job = state?.job || {};
                const imageDirs = Array.isArray(state?.image_dirs)
                    ? state.image_dirs.map(item => String(item || '').trim()).filter(Boolean)
                    : [];
                const images = Array.isArray(state?.images)
                    ? state.images.map(item => ({
                        path: String(item?.path || '').trim(),
                        filename: String(item?.filename || '').trim()
                    })).filter(item => item.path)
                    : [];
                const completed = Array.isArray(state?.completed_images)
                    ? [...new Set(state.completed_images.map(item => String(item || '').trim()).filter(Boolean))]
                    : [];

                if (switchingTask) {
                    manualAnnotationCache.value = {};
                    manualAnnotationFileCache.value = {};
                }
                manualTaskJobId.value = targetJobId;
                manualTaskImageDirs.value = imageDirs;
                manualTaskCompletedImages.value = completed;
                manualImportedJobId.value = '';
                manualImages.value = images;
                manualDatasetDir.value = `task:${targetJobId}`;
                manualOutputDir.value = String(job?.output_dir || manualOutputDir.value || '').trim();
                if (imageDirs.length) {
                    selectedDatasets.value = [...imageDirs];
                }

                if (job && String(job.job_id || '').trim()) {
                    syncJobSummaryFromDetail(job);
                    if (activeJob.value && String(activeJob.value.job_id || '').trim() === targetJobId) {
                        activeJob.value = {
                            ...activeJob.value,
                            ...job
                        };
                    }
                }

                if (!manualImages.value.length) {
                    clearManualImageState();
                    return true;
                }

                let targetIndex = 0;
                if (preferredPath) {
                    const found = manualImages.value.findIndex(item => item.path === preferredPath);
                    if (found >= 0) targetIndex = found;
                } else if (!switchingTask && previousPath) {
                    const found = manualImages.value.findIndex(item => item.path === previousPath);
                    if (found >= 0) targetIndex = found;
                } else {
                    const completedSet = new Set(completed);
                    const firstPending = manualImages.value.findIndex(item => !completedSet.has(item.path));
                    if (firstPending >= 0) targetIndex = firstPending;
                }
                await loadManualImageAtIndex(targetIndex, { loadSaved: true });
                return true;
            } catch (err) {
                if (!options.silent) appendLog(`Manual task load failed: ${err.message}`, 'err');
                return false;
            } finally {
                manualImageLoading.value = false;
            }
        };

        const goManualPrevImage = async () => {
            if (!manualHasPrev.value) return;
            if (manualImageLoading.value || manualSegBusy.value || manualSaveBusy.value) return;
            await loadManualImageAtIndex(manualImageIndex.value - 1, { loadSaved: true });
        };

        const goManualNextImage = async () => {
            if (!manualHasNext.value) return;
            if (manualImageLoading.value || manualSegBusy.value || manualSaveBusy.value) return;
            await loadManualImageAtIndex(manualImageIndex.value + 1, { loadSaved: true });
        };

        const runManualSegmentation = async () => {
            if (activeTab.value !== 'manual') return;
            if (!manualActiveImagePath.value) {
                appendLog('No manual image loaded', 'warn');
                return;
            }
            const bbox = getCurrentExampleBox();
            const promptPoints = Array.isArray(manualPromptPoints.value)
                ? manualPromptPoints.value
                    .map(item => ({
                        x: Math.round(Number(item?.x || 0) * canvasScale.x),
                        y: Math.round(Number(item?.y || 0) * canvasScale.y),
                        label: Number(item?.label) === 0 ? 0 : 1
                    }))
                    .filter(item => Number.isFinite(item.x) && Number.isFinite(item.y))
                : [];
            if (!bbox && !promptPoints.length) {
                appendLog('Draw a box or add prompt points first', 'warn');
                return;
            }
            if (manualSegBusy.value) {
                if (manualSelectionMode.value === 'point') {
                    manualPointSegDirty.value = true;
                }
                return;
            }
            const targetPath = manualActiveImagePath.value;
            const fileMeta = getManualAnnotationFileMeta(targetPath);
            const requestKey = JSON.stringify({
                image: targetPath,
                mode: manualSelectionMode.value,
                bbox: bbox || [],
                points: promptPoints
            });
            if (manualSelectionMode.value === 'point') {
                manualPointSegDirty.value = false;
            }
            manualSegBusy.value = true;
            try {
                const payload = {
                    image_path: targetPath,
                    example_bbox: bbox || null,
                    points: promptPoints.map(item => [item.x, item.y]),
                    labels: promptPoints.map(item => item.label),
                    conf: Number(config.value.conf || 0.25),
                    half: true,
                    save_visualization: !!config.value.save_visualization,
                    prompt_label: String(config.value.prompt_label || 'object'),
                    output_dir: manualOutputDir.value || null,
                    json_path: String(fileMeta?.json_path || '').trim() || null
                };
                const res = await fetchJson('/api/manual/visual-segment', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                if (manualActiveImagePath.value !== targetPath) return;
                if (manualSelectionMode.value === 'point') {
                    const latestPoints = Array.isArray(manualPromptPoints.value)
                        ? manualPromptPoints.value
                            .map(item => ({
                                x: Math.round(Number(item?.x || 0) * canvasScale.x),
                                y: Math.round(Number(item?.y || 0) * canvasScale.y),
                                label: Number(item?.label) === 0 ? 0 : 1
                            }))
                            .filter(item => Number.isFinite(item.x) && Number.isFinite(item.y))
                        : [];
                    const latestKey = JSON.stringify({
                        image: manualActiveImagePath.value,
                        mode: manualSelectionMode.value,
                        bbox: [],
                        points: latestPoints
                    });
                    if (latestKey !== requestKey) {
                        manualPointSegDirty.value = true;
                        return;
                    }
                }
                manualOutputDir.value = String(res.output_dir || manualOutputDir.value || '');
                syncManualAnnotationFileMeta(targetPath, res);
                const existing = normalizeManualAnnotationList(manualAnnotations.value);
                const incoming = normalizeManualAnnotationList(res.annotations || []);
                const pointSessionIdx = Number(manualPointSessionIndex.value);
                const pointSessionActive = (
                    manualSelectionMode.value === 'point' &&
                    promptPoints.length > 0 &&
                    Number.isInteger(pointSessionIdx) &&
                    pointSessionIdx >= 0 &&
                    pointSessionIdx < existing.length
                );
                const replaceIdx = pointSessionActive ? pointSessionIdx : Number(manualReplaceIndex.value);
                const replacing = Number.isInteger(replaceIdx) && replaceIdx >= 0 && replaceIdx < existing.length;
                if (!incoming.length) {
                    appendLog(replacing ? 'Replace produced no result, keep original' : 'No new instance found', 'warn');
                    return;
                }

                let merged = [];
                if (replacing) {
                    merged = [...existing];
                    merged.splice(replaceIdx, 1, ...incoming);
                } else {
                    merged = [...existing, ...incoming];
                }
                applyManualAnnotations(merged, targetPath, { updateCache: true });
                const saved = await saveManualAnnotations(merged, { silent: true });
                if (!saved) {
                    applyManualAnnotations(existing, targetPath, { updateCache: true });
                    appendLog('Manual merge save failed', 'err');
                    return;
                }
                if (pointSessionActive) {
                    manualPointSessionIndex.value = replaceIdx;
                    appendLog(`Manual point update: #${replaceIdx + 1}`, 'ok');
                } else if (manualSelectionMode.value === 'point' && promptPoints.length > 0) {
                    manualPointSessionIndex.value = Math.max(0, merged.length - incoming.length);
                    appendLog(`Manual point target added: #${manualPointSessionIndex.value + 1}`, 'ok');
                } else if (replacing) {
                    manualReplaceIndex.value = -1;
                    appendLog(`Manual replaced: #${replaceIdx + 1} -> +${incoming.length}, total ${merged.length}`, 'ok');
                } else {
                    appendLog(`Manual segmented: +${incoming.length}, total ${merged.length}`, 'ok');
                }
                activeBox.value = null;
                if (manualSelectionMode.value !== 'point') {
                    manualPromptPoints.value = [];
                    manualSelectionMode.value = 'pan';
                    manualPointSessionIndex.value = -1;
                }
                redrawCanvas();
            } catch (err) {
                appendLog(`Manual segmentation failed: ${err.message}`, 'err');
            } finally {
                manualSegBusy.value = false;
                if (
                    manualSelectionMode.value === 'point' &&
                    manualPointSegDirty.value &&
                    manualPromptPoints.value.length &&
                    manualActiveImagePath.value === targetPath
                ) {
                    manualPointSegDirty.value = false;
                    runManualSegmentation();
                }
            }
        };

        const addManualPromptPoint = async (point, label = 1) => {
            if (!point || activeTab.value !== 'manual' || !canvasImageLoaded.value) return;
            const width = Number(mainCanvas.value?.width || 0);
            const height = Number(mainCanvas.value?.height || 0);
            manualPromptPoints.value = [
                ...manualPromptPoints.value,
                {
                    x: Math.max(0, Math.min(width, Number(point.x || 0))),
                    y: Math.max(0, Math.min(height, Number(point.y || 0))),
                    label: Number(label) === 0 ? 0 : 1
                }
            ];
            activeBox.value = null;
            redrawCanvas();
            await runManualSegmentation();
        };

        const clearManualPromptPoints = () => {
            manualPromptPoints.value = [];
            manualPointSessionIndex.value = -1;
            manualPointSegDirty.value = false;
            redrawCanvas();
        };

        const removeLastManualPromptPoint = async () => {
            const points = Array.isArray(manualPromptPoints.value) ? manualPromptPoints.value : [];
            if (!points.length) return false;

            manualPromptPoints.value = points.slice(0, -1);
            manualPointSegDirty.value = false;
            activeBox.value = null;
            redrawCanvas();

            if (manualPromptPoints.value.length) {
                await runManualSegmentation();
                return true;
            }

            const sessionIdx = Number(manualPointSessionIndex.value);
            if (
                Number.isInteger(sessionIdx) &&
                sessionIdx >= 0 &&
                sessionIdx < manualAnnotations.value.length &&
                !manualSaveBusy.value
            ) {
                const backup = normalizeManualAnnotationList(manualAnnotations.value);
                const next = backup.filter((_, i) => i !== sessionIdx);
                applyManualAnnotations(next, manualActiveImagePath.value, { updateCache: true });
                manualSaveBusy.value = true;
                const ok = await saveManualAnnotations(next, { silent: true });
                if (!ok) {
                    applyManualAnnotations(backup, manualActiveImagePath.value, { updateCache: true });
                }
                manualSaveBusy.value = false;
            }

            manualPointSessionIndex.value = -1;
            return true;
        };

        const finishManualPointTarget = () => {
            manualPromptPoints.value = [];
            manualPointSessionIndex.value = -1;
            manualPointSegDirty.value = false;
            activeBox.value = null;
            manualSelectionMode.value = 'point';
            redrawCanvas();
        };

        const syncManualAnnotationTaskProgress = async (imagePath) => {
            const jobId = String(activeManualAnnotationJobId.value || manualTaskJobId.value || '').trim();
            const targetPath = String(imagePath || '').trim();
            if (!jobId || !targetPath) return null;
            try {
                const updated = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/manual-progress`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ image_path: targetPath })
                });
                manualTaskJobId.value = jobId;
                manualTaskCompletedImages.value = [...new Set([
                    ...manualTaskCompletedImages.value.map(item => String(item || '').trim()).filter(Boolean),
                    targetPath
                ])];
                syncJobSummaryFromDetail(updated);
                if (activeJob.value && String(activeJob.value.job_id || '').trim() === jobId) {
                    activeJob.value = {
                        ...activeJob.value,
                        ...updated
                    };
                }
                return updated;
            } catch (err) {
                appendLog(`Manual task progress sync failed: ${err.message}`, 'warn');
                return null;
            }
        };

        const createManualAnnotationTask = async () => {
            if (activeTab.value !== 'manual') return;
            if (manualCreateJobBusy.value || manualSegBusy.value || manualSaveBusy.value || manualImageLoading.value) return;
            const imageDirs = [...new Set(
                selectedDatasets.value
                    .map(item => String(item || '').trim())
                    .filter(Boolean)
            )];
            if (!imageDirs.length) {
                appendLog('Select at least one dataset first', 'warn');
                return;
            }
            const preferredPath = String(manualActiveImagePath.value || manualPendingPreferredPath.value || '').trim();
            manualCreateJobBusy.value = true;
            try {
                const res = await fetchJson('/api/jobs/manual-annotation', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        image_dirs: imageDirs,
                        recursive: !!config.value.recursive
                    })
                });
                const jobId = String(res?.job_id || '').trim();
                if (!jobId) throw new Error('Manual task create returned empty job_id');
                manualImportedJobId.value = '';
                manualTaskJobId.value = jobId;
                manualTaskImageDirs.value = imageDirs;
                manualTaskCompletedImages.value = [];
                await refreshJobsList();
                await loadManualAnnotationTask(jobId, {
                    preferredPath,
                    keepCurrent: true,
                    silent: true
                });
                appendLog(`Manual annotation task created: ${jobId.slice(0, 8)}`, 'ok');
            } catch (err) {
                appendLog(`Manual annotation task create failed: ${err.message}`, 'err');
            } finally {
                manualCreateJobBusy.value = false;
            }
        };

        const finishManualAnnotationTask = async (jobOverride = null) => {
            const jobId = String(jobOverride?.job_id || activeManualAnnotationJobId.value || manualTaskJobId.value || '').trim();
            if (!jobId) {
                appendLog('No active manual annotation task', 'warn');
                return;
            }
            if (manualCreateJobBusy.value || manualSegBusy.value || manualSaveBusy.value || manualImageLoading.value) return;
            if (!confirm(`Finish manual annotation task ${jobId.slice(0, 8)}?`)) return;

            manualCreateJobBusy.value = true;
            try {
                const updated = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/manual-complete`, {
                    method: 'POST'
                });
                syncJobSummaryFromDetail(updated);
                if (activeJob.value && String(activeJob.value.job_id || '').trim() === jobId) {
                    activeJob.value = {
                        ...activeJob.value,
                        ...updated
                    };
                }
                manualTaskJobId.value = '';
                manualTaskImageDirs.value = [];
                manualTaskCompletedImages.value = [];
                await refreshJobsList();
                if (activeTab.value === 'manual' && !manualImportingFromDrop.value) {
                    await loadManualImages({
                        keepCurrent: true,
                        preferredPath: manualActiveImagePath.value,
                        ignoreTaskState: true,
                        silent: true
                    });
                }
                appendLog(`Manual annotation completed: ${jobId.slice(0, 8)}`, 'ok');
            } catch (err) {
                appendLog(`Manual annotation finish failed: ${err.message}`, 'err');
            } finally {
                manualCreateJobBusy.value = false;
            }
        };

        const toggleManualAnnotationTask = async () => {
            if (manualTaskInProgress.value) {
                await finishManualAnnotationTask();
                return;
            }
            await createManualAnnotationTask();
        };

        const saveManualAnnotations = async (annotations, options = {}) => {
            const silent = !!options.silent;
            const targetPath = manualActiveImagePath.value;
            if (!targetPath) return false;
            try {
                const fileMeta = getManualAnnotationFileMeta(targetPath);
                const payload = {
                    image_path: targetPath,
                    annotations: normalizeManualAnnotationList(annotations),
                    output_dir: manualOutputDir.value || null,
                    prompt_label: String(config.value.prompt_label || 'object'),
                    json_path: String(fileMeta?.json_path || '').trim() || null
                };
                const res = await fetchJson('/api/manual/save-annotations', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                if (manualActiveImagePath.value === targetPath) {
                    manualOutputDir.value = String(res.output_dir || manualOutputDir.value || '');
                    syncManualAnnotationFileMeta(targetPath, res);
                    applyManualAnnotations(res.annotations || [], targetPath, { updateCache: true });
                }
                await syncManualAnnotationTaskProgress(targetPath);
                await autoRefreshImportedJobPreviewForImage(targetPath);
                if (!silent) appendLog(`Manual annotations saved: ${Array.isArray(res.annotations) ? res.annotations.length : 0}`, 'ok');
                return true;
            } catch (err) {
                if (!silent) appendLog(`Manual save failed: ${err.message}`, 'err');
                return false;
            }
        };

        const deleteManualAnnotation = async (idx) => {
            if (manualSegBusy.value || manualSaveBusy.value) return;
            if (!manualActiveImagePath.value) return;
            if (!Number.isInteger(idx) || idx < 0 || idx >= manualAnnotations.value.length) return;
            hoveredCanvasAnnotationIndex.value = -1;

            const backup = normalizeManualAnnotationList(manualAnnotations.value);
            const next = backup.filter((_, i) => i !== idx);
            applyManualAnnotations(next, manualActiveImagePath.value, { updateCache: true });
            manualSaveBusy.value = true;
            const ok = await saveManualAnnotations(next, { silent: true });
            if (!ok) {
                applyManualAnnotations(backup, manualActiveImagePath.value, { updateCache: true });
            } else {
                if (manualReplaceIndex.value === idx) manualReplaceIndex.value = -1;
                else if (manualReplaceIndex.value > idx) manualReplaceIndex.value -= 1;
                appendLog(`Manual instance deleted: #${idx + 1}`, 'ok');
            }
            manualSaveBusy.value = false;
        };

        const quickDeleteHoveredCanvasAnnotation = () => {
            const idx = Number(hoveredCanvasAnnotationIndex.value);
            if (!Number.isInteger(idx) || idx < 0) return false;
            if (activeTab.value === 'manual') {
                if (manualSegBusy.value || manualSaveBusy.value) return false;
                if (idx >= manualAnnotations.value.length) return false;
                hoveredCanvasAnnotationIndex.value = -1;
                deleteManualAnnotation(idx);
                return true;
            }
            if (activeTab.value === 'template') {
                if (previewBusy.value) return false;
                if (idx >= templatePreviewInstances.value.length) return false;
                hoveredCanvasAnnotationIndex.value = -1;
                deleteTemplatePreviewAnnotation(idx);
                return true;
            }
            return false;
        };

        const prepareManualReplace = (idx) => {
            if (manualSegBusy.value || manualSaveBusy.value) return;
            if (!Number.isInteger(idx) || idx < 0 || idx >= manualAnnotations.value.length) return;
            manualReplaceIndex.value = manualReplaceIndex.value === idx ? -1 : idx;
        };

        const getJobResultDragPayload = (dataTransfer) => {
            if (!dataTransfer || typeof dataTransfer.getData !== 'function') return null;
            let raw = String(dataTransfer.getData('application/x-sam3-job-result') || '').trim();
            if (!raw) {
                const text = String(dataTransfer.getData('text/plain') || '').trim();
                const prefix = 'sam3-job-result:';
                if (text.startsWith(prefix)) raw = text.slice(prefix.length).trim();
            }
            if (!raw) return null;
            try {
                const parsed = JSON.parse(raw);
                const imagePath = String(parsed?.image_path || '').trim();
                if (!imagePath) return null;
                return {
                    image_path: imagePath,
                    image_name: String(parsed?.image_name || '').trim(),
                    json_path: String(parsed?.json_path || '').trim(),
                    output_dir: String(parsed?.output_dir || '').trim(),
                    job_id: String(parsed?.job_id || '').trim()
                };
            } catch (err) {
                return null;
            }
        };

        const inferFilenameFromPath = (path) => {
            const normalized = String(path || '').replace(/\\/g, '/');
            const parts = normalized.split('/').filter(Boolean);
            return parts.length ? parts[parts.length - 1] : '';
        };

        const startJobResultDrag = (e, res, job) => {
            const payload = buildJobResultImportPayload(res, job);
            if (!payload || !e?.dataTransfer) return;
            const text = JSON.stringify(payload);
            try {
                e.dataTransfer.setData('application/x-sam3-job-result', text);
                e.dataTransfer.setData('text/plain', `sam3-job-result:${text}`);
                e.dataTransfer.effectAllowed = 'copy';
            } catch (err) {
                // ignore drag payload failures
            }
        };

        const buildJobResultImportPayload = (res, job) => {
            const imagePath = String(res?.image_path || '').trim();
            if (!imagePath) return null;
            return {
                image_path: imagePath,
                image_name: String(res?.image_name || inferFilenameFromPath(imagePath)),
                json_path: String(res?.json_path || '').trim(),
                output_dir: String(job?.output_dir || res?.output_dir || '').trim(),
                job_id: String(job?.job_id || res?.job_id || '').trim()
            };
        };

        const canImportResultToManual = (res, job) => {
            if (manualTaskInProgress.value) return false;
            if (isManualAnnotationJob(job)) return false;
            return !!buildJobResultImportPayload(res, job);
        };

        const importHistoryResultToManual = async (res, job) => {
            const payload = buildJobResultImportPayload(res, job);
            if (!payload) {
                appendLog('Result has no image path, cannot import to manual mode', 'warn');
                return;
            }
            await importJobResultToManual(payload);
        };

        const buildAllJobResultImportPayloads = (job) => {
            const rows = Array.isArray(job?.results) ? job.results : [];
            const payloads = [];
            const seen = new Set();
            for (const row of rows) {
                const payload = buildJobResultImportPayload(row, job);
                if (!payload) continue;
                const key = String(payload.image_path || '').trim();
                if (!key || seen.has(key)) continue;
                seen.add(key);
                payloads.push(payload);
            }
            return payloads;
        };

        const canImportAllJobResultsToManual = (job) => {
            if (manualTaskInProgress.value) return false;
            if (isManualAnnotationJob(job)) return false;
            return buildAllJobResultImportPayloads(job).length > 0;
        };

        const importAllJobResultsToManual = async (job) => {
            if (manualImportingFromDrop.value) return;
            const payloads = buildAllJobResultImportPayloads(job);
            if (!payloads.length) {
                appendLog('No importable results in current job', 'warn');
                return;
            }
            manualImportingFromDrop.value = true;
            try {
                const jobId = String(job?.job_id || payloads[0]?.job_id || '').trim();
                if (jobId) manualImportedJobId.value = jobId;
                manualTaskJobId.value = '';
                manualTaskImageDirs.value = [];
                manualTaskCompletedImages.value = [];
                if (activeTab.value !== 'manual') {
                    activeTab.value = 'manual';
                    await nextTick();
                }

                let resolvedOutputDir = String(manualOutputDir.value || '').trim();
                const importedCache = {};
                const importedFileCache = {};
                const importedImages = [];
                const defaultLabel = String(config.value.prompt_label || 'object');

                for (const payload of payloads) {
                    const requestOutputDir = String(payload.output_dir || resolvedOutputDir || '').trim();
                    const req = {
                        image_path: payload.image_path,
                        json_path: String(payload.json_path || '').trim() || null,
                        output_dir: requestOutputDir || null,
                        prompt_label: defaultLabel
                    };
                    try {
                        const res = await fetchJson('/api/manual/load-result', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify(req)
                        });
                        const imagePath = String(res.image_path || payload.image_path || '').trim();
                        if (!imagePath) continue;
                        const imageName = String(payload.image_name || inferFilenameFromPath(imagePath));
                        importedImages.push({ path: imagePath, filename: imageName });
                        importedCache[imagePath] = normalizeManualAnnotationList(res.annotations || []);
                        importedFileCache[imagePath] = {
                            json_path: String(res.json_path || payload.json_path || '').trim(),
                            xml_path: String(res.xml_path || '').trim()
                        };
                        const outputDir = String(res.output_dir || requestOutputDir || '').trim();
                        if (outputDir) resolvedOutputDir = outputDir;
                    } catch (err) {
                        const displayName = String(payload.image_name || inferFilenameFromPath(payload.image_path) || payload.image_path);
                        appendLog(`Import skipped: ${displayName} (${err.message})`, 'warn');
                    }
                }

                if (!importedImages.length) {
                    appendLog('Import all failed: no usable result annotations', 'err');
                    return;
                }

                const orderedImages = [];
                const seen = new Set();
                for (const item of importedImages) {
                    const key = String(item?.path || '').trim();
                    if (!key || seen.has(key)) continue;
                    seen.add(key);
                    orderedImages.push(item);
                }
                manualImages.value = orderedImages;
                manualAnnotationCache.value = {
                    ...manualAnnotationCache.value,
                    ...importedCache
                };
                manualAnnotationFileCache.value = {
                    ...manualAnnotationFileCache.value,
                    ...importedFileCache
                };
                if (resolvedOutputDir) manualOutputDir.value = resolvedOutputDir;

                const first = orderedImages[0];
                const loaded = await loadManualImageByPath(first.path, first.filename || '');
                if (loaded) {
                    applyManualAnnotations(importedCache[first.path] || [], first.path, { updateCache: false });
                }
                appendLog(`Manual imported ${orderedImages.length}/${payloads.length} image result(s)`, 'ok');
            } finally {
                manualImportingFromDrop.value = false;
            }
        };

        const loadManualImageByPath = async (imagePath, imageName = '') => {
            const path = String(imagePath || '').trim();
            if (!path) return false;
            const seq = manualImageLoadSeq.value + 1;
            manualImageLoadSeq.value = seq;
            manualImageLoading.value = true;
            try {
                const blob = await fetchImageBlobByPath(path);
                await loadBlobIntoCanvas(blob);
                if (manualImageLoadSeq.value !== seq) return false;

                const filename = String(imageName || inferFilenameFromPath(path) || '').trim();
                const list = [...manualImages.value];
                let idx = list.findIndex(it => it.path === path);
                if (idx < 0) {
                    list.unshift({ path, filename });
                    idx = 0;
                } else if (filename && !list[idx].filename) {
                    list[idx] = { ...list[idx], filename };
                }
                manualImages.value = list;
                manualImageIndex.value = idx;
                manualActiveImagePath.value = path;
                manualActiveImageName.value = filename || list[idx]?.filename || '';
                setCanvasPreviewSource('dataset', path);
                manualReplaceIndex.value = -1;
                manualSelectionMode.value = 'pan';
                manualPromptPoints.value = [];
                manualPointSessionIndex.value = -1;
                manualPointSegDirty.value = false;
                activeBox.value = null;
                applyManualAnnotations([], path, { updateCache: false });
                return true;
            } catch (err) {
                if (manualImageLoadSeq.value === seq) appendLog(`Manual image load failed: ${err.message}`, 'err');
                return false;
            } finally {
                if (manualImageLoadSeq.value === seq) manualImageLoading.value = false;
            }
        };

        const importJobResultToManual = async (payload) => {
            const imagePath = String(payload?.image_path || '').trim();
            if (!imagePath) return;
            manualImportingFromDrop.value = true;
            try {
                const jobId = String(payload?.job_id || '').trim();
                if (jobId) manualImportedJobId.value = jobId;
                manualTaskJobId.value = '';
                manualTaskImageDirs.value = [];
                manualTaskCompletedImages.value = [];
                if (activeTab.value !== 'manual') {
                    activeTab.value = 'manual';
                    await nextTick();
                }

                const imageName = String(payload?.image_name || inferFilenameFromPath(imagePath));
                const loaded = await loadManualImageByPath(imagePath, imageName);
                if (!loaded) return;

                const outputDir = String(payload?.output_dir || '').trim();
                if (outputDir) manualOutputDir.value = outputDir;

                try {
                    const req = {
                        image_path: imagePath,
                        json_path: String(payload?.json_path || '').trim() || null,
                        output_dir: manualOutputDir.value || null,
                        prompt_label: String(config.value.prompt_label || 'object')
                    };
                    const res = await fetchJson('/api/manual/load-result', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(req)
                    });
                    if (manualActiveImagePath.value !== imagePath) return;
                    manualOutputDir.value = String(res.output_dir || manualOutputDir.value || '');
                    syncManualAnnotationFileMeta(imagePath, res);
                    applyManualAnnotations(res.annotations || [], imagePath, { updateCache: true });
                    appendLog(`Manual result imported: ${manualAnnotations.value.length} instance(s)`, 'ok');
                } catch (err) {
                    appendLog(`Import result failed: ${err.message}`, 'err');
                }
            } finally {
                manualImportingFromDrop.value = false;
            }
        };

        const syncJobSummaryFromDetail = (detail) => {
            const detailId = String(detail?.job_id || '').trim();
            if (!detailId) return;
            jobs.value = jobs.value.map((job) => (
                job.job_id === detailId
                    ? {
                        ...job,
                        status: detail.status,
                        message: detail.message,
                        progress: detail.progress,
                        current_image: detail.current_image,
                        processed_images: detail.processed_images,
                        total_images: detail.total_images,
                        finished_at: detail.finished_at
                    }
                    : job
            ));
        };

        const applyLiveJobUpdate = (detail) => {
            const detailId = String(detail?.job_id || '').trim();
            if (!detailId) return;
            syncJobSummaryFromDetail(detail);
            if (activeJob.value && String(activeJob.value.job_id || '').trim() === detailId) {
                activeJob.value = detail;
            }
        };

        const normalizePathKey = (value) => String(value || '').replace(/\\/g, '/').trim();

        const findJobResultIndexByImagePath = (jobDetail, imagePath) => {
            const target = normalizePathKey(imagePath);
            if (!target) return -1;
            const rows = Array.isArray(jobDetail?.results) ? jobDetail.results : [];
            let idx = rows.findIndex((row) => normalizePathKey(row?.image_path) === target);
            if (idx >= 0) return idx;
            const targetName = inferFilenameFromPath(target).toLowerCase();
            if (!targetName) return -1;
            return rows.findIndex((row) => inferFilenameFromPath(normalizePathKey(row?.image_path)).toLowerCase() === targetName);
        };

        const autoRefreshImportedJobPreviewForImage = async (imagePath) => {
            const targetPath = normalizePathKey(imagePath || manualActiveImagePath.value);
            if (!targetPath) return;
            const jobId = String(manualImportedJobId.value || '').trim();
            if (!jobId) return;
            if (manualRefreshBusy.value || manualAutoSyncBusy.value) return;

            manualAutoSyncBusy.value = true;
            try {
                let detail = null;
                if (
                    activeJob.value &&
                    String(activeJob.value.job_id || '').trim() === jobId &&
                    Array.isArray(activeJob.value.results)
                ) {
                    detail = activeJob.value;
                } else {
                    detail = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}`);
                }

                const resultIndex = findJobResultIndexByImagePath(detail, targetPath);
                if (resultIndex < 0) return;

                const total = Math.max(1, Number(detail?.total_images || detail?.results?.length || 1));
                const refreshed = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/refresh-cleaned`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        result_index: resultIndex,
                        processed: total,
                        total,
                        finalize: true
                    })
                });
                manualImportedJobId.value = String(refreshed?.job_id || jobId);
                if (activeJob.value && String(activeJob.value.job_id || '').trim() === jobId) {
                    activeJob.value = refreshed;
                }
                syncJobSummaryFromDetail(refreshed);
            } catch (err) {
                appendLog(`Auto preview refresh failed: ${err.message}`, 'warn');
            } finally {
                manualAutoSyncBusy.value = false;
            }
        };

        const refreshManualCleanedJobResultPreviews = async (jobOverride = null) => {
            if (manualRefreshBusy.value || manualImportingFromDrop.value) return;
            if (manualImageLoading.value || manualSegBusy.value || manualSaveBusy.value) return;
            let selectedJob = jobOverride || activeJob.value || null;
            const jobId = String(manualImportedJobId.value || selectedJob?.job_id || '').trim();
            if (!jobId) {
                appendLog('No imported job found for cleaned refresh', 'warn');
                return;
            }
            manualRefreshBusy.value = true;
            try {
                if (!selectedJob || selectedJob.job_id !== jobId || !Array.isArray(selectedJob.results) || !selectedJob.results.length) {
                    selectedJob = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}`);
                }

                const allResults = Array.isArray(selectedJob?.results) ? selectedJob.results : [];
                const refreshIndices = [];
                for (let i = 0; i < allResults.length; i += 1) {
                    const item = allResults[i];
                    if (!item || typeof item !== 'object') continue;
                    if (!String(item.image_path || '').trim()) continue;
                    if (!String(item.json_path || '').trim()) continue;
                    refreshIndices.push(i);
                }
                if (!refreshIndices.length) {
                    appendLog('No refreshable cleaned results in selected job', 'warn');
                    return;
                }

                const total = refreshIndices.length;
                const cleaningStub = {
                    ...selectedJob,
                    status: 'cleaning',
                    message: `Refreshing previews 0/${total}`,
                    progress: 0
                };
                if (activeJob.value && activeJob.value.job_id === jobId) {
                    activeJob.value = cleaningStub;
                }
                syncJobSummaryFromDetail(cleaningStub);

                for (let cursor = 0; cursor < total; cursor += 1) {
                    const resultIndex = refreshIndices[cursor];
                    const processed = cursor + 1;
                    const finalize = processed >= total;
                    const refreshed = await fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/refresh-cleaned`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            result_index: resultIndex,
                            processed,
                            total,
                            finalize
                        })
                    });
                    manualImportedJobId.value = String(refreshed?.job_id || jobId);
                    if (activeJob.value && activeJob.value.job_id === jobId) {
                        activeJob.value = refreshed;
                    }
                    syncJobSummaryFromDetail(refreshed);
                }

                appendLog(`Cleaned previews refreshed: ${jobId.slice(0, 8)}`, 'ok');
                nextTick(() => {
                    if (typeof lucide !== 'undefined') lucide.createIcons();
                });
            } catch (err) {
                appendLog(`Refresh cleaned previews failed: ${err.message}`, 'err');
            } finally {
                manualRefreshBusy.value = false;
            }
        };

        const isEditableElement = (el) => {
            if (!el) return false;
            if (el.isContentEditable) return true;
            const tag = String(el.tagName || '').toLowerCase();
            return tag === 'input' || tag === 'textarea' || tag === 'select';
        };

        const handleGlobalKeydown = (e) => {
            if (e.defaultPrevented) return;
            if (isEditableElement(e.target)) return;
            const key = String(e.key || '').toLowerCase();
            const isUndo = (e.ctrlKey || e.metaKey) && !e.altKey && key === 'z';
            if (isUndo && activeTab.value === 'manual' && manualSelectionMode.value === 'point') {
                e.preventDefault();
                removeLastManualPromptPoint();
                return;
            }
            if (e.metaKey || e.ctrlKey || e.altKey) return;
            const isSpace = key === ' ' || String(e.code || '').toLowerCase() === 'space';
            if (activeTab.value === 'manual') {
                if (isSpace) {
                    if (quickDeleteHoveredCanvasAnnotation()) e.preventDefault();
                    return;
                }
                if (key === 'a') {
                    e.preventDefault();
                    goManualPrevImage();
                    return;
                }
                if (key === 'd') {
                    e.preventDefault();
                    goManualNextImage();
                    return;
                }
                if (key === 'q') {
                    e.preventDefault();
                    if (!canvasImageLoaded.value || !manualActiveImagePath.value) {
                        appendLog('Load manual image first', 'warn');
                        return;
                    }
                    manualSelectionMode.value = 'box';
                    manualPromptPoints.value = [];
                    manualPointSessionIndex.value = -1;
                    manualPointSegDirty.value = false;
                    activeBox.value = null;
                    redrawCanvas();
                    appendLog('Box prompt armed (Q): drag to select target', 'ok');
                    return;
                }
                if (key === 'w') {
                    e.preventDefault();
                    if (!canvasImageLoaded.value || !manualActiveImagePath.value) {
                        appendLog('Load manual image first', 'warn');
                        return;
                    }
                    if (manualSelectionMode.value === 'point') {
                        finishManualPointTarget();
                        appendLog('Point target finished (W): ready for next target', 'ok');
                        return;
                    }
                    manualSelectionMode.value = 'point';
                    manualPromptPoints.value = [];
                    manualPointSessionIndex.value = -1;
                    manualPointSegDirty.value = false;
                    activeBox.value = null;
                    redrawCanvas();
                    appendLog('Point prompt armed (W): click to auto-segment current target', 'ok');
                    return;
                }
                if (key === 'f') {
                    e.preventDefault();
                    manualPointLabel.value = 1;
                    return;
                }
                if (key === 'g') {
                    e.preventDefault();
                    manualPointLabel.value = 0;
                    return;
                }
                if (key === 'c') {
                    e.preventDefault();
                    clearManualPromptPoints();
                    return;
                }
                if (key === 'e') {
                    e.preventDefault();
                    toggleManualAnnotationTask();
                    return;
                }
                if (key === 'r') {
                    e.preventDefault();
                    refreshManualCleanedJobResultPreviews();
                    return;
                }
                if (key === 'escape') {
                    if (manualSelectionMode.value === 'box' || manualSelectionMode.value === 'point') {
                        e.preventDefault();
                        manualSelectionMode.value = 'pan';
                        activeBox.value = null;
                        manualPromptPoints.value = [];
                        manualPointSessionIndex.value = -1;
                        manualPointSegDirty.value = false;
                        redrawCanvas();
                    }
                }
                return;
            }

            if (activeTab.value === 'template' || activeTab.value === 'visual') {
                if (isSpace && activeTab.value === 'template') {
                    if (quickDeleteHoveredCanvasAnnotation()) e.preventDefault();
                    return;
                }
                if (key === 'q' || key === 'e') {
                    e.preventDefault();
                    if (!canvasImageLoaded.value) {
                        appendLog('Load image first', 'warn');
                        return;
                    }
                    if (activeTab.value === 'template' && canvasPreviewKind.value === 'template') {
                        appendLog('Patch preview is inspection-only; reopen a reference image to draw boxes', 'warn');
                        return;
                    }
                    canvasBoxDrawScope.value = key === 'q' ? 'selected' : 'all';
                    canvasBoxDrawArmed.value = true;
                    appendLog(
                        key === 'q'
                            ? 'Box draw armed (Q single): drag to select target'
                            : 'Box draw armed (E all): drag to select target',
                        'ok'
                    );
                    return;
                }
                if (key === 'escape' && canvasBoxDrawArmed.value) {
                    e.preventDefault();
                    canvasBoxDrawArmed.value = false;
                }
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
                    fitCanvas(true);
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
                setCanvasPreviewSource('', '');
                activeBox.value = null;
                previewInstances.value = [];
                redrawCanvas();
            } catch (err) {
                appendLog(err.message, 'err');
            }
        };

        const fitCanvas = (resetZoom = true) => {
            if (!imageObj || !mainCanvas.value || !canvasWrapper.value) return;
            const wrap = canvasWrapper.value;
            const rw = Math.max(wrap.clientWidth - 4, 300);
            const rh = Math.max(wrap.clientHeight - 4, 200);

            mainCanvas.value.width = Math.max(1, Math.round(imageObj.naturalWidth));
            mainCanvas.value.height = Math.max(1, Math.round(imageObj.naturalHeight));
            canvasBaseSize.value = {
                width: mainCanvas.value.width,
                height: mainCanvas.value.height
            };

            canvasScale.x = 1;
            canvasScale.y = 1;

            if (resetZoom) {
                const fitRatio = Math.min(
                    rw / Math.max(1, imageObj.naturalWidth),
                    rh / Math.max(1, imageObj.naturalHeight),
                    1
                );
                canvasZoom.value = Number(Math.max(0.05, fitRatio).toFixed(4));
            }
        };

        const redrawCanvas = () => {
            const ctx = mainCanvas.value?.getContext('2d');
            if (!ctx) return;
            ctx.clearRect(0, 0, mainCanvas.value.width, mainCanvas.value.height);
            if (imageObj) {
                ctx.imageSmoothingEnabled = true;
                ctx.imageSmoothingQuality = 'high';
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
                    const isHovered = (activeTab.value === 'manual' || activeTab.value === 'template') && i === hoveredCanvasAnnotationIndex.value;
                    const stroke = isHovered ? 'rgb(244, 63, 94)' : `rgb(${color[0]}, ${color[1]}, ${color[2]})`;
                    const fill = isHovered ? 'rgba(244, 63, 94, 0.30)' : `rgba(${color[0]}, ${color[1]}, ${color[2]}, 0.22)`;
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
                        ctx.lineWidth = isHovered ? 2.2 : 1.5;
                        ctx.stroke();
                    }

                    const box = Array.isArray(inst.bbox_xyxy) ? inst.bbox_xyxy : [];
                    if (box.length === 4) {
                        const x1 = Number(box[0]) / canvasScale.x;
                        const y1 = Number(box[1]) / canvasScale.y;
                        const x2 = Number(box[2]) / canvasScale.x;
                        const y2 = Number(box[3]) / canvasScale.y;
                        ctx.strokeStyle = stroke;
                        ctx.lineWidth = isHovered ? 2.2 : 1.5;
                        if (isHovered) ctx.setLineDash([6, 4]);
                        ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
                        if (isHovered) ctx.setLineDash([]);
                        const score = Number(inst.score || 0);
                        const scoreText = score > 0 ? score.toFixed(3) : '';
                        const text = isHovered ? (scoreText ? `${scoreText} | Space delete` : 'Space delete') : scoreText;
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
            if (activeTab.value === 'manual' && manualPromptPoints.value.length) {
                for (const item of manualPromptPoints.value) {
                    const x = Number(item?.x || 0);
                    const y = Number(item?.y || 0);
                    const positive = Number(item?.label) !== 0;
                    ctx.beginPath();
                    ctx.arc(x, y, 6, 0, Math.PI * 2);
                    ctx.fillStyle = positive ? 'rgba(34, 197, 94, 0.95)' : 'rgba(239, 68, 68, 0.95)';
                    ctx.fill();
                    ctx.lineWidth = 2;
                    ctx.strokeStyle = '#ffffff';
                    ctx.stroke();
                    ctx.beginPath();
                    if (positive) {
                        ctx.moveTo(x - 3, y);
                        ctx.lineTo(x + 3, y);
                        ctx.moveTo(x, y - 3);
                        ctx.lineTo(x, y + 3);
                    } else {
                        ctx.moveTo(x - 3, y - 3);
                        ctx.lineTo(x + 3, y + 3);
                        ctx.moveTo(x + 3, y - 3);
                        ctx.lineTo(x - 3, y + 3);
                    }
                    ctx.lineWidth = 1.4;
                    ctx.strokeStyle = '#ffffff';
                    ctx.stroke();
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

        const pointInPolygon = (x, y, points) => {
            if (!Array.isArray(points) || points.length < 3) return false;
            let inside = false;
            for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
                const xi = Number(points[i][0] || 0);
                const yi = Number(points[i][1] || 0);
                const xj = Number(points[j][0] || 0);
                const yj = Number(points[j][1] || 0);
                const intersect = ((yi > y) !== (yj > y))
                    && (x < ((xj - xi) * (y - yi)) / ((yj - yi) || 1e-6) + xi);
                if (intersect) inside = !inside;
            }
            return inside;
        };

        const findCanvasAnnotationAtPoint = (point) => {
            if (!point) return -1;
            if (activeTab.value !== 'manual' && activeTab.value !== 'template') return -1;
            const list = Array.isArray(previewInstances.value) ? previewInstances.value : [];
            if (!list.length) return -1;
            const px = Number(point.x || 0);
            const py = Number(point.y || 0);
            const padding = 4;

            for (let i = list.length - 1; i >= 0; i--) {
                const inst = list[i] || {};
                const seg = Array.isArray(inst.segmentation) ? inst.segmentation : [];
                if (seg.length >= 3) {
                    const segCanvas = seg.map(pt => [
                        Number(pt[0] || 0) / canvasScale.x,
                        Number(pt[1] || 0) / canvasScale.y
                    ]);
                    if (pointInPolygon(px, py, segCanvas)) return i;
                }

                const box = Array.isArray(inst.bbox_xyxy) ? inst.bbox_xyxy : [];
                if (box.length === 4) {
                    const x1 = Number(box[0] || 0) / canvasScale.x;
                    const y1 = Number(box[1] || 0) / canvasScale.y;
                    const x2 = Number(box[2] || 0) / canvasScale.x;
                    const y2 = Number(box[3] || 0) / canvasScale.y;
                    if (px >= (x1 - padding) && px <= (x2 + padding) && py >= (y1 - padding) && py <= (y2 + padding)) {
                        return i;
                    }
                }
            }
            return -1;
        };

        const updateHoveredCanvasAnnotationFromEvent = (e) => {
            if (!canvasImageLoaded.value || !mainCanvas.value || !e) {
                if (hoveredCanvasAnnotationIndex.value !== -1) {
                    hoveredCanvasAnnotationIndex.value = -1;
                    redrawCanvas();
                }
                return;
            }
            if (isDrawing.value || isPanningCanvas.value) {
                if (hoveredCanvasAnnotationIndex.value !== -1) {
                    hoveredCanvasAnnotationIndex.value = -1;
                    redrawCanvas();
                }
                return;
            }
            const idx = findCanvasAnnotationAtPoint(getPointerPos(e));
            if (idx !== hoveredCanvasAnnotationIndex.value) {
                hoveredCanvasAnnotationIndex.value = idx;
                redrawCanvas();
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

        const startCanvasPan = (e) => {
            if (!canvasWrapper.value) return false;
            isPanningCanvas.value = true;
            panStartPoint.value = {
                x: e.clientX,
                y: e.clientY,
                left: canvasWrapper.value.scrollLeft,
                top: canvasWrapper.value.scrollTop
            };
            mainCanvas.value.setPointerCapture(e.pointerId);
            return true;
        };

        const onCanvasDown = (e) => {
            canvasPasteArmed.value = true;
            if (!canvasImageLoaded.value) return;
            if (activeTab.value === 'manual' && (manualImageLoading.value || manualSegBusy.value || manualSaveBusy.value)) return;
            hoveredCanvasAnnotationIndex.value = -1;
            if (activeTab.value === 'manual') {
                if (manualSelectionMode.value === 'point') {
                    if (Number(e?.button) === 2) return;
                    addManualPromptPoint(getPointerPos(e), manualPointLabel.value);
                    return;
                }
                if (manualSelectionMode.value !== 'box') {
                    startCanvasPan(e);
                    return;
                }
            } else if ((activeTab.value === 'template' || activeTab.value === 'visual') && !canvasBoxDrawArmed.value) {
                startCanvasPan(e);
                return;
            }
            isDrawing.value = true;
            startPoint.value = getPointerPos(e);
            activeBox.value = { ...startPoint.value, x2: startPoint.value.x, y2: startPoint.value.y };
            if (activeTab.value === 'visual') {
                previewInstances.value = [];
            }
            mainCanvas.value.setPointerCapture(e.pointerId);
            redrawCanvas();
        };

        const onCanvasContextMenu = (e) => {
            if (activeTab.value !== 'manual') return;
            if (!canvasImageLoaded.value) return;
            if (manualImageLoading.value || manualSegBusy.value || manualSaveBusy.value) return;
            if (manualSelectionMode.value !== 'point') return;
            if (e?.preventDefault) e.preventDefault();
            addManualPromptPoint(getPointerPos(e), 0);
        };

        const onCanvasMove = (e) => {
            if (isPanningCanvas.value && canvasWrapper.value) {
                const dx = e.clientX - panStartPoint.value.x;
                const dy = e.clientY - panStartPoint.value.y;
                canvasWrapper.value.scrollLeft = panStartPoint.value.left - dx;
                canvasWrapper.value.scrollTop = panStartPoint.value.top - dy;
                return;
            }
            if (!isDrawing.value) {
                updateHoveredCanvasAnnotationFromEvent(e);
                return;
            }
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
            if (e?.type === 'pointerleave' && hoveredCanvasAnnotationIndex.value !== -1) {
                hoveredCanvasAnnotationIndex.value = -1;
                redrawCanvas();
            }
            if (isPanningCanvas.value) {
                isPanningCanvas.value = false;
                return;
            }
            if (!isDrawing.value) return;
            isDrawing.value = false;
            redrawCanvas();
            if (
                activeTab.value === 'template' &&
                config.value.reference_preview_enabled &&
                selectedReference.value &&
                activeBox.value
            ) {
                requestReferencePreview(false, true, canvasBoxDrawScope.value);
                canvasBoxDrawArmed.value = false;
            } else if (
                activeTab.value === 'manual' &&
                manualSelectionMode.value === 'box' &&
                activeBox.value
            ) {
                manualSelectionMode.value = 'pan';
                runManualSegmentation();
            } else if (activeTab.value === 'template' || activeTab.value === 'visual') {
                canvasBoxDrawArmed.value = false;
            }
        };

        const clearBox = () => {
            activeBox.value = null;
            hoveredCanvasAnnotationIndex.value = -1;
            if (activeTab.value === 'visual') {
                previewInstances.value = [];
            }
            if (activeTab.value === 'manual') {
                manualPromptPoints.value = [];
                manualPointSessionIndex.value = -1;
                manualPointSegDirty.value = false;
                manualSelectionMode.value = 'pan';
            }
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

        const getDataTransferZipFile = (dataTransfer) => {
            if (!dataTransfer) return null;
            const items = Array.from(dataTransfer.items || []);
            for (const item of items) {
                if (!item || item.kind !== 'file') continue;
                const file = item.getAsFile ? item.getAsFile() : null;
                const normalized = normalizeZipFile(file);
                if (normalized) return normalized;
            }
            const files = Array.from(dataTransfer.files || []);
            for (const file of files) {
                const normalized = normalizeZipFile(file);
                if (normalized) return normalized;
            }
            return null;
        };

        const handleCanvasDragEnter = (e) => {
            const imageFile = getDataTransferImageFile(e?.dataTransfer);
            const jobPayload = getJobResultDragPayload(e?.dataTransfer);
            if (!imageFile && !jobPayload) return;
            isCanvasDragActive.value = true;
            canvasPasteArmed.value = true;
        };

        const handleCanvasDragOver = (e) => {
            const imageFile = getDataTransferImageFile(e?.dataTransfer);
            const jobPayload = getJobResultDragPayload(e?.dataTransfer);
            if (!imageFile && !jobPayload) return;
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
            const jobPayload = getJobResultDragPayload(e?.dataTransfer);
            if (jobPayload) {
                await importJobResultToManual(jobPayload);
                return;
            }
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
                    fitCanvas(false);
                    redrawCanvas();
                }
            });
            if (canvasWrapper.value) observer.observe(canvasWrapper.value);
            window.addEventListener('paste', handleGlobalPaste);
            window.addEventListener('pointerdown', handleGlobalPointerDown, true);
            window.addEventListener('keydown', handleGlobalKeydown);

            // Initial checks
            if (authUsername.value) saveAuth();
            else refreshJobsList(); // to show empty state

            intervalIds.push(setInterval(refreshJobsList, 5000));
            intervalIds.push(setInterval(() => refreshModelStatus(true), 3000));
            intervalIds.push(setInterval(() => {
                if (typeof lucide !== 'undefined') lucide.createIcons();
            }, 1000));

            onUnmounted(() => {
                stopSidebarResize();
                observer.disconnect();
                window.removeEventListener('paste', handleGlobalPaste);
                window.removeEventListener('pointerdown', handleGlobalPointerDown, true);
                window.removeEventListener('keydown', handleGlobalKeydown);
                for (const id of intervalIds) clearInterval(id);
                if (uploadStatusClearTimer) clearTimeout(uploadStatusClearTimer);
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
                if (!jobs.value.length) {
                    showJobSelection.value = false;
                }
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
            // Expand immediately so chevron state stays in sync with click state.
            activeJob.value = {
                ...job,
                results: Array.isArray(job.results) ? job.results : []
            };
            resultViewTab.value = 'prediction';
            try {
                const fulJob = await fetchJson(`/api/jobs/${job.job_id}`);
                if (activeJob.value && activeJob.value.job_id === job.job_id) {
                    activeJob.value = fulJob;
                }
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
                    applyLiveJobUpdate(data);
                    if (data.status === 'completed' || data.status === 'cleaned' || data.status === 'failed' || data.status === 'cancelled') {
                        const logType = (data.status === 'completed' || data.status === 'cleaned') ? 'ok' : (data.status === 'cancelled' ? 'warn' : 'err');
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
            const status = String(job?.status || '').trim().toLowerCase();
            if (!job || !job.job_id || (status !== 'completed' && status !== 'cleaned')) return;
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
            if (job.status === 'running' || job.status === 'cancelling' || job.status === 'annotating') {
                appendLog('Running job cannot be deleted', 'warn');
                return;
            }
            if (!confirm(`Delete job record ${job.job_id.slice(0, 8)}? (output files will be kept)`)) return;

            try {
                deletingJobId.value = job.job_id;
                await fetchJson(`/api/jobs/${encodeURIComponent(job.job_id)}?delete_output=false`, { method: 'DELETE' });
                selectedJobIds.value = selectedJobIds.value.filter(id => id !== job.job_id);
                if (!selectedJobIds.value.length) showJobSelection.value = false;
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
            if (job.status === 'running' || job.status === 'cancelling' || job.status === 'annotating') return;
            showJobSelection.value = true;
            if (isJobSelected(job.job_id)) {
                selectedJobIds.value = selectedJobIds.value.filter(id => id !== job.job_id);
            } else {
                selectedJobIds.value = [...selectedJobIds.value, job.job_id];
            }
        };

        const toggleSelectAllJobs = () => {
            if (allSelectableSelected.value) {
                selectedJobIds.value = [];
                showJobSelection.value = false;
                return;
            }
            showJobSelection.value = true;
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
                if (!selectedJobIds.value.length) showJobSelection.value = false;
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
            if (resultViewTab.value === 'prediction') {
                return String(res.prediction_preview_path || res.pasted_preview_path || res.image_path || '');
            }
            if (resultViewTab.value === 'pasted') {
                return String(res.pasted_preview_path || res.prediction_preview_path || res.image_path || '');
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
                if (mode === 'manual') {
                    await toggleManualAnnotationTask();
                    return;
                }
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
                        payload.save_result_visualization = config.value.save_result_visualization;
                        endpoint = '/api/jobs/text';
                    }
                    else if (mode === 'points') {
                        // Simplified points submission (assume global by default for this new clean UI)
                        payload.global_points = config.value.global_points || [];
                        payload.allow_default_points = true;
                        payload.save_result_visualization = config.value.save_result_visualization;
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
            hoveredCanvasAnnotationIndex.value = -1;
            manualPromptPoints.value = [];
            manualPointSessionIndex.value = -1;
            manualPointSegDirty.value = false;
            if (newTab !== 'manual') {
                manualReplaceIndex.value = -1;
                manualSelectionMode.value = 'pan';
                isPanningCanvas.value = false;
            }
            if (newTab !== 'template' && newTab !== 'visual') {
                canvasBoxDrawArmed.value = false;
            }
            // Clear box if switching to visual -> template or vice versa and source changed
            if (newTab === 'visual') {
                selectedReference.value = ''; // Detach template ref
                setCanvasPreviewSource('', '');
                imageObj = null; canvasImageLoaded.value = false; redrawCanvas();
                resetCanvasViewport();
                canvasBoxDrawArmed.value = false;
                if (singleImageUpload.value && singleImageUpload.value.files[0]) {
                    loadBlobIntoCanvas(singleImageUpload.value.files[0]);
                }
            } else if (newTab === 'template') {
                imageObj = null; canvasImageLoaded.value = false; redrawCanvas();
                resetCanvasViewport();
                canvasBoxDrawArmed.value = false;
                const pendingTemplatePreview = String(templatePendingPreviewPath.value || '').trim();
                templatePendingPreviewPath.value = '';
                if (pendingTemplatePreview) {
                    loadTemplateAssetPreview(pendingTemplatePreview);
                } else if (selectedReference.value) {
                    selectReference(selectedReference.value, { toggle: false }); // Trigger reload
                }
            } else if (newTab === 'manual') {
                imageObj = null; canvasImageLoaded.value = false; redrawCanvas();
                resetCanvasViewport();
                if (!manualImportingFromDrop.value) {
                    if (!manualTaskInProgress.value) {
                        manualImportedJobId.value = '';
                    }
                    loadManualImages({ keepCurrent: true, silent: true });
                }
            }
        });

        watch(selectedDatasets, () => {
            if (activeTab.value !== 'manual') return;
            if (manualImportingFromDrop.value) return;
            if (manualTaskInProgress.value) return;
            manualImportedJobId.value = '';
            loadManualImages({ keepCurrent: true, silent: true });
        }, { deep: true });

        watch(() => config.value.recursive, () => {
            if (activeTab.value !== 'manual') return;
            if (manualImportingFromDrop.value) return;
            if (manualTaskInProgress.value) return;
            manualImportedJobId.value = '';
            loadManualImages({ keepCurrent: true, silent: true });
        });

        return {
            locale, t, toggleLocale,
            advSettingsOpen,
            isDatasetsOpen, isReferenceOpen, isPatchOpen,
            datasetPanelRef, referencePanelRef, patchPanelRef,
            datasetUploadInput, referenceUploadInput, patchUploadInput, sidebarDropTarget,
            getSidebarSectionStyle, startSidebarResize, toggleSidebarSection,
            canvasPreviewKind, canvasPreviewPath,
            authUsername, loggedInUser, saveAuth,
            tabs, activeTab, activeTabLabel,
            datasets, selectedDatasets, expandedDatasets, handleDatasetUpload, toggleDatasetSelection, toggleDatasetExpand, deleteDataset, refreshStorage, openSidebarUploadDialog, handleSidebarListDragEnter, handleSidebarListDragOver, handleSidebarListDragLeave, handleSidebarListDrop, previewDatasetImage,
            referenceAssets, selectedReference, selectReference, handleAssetUpload, deleteAsset,
            templateAssets, selectedTemplates, toggleTemplateSelection, previewTemplateAsset,
            config,
            jobs, activeJob, resultViewTab, toggleJob, downloadResult, downloadJobResult, deleteJob, stopJob, isDownloading, deletingJobId, stoppingJobId,
            selectedJobIds, selectedJobCount, showJobCheckboxes, isBatchDeleting, allSelectableSelected, isJobSelected, toggleJobSelection, toggleSelectAllJobs, batchDeleteSelectedJobs,
            modelStatus, modelStatusText, modelStatusPillClass, modelStatusDotClass, modelStatusTitle, uploadStatus, uploadMonitorVisible, uploadMonitorProgress, uploadMonitorScopeText, uploadMonitorStateText, uploadMonitorBarClass, uploadMonitorPillClass, monitorJobs,
            buildExternalViewerUrl, getResultImagePath, openExternalViewer,
            startJobResultDrag, importHistoryResultToManual, canImportResultToManual, importAllJobResultsToManual, canImportAllJobResultsToManual, manualImportingFromDrop, manualRefreshBusy, refreshManualCleanedJobResultPreviews,
            autoLogs, formatTimeShort, formatTimeCompact, formatJobTitle, formatJobTypeCompact, formatJobStatusCompact, getJobStatusBadgeClass, getMonitorJobPillClass,
            mainCanvas, canvasWrapper, canvasImageLoaded, canvasStyle, canvasCursorClass, onCanvasWheel, onCanvasDown, onCanvasMove, onCanvasUp, onCanvasContextMenu, activeBox, clearBox, currentBoxStr, canvasZoomPercent,
            activateCanvasPaste,
            handleCanvasPaste,
            isCanvasDragActive, handleCanvasDragEnter, handleCanvasDragOver, handleCanvasDragLeave, handleCanvasDrop,
            singleImageUpload, loadSingleVisualImage,
            previewInstances, previewBusy, requestReferencePreview, templatePreviewInstances, deleteTemplatePreviewAnnotation,
            manualImages, manualImageIndex, manualImageLoading, manualSegBusy, manualCreateJobBusy, manualSaveBusy, manualAnnotations, manualReplaceIndex, manualSelectionMode, manualPointLabel, manualPromptPoints, manualPointStats, clearManualPromptPoints,
            manualActiveImageName, manualTotalImages, manualHasPrev, manualHasNext, manualTaskCompletedCount, manualTaskInProgress,
            goManualPrevImage, goManualNextImage, runManualSegmentation, toggleManualAnnotationTask, createManualAnnotationTask, finishManualAnnotationTask, loadManualAnnotationTask, deleteManualAnnotation, prepareManualReplace,
            canSubmit, submitTask
        };
    }
});

app.component('lazy-image', LazyImage);
app.mount('#app');
