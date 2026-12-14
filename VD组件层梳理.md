VD 前端组件层梳理
按源码目录组织，说明各组件的职责边界与复用关系。组件根目录位于 src/views/main/vd/c-cpns/，另有 src/components/ 下的通用图表组件与 c-cpns/component/ 下的编辑控件。

一、组件分层
层	目录	职责
通用组合式逻辑	c-cpns 顶层 ts	版本、文档预览、调校结果编解码
通用 UI 组件	c-cpns 顶层 vue	版本条、升版弹窗、预览弹窗、上传、选择、评价表单
编辑态表格族	c-cpns/transpose/	转置表格，列＝数据源行（本项目/竞品/阶段），行＝指标；可编辑
只读态表格族	c-cpns/plain/	同名表格的只读/展示版，表头为指标、列按分组展开
目标定义专用	c-cpns/transpose/target-definition/	一级/二级目标表、业务规则 ts
设计验证专用	c-cpns/design-verification/	五个面板表 + 对应的 ts 定义
虚拟调校专用	c-cpns/virtual-tuning/	标定输出、配置信息等面板
编辑控件	c-cpns/component/	可编辑单元格、区间评分、懒加载容器
全局图表组件	src/components/	曲线工具、图表、结果面板（主要供 VDA 数据处理子系统使用）
关键分层原则：transpose 与 plain 一一对应同名表格组件，共用同一份数据结构，区别在于前者是编辑态（转置录入），后者是只读态（展示/对比）。清单里"前端没显示"的争议就来自这两族的表头口径不同。

二、通用组合式逻辑
文件	职责
usePageVersion.ts	页面级版本通用逻辑。两种模式：单页模式（切历史版＝只读预览后白名单字段写回表单）、整页模式（切历史版＝整份 projectData 整体回填）。安全约定是切版本纯内存覆盖、绝不改动活表。提供版本列表、切版、回活跃版、历史版覆盖保存、升版后刷新、取单版快照；支持页面自定义切换器来合并"本页版 + 引用页版"叠加计划
useDocxPreview.ts	导 Word 报告先预览再下载。接住 docx Blob 交给预览弹窗，用户点确认才落盘；非 Blob 静默当失败（避免与响应拦截器重复提示）；关闭弹窗后释放 Blob
tuning-result.ts	调校策划「策划结果」取值编解码。落库仍是单字符串：全新调校 / 借用|项目|子项目 / 视同{子项目名} / 其它|{补充说明} / 空。含"其它"判定、补充说明编解码、按结果字段分组的附件存取、提交前打包、保存前检查（补充说明必填拦保存，附件未传只提示）
version-fields.ts	页面级版本常量与前端字段白名单。定义页面标识、整页分组构成、开发策划主表字段与子表字段清单；与后端归属映射一一对应，改后端需同步
const.ts	全量类型定义、字段契约、阶段常量 STAGE、平台选项、分区与面板映射、
三、通用 UI 组件
组件	职责
VersionBar.vue	页面版本条。显示当前版本、版本下拉、活跃版、加载态、上游引用摘要；发出切版本与升版事件
UpgradeDialog.vue	升版确认弹窗。支持单页模式与整页分组模式；说明"升版将把当前活跃版中归本页的字段归档为历史版，随后活跃版字段将被清空"；升版成功回报已归档版与当前编辑版
DocxPreviewDialog.vue	文档预览弹窗，确认后才下载
VdFileUpload.vue / VdImageUpload.vue	文件上传与图片上传（vd 专用副本，避免改动被非 vd 模块引用的共享组件）
vehicle-select.vue	车型选择
stage.vue	阶段展示/配置
performanceComparison.vue	性能对比视图
tuning-result-cell.vue	调校结果单元格，与 tuning-result.ts 的编码约定一一对应
upper-support-table.vue / suspension-bushing-table.vue
主观评价组件族
组件	职责
subjectiveEvaluation.vue	舒适/操控主观评价录入。含九组操控性能评价指标数组、评价基础信息、明细评价（前轴/后轴/整车 + 典型车速、道路、转向输入）
subjectiveEvaluation-steering.vue	转向主观评价录入。六个二级目标（转向力、回正、质感、末端保护、转向干扰、极限工况）与各自三级指标、评价方法、按转向模式分别打分
subjectiveEvaluation-damper.vue	减振器相关主观评价
subjectiveForm.vue	评价表单基础信息
四、编辑控件（component/）
组件	职责
editable-cell.vue	可编辑单元格，支持目标形式（数值、≤、≥、区间等）与前缀存储约定
editable-button.vue	可编辑按钮
range-score-cell.vue	区间评分单元格
lazy-collapse-item.vue	懒加载折叠面板（多个大页面用它避免一次性渲染全部表格）
lazy-mount.vue	懒挂载容器
五、编辑态表格族（transpose/）
核心表格（与 plain 同名对应）
组件	对应面板
complete-vehicle-table.vue	整车信息及配置
level-one-table / level-two-table（在 target-definition/）	主观一级/二级目标
smooth-table.vue	平顺性客观目标
operate-steadily-table.vue	操稳客观目标
turn-table.vue	转向客观目标
system-performance-table.vue	性能集成
body-system-table.vue	车身系统
trim-system-target-table.vue	内外饰系统
suspension-k-target-table.vue	悬架K特性
suspension-c-target-table.vue	悬架C特性
suspension-friction-target-table.vue	悬架摩擦力特性
four-wheel-alignment-target-table.vue	四轮定位参数设计
rigid-body-modal-target-table.vue	刚体模态
front-steering-hardware-target-table.vue	前转向系统硬件性能
eps-power-target-table.vue	EPS助力性能
rear-steering-performance-target-table.vue	后转向系统硬件性能
tire-performance-target-table.vue	轮胎性能
spring-target-table.vue	弹簧
stabilizer-bar-target-table.vue	稳定杆
front-buffer-table.vue / front-buffer-table-one.vue	前缓冲体
衬套分区组件（transpose/ 下大量同构组件）
按平台与悬架形式组合，每个组件对应一个具体衬套位置表，例如 fea-front-half-front-subframe-front-lower-arm-front-bushing-table.vue、r3-front-double-wishbone-shock-absorber-top-mount-bushing-table.vue、oea-rear-leaf-spring-front-spring-eye-bushing-table.vue 等。分区容器组件包括 bushing-mount-section.vue、fea-bushing-section.vue、mea-bushing-section.vue、oea-bushing-section.vue、r0/r1/r2/r3-bushing-section.vue、sea-bushing-section.vue、platform-bushing-section.vue、sea-bushing-table-list.vue、sea-bushing-table.vue。后端有对应的 suspension_bushing_map.py 字典，把衬套 key 映射到中文描述（由 Java 侧字典自动生成）。

