import { useEffect, useRef, useState } from 'react'
import { Alert, Button, DatePicker, Input, Modal, Switch, Table, Tag, message } from 'antd'
import type { Dayjs } from 'dayjs'
import { apiGet, apiUpload } from '../../shared/api/client'

type PurchaseRow = {
  key: string
  doc_no: string
  occurred_at: string
  inbound_type: string
  audit_status: string
  supplier: string
  warehouse: string
  purchase_order: string
  code: string
  name: string
  quantity: string
  amount: string
  unit_price: string
  price_missing: boolean
  cost_eligible: boolean
}

type PurchasePage = {
  total: number
  page: number
  pageSize: number
  rows: PurchaseRow[]
  summary: {
    amount: string
    quantity: string
    docs: number
    missingPriceRows: number
    missingPriceQuantity: string
  }
}

type ImportReport = {
  filename: string
  totalRows: number
  imported: number
  duplicates: number
  docs: number
  codes: number
  quantityTotal: string
  amountTotal: string
  missingPriceRows: number
  missingPriceQuantity: string
  missingPriceSamples: PurchaseRow[]
  missingPriceTruncated: boolean
  suspiciousDocCount: number
  suspiciousDocs: { doc_no: string; rows: number; amount: string }[]
}

const emptyPage: PurchasePage = {
  total: 0, page: 1, pageSize: 50, rows: [],
  summary: { amount: '0.00', quantity: '0', docs: 0, missingPriceRows: 0, missingPriceQuantity: '0' },
}

