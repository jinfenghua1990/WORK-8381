import { useEffect, useState } from 'react'
import { Alert, Button, Input, Table, Tag, message } from 'antd'
import { apiGet } from '../../shared/api/client'

type CostCode = {
  code: string
  name: string
  quantity: string
  revenue: string
  cost: string
  gross: string
  grossRate: string
  lines: number
  estimatedLines: number
  unknownLines: number
  shortageQuantity: string
  missingCostQuantity: string
  inboundQuantity: string
  inboundAmount: string
  inboundAvgPrice: string
  saleAvgPrice: string
  priceRatio: string
  priceFlag: string
  costQuality: 'ok' | 'partial' | 'estimated' | 'unknown'
}

type CostReport = {
  summary: {
    outboundLines: number
    quantity: string
    revenue: string
    cost: string
    gross: string
    grossRate: string
    costQuality: 'ok' | 'incomplete'
    codes: number
    incompleteCodes: number
    estimatedCost: string
    estimatedQuantity: string
    missingCostQuantity: string
    shortageLines: number
    unknownCostLines: number
    unknownCostCodes: string[]
    highMarkupCodes: string[]
    belowCostCodes: string[]
  }
  byCode: CostCode[]
  warnings: {
    shortageCodes: string[]
    missingPriceCodes: string[]
    unknownCostCodes: string[]
    highMarkupCodes: string[]
    belowCostCodes: string[]
  }
}

const QUALITY_LABEL: Record<CostCode['costQuality'], { text: string; color: string }> = {
  ok: { text: '完整', color: 'green' },
  partial: { text: '含无价批次', color: 'orange' },
  estimated: { text: '含负库存暂估', color: 'gold' },
  unknown: { text: '无采购价', color: 'red' },
}

const money = (value: string) => value ? `¥${value}` : '-'

