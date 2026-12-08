# 工程架构与当前范围

工程根目录：`D:\Work-OS-V3\frontend-studio`。前端页面和 `/api` 均由本机 FastAPI 服务通过唯一端口 `http://127.0.0.1:8381` 提供。已有工作台是预览，当前没有正式登录或业务数据。

遵循 `SPECIFICATION.md` 的模块化单体与六层架构。后端 `app/main.py` 只装配应用和路由；`app/core` 为公共基础；`app/modules` 按领域隔离。跨领域业务通过服务接口，正式记账由未来的 PostingService 统一负责，往来由未来的 SubledgerService 负责。前端 `src/modules` 是未来业务模块位置，`src/shared` 是公共能力。各阶段分别开发和验收。

## 本地阶段边界

- 暂不创建或连接数据库、R2、GitHub。规范中的 PostgreSQL 18、Alembic、SQLAlchemy 和 R2 是后续目标，不以文件或 SQLite 冒充正式财务数据库。
- 发票 Excel 临时导入支持将文件按 SHA-256 保存至 `D:\Work-OS-V3-Data\originals\invoices`，批次快照保存在 `D:\Work-OS-V3-Data\imports\invoice-batches`。同方向、相同文件重复导入不会新建批次；跨文件发票级判重、原件中心统一存储适配器、鉴权及备份仍未实现。文件与快照仅供本机复核，不是正式账套。`ObjectStorage` 仍为未来统一存储接口定义。
- 不复制旧系统代码或数据；不将模拟数据作为正式结果。保留现有预览界面供后续开发。
- 数据库事务、正式权限、过账、FIFO、完整导入复核流程与报表均未实现，也未通过验收。

## 领域边界

foundation：主体、往来单位、权限和基础资料；evidence：原件和导入；ledger：总账及往来；treasury：银行、发票和费用；coffee：采购、库存和销售；projects：项目；integrations：外部接口；analytics：只读分析。具体表和服务应在相应阶段按规范实现和测试。

## 咖啡域（本地已实现部分）

当前只实现商品档案（成品主数据），其余采购、入库、库存、FIFO、盘点、销售仍待按阶段建设。

- 接口：`GET/POST /api/coffee/items`、`PUT /api/coffee/items/{id}`、`PATCH /api/coffee/items/{id}/status`。
- 存储：一货号一文件，落 `D:\Work-OS-V3-Data\metadata\coffee\items\<uuid>.json`（可用 `WORK_OS_DATA_DIR` 覆盖根目录）。写入走临时文件 + `os.replace`，不做半截文件。
- 校验：商品编号唯一且不区分大小写，仅允许字母、数字、点、下划线、短横线，最长 40 位；名称必填、最长 80；分类 40、规格 80、单位 10、备注 200；一律拒绝控制字符。
- 停用不删除：`status` 只有 `active`/`inactive`，停用保留历史单据引用。本阶段商品档案不含价格、批次与数量，后续金额字段必须使用十进制字符串，禁止 float。

### 从销售出库单自动建档

- 接口：`POST /api/coffee/items/import-sales`（multipart，仅 `.xlsx`，上限 20 MB）。
- 列定位按表头名称匹配（货品编号/商品编号/货号、货品名称/品名、规格、货品条码），不依赖列序；缺「货品编号」或「货品名称」列直接拒绝。
- 以「货品编号」为唯一键：同一编号下的多个名称，出现次数最多者为主名称，其余写入 `aliases`；已存在档案**不覆盖**主名称与规格，只补别名，避免冲掉人工维护数据。
- 编号为空、名称为空、编号字符集不合法的行跳过并回报原因，不自动编号。同名货品挂在不同编号下会作为冲突列出，需人工确认。
- 数值型编号按整数文本读取，避免 `6972175394878` 变成科学计数法。重复导入幂等。

### 销售台账（出库口径）

