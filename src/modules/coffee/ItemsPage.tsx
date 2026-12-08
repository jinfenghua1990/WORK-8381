import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Button, Input, Modal, Select, Table, Tag, message } from 'antd'
import { apiGet, apiSend, apiUpload } from '../../shared/api/client'

type ItemStatus = 'active' | 'inactive'
type Item = {
  id: string
  code: string
  name: string
  category: string
  spec: string
  uom: string
  barcode: string
  remark: string
  aliases: string[]
  source: string
  status: ItemStatus
  created_at: string
  updated_at: string
}

type Draft = { code: string; name: string; category: string; spec: string; uom: string; barcode: string; remark: string }
const emptyDraft: Draft = { code: '', name: '', category: '', spec: '', uom: '盒', barcode: '', remark: '' }

type ImportReport = {
  totalRows: number
  itemCount: number
  created: number
  aliased: number
  aliasAdded: number
  unchanged: number
  skipped: { code: string; name: string; reason: string }[]
  skippedCount: number
  conflicts: { name: string; codes: string[] }[]
}

const statusOptions = [
  { value: '', label: '全部状态' },
  { value: 'active', label: '启用' },
  { value: 'inactive', label: '停用' },
]

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export default function ItemsPage({ active }: { active: boolean }) {
  const [rows, setRows] = useState<Item[]>([])
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Item | null>(null)
  const [draft, setDraft] = useState<Draft>(emptyDraft)
  const [busy, setBusy] = useState(false)
  const [importing, setImporting] = useState(false)
  const [report, setReport] = useState<ImportReport | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const [notice, context] = message.useMessage()

  async function refresh(nextQuery = query, nextStatus = status) {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (nextQuery.trim()) params.set('q', nextQuery.trim())
      if (nextStatus) params.set('status', nextStatus)
      const suffix = params.toString() ? `?${params.toString()}` : ''
      setRows(await apiGet<Item[]>(`/api/coffee/items${suffix}`))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!active) return
    refresh().catch(() => notice.error('无法读取商品档案'))
    // 仅在切换到本页时拉取，筛选项变化走工具栏回调。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active])

  function openCreate() {
    setEditing(null)
    setDraft(emptyDraft)
    setOpen(true)
  }

  function openEdit(item: Item) {
    setEditing(item)
    setDraft({
      code: item.code, name: item.name, category: item.category,
      spec: item.spec, uom: item.uom, barcode: item.barcode, remark: item.remark,
    })
    setOpen(true)
  }

  async function submit() {
    if (!draft.code.trim()) { notice.warning('请填写商品编号'); return }
    if (!draft.name.trim()) { notice.warning('请填写商品名称'); return }
    setBusy(true)
    try {
      if (editing) {
        await apiSend<Item>(`/api/coffee/items/${editing.id}`, 'PUT', draft)
        notice.success('商品档案已更新')
      } else {
        await apiSend<Item>('/api/coffee/items', 'POST', draft)
        notice.success('商品档案已建立')
      }
      setOpen(false)
      await refresh()
    } catch (error) {
      notice.error(error instanceof Error ? error.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }

  async function toggleStatus(item: Item) {
    const next: ItemStatus = item.status === 'active' ? 'inactive' : 'active'
    try {
      await apiSend<Item>(`/api/coffee/items/${item.id}/status`, 'PATCH', { status: next })
      notice.success(next === 'active' ? '已启用' : '已停用，历史单据不受影响')
      await refresh()
    } catch (error) {
      notice.error(error instanceof Error ? error.message : '操作失败')
    }
  }

  async function importSales(file: File) {
    const form = new FormData()
    form.append('file', file)
    setImporting(true)
    try {
      const result = await apiUpload<ImportReport>('/api/coffee/items/import-sales', form)
      setReport(result)
      await refresh()
      notice.success(`导入完成：新建 ${result.created} 个货号`)
    } catch (error) {
      notice.error(error instanceof Error ? error.message : '导入失败')
    } finally {
      setImporting(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  const activeCount = useMemo(() => rows.filter(item => item.status === 'active').length, [rows])

  return <div className="projects-content">
    {context}
    <div className="projects-toolbar">
      <Button type="primary" onClick={openCreate}>新增商品</Button>
      <Button loading={importing} onClick={() => fileInput.current?.click()}>从销售出库单导入</Button>
      <Input.Search
        allowClear
        placeholder="编号 / 名称 / 别名 / 条码"
        style={{ width: 240 }}
        value={query}
        onChange={event => setQuery(event.target.value)}
        onSearch={value => { setQuery(value); refresh(value, status).catch(() => notice.error('查询失败')) }}
      />
      <Select
        style={{ width: 120 }}
        value={status}
        onChange={value => { setStatus(value); refresh(query, value).catch(() => notice.error('查询失败')) }}
        options={statusOptions}
      />
      <span>共 {rows.length} 个货号，其中启用 {activeCount} 个；停用不删除历史单据。</span>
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
    <Table<Item>
      size="small"
      rowKey="id"
      loading={loading}
      dataSource={rows}
      pagination={{ pageSize: 20, showSizeChanger: false, showTotal: total => `共 ${total} 条` }}
      locale={{ emptyText: '暂无商品档案，请先新增或从销售出库单导入' }}
      columns={[
        { title: '商品编号', dataIndex: 'code', width: 140 },
        { title: '商品名称', dataIndex: 'name' },
        {
          title: '别名', dataIndex: 'aliases', width: 220,
          render: (aliases: string[]) => aliases?.length
            ? <span title={aliases.join('\n')}>{aliases.slice(0, 2).map(name => <Tag key={name}>{name}</Tag>)}{aliases.length > 2 && <Tag>+{aliases.length - 2}</Tag>}</span>
            : '-',
        },
        { title: '分类', dataIndex: 'category', width: 100, render: (value: string) => value || '-' },
        { title: '规格', dataIndex: 'spec', width: 110, render: (value: string) => value || '-' },
        { title: '单位', dataIndex: 'uom', width: 60 },
        { title: '条码', dataIndex: 'barcode', width: 140, render: (value: string) => value || '-' },
        {
          title: '状态', dataIndex: 'status', width: 76,
          render: (value: ItemStatus) => <Tag color={value === 'active' ? 'blue' : 'default'}>{value === 'active' ? '启用' : '停用'}</Tag>,
        },
        { title: '更新时间', dataIndex: 'updated_at', width: 140, render: formatTime },
        {
          title: '操作', key: 'op', width: 110,
          render: (_, item) => <>
            <Button type="link" size="small" onClick={() => openEdit(item)}>编辑</Button>
            <Button type="link" size="small" onClick={() => toggleStatus(item)}>{item.status === 'active' ? '停用' : '启用'}</Button>
          </>,
        },
      ]}
    />
    <Modal
      open={open}
      title={editing ? `编辑商品 ${editing.code}` : '新增商品'}
      onCancel={() => setOpen(false)}
      onOk={submit}
      confirmLoading={busy}
      okText="保存"
      cancelText="取消"
      destroyOnHidden
    >
      <div className="project-form">
        <label htmlFor="item-code">商品编号</label>
        <Input id="item-code" maxLength={40} value={draft.code} onChange={event => setDraft({ ...draft, code: event.target.value })} placeholder="字母、数字、点、下划线或短横线" />
        <label htmlFor="item-name">商品名称</label>
        <Input id="item-name" maxLength={80} value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} placeholder="输入实际商品名称" />
        <label htmlFor="item-category">商品分类</label>
        <Input id="item-category" maxLength={40} value={draft.category} onChange={event => setDraft({ ...draft, category: event.target.value })} placeholder="选填，如咖啡液、挂耳" />
        <label htmlFor="item-spec">规格</label>
        <Input id="item-spec" maxLength={80} value={draft.spec} onChange={event => setDraft({ ...draft, spec: event.target.value })} placeholder="选填，如 250ml×6" />
        <label htmlFor="item-uom">计量单位</label>
        <Input id="item-uom" maxLength={10} value={draft.uom} onChange={event => setDraft({ ...draft, uom: event.target.value })} placeholder="盒" />
        <label htmlFor="item-barcode">货品条码</label>
        <Input id="item-barcode" maxLength={40} value={draft.barcode} onChange={event => setDraft({ ...draft, barcode: event.target.value })} placeholder="选填" />
        <label htmlFor="item-remark">备注</label>
        <Input id="item-remark" maxLength={200} value={draft.remark} onChange={event => setDraft({ ...draft, remark: event.target.value })} placeholder="选填" />
      </div>
    </Modal>
    <Modal
      open={Boolean(report)}
      title="销售出库单导入结果"
      onCancel={() => setReport(null)}
      onOk={() => setReport(null)}
      okText="知道了"
      cancelText="关闭"
      width={620}
    >
      {report && <div className="import-report">
        <p>共读取 <b>{report.totalRows}</b> 行明细，识别出 <b>{report.itemCount}</b> 个货品编号。</p>
        <ul className="report-list">
          <li>新建档案：<b>{report.created}</b> 个</li>
          <li>已存在并补充别名：<b>{report.aliased}</b> 个（新增别名 {report.aliasAdded} 条）</li>
          <li>无变化：<b>{report.unchanged}</b> 个</li>
          <li>跳过行：<b>{report.skippedCount}</b> 行</li>
        </ul>
        {report.conflicts.length > 0 && <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 10 }}
          message="同名货品挂在多个编号下"
          description={<ul className="report-list">{report.conflicts.map(item => <li key={item.name}>{item.name}：{item.codes.join(' / ')}</li>)}</ul>}
        />}
        {report.skipped.length > 0 && <Alert
          type="info"
          showIcon
          message={`跳过明细（前 ${report.skipped.length} 条）`}
          description={<ul className="report-list">{report.skipped.map((item, index) => <li key={`${item.code}-${index}`}>{item.code || '无编号'}｜{item.name || '无名称'}：{item.reason}</li>)}</ul>}
        />}
      </div>}
    </Modal>
  </div>
}
