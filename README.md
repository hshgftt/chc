# VD 项目管理系统

整车操稳 / 平顺性性能开发数据平台。Vue 3 + TypeScript + Pinia + FastAPI + SQLAlchemy + Alembic，开发期用 SQLite，生产可无缝切 PostgreSQL。

数据模型已按 [docs/数据库设计说明-v2.md](docs/数据库设计说明-v2.md) 落地为 **22 张表**（结构层 / 版本层 / 值层 / 实体账号层 / 权限审批 / 提醒通知 / 审计），主键统一为 UUID 字符串。

## 目录

```
chc1/
├─ backend/
│  ├─ app/
│  │  ├─ models/        v2 22 张表（结构 3 / 版本 2 / 值 6 / 实体账号 6 / 权限审批 2 / 提醒通知 2 / 审计 1）
│  │  ├─ services/      业务服务（结构同步、版本线/审批/引用、页面服务、乐观锁、提醒 outbox、审计）
│  │  ├─ api/           REST 路由，统一挂在 /api（platforms / projects / targets / vehicles / revisions / approvals / members / notify / meta）
│  │  ├─ schemas/       Pydantic 入参校验
│  │  ├─ seed/          用户、指标目录、BDS 预设、结构 fixture、演示项目与平台版本
│  │  └─ main.py        应用入口（CORS、异常映射、静态托管 dist）
│  ├─ migrations/       Alembic 迁移（0001_init_v2_schema）
│  ├─ alembic.ini
│  ├─ tests/            pytest（24 项：接口 / 权限审批 / 引用 / 乐观锁 / 提醒 worker / Alembic 建表）
│  ├─ requirements.txt
│  └─ vd.db             开发库（可删，用 alembic + seed 重建）
├─ frontend/
│  ├─ src/stores/       Pinia：app（平台/项目缓存 + 当前项目/子项目）、session（当前用户）、revision（版本线/只读查看/引用）、approval（待我审批）
│  ├─ src/composables/  useRevisionScope.ts（页面接入版本线的最小样板）
│  ├─ src/views/        车型看板 / 平台基本信息 / 平台目标 / 系统&零部件性能目标 / 开发策划 / 目标定义
│  ├─ src/components/   业务组件（planning / target / common/VersionBar）
│  ├─ src/utils/        rules.ts（与后端 rules.py 同构）、targetState.ts
│  └─ dist/             构建产物（由后端单端口托管）
└─ docs/
   └─ 数据库设计说明-v2.md
```

## 启动

后端（Python 3.11+）：

```bash
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head          # 建 22 张表（含部分唯一索引 uq_revision_one_draft）
python -m app.seed.seed                 # 灌种子（用户 / 平台结构 / 车辆 / 演示项目 / 平台版本 / 提醒规则）
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

重置开发库：

```bash
cd backend
rm -f vd.db
python -m alembic upgrade head && python -m app.seed.seed
```

> 应用启动时若库为空且 `VD_AUTO_SEED=1` 会自动建表并灌种子；推荐显式走 Alembic 以保留迁移版本记录。

前端：

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173 ，/api 代理到 8000
npm run build      # 产物进 dist，后端启动后直接访问 http://127.0.0.1:8000/
npm run typecheck  # vue-tsc --noEmit
```

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `VD_DATABASE_URL` | `sqlite:///backend/vd.db` | 换 PG：`postgresql+psycopg://user:pass@host:5432/vd` |
| `VD_STRUCTURE_API_URL` | 空 | 平台表格结构接口地址；为空时读 `app/seed/platform_fixture.json` |
| `VD_AUTO_SEED` | `1` | 启动时若库为空则自动灌种子 |
| `VD_DEFAULT_USER` | `admin` | 请求未带 `X-User-Id` 时的默认用户（演示用管理员） |
| `VD_SMTP_HOST` / `VD_SMTP_PORT` / `VD_SMTP_USER` / `VD_SMTP_PASSWORD` / `VD_SMTP_FROM` | 空 | 未配置时通知 worker 走 dry-run（状态置 sent，不真发信） |
| `VD_CORS_ORIGINS` | `http://127.0.0.1:5173` | 逗号分隔 |

## 用户与权限（演示）

种子用户：`admin` 管理员 / `editor` 李编辑 / `approver` 王审批 / `viewer` 赵只读（邮箱 `*@vd.local`）。
前端所有请求通过请求头 `X-User-Id` 传当前用户（侧栏底部可切换用户，写入 `localStorage.vd.userId`）；未传时后端按 `VD_DEFAULT_USER` 取管理员。

