# 数据库设计说明 v2 · 评审意见

> 评审对象：`数据库设计说明-v2.md`
> 结论：**大方向合理，可以落地**——版本是一等实体、历史版按 `revision_id` 过滤同一套表、键用逻辑域不用页面、加字段零 DDL、乐观锁 + outbox、不硬上 MQ，这些判断都没问题，不需要推翻。
> 但文档里有 **10 处自相矛盾或会踩坑的地方**，落地前建议先改，否则实现到一半要返工；另有 9 条"还能更优"的建议，按时效收益排序。

---

## 一、必须改的（硬伤 / 自相矛盾）

### 1. `scope_type` 词表不统一

| 位置 | 使用的值 |
| --- | --- |
| `revision.scope_type`（§3.2） | `platform` / `project` / `sub_target` |
| `scope_member.scope_type`（§3.5） | `platform` / `project` / `sub_project` |
| `reminder_rule.scope_type`（§3.6） | `platform` / `project` / `sub_project` |

同一个 `sub_project.id` 在版本层被叫 `sub_target`，在权限/提醒层被叫 `sub_project`。后面的权限校验、提醒解析、引用解析每个查询都要写两套映射，且很容易漏。

**改法**：全系统统一成 `platform` / `project` / `sub_project` 三个值；"目标定义"是页面/逻辑域概念，不是 scope 类型。建议在 `app/constants.py` 里定义唯一常量集合并在迁移里加 CHECK。

```python
SCOPE_PLATFORM = "platform"
SCOPE_PROJECT = "project"
SCOPE_SUB_PROJECT = "sub_project"
SCOPE_TYPES = {SCOPE_PLATFORM, SCOPE_PROJECT, SCOPE_SUB_PROJECT}
```

---

### 2. `scope_member.page_key` 与原则"键是逻辑域，不是页面"矛盾（§3.5）

页面改版、拆分、改 key 时，授权记录全部失效——而这套设计最大的卖点就是"页面改版不用动数据"。

**改法**：权限绑逻辑域而不是页面：

```text
scope_member(scope_type, scope_id, domain_key, user_id, role)
```

`domain_key` 取逻辑域（`platform.basic` / `target.definition` / `form_key`…），`''` = 整个 scope。页面到逻辑域的映射放页面配方里（`PAGE_RECIPES["platform_target"].domains`），配方改版只改代码，授权记录不动。

同时：`unique(scope_type, scope_id, page_key, user_id, role)` 建议改成 `unique(scope_type, scope_id, domain_key, user_id)`，一个用户在一个域上只有一个角色（role 单值），避免"同一个人既是 editor 又是 viewer"这类语义模糊。

---

### 3. `note` 表带了视图字段（§3.3）

`note.panel_key`、`note_type` 是纯视图概念，放进数据表等于又把页面绑回来了（违反原则 5）。

**改法**：

```text
note(
  id, revision_id fk cascade, note_key, row_id fk structure_row set null,
  content, attachment_id fk attachment set null,
  version, updated_by, updated_at
)
unique(revision_id, note_key, row_id)
```

`note_type`（summary / deviation / source）由页面配方决定；需要"一个逻辑域多条备注"时用 `note_key` 区分，不要用类型列。

---

### 4. `vehicle_part_choice` 并入 `form_row` 是退步（§2、§3.3）

部件选择（这台车用了平台里的哪个减振器 / 哪根弹簧 / 哪条轮胎）本质是**引用 `structure_row` 的关系**：有真外键、有唯一约束、要校验所选行确实存在。塞进 `form_row.data` JSON 后这些全丢，而且 JSON 里的字段没有类型约束，接口同步改名/删行时无从校验。

**改法**（二选一）：

- **方案 A（推荐）**：保留这张 3 列小表 `vehicle_part_choice(revision_id, sub_project_id, module_key, row_id fk structure_row, seq)`，代价很小。
- **方案 B**：`form_row` 增加一列 `ref_row_id fk structure_row null`，`form_key='planning.part_choice'` 的行用它存引用，其余自由字段仍走 `data` JSON。