其他 transpose 组件
组件	职责
createCustomizedHeader.tsx	自定义表头渲染（含分类分组表头、BDS 自动填充行、目标形式行等）
vda-table.vue	VDA 参数表
steering-first-performance.vue / steering-second-performance.vue	转向一级/二级性能（各阶段达成度页面用）
suspension-first-performance.vue / suspension-second-performance.vue	悬架一级/二级性能
tire-tuning-input-table.vue / tire-y-input-table.vue	轮胎调校输入
front-buffer.vue / rear-buffer.vue / front-damping.vue / rear-damping.vue 等（virtual-tuning 下）	虚拟调校输出面板
calibration-parameter-output.vue / virtual-calibration-output-cloud-chariot-software.vue
transpose 下的逻辑 ts
文件	职责
targetCompetitiveness.ts	目标竞争力判定（●/▲）与落库重算
bdsCalc.ts	BDS 衍生指标公式
bdsAutoFill.ts	按 BDS 分数自动填充
metricFormat.ts	目标形式（x±y、≤、≥、数值、括号区间、公式＋下限）与值归一化
metricTypeOrder.ts	表格列按 type 统一排序
mergedRow.ts	第一列相同数据的合并行数与色带渲染
utils.ts	范围字符串解析（min-max）与范围越界判断
target-definition/basicCar.ts	基础车多选编解码、列 type、行对齐、达成度行剔除
target-definition/basicCarTestNumbers.ts	基础车三个试验单号取数（带项目配置缓存）
target-definition/damperTargetName.ts	目标名称生成与解析（减振器类型＋高低车）
target-definition/lacu.ts	LACU 判定与落库重算
target-definition/objectiveMetricGroups.ts	数据来源统计用的指标分组与摘要生成、试验单号映射
target-definition/platformInput.t
六、只读态表格族（plain/）
与 transpose 同名对应的约 36 个组件，表头为指标、按分组展开列，用于只读展示与对比。该族只被实车调校页引用；编辑态族被目标定义、目标分解、平台目标、性能验收、各阶段达成度、开发策划、虚拟调校等九处复用。

七、设计验证专用（design-verification/）
组件	配套 ts
input-file-table.vue	inputFileTable.ts
vehicle-basic-info-table.vue	vehicleBasicInfo.ts
clause-check-table.vue	clauseCheck.ts
general-layout-table.vue	generalLayout.ts
xz-vehicle-target-table.vue	xzVehicleTarget.ts
对应设计验证页五个面板：输入文件说明、车辆基本信息、设计规范以及C十条自查、总布置、X+Z向动力学目标分解。

八、数据对比专用（data-comparison/）
metricCatalog.ts（指标目录）、types.ts、useClickOutside.ts。
九、复用关系要点
组件族	被哪些页面引用
transpose/ 表格族	目标定义、目标分解、平台目标、性能验收、各阶段达成度、开发策划、虚拟调校、设计验证、实车调校
plain/ 表格族	仅实车调校页
通用组合式逻辑	三个导 Word 页共用 useDocxPreview；各版本页共用 usePageVersion
主观评价组件族	性能验收、实车调校
design-verification/	设计验证、虚拟调校
virtual-tuning/	虚拟调校
十、重写时值得保留的设计
设计	说明
编辑态与只读态共用数据结构	transpose 列＝数据源行、plain 表头＝指标，同一份数据两种呈现，避免双份字段定义
字段归属下沉到「字段 + type 前缀」	同一数组列被多页复用但各编辑不同 type 行，后端按前端 predicate 同构判定归属
落库载体独立行	竞争力判定、LACU 判定各用一条独立行落库，渲染前过滤，不污染展示数据
懒加载折叠面板	大页面用 lazy-collapse-item / lazy-mount 避免一次性渲染全部表格
常量单一真源	版本字段、指标分组、列排序、平台选项等集中在 ts 常量，前后端需同