- 权限：`scope_member`（owner / editor / approver / viewer，`domain_key=''` 全域生效；管理员旁路）；
- 创建项目时创建人自动成为该项目 owner；
- 审批：提交人不能审批自己提交的版本（禁止自审）；审批人 / 管理员可通过 / 驳回；提交人 / 管理员可撤销提交。

## 接口

### 基础 / 平台

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/meta` | 前端下拉常量（planning / target / system_modules / scope_types / page_recipes） |
| GET | `/api/platforms` | 平台列表 |
| POST | `/api/platforms/sync` | 拉取结构接口并幂等落库 |
| GET | `/api/platforms/{id}/structure` | 平台结构（moduleOrder / tabs / modules / sections） |
| GET | `/api/platforms/{id}/options` | 从结构行派生的悬架 / 减振器 / 转向下拉选项 |
| GET | `/api/platforms/{id}/basic?revision_id=` | 平台基本信息（不传 revision_id = 当前版本；传 = 指定历史版只读） |
| PUT | `/api/platforms/{id}/basic` | 保存并提交审批（写草稿 + submit，V2 起 `reason` 必填） |
| PUT | `/api/platforms/{id}/basic/draft?revision_id=` | 仅保存草稿（不提交审批） |
| GET | `/api/platforms/{id}/target?revision_id=` | 平台目标（本平台列 / 竞品列 / 对比列 / 实时竞争力与 LACU） |
| PUT | `/api/platforms/{id}/target` | 保存平台目标草稿 |
| GET | `/api/platforms/{id}/system-target?revision_id=` | 系统&零部件性能目标（KC / 衬套，结构 JSON 驱动） |
| PUT | `/api/platforms/{id}/system-target` | 保存系统&零部件性能目标草稿（按模块 dataset 分别替换） |

### 通用页面装配（配方引擎，chc 优点吸收）

页面差异全在代码配方 `backend/app/views.py`（`form_key` / `note_key` / `module_key` 是逻辑域，不绑页面），数据仍落 22 张表。`{page_key}` 支持 `platform-basic` / `platform-target` / `platform-system-parts` / `platform-sim-basic` / `platform-sim-ext` / `platform-virtual-tuning` / `platform-real-vehicle` / `platform-docs`，以及子项目页 `target-definition`（平台路由 key 如 `system-target`、`sim-basic` 也会自动映射）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/platforms/{id}/pages/{page_key}?revision=current\|latest\|draft\|<id>` | 装配 PageView（面板 / 行 / 单元格 + version），历史版只读 |
| PUT | `/api/platforms/{id}/pages/{page_key}/cells` | 批量 upsert 指标格（`{items:[{row_id,field_key,dim_key,value_form,num_min,num_max,text_value,version}]}`），冲突 409 `STALE_VERSION` + conflicts，整批回滚 |
| PUT | `/api/platforms/{id}/pages/{page_key}/form` | 批量 upsert 表单值（按 `(page_key,section_key)` 翻译成逻辑域 `form_key`） |
| PUT | `/api/platforms/{id}/pages/{page_key}/sources` | 整体替换车型列（`key:"e:<id>"` 保留列 id，历史版 `dim_key` 不漂移） |
| POST | `/api/platforms/{id}/pages/{page_key}/notes` | 写页面备注（note_key = page_key + note_type） |
| GET | `/api/sub-projects/{id}/pages/target-definition?revision=` | 目标定义页 PageView（含 `ref_pin` 上游版本提示） |
| PUT | `/api/sub-projects/{id}/pages/target-definition/cells` | 目标定义单元格批量 upsert（同上乐观锁） |
| PUT | `/api/sub-projects/{id}/pages/target-definition/form` | 目标定义表单值批量 upsert |
| PUT | `/api/sub-projects/{id}/pages/target-definition/sources` | 目标定义车型列替换 |
| POST | `/api/sub-projects/{id}/pages/target-definition/notes` | 目标定义备注 |
| PUT | `/api/sub-projects/{id}/pages/target-definition/pin` | 引用开发策划：`ref_revision_id=null` 跟随最新 / 指定已发布版钉住 |
| POST | `/api/sub-projects/{id}/pages/target-definition/bds-fill` | BDS 分数预设值写入当前草稿 |

