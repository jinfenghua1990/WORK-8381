# Work-OS 2.0 技术架构与数据库设计规范

**版本：** 1.0 冻结候选版  
**建设模式：** Clean-room Rebuild  
**工程原则：** 全新编写，不继承旧代码及数据库结构

---

# 第一部分：总体架构

## 1. 建设目标

Work-OS 2.0 是一套独立的企业经营与财务管理系统。

采用模块化单体架构，统一管理：

1. 系统基础与权限
2. 原始凭证与数据导入
3. 财务总账与往来核销
4. 银行流水与发票
5. 咖啡采购、库存与销售
6. 展会项目
7. 外部业务系统财务接口
8. 公司经营分析

不建设微服务，不保留旧版兼容层，不让各个业务模块重复开发财务逻辑。

## 2. 技术栈

| 层级 | 技术 |
|---|---|
| 前端 | React 19 |
| 开发语言 | TypeScript |
| 前端构建 | Vite |
| 页面路由 | React Router |
| 数据请求 | TanStack Query |
| UI | Ant Design |
| 后端 | Python 3.12 |
| API | FastAPI |
| 数据验证 | Pydantic v2 |
| ORM | SQLAlchemy 2 |
| 数据库驱动 | psycopg3 |
| 数据库 | PostgreSQL 18 |
| 数据库版本 | Alembic，全新 0001 基线 |
| 对象存储 | Cloudflare R2 |
| 自动化测试 | Pytest + Playwright |
| 部署 | Docker |

不引入 SQLite 运行模式、Redis、Celery 和微服务。

## 3. 六层架构

L1：系统基础层
- 登录与权限
- 经营主体
- 业务线
- 往来单位
- 币种与计量单位
- 原始凭证
- 数据导入

L2：财务基础引擎
- 会计科目
- 会计期间
- 双分录凭证
- 应收应付
- 收付款核销
- 外币汇兑
- 审批与关账

L3：财务业务层
- 银行账户
- 银行流水
- 取得发票
- 开具发票
- 经营费用
- 个人垫付
- 电商税务核算

L4：经营业务层
- 商品档案
- 耗材档案
- 采购
- 到货入库
- FIFO 库存
- 包装耗材
- 销售台账
- 销售出库

L5：项目及外部业务层
- 展会项目
- 项目预算
- 样品管理
- ALSVID 外部接口

L6：经营分析层
- 公司总览
- 项目利润
- 资产负债表
- 利润表
- 现金流量表
- 库存分析

## 4. 模块依赖规则

所有模块只能通过规定的 Service 接口调用其他模块。

特别规定：

- L3、L4、L5 不允许直接写入总账凭证表。
- 所有正式财务记账统一通过 PostingService。
- 所有应收应付通过 SubledgerService。
- 经营分析只能读取已确认的业务和财务数据。
- 已过账数据不得直接修改。
- 冲销必须生成新的反向记录。

---

# 第二部分：工程目录

D:\Work-OS-V2

backend/
- app/
  - core/
  - modules/
    - foundation/
    - evidence/
    - ledger/
    - treasury/
    - coffee/
    - projects/
    - integrations/
    - analytics/
  - main.py
- alembic/
- tests/

frontend/
- src/
  - app/
  - shared/
  - modules/
- e2e/

docs/
- ARCHITECTURE.md
- DATABASE_DESIGN.md
- DATA_DICTIONARY.md
- BUSINESS_RULES.md
- API_CONTRACTS.md
- SECURITY_RULES.md
- TEST_ACCEPTANCE.md
- DEPLOYMENT.md

docker/
- Docker Compose 配置及部署说明

每个业务模块独立拥有：
- models
- schemas
- repositories
- services
- routers
- tests

main.py 只负责装配应用和注册路由，不承载业务代码。

---

# 第三部分：数据库总体设计

## 1. 数据库基本规则