export default function CostPage({ active }: { active: boolean }) {
  const [data, setData] = useState<CostReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [keyword, setKeyword] = useState('')
  const [notice, context] = message.useMessage()

  async function load() {
    setLoading(true)
    try {
      setData(await apiGet<CostReport>('/api/coffee/cost/fifo'))
    } catch (error) {
      notice.error(error instanceof Error ? error.message : '无法计算成本')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!active) return
    load().catch(() => undefined)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active])

  const summary = data?.summary
  const rows = (data?.byCode ?? []).filter(item => {
    const key = keyword.trim().toLowerCase()
    if (!key) return true
    return item.code.toLowerCase().includes(key) || item.name.toLowerCase().includes(key)
  })

  return <div className="projects-content">
    {context}
    <div className="projects-toolbar">
      <Button loading={loading} onClick={() => load().catch(() => undefined)}>重新计算</Button>
      <Input.Search
        allowClear
        placeholder="货号 / 货品名称"
        style={{ width: 260 }}
        value={keyword}
        onChange={event => setKeyword(event.target.value)}
      />
      <span>按采购入库单价做 FIFO 结转；平台导出的成本与毛利不参与。</span>
    </div>

    {summary && <div className="cost-summary">
      <div className="cost-card">
        <span>销售收入</span>
        <b>{money(summary.revenue)}</b>
        <small>{summary.quantity} 件 / {summary.outboundLines} 行</small>
      </div>
      <div className="cost-card">
        <span>销售成本（FIFO）</span>
        <b>{money(summary.cost)}</b>
        <small>{summary.codes} 个货号</small>
      </div>
      <div className="cost-card">
        <span>毛利</span>
        <b className={Number(summary.gross) >= 0 ? 'cost-gain' : 'cost-loss'}>{money(summary.gross)}</b>
        <small>毛利率 {summary.grossRate || '-'}%</small>
      </div>
      <div className="cost-card">
        <span>成本完整度</span>
        <b className={summary.costQuality === 'ok' ? 'cost-gain' : 'cost-loss'}>
          {summary.incompleteCodes} / {summary.codes}
        </b>
        <small>货号成本不完整</small>
      </div>
    </div>}

    {summary && summary.costQuality !== 'ok' && <Alert
      type="warning"
      showIcon
      style={{ marginBottom: 10 }}
      message="毛利不完整，不能直接用于决策"
      description={<ul className="report-list">
        <li>无采购单价的数量：<b>{summary.missingCostQuantity}</b> 件（成本未计，毛利偏高）</li>
        <li>负库存暂估：<b>{summary.estimatedQuantity}</b> 件、暂估成本 <b>¥{summary.estimatedCost}</b>，涉及 {summary.shortageLines} 行</li>
        <li>完全没有采购价的货号：<b>{summary.unknownCostLines}</b> 行（{summary.unknownCostCodes.slice(0, 6).join('、') || '-'}）</li>
        {summary.highMarkupCodes.length > 0 && <li>售价达到进价 3 倍以上的货号：<b>{summary.highMarkupCodes.length}</b> 个（{summary.highMarkupCodes.slice(0, 6).join('、')}），请确认进价是否漏了加工费或包装费</li>}
        {summary.belowCostCodes.length > 0 && <li>售价低于进价的货号：<b>{summary.belowCostCodes.length}</b> 个（{summary.belowCostCodes.slice(0, 6).join('、')}），多为赠品或清仓</li>}
      </ul>}
    />}

    <Table<CostCode>
      size="small"
      rowKey="code"
      loading={loading}
      dataSource={rows}
      rowClassName={row => row.costQuality === 'unknown' ? 'ledger-row-duplicate' : ''}
      locale={{ emptyText: '暂无成本数据，请先导入采购入库单与销售出库单' }}
      pagination={{ pageSize: 50, showSizeChanger: true, pageSizeOptions: [50, 100, 200], showTotal: total => `共 ${total} 个货号` }}
      columns={[
        { title: '货号', dataIndex: 'code', width: 135 },
        { title: '货品名称', dataIndex: 'name', ellipsis: true },
        { title: '销售数量', dataIndex: 'quantity', width: 90, align: 'right' },
        { title: '收入', dataIndex: 'revenue', width: 110, align: 'right', render: money },
        { title: '成本', dataIndex: 'cost', width: 110, align: 'right', render: money },
        {
          title: '毛利', dataIndex: 'gross', width: 110, align: 'right',
          render: (value: string) => <span className={Number(value) >= 0 ? 'cost-gain' : 'cost-loss'}>{money(value)}</span>,
        },
        { title: '毛利率', dataIndex: 'grossRate', width: 90, align: 'right', render: (value: string) => value ? `${value}%` : '-' },
        { title: '入库均价', dataIndex: 'inboundAvgPrice', width: 100, align: 'right', render: (value: string) => value || '无价' },
        {
          title: '售价/进价', dataIndex: 'priceRatio', width: 100, align: 'right',
          render: (value: string, row) => {
            if (!value) return '-'
            const level = row.priceFlag === 'high_markup' ? 'ledger-duplicate-hint' : row.priceFlag === 'below_cost' ? 'cost-loss' : ''
            return <span className={level}>{value}×</span>
          },
        },
        {
          title: '成本状态', dataIndex: 'costQuality', width: 130,
          render: (value: CostCode['costQuality']) => <Tag color={QUALITY_LABEL[value].color}>{QUALITY_LABEL[value].text}</Tag>,
        },
        {
          title: '待补/暂估', dataIndex: 'missingCostQuantity', width: 120, align: 'right',
          render: (value: string, row) => {
            const parts = []
            if (value !== '0') parts.push(`缺价 ${value}`)
            if (row.shortageQuantity !== '0') parts.push(`负库 ${row.shortageQuantity}`)
            return parts.length ? parts.join(' / ') : '-'
          },
        },
      ]}
    />
  </div>
}
