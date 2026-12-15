# VD 项目管理系统

整车操稳 / 平顺性性能开发数据平台。Vue 3 + TypeScript + Pinia + FastAPI + SQLAlchemy，开发期用 SQLite，生产可无缝切 PostgreSQL。

## 目录

```
chc1/
├─ backend/
│  ├─ app/
│  │  ├─ models/        12 张表：结构层 / 目录层 / 核心实体 / 通用数据层 / 版本快照
│  │  ├─ services/      业务服务（平台同步、策划聚合、目标定义、版本管控、规则纯函数）
│  │  ├─ api/           REST 路由，统一挂在 /api
│  │  ├─ schemas/       Pydantic 入参校验
│  │  ├─ seed/          指标目录、BDS 预设、结构 fixture、演示项目
│  │  └─ main.py        应用入口（CORS、异常映射、静态托管 dist）
│  ├─ tests/            pytest（16 项接口与规则测试）
│  ├─ requirements.txt
│  └─ vd.db             开发库（可删，启动自动重建 + 种子）
├─ frontend/
│  ├─ src/stores/       app.ts：平台/项目列表缓存 + 当前项目、当前子项目上下文（持久化 vd.state.v1）
│  ├─ src/views/        车型看板 / 平台基本信息 / 平台目标 / 系统&零部件性能目标 / 开发策划 / 目标定义
│  ├─ src/components/   业务组件（planning / target / common）
│  ├─ src/utils/        rules.ts（与后端 rules.py 同构）、targetState.ts
│  └─ dist/             构建产物（由后端单端口托管）
└─ docs/
   └─ 数据库设计说明.md
```

## 启动

后端（Python 3.11+）：