- 主键：BIGINT GENERATED ALWAYS AS IDENTITY。
- 对外使用独立 UUID 标识，避免暴露内部自增 ID。
- 业务数据按照经营主体隔离。
- 需要经营维度的记录关联 business_line_id。
- 财务记录关联 entity_id。
- 使用真实外键，禁止依赖前端自行保证数据关系。
- 已过账记录不可物理删除。
- 主档采用停用状态，不通过删除破坏历史关联。
- 不使用 SQLite 兼容结构。
- 不继承 Schema 1～68。

## 2. 数值精度

| 数据类型 | PostgreSQL | 规则 |
|---|---|---|
| 货币金额 | NUMERIC(20,4) | 根据币种最小货币单位校验 |
| 商品单价 | NUMERIC(20,6) | 保留六位小数 |
| 汇率 | NUMERIC(20,8) | 保留八位小数 |
| 商品数量 | NUMERIC(18,4) | 根据计量单位限制 |
| 税率 | NUMERIC(10,6) | 小数存储 |
| 分摊比例 | NUMERIC(10,6) | 小数存储 |

所有金额计算使用 Python Decimal。

前后端金额、数量、汇率通过十进制字符串传输，禁止使用 JavaScript Number 或 Python float 作为财务计算依据。

CNY 为默认本位币，经营主体允许单独设置本位币。币种字典维护最小货币单位。

---

# 第四部分：数据库表结构

以下为逻辑数据库模型。表的建立按照开发阶段逐步完成，不要求第一天全部创建。

## L1：系统基础与原始凭证

### A. 主数据

| 表名 | 主要字段 | 用途 |
|---|---|---|
| legal_entities | code、name、tax_id、base_currency、status | 公司及经营主体 |
| business_lines | code、name、status | 咖啡、自行车、展会、公共业务 |
| parties | name、tax_id、country、status | 客户、供应商、员工、平台 |
| party_roles | party_id、role | 往来单位多角色 |
| currencies | code、minor_unit | 币种 |
| uoms | code、decimal_places | 计量单位 |
| tax_codes | code、rate、effective_from、effective_to | 税率及生效日期 |

### B. 用户与权限

| 表名 | 主要字段 | 用途 |
|---|---|---|
| users | email、password_hash、status | 用户 |
| roles | code、name | 角色 |
| permissions | resource、action | 权限 |
| user_roles | user_id、role_id、entity_id | 用户角色及主体范围 |
| role_permissions | role_id、permission_id | 角色权限 |
| user_sessions | user_id、session_hash、expires_at | 登录会话 |
| audit_logs | actor_id、action、resource、before_json、after_json | 操作审计 |

权限至少支持：
- 系统管理员
- 财务审核
- 财务录入
- 业务录入
- 只读查看

高风险财务操作实行提交人与审批人分离。

### C. 统一单据与原始凭证

| 表名 | 主要字段 | 用途 |
|---|---|---|
| documents | entity_id、business_line_id、doc_type、doc_no、doc_date、status | 统一单据身份 |
| evidence_objects | sha256、r2_key、size、mime_type、verified_at | 原始文件实体 |
| evidence_uploads | evidence_id、uploaded_by、uploaded_at、source | 上传历史 |
| evidence_links | evidence_id、document_id、relation_role | 原件与单据关联 |

统一 documents 是重要设计：不同业务模块拥有自己的单据表，但都关联一个统一单据身份。原件中心通过真实外键关联单据，避免依赖无法验证的多态外键。

### D. 六阶段数据导入

| 表名 | 主要字段 | 用途 |
|---|---|---|
| import_batches | source、category、status、file_id | 导入批次 |
| import_raw_rows | batch_id、row_no、raw_json | 原始行 |
| import_mapping_templates | name、source_type | 导入模板 |
| import_mapping_versions | template_id、version、status | 模板版本 |
| import_mapping_fields | version_id、source_column、target_field | 字段映射 |
| import_staged_rows | batch_id、row_no、normalized_json、errors | 标准数据草稿 |
| import_confirmations | batch_id、confirmed_by、confirmed_at | 人工确认 |
| import_posting_records | batch_id、document_id、idempotency_key | 正式入库记录 |

导入流程：

原始文件归档 → 原始行快照 → 字段映射 → 标准化校验 → 人工复核 → 正式入库。