export default function PurchasesPage({ active }: { active: boolean }) {
  const [data, setData] = useState<PurchasePage>(emptyPage)
  const [query, setQuery] = useState('')
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null)
  const [pageSize, setPageSize] = useState(50)
  const [missingOnly, setMissingOnly] = useState(false)
  const [loading, setLoading] = useState(false)
  const [importing, setImporting] = useState(false)
  const [report, setReport] = useState<ImportReport | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const [notice, context] = message.useMessage()

  async function refresh(nextPage = 1, nextSize = pageSize, nextQuery = query,
    nextRange = range, nextMissing = missingOnly) {
    setLoading(true)
    try {
      const params = new URLSearchParams({ page: String(nextPage), page_size: String(nextSize) })
      if (nextQuery.trim()) params.set('q', nextQuery.trim())
      if (nextRange?.[0]) params.set('date_from', nextRange[0].format('YYYY-MM-DD'))
      if (nextRange?.[1]) params.set('date_to', nextRange[1].format('YYYY-MM-DD'))
      if (nextMissing) params.set('missing_price', 'true')
      setData(await apiGet<PurchasePage>(`/api/coffee/purchases?${params.toString()}`))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!active) return
    refresh(1, pageSize).catch(() => notice.error('无法读取采购入库记录'))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active])

  async function importPurchases(file: File) {
    const form = new FormData()
    form.append('file', file)
    setImporting(true)
    try {
      const result = await apiUpload<ImportReport>('/api/coffee/purchases/import', form)
      setReport(result)
      await refresh(1, pageSize)
      if (result.missingPriceRows > 0) {
        notice.warning(`新增 ${result.imported} 行，其中 ${result.missingPriceRows} 行没有采购金额`)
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

  const missing = data.summary.missingPriceRows

  return <div className="projects-content">
    {context}
    <div className="projects-toolbar">
      <Button loading={importing} onClick={() => fileInput.current?.click()}>导入采购入库单</Button>
      <Input.Search
        allowClear
        placeholder="单号 / 货号 / 货品名称 / 供应商 / 采购订单号"
        style={{ width: 300 }}
        value={query}
        onChange={event => setQuery(event.target.value)}
        onSearch={value => { setQuery(value); refresh(1, pageSize, value, range).catch(() => notice.error('查询失败')) }}
      />
      <DatePicker.RangePicker
        value={range}
        onChange={value => { setRange(value); refresh(1, pageSize, query, value).catch(() => notice.error('查询失败')) }}
      />
      <span>
        共 {data.total} 行，{data.summary.docs} 张单据；数量合计 {data.summary.quantity}，
        采购金额合计 ¥{data.summary.amount}。
      </span>
      <input
        ref={fileInput}
        type="file"
        accept=".xlsx"
        hidden
        onChange={event => {
          const file = event.target.files?.[0]
          if (file) importPurchases(file).catch(() => notice.error('导入失败'))
        }}
      />
    </div>
    {missing > 0 && <Alert
      type="warning"
      showIcon
      style={{ marginBottom: 10 }}
      message={`缺采购单价：${missing} 行、共 ${data.summary.missingPriceQuantity} 件`}
      description="这些行没有采购金额，数量照常计入库存，但结转不了成本。成本分析里的毛利会偏高，必须补齐或人工确认后才可信。"
      action={<span className="dup-only-toggle">
        只看缺价
        <Switch size="small" checked={missingOnly} onChange={checked => {
          setMissingOnly(checked)
          refresh(1, pageSize, query, range, checked).catch(() => notice.error('查询失败'))
        }} />
      </span>}
    />}
    <Table<PurchaseRow>
      size="small"
      rowKey="key"
      loading={loading}
      dataSource={data.rows}
      rowClassName={row => row.price_missing ? 'ledger-row-duplicate' : ''}
      locale={{ emptyText: missingOnly ? '当前没有缺采购单价的入库行' : '暂无采购入库记录，请先导入采购入库单' }}
      pagination={{
        current: data.page,
        pageSize: data.pageSize,
        total: data.total,
        showSizeChanger: true,
        pageSizeOptions: [50, 100, 200],
        showTotal: total => `共 ${total} 条`,
        onChange: nextPage => refresh(nextPage, pageSize).catch(() => notice.error('翻页失败')),
        onShowSizeChange: (_, size) => { setPageSize(size); refresh(1, size).catch(() => notice.error('翻页失败')) },
      }}
      columns={[
        { title: '入库日期', dataIndex: 'occurred_at', width: 130 },
        { title: '入库单号', dataIndex: 'doc_no', width: 160 },
        { title: '供应商', dataIndex: 'supplier', width: 170, ellipsis: true },
        { title: '货品编号', dataIndex: 'code', width: 135 },
        { title: '货品名称', dataIndex: 'name', ellipsis: true },
        { title: '数量', dataIndex: 'quantity', width: 70, align: 'right' },
        {
          title: '采购单价', dataIndex: 'unit_price', width: 100, align: 'right',
          render: (value: string) => value ? value : <Tag color="warning">缺价</Tag>,
        },
        { title: '采购金额', dataIndex: 'amount', width: 100, align: 'right', render: (value: string) => value || '-' },
        { title: '入库类型', dataIndex: 'inbound_type', width: 110, render: (value: string, row) => row.cost_eligible ? value : <span className="ledger-duplicate-hint">{value}（不计成本）</span> },
        { title: '采购订单', dataIndex: 'purchase_order', width: 140 },
      ]}
    />
    <Modal
      open={Boolean(report)}
      title="采购入库单导入结果"
      onCancel={() => setReport(null)}
      onOk={() => setReport(null)}
      okText="知道了"
      width={640}
    >
      {report && <div className="import-report">
        <p>文件：{report.filename}</p>
        <ul className="report-list">
          <li>读取明细：<b>{report.totalRows}</b> 行</li>
          <li>新入账：<b>{report.imported}</b> 行</li>
          <li>整行重复已丢弃：<b>{report.duplicates}</b> 行</li>
          <li>涉及单据 <b>{report.docs}</b> 张、货号 <b>{report.codes}</b> 个</li>
          <li>数量合计 <b>{report.quantityTotal}</b>，采购金额合计 <b>¥{report.amountTotal}</b></li>
          <li>缺采购单价：<b>{report.missingPriceRows}</b> 行、共 <b>{report.missingPriceQuantity}</b> 件（数量入库存，成本结转不了）</li>
        </ul>
        {report.missingPriceRows > 0 && <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 10 }}
          message={report.missingPriceTruncated
            ? `缺价明细（列出前 ${report.missingPriceSamples.length} 行，共 ${report.missingPriceRows} 行）`
            : `缺价明细（共 ${report.missingPriceRows} 行）`}
          description={<ul className="report-list">
            {report.missingPriceSamples.map(item => <li key={item.key}>
              {item.occurred_at}｜{item.doc_no}｜{item.code}｜{item.name}｜数量 {item.quantity}
            </li>)}
          </ul>}
        />}
        {report.suspiciousDocCount > 0 && <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 10 }}
          message={`${report.suspiciousDocCount} 张单据内多个货品金额完全相同`}
          description={<div>
            <p className="report-note">可能把「单据总金额」当成每行金额用了，请核对单价是否被放大。</p>
            <ul className="report-list">
              {report.suspiciousDocs.map(item => <li key={item.doc_no}>
                {item.doc_no}｜{item.rows} 行｜每行金额 {item.amount}
              </li>)}
            </ul>
          </div>}
        />}
        <Alert
          type="info"
          showIcon
          message="采购单价是成本的唯一来源"
          description="后续 FIFO 出库成本全部由此结转；平台导出的货品成本不会参与。组装拆卸入库、调拨入库不计入成本。"
        />
      </div>}
    </Modal>
  </div>
}