---

### 5. 发布后克隆的引用继承规则打架（§4.1 vs §4.3.4），且 `inherit_prev` 没默认值

- §4.1：`自动开新草稿 rev_no+1（inherit_prev=False 清空 / True 克隆，克隆 metric_value / form_value / form_row / vehicle_source / note + revision_ref）`
- §4.3.4：`新草稿的 revision_ref 默认 follow_latest（跟随最新已发布），可重新钉住`

两处对"新草稿的引用要不要复制"给出相反说法。另外 `inherit_prev` 不写默认值，实现者不知道升版后是新草稿空白的还是继承上一版的——这直接决定用户体验。

**改法**（定死）：

```text
发布后：clone 全部值层（metric_value / form_value / form_row / vehicle_source / note）
        引用重置为 mode='follow_latest'、ref_revision_id=NULL（不复制旧钉）
        revision_ref.last_seen_revision_id = 发布时冻结的那个 ref_revision_id
默认 inherit_prev=True（克隆）；inherit_prev=False（清空）只用于 recipe 标记为
        reset_on_publish=True 的纯输入域（如 platform.basic）
```

---

### 6. "上游变化提示"缺比对基线，无法实现（§4.3.6）

想提示"开发策划已更新到 Vn，引用数据已按最新版展示"，就需要知道"上次看到的是哪一版"，但 `revision_ref`（`revision_id, ref_scope_type, ref_scope_id, ref_revision_id, mode`）里没有这个字段。

**改法**：`revision_ref` 加 `last_seen_revision_id uuid null`——读取 `follow_latest` 时刷新它；提示条件变为 `resolved_revision_id != last_seen_revision_id`。或者退一步：只跟"上一版冻结的 `ref_revision_id`"（通过 `revision.based_on_revision_id` 查上一版）比，不加列。

---

### 7. `reason` 双写，两份真相（§3.2、§3.5、§4.1）

- `revision.reason`：升版原因（V2 起提交审批必填）
- `approval.reason`：提交时的升版原因（V2 起必填）

§4.1 又写"审批通过时写 `revision.reason`"。同一信息存两处，审批人改了一处另一处就漂移。

**改法**：单一来源——**提交审批时写 `revision.reason`，审批通过不改它**；`approval` 只留 `comment`（提交说明 + 审批意见，可拆成 `submit_comment` / `decision_comment` 两列，或复用一列加前缀）。`approval` 表删掉 `reason` 列。

---

### 8. `notification` 幂等键有两处漏洞（§3.6）

`unique(biz_key, recipient_email)` + `biz_key` 取值：

1. `biz_key = approval_id`：同一审批的"提交待审"和"审批结果（通过/驳回）"共用 `approval_id` → 撞唯一键，审批结果通知发不出去。
2. 提醒 `biz_key = rule_id:target_key:due_at`：`advance_days=[3,1,0]` 三档提醒共用同一个键 → 只剩一条。

**改法**：

```text
审批通知：biz_key = "approval:{approval_id}:submitted" | ":approved" | ":rejected"
提醒通知：biz_key = "rule:{rule_id}:target:{target_key}:due:{due_at_iso}:adv:{advance_days}"
```

---

### 9. `notification` worker 没有认领机制（§4.6.2）

"扫 `status='pending' AND scheduled_at <= now` → SMTP 发送"——两个 worker（或多实例）同时扫到同一批行会重复发邮件；发送过程中进程挂了，行会一直是 `pending` 被反复重试。

**改法**：

- 加一列 `status='sending'` 中间态 + 认领更新：`UPDATE notification SET status='sending', locked_at=now() WHERE id=? AND status='pending'`，影响 0 行跳过；发送完再 `SET status='sent'/'failed'`。
- 卡死的 `sending` 行用 `locked_at < now() - timeout` 回收为 `pending`。
- PG 上也可以 `SELECT ... FOR UPDATE SKIP LOCKED`，但认领更新在 SQLite 上同样成立，二选一即可。

---