### 项目 / 目标定义 / 车辆

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/projects` | 项目列表（含当前版本 revision_id / rev_no / status） |
| POST | `/api/projects` | 新建项目（创建人自动成为项目 owner） |
| DELETE | `/api/projects/{id}` | 删除项目（连带子项目、版本线与值层） |
| GET | `/api/projects/{id}/planning?revision_id=` | 开发策划整页聚合读取 |
| PUT | `/api/projects/{id}/planning` | 开发策划整页聚合保存（单事务） |
| GET | `/api/sub-projects/{id}/target-definition?revision_id=` | 目标定义整页（含实时计算的竞争力 / LACU 与引用状态） |
| PUT | `/api/sub-projects/{id}/target-definition` | 目标定义保存草稿 |
| POST | `/api/sub-projects/{id}/target-definition/bds-fill?revision_id=` | BDS 分数自动填充目标值 |
| GET | `/api/vehicles` | 车辆库列表（`?q=` 搜索） |
| GET | `/api/vehicles/{id}/values` | 单车各指标值（带入竞品列） |

### 版本线 / 引用 / 审批

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/revisions?scope_type=&scope_id=` | 版本线：当前版本（含 is_editable / refs）、待审批、已发布历史、生效版本 |
| GET | `/api/revisions/{id}` | 版本详情（refs / pending_approval / approvals） |
| POST | `/api/revisions/{id}/submit` | 提交审批（`reason` / `submit_comment`；rev_no≥2 原因必填；提交时冻结引用版本） |
| POST | `/api/revisions/{id}/cancel` | 撤销提交（退回草稿） |
| POST | `/api/revisions/{id}/restore` | 把历史版恢复到当前草稿（`from_revision_id` / `refs_mode=pinned|follow_latest`） |
| PUT | `/api/revisions/{id}/refs/{ref_scope_type}/{ref_scope_id}` | 草稿切换引用模式（follow_latest / pinned） |
| POST | `/api/revisions/{id}/refs/{ref_scope_type}/{ref_scope_id}/confirm` | 确认上游版本变化（更新 last_seen） |
| GET | `/api/revisions/{id}/audit` | 版本审计事件 |
| GET | `/api/approvals?status=&scope_type=&scope_id=&mine=` | 审批列表（含 `can_decide`） |
| POST | `/api/approvals/{id}/approve` | 通过 = 发布当前版本 + 自动开启下一版草稿（克隆值层） |
| POST | `/api/approvals/{id}/reject` | 驳回 = 退回草稿 |

