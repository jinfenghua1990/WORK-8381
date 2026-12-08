import { useEffect, useRef, useState } from 'react'
import { Alert, Button, DatePicker, Input, Modal, Switch, Table, Tag, message } from 'antd'
import type { Dayjs } from 'dayjs'
import { apiGet, apiUpload } from '../../shared/api/client'

type LedgerRow = {
  key: string
  ordered_at: string
  order_no: string
  shop_order_no: string
  channel: string
  warehouse: string
  code: string
  name: string
  spec: string
  quantity: string
  price: string
  amount: string
  discount_amount: string
  shipping_company?: string
  logistics: string
  tracking_no: string
  customer: string
  shipped_at: string
  amount_zero: boolean
  possible_duplicate?: boolean
  duplicate_group?: string
  platform_cost?: string
  platform_gross_profit?: string
  platform_gross_rate?: string
  platform_untaxed_profit?: string
}

type LedgerPage = {
  total: number
  page: number
  pageSize: number
  rows: LedgerRow[]
  summary: {
    amount: string
    quantity: number
    orders: number
    giftRows: number
    duplicateRows: number
    duplicateGroups: number
  }
}

type ImportReport = {
  filename: string
  totalRows: number
  imported: number
  duplicates: number
  possibleDuplicates: {
    key: string
    groupKey: string
    order_no: string
    code: string
    name: string
    quantity: string
    price: string
    amount: string
    ordered_at: string
  }[]
  possibleDuplicateCount: number
  possibleDuplicatesTruncated: boolean
  ledgerDuplicateGroups: number
  ledgerDuplicateRows: number
  giftRows: number
  orders: number
  amountTotal: string
  quantityTotal: number
}

type DuplicateMember = {
  key: string
  ordered_at: string
  order_no: string
  shop_order_no: string
  logistics: string
  tracking_no: string
  receiver: string
  shipped_at: string
  quantity: string
  amount: string
}

type DuplicateGroup = {
  groupKey: string
  order_no: string
  code: string
  name: string
  spec: string
  quantity: string
  price: string
  amount: string
  rows: number
  totalQuantity: number
  totalAmount: string
  members: DuplicateMember[]
}

type DuplicateReport = {
  groupCount: number
  rowCount: number
  amountTotal: string
  groups: DuplicateGroup[]
}

const emptyPage: LedgerPage = {
  total: 0, page: 1, pageSize: 50, rows: [],
  summary: { amount: '0.00', quantity: 0, orders: 0, giftRows: 0, duplicateRows: 0, duplicateGroups: 0 },
}