- 接口：`GET /api/coffee/sales`（分页/关键字/日期/货号/`duplicates=true` 只看疑似重复）、`GET /api/coffee/sales/batches`、`GET /api/coffee/sales/duplicates`（疑似重复分组全量清单）、`POST /api/coffee/sales/import`。
- 存储：按导入批次落 `D:\Work-OS-V3-Data\metadata\coffee\sales\batches\<uuid>.json`，一个文件含该批次全部明细。
- 口径：平台《销售单明细账》只含已发货/已出库明细，导出时已过滤取消单；表中无状态字段，也无退款冲红行。
- 去重：**只有 31 个原始字段整行完全一致才判重复并丢弃**。同订单同货品同规格同数量同单价同金额但其他字段不同的行**保留入账**，并在导入回执里列为「疑似重复，需人工核对」——宽松去重会静默丢掉真实销售。
- 疑似重复警告必须长期可见，不能只活在一次导入弹窗里：查询时按业务键实时标注 `possible_duplicate` / `duplicate_group`，台账页顶部常驻提示「N 组 / M 行」，可切换「只看疑似重复」，可打开核对清单逐组比对物流单号与发货时间。**标注不等于删除**，任何疑似重复行都不会被自动移除。
- 两个统计口径要分清：导入回执的 `possibleDuplicateCount` 是**本次新增**的疑似行数；`ledgerDuplicateGroups` / `ledgerDuplicateRows` 与 `GET /duplicates` 是**全表累计**（含组内原始行）。
- 平台「货品成本 / 毛利 / 毛利率 / 未税毛利 / 未税毛利率」**原样保存**，字段名以 `platform_` 前缀，列表在 `REFERENCE_ONLY_FIELDS` 中显式标注；**不参与任何成本或利润计算**。销售成本与毛利只由采购入库单 + FIFO 结转生成。
- 赠品/0 元行以 `amount_zero` 标记，不计入收入。

### 采购入库（成本唯一来源）

- 接口：`GET /api/coffee/purchases`（分页/关键字/日期/货号/`missing_price=true`）、`GET /api/coffee/purchases/batches`、`POST /api/coffee/purchases/import`。
- 存储：按导入批次落 `D:\Work-OS-V3-Data\metadata\coffee\purchases\batches\<uuid>.json`。
- 解析：按表头名定位列，必需「申请单号/入库单号、创建时间、货品编号、入库数量」；货品名称、往来单位、金额、采购订单号可选。数量一律转文本，**绝不输出 `1E+2` 这种科学计数法**。
- 单价：`unit_price = 采购金额 ÷ 入库数量`，保留 6 位；金额为 0 或缺失时 `unit_price` 为空、`price_missing = true`，数量照常计入库存但**不计成本**。
- 幂等：整行 13 个原始字段完全一致才判重复丢弃，其余保留。
- 组装拆卸、调拨、其他、退货入库标 `cost_eligible = false`，不进 FIFO。
- 导入回执额外检查「同一单据内多个货品金额完全相同」：这是「单据总金额被当行级金额」的典型征兆，会报 `suspiciousDocs` 让人核对，不自动改数。

### 成本分析

- 接口：`GET /api/coffee/cost/fifo`（可选 `code`），输出汇总 + 按货号明细。
- 毛利 = 销售收入（台账金额）− FIFO 结转成本。平台参考值一律不读。
- 每个货号给出 `costQuality`：`ok` 完整 / `partial` 含无价批次 / `estimated` 含负库存暂估 / `unknown` 完全无采购价。
- 同时给 `inboundAvgPrice`、`saleAvgPrice`、`priceRatio`（售价 ÷ 进价）：倍率 ≥ 3 标 `high_markup`，≤ 0.9 标 `below_cost`。这是**提示人工核对进价是否漏了加工费或包装费**，不是自动判定错误。
- 只要存在任一不完整货号，汇总 `costQuality = incomplete`，页面上必须显式提示「毛利不完整，不能直接用于决策」。

### 成本结转（FIFO）

- 引擎：`backend/app/modules/coffee/fifo.py` 的 `allocate_outbound(inbound, outbound)`，纯函数、无 IO，输入是采购入库批次与出库明细，输出是逐行成本 + 明细层级。
- 成本唯一来源是采购入库单价。平台导出的「货品成本 / 毛利」永不参与。
- **允许负库存**：先卖后进、入库漏录都会耗尽 FIFO 队列。此时剩余数量按「出库时点之前最近一次有价批次单价」暂估，`cost_source = estimated`，并在 `shortage_qty` / `shortageCodes` 中记录。
- 批次没有采购单价时，该部分数量记入 `cost_missing_qty`，成本不计，`cost_source = missing`。该货号完全没有任何价格时记 `unknown`，成本为 0 —— **必须报警，不能当真实成本使用**。
- 每行保留 `layers`：来自哪张入库单、取了多少、什么单价、金额多少，可逐笔回溯；暂估层以 `暂估@<时间>` 标识来源批次。
- 金额一律 Decimal：单位成本保留 6 位小数，金额 2 位。测试见 `backend/tests/test_coffee_fifo.py`（9 项，含跨批次、负库存、无价批次、乱序输入、多货号隔离、精度）。

## 项目与取得发票（本地）

项目档案保存在工程外的数据目录 metadata/projects，以项目标识及所属业务关联咖啡、展会或自行车。取得发票的人工项目归属单独保存在 metadata/invoice-projects，不修改原始文件或导入快照。项目列表展示待复核发票关联；发票金额不是已确认成本，成本核算、项目财务入账、权限和审计仍需后续实现和验收。自行车业务接口仍为预留。