### 成员 / 提醒 / 通知 / 审计

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/users` | 用户列表 |
| GET / POST | `/api/members` | scope 成员列表 / 指派成员（owner / editor / approver / viewer，可带 domain_key） |
| DELETE | `/api/members/{id}` | 移除成员 |
| GET / POST | `/api/reminders` | 提醒规则列表 / 新建（全局规则仅管理员；scope 规则需 owner） |
| PUT / DELETE | `/api/reminders/{id}` | 修改 / 删除提醒规则（写审计） |
| POST | `/api/reminders/scan` | 扫描到期节点生成通知 outbox（幂等） |
| GET | `/api/notifications?status=&limit=` | 通知 outbox 列表 |
| POST | `/api/notifications/run-worker` | 发送通知（无 SMTP 走 dry-run；失败重试 3 次后 failed；超时回收） |
| GET | `/api/audit?target_type=&target_id=&limit=` | 审计事件列表 |

## 版本管控（v2 审批版）

- 每个 scope（`platform` / `project` / `sub_project`）一条版本线：`draft → pending_review → published`；
- 草稿可编辑；提交审批后冻结引用版本、禁止编辑；通过 = 发布 + 自动开新草稿（`rev_no+1`，克隆上一版值层并重映射车辆来源 id）；驳回 / 撤销 = 退回草稿；
- 部分唯一索引 `uq_revision_one_draft` 保证同一 scope 同时只有一个工作版本（草稿或待审批）；
- 历史已发布版可只读查看（页面按 `revision_id` 读取）或恢复到当前草稿（不产生新版本号）；
- 引用（目标定义 ← 开发策划）：草稿 `follow_latest` 实时解析最新已发布版，`pinned` 固定版本；上游变化提示 `upstream_changed` 并可确认；提交审批时冻结为 pinned；
- 乐观锁：值层各表 `version` 字段，更新带版本条件；冲突整批回滚并返回 409 `STALE_VERSION` + conflicts 明细；
- 前端版本条（`VersionBar`）支持：提交审批（填原因/说明）、撤销提交、通过/驳回（审批人）、历史版只读查看/恢复、引用状态确认与切换；侧栏「待我审批」展示全局待办。

## 测试

```bash
cd backend
python -m pytest -q     # 29 passed
```

覆盖：结构同步幂等、五个页面读写回归（字符串 ID）、审批全流程与禁自审、域级权限 403、成员指派、乐观锁 409 整批回滚、历史恢复、引用 follow_latest/pinned/上游变化确认、提醒扫描幂等与 worker 重试/dry-run/超时回收、Alembic 建 22 表与 `uq_revision_one_draft`；通用页面引擎 8 个平台配方页与目标定义页装配、cells 批量写与版本冲突整批回滚、表单 / 车型列 / 备注写入、引用钉住与回退、版本选择器。

## 页面目录树

- 一级目录树：**车型看板**、**待我审批**、**平台开发**、**车型开发**。
- 平台开发 → 二级：按平台划分（示例平台A / 示例平台B）。
- 平台开发 → 三级（每个平台下 8 个页面）：
  1. 基本信息（开发节点、开发团队、平台输入信息、平台方案三原则；保存草稿 / 提交审批）
  2. 平台目标（平台信息与性能定位、竞品车多台增删、车辆基本信息含对比列、主观/客观目标、实时竞争力与 LACU）
  3. 系统&零部件性能目标（配方引擎驱动：KC / 衬套 / 刚度 / 参数 / 液压衬套；行与列来自平台结构接口 JSON，单元格 450ms 防抖自动批量保存）
  4. 基础性能仿真设计（K&C / 模态仿真方案由平台结构派生，表单按板块保存）
  5. 拓展性能仿真设计（弹簧 / 稳定杆 / 轮胎 / 阻尼 / 操控 / 舒适仿真方案）
  6. 虚拟调校（保留入口，需求待补充）
  7. 实车验证（保留入口，暂不开发具体内容）
  8. 体系文件（按最新发布版本列出可导出文件）
- 通用平台页由 `frontend/src/views/PlatformPageView.vue` 一套组件渲染；`stores/pageView.ts` 按 `kind:scopeId:pageKey` 分槽缓存页面，pending 单元格 450ms 防抖批量 PUT（带 version 乐观锁，冲突保留待保存格），切版本前先 flush，历史版停靠位置记在 localStorage。
- 前端 Pinia 状态层（10 个 store）：`app`（平台 / 项目缓存与上下文）、`session`（当前用户）、`revision`（版本线 / 只读查看 / 引用）、`approval`（待我审批）、`pageView`（页面分槽与防抖保存）、`planning`（开发策划整页草稿 / 校验 / 保存 / 子项目增删）、`meta`（体系常量 / 车辆库 / 项目版本缓存）、`nav`（树展开 / 侧栏区块 / 全局弹窗）、`dashboard`（看板检索 / 加载）、`toast`（提示消息与最近记录）；开发策划页、看板、侧栏、通用平台页均已由 store 驱动，组件只保留 UI 交互。
- 车型开发 → 开发策划、目标定义。
- 平台结构接口数据只在后端消费（供悬架/动力总成方案下拉、系统&零部件目标等页面使用），**不做独立前端页面**。

## 本轮范围

- 已做：后端 v2 22 表 + Alembic 迁移 + 服务层/路由/种子/测试；前端字符串 ID 适配 + Pinia 状态（app/session/revision/approval）+ 审批版版本条 + 侧栏用户切换与待我审批；SQLite 重建与种子。
- 本轮吸收 chc 优点：后端新增页面配方引擎（`views.py` + `page_service.py` + `api/pages.py`），平台 8 页与目标定义页统一 PageView 装配、批量 cells/form/sources/notes/pin/bds-fill 接口（保留乐观锁、权限、审批流）；前端新增 Pinia stores（pageView / planning / meta / nav / dashboard / toast，连同原 app / session / revision / approval 共 10 个）与 `usePageView.ts`、通用 `PlatformPageView.vue` 及 PanelTable/ValueCell/FormPanel/SourcePicker/DocList，系统目标与仿真/文件/占位页已接入，开发策划页 / 看板 / 侧栏改为 store 驱动。
- 暂不做：平台设置、数据对比、保存文档、系统&零部件性能目标的其它模块（硬点/悬置/球头等，待补充结构定义）、虚拟调校与实车验证具体内容、体系文件真实导出、真实邮件发送与定时调度接入、成员管理 UI（接口已具备）。