### 10. `structure_field` 删掉本地覆盖，是对已确认口径的回退（§3.1）

之前已确认的是"**字段以接口为基线 + 本地覆盖补录**"。v2 写"不做本地覆盖 / 补录"。接口字段缺中文名、缺单位、或方向判断写错时，页面 label 直接是空 / 原始 key。

**改法**：成本几乎为零，加两个 nullable 列：

```text
structure_field.label_override varchar(128) null
structure_field.unit_override  varchar(32)  null
```

读取时 `COALESCE(label_override, auto_label)`。不加的话，后面加回来要迁移 + 改同步逻辑。

---

## 二、还能更优的（按收益排序）

### 11. 补真外键与 CHECK，兑现"真外键"卖点

v2 里大量 `varchar(36)` 的裸引用，和"真外键"的对比表不符：

| 列 | 建议 |
| --- | --- |
| `revision.based_on_revision_id` | FK `revision.id` ON DELETE SET NULL |
| `revision.created_by` / `published_by` | FK `user_account.id` ON DELETE SET NULL |
| `approval.submitted_by` / `decided_by` | 同上 |
| `revision_ref.ref_revision_id` | FK `revision.id` ON DELETE RESTRICT（历史版必须可复现，不能悬空） |
| `scope_member.user_id` | 已是 FK，OK |

CHECK 约束（SQLite / PG 都支持）：

```sql
-- revision_ref 不变量
CHECK ((mode = 'pinned') = (ref_revision_id IS NOT NULL))
-- form_value 双列
CHECK (value_text IS NULL OR num_value IS NULL)
```

---

### 12. `row_key` 的稳定性规则要写进文档（§3.1 / §4.8）

结构同步的唯一键是 `(owner_key, module_key, section_key, row_key)`，但文档没说 `row_key` 怎么生成。如果 row_key 含 `sort_no` 或可变名称，接口改一次名就多一行新行，历史 `metric_value` 全对不上。

**规则**：

1. 接口给了稳定 ID → 直接用 ID 作 `row_key`。
2. 没有 → 用不可变的身份字段拼接 + 短哈希（如 `f"{module_key}:{section_key}:{hash(identity_fields)}"`）。
3. 禁止包含 `sort_no`、显示名、`label` 等可变字段。

---

### 13. 寻址维度统一：`dim_key` 漏了子项目，`form_value.sub_key` 又是另一套

- `metric_value.dim_key` 列了 `self / vehicle:<id> / stage:<s0> / project / bds`——没有 `sub_project`。
- `form_value.sub_key` = "子项目 id 或 ''"——同一维度有两种写法。

**改法**：要么把子项目统一进 `dim_key`（`dim_key='sub_project:<id>'`），`form_value.sub_key` 删掉；要么明确 `sub_key` 只用于"项目级版本线里按子项目存的值"，并在文档里给出**为什么它不算第二条版本线**。不写清楚，后面每个人理解不一样。

---

### 14. `attachment` 没有归属

`attachment(id, storage_key, file_name, mime, size_bytes, uploaded_by, created_at)`——没有 `revision_id` / scope，只有上传人。谁能下载、孤儿文件谁清、删版本时附件留不留，都没法答。

**改法**：加 `revision_id fk revision on delete cascade`（或 `scope_type + scope_id`），上传即挂；`vehicle_source.attachment_id` / `note.attachment_id` 仍可引用同一张表做门面附件。

---

### 15. 缺"破坏性操作"的留痕

审批有 `approval` 表，但 §4.5 的"恢复历史版到草稿"、权限变更（`scope_member` 增删改）、提醒规则变更都没有记录。恢复历史版是把上一版内容覆盖进当前草稿，出了问题无从追溯。

**改法**：加一张轻量表（从 20 涨到 21 张，值得）：

```text
revision_event(id, revision_id fk cascade, event_type, payload json,
               actor_id fk user_account set null, created_at)
```

`event_type` ∈ `created / submitted / approved / rejected / cancelled / published / draft_created / restored_from`。恢复操作带 `payload = {"from_revision_id": "..."}`。