export default function SalesPage({ active }: { active: boolean }) {
  const [data, setData] = useState<LedgerPage>(emptyPage)
  const [query, setQuery] = useState('')
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(50)
  const [dupOnly, setDupOnly] = useState(false)
  const [loading, setLoading] = useState(false)
  const [importing, setImporting] = useState(false)
  const [report, setReport] = useState<ImportReport | null>(null)
  const [dupReport, setDupReport] = useState<DuplicateReport | null>(null)
  const [dupLoading, setDupLoading] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const [notice, context] = message.useMessage()

  async function refresh(nextPage = page, nextSize = pageSize, nextQuery = query,
    nextRange = range, nextDupOnly = dupOnly) {
    setLoading(true)
    try {
      const params = new URLSearchParams({ page: String(nextPage), page_size: String(nextSize) })
      if (nextQuery.trim()) params.set('q', nextQuery.trim())
      if (nextRange?.[0]) params.set('date_from', nextRange[0].format('YYYY-MM-DD'))
      if (nextRange?.[1]) params.set('date_to', nextRange[1].format('YYYY-MM-DD'))
      if (nextDupOnly) params.set('duplicates', 'true')
      setData(await apiGet<LedgerPage>(`/api/coffee/sales?${params.toString()}`))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!active) return
    refresh(1, pageSize).catch(() => notice.error('无法读取销售台账'))
    // 仅在切换到本页时拉取，筛选变化走工具栏回调。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active])

  async function openDuplicates() {
    setDupLoading(true)
    setDupReport(null)
    try {
      setDupReport(await apiGet<DuplicateReport>('/api/coffee/sales/duplicates'))
    } catch {
      notice.error('无法读取疑似重复清单')
    } finally {
      setDupLoading(false)
    }
  }

  async function importSales(file: File) {
    const form = new FormData()
    form.append('file', file)
    setImporting(true)
    try {
      const result = await apiUpload<ImportReport>('/api/coffee/sales/import', form)
      setReport(result)
      setPage(1)
      await refresh(1, pageSize)
      if (result.possibleDuplicateCount > 0) {
        notice.warning(`新增 ${result.imported} 行，其中 ${result.possibleDuplicateCount} 行疑似重复，请核对`)
      } else {
        notice.success(`导入完成：新增 ${result.imported} 行`)
      }
    } catch (error) {
      notice.error(error instanceof Error ? error.message : '导入失败')
    } finally {
      setImporting(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  const hasDuplicates = data.summary.duplicateGroups > 0

  return <div className="projects-content">
    {context}
    <div className="projects-toolbar">
      <Button loading={importing} onClick={() => fileInput.current?.click()}>导入销售出库单</Button>
      <Input.Search
        allowClear
        placeholder="订单号 / 货号 / 货品名称 / 客户 / 渠道"
        style={{ width: 280 }}
        value={query}
        onChange={event => setQuery(event.target.value)}
        onSearch={value => { setQuery(value); setPage(1); refresh(1, pageSize, value, range).catch(() => notice.error('查询失败')) }}
      />
      <DatePicker.RangePicker
        value={range}
        onChange={value => { setRange(value); setPage(1); refresh(1, pageSize, query, value).catch(() => notice.error('查询失败')) }}
      />
      <span>
        共 {data.total} 行，含 {data.summary.orders} 个订单；数量合计 {data.summary.quantity}，
        金额合计 ¥{data.summary.amount}，其中赠品/0 元行 {data.summary.giftRows} 行。
      </span>
      <input
        ref={fileInput}
        type="file"
        accept=".xlsx"
        hidden
        onChange={event => {
          const file = event.target.files?.[0]
          if (file) importSales(file).catch(() => notice.error('导入失败'))
        }}
      />
    </div>
    {hasDuplicates && <Alert
      type="warning"
      showIcon
      style={{ marginBottom: 10 }}
      message={`疑似重复：${data.summary.duplicateGroups} 组、共 ${data.summary.duplicateRows} 行，均已保留入账`}
      description="同一订单下货品、规格、数量、单价、金额完全相同，但物流单号或发货时间不同。这类行不自动删除，需人工核对是否为重复发货。"
      action={<div className="dup-alert-actions">
        <Button size="small" onClick={() => openDuplicates().catch(() => undefined)}>核对清单</Button>
        <span className="dup-only-toggle">
          只看疑似重复
          <Switch size="small" checked={dupOnly} onChange={checked => {
            setDupOnly(checked)
            setPage(1)
            refresh(1, pageSize, query, range, checked).catch(() => notice.error('查询失败'))
          }} />
        </span>
      </div>}
    />}
    <Table<LedgerRow>
      size="small"
      rowKey="key"
      loading={loading}
      dataSource={data.rows}
      rowClassName={row => row.possible_duplicate ? 'ledger-row-duplicate' : ''}
      locale={{ emptyText: data.summary.duplicateRows > 0 && dupOnly ? '当前没有符合筛选条件的疑似重复行' : '暂无销售台账，请先导入销售出库单' }}
      expandable={{
        expandedRowRender: row => <div className="ledger-detail">
          <span>物流：{row.logistics || '-'} / {row.tracking_no || '-'}</span>
          <span>客户：{row.customer || '-'}</span>
          <span>网店单号：{row.shop_order_no || '-'}</span>
          <span>优惠：{row.discount_amount || '0.00'}</span>
          {row.possible_duplicate && <span className="ledger-duplicate-hint">
            疑似重复组 {row.duplicate_group}：该组共有多行，保留未删，请核对是否重复发货
          </span>}
          <span className="ledger-reference">
            平台参考值（仅存不算）：成本 {row.platform_cost || '-'}｜毛利 {row.platform_gross_profit || '-'}｜
            毛利率 {row.platform_gross_rate || '-'}｜未税毛利 {row.platform_untaxed_profit || '-'}
          </span>
        </div>,
      }}
      pagination={{
        current: data.page,
        pageSize: data.pageSize,
        total: data.total,
        showSizeChanger: true,
        pageSizeOptions: [50, 100, 200],
        showTotal: total => `共 ${total} 条`,
        onChange: (nextPage, nextSize) => {
          setPage(nextPage)
          setPageSize(nextSize)
          refresh(nextPage, nextSize).catch(() => notice.error('翻页失败'))
        },
      }}
      columns={[
        { title: '下单时间', dataIndex: 'ordered_at', width: 140 },
        { title: '订单编号', dataIndex: 'order_no', width: 150 },
        { title: '销售渠道', dataIndex: 'channel', width: 200, ellipsis: true },
        { title: '发货仓库', dataIndex: 'warehouse', width: 110 },
        { title: '货品编号', dataIndex: 'code', width: 135 },
        { title: '货品名称', dataIndex: 'name', ellipsis: true },
        { title: '规格', dataIndex: 'spec', width: 90 },
        { title: '数量', dataIndex: 'quantity', width: 70, align: 'right' },
        { title: '单价', dataIndex: 'price', width: 90, align: 'right' },
        {
          title: '金额', dataIndex: 'amount', width: 100, align: 'right',
          render: (value: string, row) => row.amount_zero ? <Tag color="gold">赠品</Tag> : value,
        },
        {
          title: '核对', dataIndex: 'possible_duplicate', width: 96,
          render: (value: boolean) => value ? <Tag color="warning">疑似重复</Tag> : null,
        },
        { title: '发货时间', dataIndex: 'shipped_at', width: 130, render: (value: string) => value || '-' },
      ]}
    />
    <Modal
      open={Boolean(report)}
      title="销售台账导入结果"
      onCancel={() => setReport(null)}
      onOk={() => setReport(null)}
      okText="知道了"
      cancelText="关闭"
      width={620}
    >
      {report && <div className="import-report">
        <p>文件：{report.filename}</p>
        <ul className="report-list">
          <li>读取明细：<b>{report.totalRows}</b> 行</li>
          <li>新入账：<b>{report.imported}</b> 行</li>
          <li>整行完全重复已丢弃：<b>{report.duplicates}</b> 行</li>
          <li>疑似重复但已保留：<b>{report.possibleDuplicateCount}</b> 行（同订单同货品同数量同价同额，仅其他字段不同，需人工核对）</li>
          <li>台账累计疑似重复：<b>{report.ledgerDuplicateGroups}</b> 组、<b>{report.ledgerDuplicateRows}</b> 行（全表口径，含历史批次）</li>
          <li>赠品/0 元行：<b>{report.giftRows}</b> 行</li>
          <li>涉及订单：<b>{report.orders}</b> 个</li>
          <li>数量合计 <b>{report.quantityTotal}</b>，金额合计 <b>¥{report.amountTotal}</b></li>
        </ul>
        {report.possibleDuplicateCount > 0 && <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 10 }}
          message={report.possibleDuplicatesTruncated
            ? `疑似重复明细（本次列出前 ${report.possibleDuplicates.length} 条，共 ${report.possibleDuplicateCount} 条）`
            : `疑似重复明细（共 ${report.possibleDuplicateCount} 条，已全部入账）`}
          description={<ul className="report-list">
            {report.possibleDuplicates.map(item => <li key={item.key}>
              {item.ordered_at}｜{item.order_no}｜{item.code}｜数量 {item.quantity}｜金额 {item.amount}
            </li>)}
          </ul>}
        />}
        {report.possibleDuplicateCount > 0 && <p className="report-note">
          该警告不会随弹窗关闭而消失：销售台账页顶部会长期提示疑似重复组数，可随时点「核对清单」查看全部明细。
        </p>}
        <Alert
          type="info"
          showIcon
          message="成本与毛利不由本表提供"
          description="平台导出的「货品成本 / 毛利」原样存档，仅作参考，不参与任何成本与利润计算；销售成本由采购入库单经 FIFO 结转生成。"
        />
      </div>}
    </Modal>
    <Modal
      open={dupReport !== null || dupLoading}
      title="疑似重复核对清单"
      onCancel={() => { setDupReport(null); setDupLoading(false) }}
      footer={<Button onClick={() => { setDupReport(null); setDupLoading(false) }}>关闭</Button>}
      width={860}
      styles={{ body: { maxHeight: 520, overflow: 'auto' } }}
    >
      {dupLoading && <p>正在统计…</p>}
      {dupReport && <div>
        <p>
          共 <b>{dupReport.groupCount}</b> 组、<b>{dupReport.rowCount}</b> 行，涉及金额 <b>¥{dupReport.amountTotal}</b>。
          这些行全部保留在台账中，删除与否由你核对后决定。
        </p>
        <Table<DuplicateGroup>
          size="small"
          rowKey="groupKey"
          dataSource={dupReport.groups}
          pagination={false}
          expandable={{
            expandedRowRender: group => <Table<DuplicateMember>
              size="small"
              rowKey="key"
              pagination={false}
              dataSource={group.members}
              columns={[
                { title: '下单时间', dataIndex: 'ordered_at', width: 140 },
                { title: '物流公司', dataIndex: 'logistics', width: 90 },
                { title: '物流单号', dataIndex: 'tracking_no', width: 150 },
                { title: '收货人', dataIndex: 'receiver', width: 90 },
                { title: '发货时间', dataIndex: 'shipped_at', width: 130, render: (value: string) => value || '-' },
                { title: '数量', dataIndex: 'quantity', width: 70, align: 'right' },
                { title: '金额', dataIndex: 'amount', width: 90, align: 'right' },
              ]}
            />,
          }}
          columns={[
            { title: '订单编号', dataIndex: 'order_no', width: 150 },
            { title: '货品编号', dataIndex: 'code', width: 135 },
            { title: '货品名称', dataIndex: 'name', ellipsis: true },
            { title: '单行数量', dataIndex: 'quantity', width: 90, align: 'right' },
            { title: '行数', dataIndex: 'rows', width: 70, align: 'right' },
            { title: '合计数量', dataIndex: 'totalQuantity', width: 90, align: 'right' },
            { title: '合计金额', dataIndex: 'totalAmount', width: 100, align: 'right' },
          ]}
        />
      </div>}
    </Modal>
  </div>
}