未经人工确认不得正式过账。

---

## L2：财务基础引擎

| 表名 | 主要字段 | 用途 |
|---|---|---|
| accounts | account_code、name、category、normal_balance | 会计科目 |
| accounting_periods | entity_id、period_ym、status、locked_at | 会计期间 |
| exchange_rates | from_currency、to_currency、rate_date、rate、source | 汇率 |
| journal_entries | entry_no、entity_id、entry_date、period_id、source_type、source_id、idempotency_key、status | 会计凭证 |
| journal_lines | journal_id、account_id、currency、orig_debit、orig_credit、exchange_rate、base_debit、base_credit | 凭证明细 |
| subledger_items | item_type、party_id、currency、orig_amount、base_amount、settled_amount、due_date、status | 应收应付 |
| settlement_events | event_type、currency、amount、base_amount、journal_entry_id | 收付款事件 |
| settlement_allocations | settlement_id、subledger_item_id、allocated_amount | 分次核销 |
| approval_requests | request_type、requested_by、approved_by、status | 审批申请 |
| approval_actions | request_id、actor_id、action、created_at | 审批历史 |

### 财务引擎核心规则

1. 借贷凭证必须平衡。
2. 每条凭证明细只能有借方或贷方金额。
3. 过账前检查主体、期间、币种、科目及辅助核算维度。
4. 同一业务事件只能正式记账一次。
5. 应收应付支持部分核销、分批收款和付款。
6. 已过账凭证禁止修改和删除。
7. 冲销必须建立反向凭证。
8. 关账后禁止直接修改该期间的财务数据。
9. 外币交易保留原币金额、汇率及本位币金额。
10. 汇兑损益独立记录。

所有凭证正式过账必须在同一个 PostgreSQL 事务内完成。

---

## L3：财务业务层

### A. 银行流水

| 表名 | 主要字段 | 用途 |
|---|---|---|
| bank_accounts | entity_id、account_no_masked、currency、status | 企业银行账户 |
| bank_statements | account_id、period、opening_balance、closing_balance | 银行对账单 |
| bank_transactions | account_id、transaction_time、amount、currency、direction、transaction_no、dedupe_fingerprint、raw_json | 原始及标准流水 |
| bank_transaction_links | bank_transaction_id、settlement_id、matched_amount | 流水与核销关联 |

银行流水保留原始字段，并提供六项财务加工维度：

- 业务线
- 项目
- 收支类别
- 资金分类
- 会计科目
- 核销状态

判重以本方账户、完整交易时间、金额、流水号、收支方向和币种等字段生成稳定指纹，重复导入不能重复记账。

### B. 发票

| 表名 | 主要字段 | 用途 |
|---|---|---|
| invoices | direction、invoice_type、invoice_no、counterparty_tax_id、original_blue_invoice_id、tax_status | 发票主表 |
| invoice_lines | invoice_id、item_name、quantity、tax_rate、net_amount、tax_amount | 发票明细 |
| invoice_tax_events | invoice_id、event_type、status、event_date | 抵扣认证及税务状态历史 |
| invoice_subledger_links | invoice_id、subledger_item_id、linked_amount | 发票与往来关联 |

必须区分：
- 取得发票：input。
- 开具发票：output。
- 蓝字发票：blue。
- 红字发票：red。

红票必须能够关联原蓝票。不同税率明细独立保存。

发票、付款、抵扣认证是三个独立事实，不允许相互替代。

### C. 费用与个人垫付

| 表名 | 主要字段 | 用途 |
|---|---|---|
| expense_documents | entity_id、business_line_id、project_id、status | 费用单 |
| expense_lines | expense_id、amount、tax_amount、account_id | 费用明细 |
| expense_allocations | expense_line_id、project_id、allocated_amount | 费用分摊 |
| personal_advances | employee_id、entity_id、status | 个人垫付 |
| personal_advance_lines | advance_id、party_id、amount、source_type | 垫付明细 |

个人垫付不得伪装成公司银行流水。

代付已有供应商应付时，应转换债权人，不得重复确认成本。

公司向个人报销付款时，再由真实公司银行流水核销个人应付。

