import type { ReactNode } from 'react'
import { ApartmentOutlined, AppstoreOutlined, BankOutlined, CoffeeOutlined, FileSearchOutlined, ProjectOutlined, SettingOutlined, TeamOutlined, CarOutlined } from '@ant-design/icons'

export type WorkspacePage = { id: string; label: string; detail?: string; reserved?: boolean; columns?: readonly string[] }
export type WorkspaceGroup = { id: string; label: string; icon: ReactNode; pages: readonly WorkspacePage[] }

const page = (id: string, label: string, detail: string, reserved = false): WorkspacePage => ({
  id, label, detail, reserved, columns: ['名称', '状态'],
})

export const groups: readonly WorkspaceGroup[] = [
  { id: 'workspace', label: '工作台', icon: <AppstoreOutlined />, pages: [
    { id: 'overview', label: '经营总览' },
    page('my-work', '我的工作台', '个人负责的业务、项目和任务'),
    page('todo', '我的待办', '待处理单据、待提交资料'),
    page('approval-center', '审批中心', '待我审批、审批记录'),
    page('notifications', '消息通知', '业务提醒、异常提醒'),
    page('recent', '最近访问', '最近查看的项目和单据'),
  ] },
  { id: 'coffee', label: '咖啡项目', icon: <CoffeeOutlined />, pages: [
    page('coffee-overview', '项目总览', '咖啡项目列表、项目收入、项目成本'),
    page('items', '商品管理', '成品档案、SKU、商品分类'),
    page('consumables', '耗材管理', '耗材档案、包装配方、配方版本'),
    page('purchases', '采购管理', '采购订单、供应商、采购明细'),
    page('receipts', '到货入库', '到货登记、入库审核、采购成本'),
    page('inventory', '库存管理', '库存总览、FIFO 批次、库存查询'),
    page('consumable-stock', '耗材库存', '耗材库存、配方扣减、待补扣'),
    page('stocktakes', '库存盘点', '盘点单、盘盈盘亏、库存调整'),
    page('sales', '销售管理', '销售台账、销售数据导入、销售出库'),
    page('cost-analysis', '成本分析', '商品成本、包装成本、库存周转、毛利'),
  ] },
  { id: 'bicycle', label: '自行车项目', icon: <CarOutlined />, pages: [
    page('bike-overview', '对接总览', 'ALSVID 系统连接状态', true),
    page('bike-projects', '项目档案', '自行车项目档案'),
    page('bike-api', '接口规范', 'API 接口定义、数据字段', true),
    page('bike-receive', '数据接收', '订单、采购、业务事件', true),
    page('bike-sync', '数据同步', '同步记录、异常记录', true),
    page('bike-mapping', '财务映射', '收入、成本、费用映射', true),
    page('bike-finance', '财务汇总', '自行车业务收支、项目利润', true),
  ] },
  { id: 'exhibition', label: '展会项目', icon: <ProjectOutlined />, pages: [
    page('project-list', '项目总览', '展会项目列表、项目状态、项目总览'),
    page('contracts', '合同管理', '合同登记、合同金额、合同附件'),
    page('budgets', '预算管理', '项目预算、费用预算、预算执行'),
    page('payment-requests', '付款申请', '付款申请、付款计划、付款状态'),
    page('project-expenses', '费用管理', '展位费、差旅费、物流费、其他费用'),
    page('samples', '样品管理', '样品登记、发出、归还、处置'),
    page('project-settlement', '项目结算', '项目收入、项目成本、项目利润'),
  ] },
  { id: 'finance', label: '财务中心', icon: <BankOutlined />, pages: [
    page('finance-overview', '财务总览', '资金总览、应收应付、经营收支'),
    page('bank', '银行资金', '银行账户、银行流水、银行对账'),
    page('payments', '收付款管理', '收款登记、付款登记、收付款核销'),
    page('invoice-input', '取得发票', '取得发票及红字发票'),
    page('invoices', '开具发票', '开具发票及红字发票'),
    page('receivables', '应收管理', '应收账款、客户往来、账龄分析'),
    page('payables', '应付管理', '应付账款、供应商往来、账龄分析'),
    page('expenses', '费用核算', '经营费用、费用分摊、费用冲销'),
    page('advances', '个人垫付', '垫付登记、报销申请、报销核销'),
    page('ledger', '会计核算', '会计科目、会计凭证、凭证审核'),
    page('tax', '税务核算', '电商税务对账、已申报未开票余额'),
    page('periods', '期间管理', '月度核算、期间关账、关账记录'),
    page('financial-reports', '财务报表', '试算平衡表、资产负债表、利润表、现金流量表'),
  ] },
  { id: 'evidence', label: '原始凭证中心', icon: <FileSearchOutlined />, pages: [
    page('originals', '原始文件库', '全部原始文件、分类检索'),
    page('bank-originals', '银行原件', '银行流水原始 Excel、对账单'),
    page('invoice-originals', '取得发票原件', '取得发票原件'),
    page('invoice-output-originals', '开具发票原件', '开具发票原件'),
    page('business-originals', '业务单据原件', '采购、合同、销售、费用附件'),
    page('imports', '数据导入', 'Excel、CSV、PDF 导入批次'),
    page('mappings', '字段映射', '导入模板、字段映射规则'),
    page('import-review', '导入复核', '数据校验、异常处理、人工确认'),
    page('file-links', '文件关联', '原件对应的业务单据和财务记录'),
  ] },
  { id: 'foundation', label: '基础档案', icon: <ApartmentOutlined />, pages: [
    page('entities', '经营主体', '公司主体、纳税主体'),
    page('business-lines', '业务分类', '咖啡、自行车、展会、公共业务'),
    page('project-records', '项目档案', '全部项目、项目编号、项目负责人'),
    page('parties', '往来单位', '客户、供应商、员工、平台'),
    page('warehouses', '仓库档案', '自有仓、工厂仓'),
    page('currencies', '币种管理', 'CNY、EUR、USD 等'),
    page('exchange-rates', '汇率管理', '汇率记录、汇率来源'),
    page('units', '计量单位', '件、盒、KG、G 等'),
    page('tax-rates', '税率管理', '税率、税码、生效日期'),
  ] },
  { id: 'settings', label: '系统设置', icon: <SettingOutlined />, pages: [
    page('users', '用户管理', '新增员工、账号管理'),
    page('roles', '角色权限', '角色、业务权限、项目权限'),
    page('approvals', '审批设置', '审批流程、审批人'),
    page('audit', '操作日志', '用户操作记录'),
    page('system-parameters', '系统参数', '编号规则、默认配置'),
    page('local-storage', '本地存储', '文件存储路径、空间使用'),
    page('backups', '数据备份', '本地备份、恢复记录'),
  ] },
]

export const pageLinks = groups.flatMap((group) => group.pages.map((page) => ({ group, page })))
export const shortcuts = [{ pageId: 'originals' }, { pageId: 'bank' }, { pageId: 'inventory' }]
export const accountIcon = <TeamOutlined />