---

### 16. `project.owner_id` 与 `scope_member(role='owner')` 双源（§3.4 vs §3.5）

两处都表达"项目 owner"。**改法**：`project.owner_id` 只当"创建人"，owner 权限统一走 `scope_member`；或者删掉 `owner_id`。

---

### 17. 索引补齐

| 表 | 索引 | 用途 |
| --- | --- | --- |
| `metric_value` | `(revision_id, dim_key)` | 按车型列 / 阶段批量读 |
| `revision_ref` | `(ref_revision_id)` | 反查"哪些目标定义钉了这版开发策划" |
| `approval` | `(status, created_at)` | 审批待办列表 |
| `scope_member` | `(scope_type, scope_id, domain_key)` | 权限解析 |

---

### 18. SQLite → PG 迁移的两个老实人坑

1. **`DateTime(timezone=True)` 在 SQLite 上不存时区**，取出来是 naive datetime，直接和 aware 的 `utcnow()` 比较会抛 `TypeError: can't compare offset-naive and offset-aware`。约定"库里一律存 UTC naive，出 API 层统一转 aware"。
2. **`Numeric(18,6)` 在 SQLite 上是浮点亲和性**，精度不保证。工程数值比较放应用层（`Decimal(str(x))`），别指望 SQLite 做精确比较；切 PG 后天然是 `numeric`。

---

### 19. `inherit_prev` 的选择权归属（结合第 5 条）

建议把 `inherit_prev` / `reset_on_publish` 写进页面配方（逻辑域级），不要交给调用方 API 参数——否则同一个 `platform.basic` 域，A 同事升版是克隆、B 同事升版是清空，数据形态不一致。

---

## 三、建议的落地节奏

v2 最诱人的是 20 张表一把梭，但现在的实现已经有 **45 个测试**跑在结构层 + 版本 + 值层 + 引用上。建议拆两期：

| 期 | 范围 | 说明 |
| --- | --- | --- |
| 一期 | 结构层（3）+ 版本层（2）+ 值层（5）+ 实体/账号（6） = 表 1–10 | 加本文 4、5、6、10 条改动；把现有 45 个测试迁过去，确认无误再删旧表 |
| 二期 | 权限 / 审批 / 提醒（表 16–20）+ `revision_event` | 全新业务，和值层耦合很浅，独立开发和上线风险小得多 |

---

## 四、采纳清单（打勾用）

- [ ] 1. `scope_type` 统一为 `platform / project / sub_project`
- [ ] 2. `scope_member` 去 `page_key`，改 `domain_key`，唯一键收成单角色
- [ ] 3. `note` 去 `panel_key` / `note_type`，唯一键 `(revision_id, note_key, row_id)`
- [ ] 4. 部件选择别塞 JSON：保留小表或 `form_row.ref_row_id`
- [ ] 5. 发布后克隆规则定死：克隆值层 + 引用重置 `follow_latest`；默认 `inherit_prev=True`
- [ ] 6. `revision_ref` 加 `last_seen_revision_id`（或改提示逻辑）
- [ ] 7. `reason` 单一来源：`revision.reason` 为准，`approval` 只留 `comment`
- [ ] 8. `notification.biz_key` 带事件类型 + 提前天数档位
- [ ] 9. `notification` 加 `sending` 认领 + `locked_at` 超时回收
- [ ] 10. `structure_field` 补 `label_override` / `unit_override`
- [ ] 11. 补 FK 与 CHECK（`revision_ref` 不变量、`form_value` 双列互斥）
- [ ] 12. 文档写明 `row_key` 稳定生成规则
- [ ] 13. 统一子项目寻址（`dim_key` 或 `sub_key` 删其一）
- [ ] 14. `attachment` 加归属
- [ ] 15. 加 `revision_event` 留痕
- [ ] 16. `owner_id` 与 `scope_member` 去重
- [ ] 17. 补 4 个索引
- [ ] 18. 迁移约定：UTC naive + 精度放应用层
- [ ] 19. `inherit_prev` 写进配方