### D. 电商税务核算

| 表名 | 主要字段 | 用途 |
|---|---|---|
| tax_reconciliation_periods | entity_id、period_ym、status | 月度税务核算 |
| tax_unbilled_cohorts | source_period、declared_amount、remaining_amount | 已申报未开票余额 |
| tax_unbilled_offsets | cohort_id、offset_period、offset_amount | FIFO 滚存抵扣 |

规则：
- 当月净额 = 当月实际销售不含税金额 - 当月退款不含税金额。
- 当月净开票金额 = 蓝字不含税金额 - 红字不含税金额。
- 期末已申报未开票余额滚存。
- 余额允许为负数。
- 保留每期原始申报依据，不覆盖历史确认快照。

---

## L4：咖啡经营业务

### A. 商品与库存基础

| 表名 | 主要字段 | 用途 |
|---|---|---|
| items | sku、name、item_type、uom_id、status | 商品及耗材 |
| item_external_mappings | item_id、platform、external_sku、valid_from、valid_to | 外部 SKU 映射 |
| warehouses | entity_id、code、warehouse_type、status | 仓库 |
| packaging_boms | product_id、version、effective_from、effective_to | 包装配方 |
| packaging_bom_lines | bom_id、consumable_item_id、quantity | 配方明细 |

商品类型区分：
- finished：正品。
- consumable：耗材。

### B. 采购与到货

| 表名 | 主要字段 | 用途 |
|---|---|---|
| purchase_orders | entity_id、supplier_id、order_no、status | 采购订单 |
| purchase_order_lines | order_id、item_id、ordered_qty、unit_price | 采购明细 |
| goods_receipts | entity_id、warehouse_id、receipt_no、received_at、status | 实际到货入库 |
| goods_receipt_lines | receipt_id、po_line_id、item_id、actual_qty、unit_cost | 到货明细 |
| receipt_bom_snapshots | receipt_line_id、bom_version、snapshot_at | 入库时冻结配方 |
| receipt_bom_snapshot_lines | snapshot_id、consumable_item_id、required_qty | 冻结配方明细 |

采购订单不增加库存。

实际采购入库单才是库存成本的来源。

### C. FIFO 库存

| 表名 | 主要字段 | 用途 |
|---|---|---|
| inventory_lots | item_id、warehouse_id、source_receipt_line_id、received_at、unit_cost、initial_qty、remaining_qty | 库存批次 |
| inventory_movements | item_id、warehouse_id、movement_type、source_type、source_id、quantity、created_at | 不可变库存流水 |
| fifo_consumptions | movement_id、lot_id、quantity、unit_cost、total_cost | FIFO 批次分配 |
| consumable_shortages | receipt_line_id、item_id、shortage_qty、status | 耗材待补扣 |
| stocktakes | entity_id、warehouse_id、stocktake_date、status | 盘点单 |
| stocktake_lines | stocktake_id、item_id、book_qty、actual_qty、difference_qty、cost_basis | 盘点明细 |

规则：
- FIFO 以实际入库日期排序。
- 正品与耗材分别管理。
- 正品入库时冻结耗材配方。
- 耗材按实际工厂仓扣减。
- 耗材成本单独计入包装费用。
- 耗材成本不进入正品批次成本。
- 耗材不足时保留真实正品入库，并形成待补扣记录。
- 库存流水不可修改和删除。
- 禁止负库存静默计算。

### D. 销售业务

| 表名 | 主要字段 | 用途 |
|---|---|---|
| sales_order_ledger | entity_id、platform、external_order_no、order_date、status | 销售台账 |
| sales_order_ledger_lines | ledger_id、external_line_key、sku、quantity、amount、status | 销售明细 |
| sales_dispatches | entity_id、warehouse_id、dispatch_no、dispatch_date、status | 实际销售出库 |
| sales_dispatch_lines | dispatch_id、ledger_line_id、item_id、quantity、cost | 出库明细 |