```bash
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

首次启动会自动建表并灌种子（`VD_AUTO_SEED` 默认开）。手动重置：

```bash
cd backend
python -m app.seed.seed --reset
```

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
| `VD_CORS_ORIGINS` | `http://127.0.0.1:5173` | 逗号分隔 |

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/meta` | 前端下拉常量 |
| GET | `/api/platforms` | 平台列表 |
| POST | `/api/platforms/sync` | 拉取结构接口并幂等落库（覆盖重建） |
| GET | `/api/platforms/{id}/structure` | 平台结构（moduleOrder / tabs / modules / sections） |
| GET | `/api/platforms/{id}/options` | 从结构行派生的悬架 / 减振器 / 转向下拉选项 |
| GET | `/api/platforms/{id}/basic` | 平台基本信息（开发节点 / 团队 / 平台输入信息 / 三原则） |
| PUT | `/api/platforms/{id}/basic` | 首次保存平台基本信息（未升版时即可再次保存）；已升版归档后返回 400，只能升版 |
| POST | `/api/platforms/{id}/basic/upgrade` | 平台基本信息升版保存：旧活跃版归档为历史版 + 本次提交成为新活跃版（升版原因必填） |
| GET | `/api/platforms/{id}/target` | 平台目标（本平台列 / 竞品列 / 对比列 / 实时竞争力与 LACU） |
| PUT | `/api/platforms/{id}/target` | 保存平台目标 |
| GET | `/api/platforms/{id}/system-target` | 系统&零部件性能目标（KC / 衬套目标 / 衬套刚度 / 衬套参数 / 液压衬套，结构 JSON 驱动） |
| PUT | `/api/platforms/{id}/system-target` | 保存系统&零部件性能目标（按模块 dataset 分别替换） |
| GET | `/api/projects` | 项目列表 |
| POST | `/api/projects` | 新建项目 |
| DELETE | `/api/projects/{id}` | 删除项目（连带子项目与多态数据） |
| GET | `/api/projects/{id}/planning` | 开发策划整页聚合读取 |
| PUT | `/api/projects/{id}/planning` | 开发策划整页聚合保存（单事务） |
| GET | `/api/sub-projects/{id}/target-definition` | 目标定义整页（含实时计算的竞争力 / LACU） |
| PUT | `/api/sub-projects/{id}/target-definition` | 目标定义保存 |
| POST | `/api/sub-projects/{id}/target-definition/bds-fill` | BDS 分数自动填充目标值 |
| GET | `/api/versions?owner_type=&owner_id=&scope=` | 历史版本列表（不含快照），按版本号倒序；同时返回当前活跃版号与升版原因 |
| POST | `/api/versions` | 升版：把当前活跃版归档为只读历史版，随后活跃版清空（`inherit_prev=true` 为复制式继承上一版）；V2 起 `reason` 必填 |
| PUT | `/api/versions/reason` | 修改当前活跃版的升版原因（V1 首发版无需原因） |
| GET | `/api/versions/latest-preview` | 查看最新历史版内容（只读，不落库） |
| GET | `/api/versions/{id}` | 历史版本详情（含快照 payload） |
| GET | `/api/versions/{id}/preview` | 历史版只读预览（按域返回，不落库、不影响活跃版） |
| POST | `/api/versions/{id}/restore` | 恢复到活跃版（以历史版内容覆盖当前活跃版，不产生新版本） |
| GET | `/api/vehicles` | 车辆库列表（`?q=` 搜索） |
| GET | `/api/vehicles/{id}/values` | 单车各指标值（带入竞品列） |

## 测试

```bash
cd backend
python -m pytest -q
```

## 页面目录树

- 一级目录树：**车型看板**、**平台开发**、**车型开发**。
- 平台开发 → 二级：按平台划分（示例平台A / 示例平台B）。
- 平台开发 → 三级（每个平台下 8 个页面）：
  1. 基本信息（已实现：开发节点、开发团队、平台输入信息、平台方案三原则）
  2. 平台目标（已实现：平台信息与性能定位、竞品车多台增删、车辆基本信息含对比列、主观/客观目标、实时竞争力与 LACU）
  3. 系统&零部件性能目标（已实现 KC 与衬套：衬套目标 / 刚度 / 参数 / 液压衬套；行与列来自平台结构接口 JSON）
  4. 基础性能仿真设计（占位）
  5. 拓展性能仿真设计（占位）
  6. 虚拟调校（占位，需求待补充）
  7. 实车验证（保留入口，暂不开发）
  8. 体系文件（占位）
- 车型开发 → 开发策划、目标定义（已实现）。
- 平台结构接口数据只在后端消费（供悬架/动力总成方案下拉、系统&零部件目标等页面使用），**不做独立前端页面**。
- 版本管控（活跃版 / 历史版两态）：平台基本信息 / 平台目标 / 系统&零部件性能目标 / 开发策划 / 目标定义 五个页面页头都有「版本条」——
  - 活跃版永远只存业务原表那一行；历史版只存 `data_version` 快照表，两处互斥、只读。
  - 页头显示「当前活跃版 V{n}」与升版原因；升版时把当前活跃版归档为只读历史版，**随后活跃版清空**（可勾选「继承上一版内容」做复制式升版）；V2 起升版原因必填。
  - 历史版列表：只读查看（弹窗展示，不落库）、「恢复到活跃版」（覆盖活跃版，不产生新版本）；查看历史版时禁止保存（提示「历史版为已归档快照，不支持保存；如需调整请回到活跃版」）。
  - 平台基本信息「只能升版不能直接改」：升版归档后必须走「升版保存」并填写原因。
  - 升版粒度：开发策划为整页升版（项目主表 + 全部子表共用同一版本号）；平台按「平台、分区」升版（基本信息 / 平台目标 / 系统目标各自独立）；目标定义为子项目单轨。

## 本轮范围

- 已做：车型看板（项目基础汇总）、平台开发（基本信息 + 平台目标 + 系统&零部件性能目标 KC/衬套）、车型开发（开发策划 + 目标定义）、版本管控（升版 / 历史版本 / 恢复，覆盖平台基本信息、平台目标、系统目标、开发策划、目标定义）。
- 暂不做：平台设置、数据对比、保存文档、系统&零部件性能目标的其它模块（硬点/悬置/球头等，待补充结构定义）、基础/拓展仿真设计、虚拟调校、实车验证内容、体系文件导出、邮件风险提示。