销售数据规则：
- 《销售单明细账》为主数据源。
- 《三源合并》只作为校验依据。
- 销售台账负责订单事实、数量和收入参考。
- FIFO 成本只能来自实际采购入库。
- 只有符合实际出库条件的数据才能扣减库存。
- 退款、销售收入和库存退回分别处理，不自动相互推导。

不开发销售退货入库和仓库调拨功能。客户退回商品只有经盘点确认实际回仓后，才按独立盘点规则增加库存。

---

## L5：展会与外部系统

| 表名 | 主要字段 | 用途 |
|---|---|---|
| projects | entity_id、project_code、name、project_type、status | 项目 |
| project_budgets | project_id、budget_period、status | 项目预算 |
| project_budget_lines | budget_id、category、budget_amount | 预算明细 |
| project_samples | project_id、item_id、status | 样品记录 |
| project_sample_lines | sample_id、movement_id、quantity、disposition | 样品出入及处置 |
| integration_inbox | source_system、event_id、revision、payload_hash、status | 外部事件接收 |
| integration_outbox | event_id、destination、payload、delivery_status | 外部事件发送 |

ALSVID-OS 与 Work-OS 保持独立数据库。

禁止跨数据库 SQL JOIN。

正式接入时使用 HTTPS、独立最小权限令牌、事件幂等校验和审计记录。

阶段 7 前只保留接口设计，不提前开发完整对接逻辑。

---

## L6：经营分析

初期采用只读 SQL View。

需要性能优化时再使用物化视图。

主要报表：
- 公司经营总览
- 资产负债表
- 利润表
- 现金流量表
- 试算平衡表
- 项目利润表
- 应收应付分析
- 库存周转分析
- 商品成本分析
- 月度税务核算

所有报表必须区分：
- 已过账数据
- 未审核数据
- 待核实数据
- 未接入数据

不得使用模拟数据冒充正式经营结果。

---

# 第五部分：关键数据关系

1. 一个经营主体拥有多条业务线。
2. 一个往来单位可以同时具有客户、供应商等角色。
3. 一个统一单据可以关联多份原始凭证。
4. 一个原始文件可以关联多次上传行为。
5. 一个会计凭证包含多条借贷明细。
6. 一个应收应付项目可以由多次收付款分批核销。
7. 一个银行流水可以对应一个或多个核销事件。
8. 一张发票可以关联多个业务往来项目。
9. 一个采购订单可以分批到货。
10. 一个入库明细可以生成多个库存批次或耗材扣减记录。
11. 一个 FIFO 出库可以消耗多个采购批次。
12. 一个销售订单可以分多次实际出库。
13. 一个项目可以关联多个预算、费用及样品记录。

所有关键关系通过 PostgreSQL 外键和唯一约束保证。

---

# 第六部分：事务、幂等与数据保护

## 1. 事务规则

以下操作必须在数据库事务内原子完成：

- 凭证过账及应收应付生成。
- 收付款核销及会计分录。
- 采购入库及正品库存批次生成。
- 耗材 FIFO 扣减及待补扣记录。
- 销售出库及 FIFO 成本分配。
- 盘点调整及库存流水。

## 2. 幂等规则

- 每次导入有唯一批次。
- 每条来源数据有稳定来源键。
- 同一来源重复导入不能重复记账。
- 同一业务事件重复请求不能重复生成凭证。
- 相同事件但内容哈希不同，必须拒绝并产生异常记录。

## 3. 不可变数据

采用追加式设计：

- 已过账会计凭证不可修改。
- 已确认库存流水不可修改。
- 已确认原始文件不允许通过业务 API 覆盖。
- 已关账期间不可直接修改。
- 修正通过反向记录或调整记录完成。

普通主档与草稿允许修改，但必须保留必要的操作审计。

---

# 第七部分：R2 原始凭证存储

新 Bucket：

work-os-v2-originals

对象存储路径采用 SHA-256 内容寻址：

sha256/前两位/后两位/完整哈希

规则：

1. Bucket 保持私有。
2. 文件名只作为元数据保存，不作为对象主键。
3. 相同文件不重复创建对象，但保留上传记录。
4. 上传后必须重新读取并验证 SHA-256 和文件大小。
5. 下载必须经过应用鉴权和哈希校验。
6. 不公开原始文件 URL。
7. 数据库记录对象位置和校验结果。
8. 定期检查 R2 与独立备份副本。
9. R2 和数据库恢复必须分别验证。

开发和正式环境使用不同的对象路径前缀和凭据。

应用层禁止覆盖和删除已归档原件；该保护不等于法规意义上的 WORM 保证。

---

# 第八部分：环境与部署

## 本地开发

Windows：

D:\Work-OS-V2

Docker Compose：
- Work-OS 应用
- PostgreSQL 18

数据库只在 Docker 内部网络提供服务，不直接暴露到公网。

浏览器统一入口：

http://localhost:8082

正式部署也只提供 8082 外部入口，前端页面和 /api 接口由同一入口提供。

## 正式环境

- 与本地开发数据库完全隔离。
- 独立环境变量及密钥。
- 不允许直接修改生产容器内的代码。
- 先本地测试，再经过 CI，最后部署。
- 正式宿主机及备份频率在上线前最终确认。

数据库连接串、R2 密钥、会话密钥均不得提交 GitHub。

---

# 第九部分：测试及验收

每个模块必须通过：

1. 数据库结构测试。
2. 业务逻辑测试。
3. PostgreSQL 18 真实集成测试。
4. API 测试。
5. 前端交互测试。
6. 权限测试。
7. 幂等及重复导入测试。
8. 异常回滚测试。
9. 审计记录测试。

关键测试案例：

- 同一银行流水重复导入。
- 同一发票重复登记。
- 蓝字和红字发票关联。
- 部分付款与多次核销。
- 关账后禁止修改。
- 外币汇率计算。
- FIFO 跨批次扣减。
- 耗材不足及后续补扣。
- 销售出库重复导入。
- 不同经营主体数据隔离。
- 未经审批禁止正式过账。

不使用 SQLite 替代 PostgreSQL 进行数据库集成验收。

---

# 第十部分：正式开发阶段

| 阶段 | 开发任务 | 验收结果 |
|---|---|---|
| 0 | 全新工程、基础架构、UI、数据库 | 基础运行稳定 |
| 1 | 主数据、权限、原件、导入中心 | 文件与导入链路正确 |
| 2 | 财务引擎、总账、应收应付 | 借贷及核销正确 |
| 3 | 银行、发票、费用、报销 | 财务业务闭环 |
| 4 | 咖啡主档、采购、入库、耗材、FIFO | 库存成本正确 |
| 5 | 销售台账及销售出库 | 实际销售与成本正确 |
| 6 | 展会及项目管理 | 项目预算与费用正确 |
| 7 | ALSVID 外部接口 | 双系统财务关联正确 |
| 8 | 经营分析与报表 | 全部数据核平 |

每个阶段完成后单独验收，不允许跳过测试直接进入下一阶段。

---

# 第十一部分：上线前待确认事项

以下事项不影响现在确定整体技术架构，但必须在相应模块开发前确认：

1. 正式起账日期。
2. 正式运行服务器及数据库部署位置。
3. 红字发票金额的存储符号及对应会计处理。
4. 外币汇率来源和汇率确认权限。
5. 采购运费、关税等是否资本化及分摊规则。
6. 个人垫付及财务高风险操作的具体审批权限。
7. 正式环境原始文件备份频率和恢复目标。
8. 期初库存、应收应付及未开票余额的原始依据和审批方式。

未确认的事项不擅自写成固定业务规则。

---

# 第十二部分：最终建设原则

Work-OS 2.0 必须遵守：

- 全新代码。
- 全新数据库。
- 全新数据库基线。
- 全新前端页面。
- 全新 API。
- 全新业务模块。
- 独立 R2 Bucket。
- 本地优先开发。
- 逐模块开发和验收。
- 旧代码不进入新工程。
- 旧数据库不自动迁移。
- 原始历史文件继续封存。
- 最终只保留一套正式运行系统。

**本规范是 Work-OS 2.0 的架构和逻辑数据库设计依据。实际建表、开发和部署必须遵守本规范，并通过对应阶段的验收。**