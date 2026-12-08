import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Button, Select, Table, Tag, message } from 'antd'
import InvoicePreview, { type PreviewData } from './InvoicePreview'
import InvoiceSourceTable, { type SourceRow } from './InvoiceSourceTable'
import type { Project } from './ProjectsPage'
import InvoiceAllocationModal, { sharesFor, type Confirmed } from './InvoiceAllocationModal'
import { UploadOutlined } from '@ant-design/icons'

type Invoice = { row: number; number: string; code: string; date: string; seller: string; buyer: string; net: string; tax: string; total: string; positive: string; invoice_status: string }
type Batch = { id: string; filename: string; direction: 'input' | 'output'; imported_at: string; status: string; records: Invoice[]; duplicate?: boolean }

type InputRow = Invoice & { batchId: string; sourceFile: string }

function invoiceDateNewestFirst(a: { date: string }, b: { date: string }): number {
  const timestamp = (value: string) => {
    if (!/^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$/.test(value)) return null
    const parsed = Date.parse(value.replace(' ', 'T'))
    return Number.isFinite(parsed) ? parsed : null
  }
  const left = timestamp(a.date), right = timestamp(b.date)
  if (left === null) return right === null ? 0 : 1
  if (right === null) return -1
  return right - left
}

export default function InvoicePage({ direction, active, openProjects }: { direction: 'input' | 'output'; active: boolean; openProjects: () => void }) {
  const [batches, setBatches] = useState<Batch[]>([])
  const [sourceRows, setSourceRows] = useState<SourceRow[]>([])
  const [viewMode, setViewMode] = useState<'details' | 'invoices'>('details')
  const [columnSettingsOpen, setColumnSettingsOpen] = useState(false)
  const [selected, setSelected] = useState<string>()
  const [year, setYear] = useState('all')
  const [confirmed, setConfirmed] = useState<Record<string, Confirmed>>({})
  const [allocationRow,setAllocationRow]=useState<InputRow|null>(null)
  const [ownership,setOwnership]=useState('all')
  const [projects, setProjects] = useState<Record<string, string>>({})
  const [projectRegistry, setProjectRegistry] = useState<Project[]>([])
  const [entityNames, setEntityNames] = useState<string[]>([])
  const [previewRow, setPreviewRow] = useState<InputRow | null>(null)
  const [previewData, setPreviewData] = useState<PreviewData | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [loading, setLoading] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const [notice, context] = message.useMessage()

  async function refresh(preferred?: string) {
    const response = await fetch('/api/invoices/batches')
    if (!response.ok) throw new Error('读取导入批次失败')
    const all: Batch[] = await response.json()
    const list = all.filter(item => item.direction === direction)
    setBatches(list)
    const sourceResponse = await fetch(`/api/invoices/source-rows/${direction}`)
    if (!sourceResponse.ok) throw new Error('读取原始明细失败')
    setSourceRows(await sourceResponse.json())
    {
      const projectResponse = await fetch('/api/invoices/projects')
      if (!projectResponse.ok) throw new Error('读取项目归类失败')
      setProjects(await projectResponse.json())
      const confirmedResponse = await fetch('/api/invoices/confirmed-projects')
      if (!confirmedResponse.ok) throw new Error('读取确认状态失败')
      setConfirmed(await confirmedResponse.json())
    }
    setSelected(current => preferred ?? current ?? list[0]?.id)
  }
  async function loadRegistry() {
    const [projectResponse, entityResponse] = await Promise.all([fetch('/api/projects'), fetch('/api/entities')])
    if (!projectResponse.ok || !entityResponse.ok) throw new Error('读取项目或主体失败')
    setProjectRegistry(await projectResponse.json())
    const entities: { name: string; status: string }[] = await entityResponse.json()
    setEntityNames(entities.filter(item => item.status === 'active').map(item => item.name.trim()))
  }
  function openAllocation(record: InputRow) {
    // 打开前重取主体和项目：项目常在别的页签里新建，缺这一步会拿到空的接收项目列表，表现为「保存不了」。
    setAllocationRow(record)
    loadRegistry().catch(() => notice.error('无法刷新项目档案'))
  }
  useEffect(() => { if (active) { refresh().catch(() => notice.error('无法读取发票批次，请检查本机服务')); loadRegistry().catch(() => notice.error('无法读取项目档案')) } }, [active])
  const batch = batches.find(item => item.id === selected)
  const inputRecords = batches.flatMap(item => item.records.map(record => ({ ...record, batchId: item.id, sourceFile: item.filename }))).sort(invoiceDateNewestFirst)
  const years = Array.from(new Set(inputRecords.map(record => /^(\d{4})/.exec(record.date)?.[1]).filter((value): value is string => Boolean(value)))).sort().reverse()
  const yearFiltered = year === 'all' ? inputRecords : year === 'unknown' ? inputRecords.filter(record => !/^\d{4}/.test(record.date)) : inputRecords.filter(record => record.date.startsWith(year))
  const hasUnknownYear = inputRecords.some(record => !/^\d{4}/.test(record.date))
  const sourceDates = sourceRows.map(row => row.fields['开票日期'] || '')
  const sourceYears = Array.from(new Set(sourceDates.map(date => /^(\d{4})/.exec(date)?.[1]).filter((value): value is string => Boolean(value)))).sort().reverse()
  const suspiciousBatches = batches.filter(item => direction === 'input' && /^开具/.test(item.filename))

  const sourceYearFiltered = sourceRows.filter(row => direction === 'input'
    ? year === 'all' || (year === 'unknown' ? !/^\d{4}/.test(row.fields['开票日期'] || '') : (row.fields['开票日期'] || '').startsWith(year))
    : row.batch_id === selected).sort((a, b) => invoiceDateNewestFirst({date:a.fields['开票日期'] || ''}, {date:b.fields['开票日期'] || ''}))
  const sourceRecordIndex=useMemo(()=>new Map(inputRecords.map(r=>[`${r.batchId}:${r.row}`,r])),[batches])
  function sourceInvoice(row: SourceRow): InputRow | undefined {
    return row.invoice_row===null?undefined:sourceRecordIndex.get(`${row.batch_id}:${row.invoice_row}`)
  }
  const projectKey = (record: InputRow) => `${record.batchId}:${record.row}`
  const suggestions = useMemo(() => projectRegistry.filter(item => item.code && item.entity_id), [projectRegistry])
  const invoiceIdentity=(r:InputRow)=>JSON.stringify([r.code,r.number,(direction==='input'?r.buyer:r.seller).trim()])
  const assignedSources=useMemo(()=>{
    const result=new Map<string,string>()
    // 已撤回的归属会留下空份额记录，不能算作「已有归属来源」，否则同号发票的其余行会被误判为重复来源。
    for(const r of inputRecords)if(r.number&&sharesFor(confirmed[projectKey(r)],r).length)result.set(invoiceIdentity(r),projectKey(r))
    return result
  },[batches,confirmed,direction])
  function status(record?:InputRow) {
    if (!record) return 'unmatched'
    const state=confirmed[projectKey(record)]
    const count=sharesFor(state,record).length
    if(count) return count>1?'split':'assigned'
    if(!state && record.number && assignedSources.has(invoiceIdentity(record))) return 'duplicate'
    return state?'unassigned':projects[projectKey(record)]?'draft':'unassigned'
  }
  const labels:Record<string,string>={unassigned:'未归属',draft:'待确认归属',assigned:'已归属',split:'已拆分',unmatched:'原始明细待匹配',duplicate:'重复来源待核对'}
  const colors:Record<string,string>={unassigned:'red',draft:'orange',assigned:'green',split:'blue',unmatched:'red',duplicate:'orange'}
  const rowsInScope=direction==='input'?yearFiltered:inputRecords.filter(r=>r.batchId===selected)
  const matches=(r?:InputRow)=>ownership==='all'||(ownership==='pending'?['unassigned','draft','unmatched','duplicate'].includes(status(r)):status(r)===ownership)
  const filtered=yearFiltered.filter(matches)
  const sourceFiltered=sourceYearFiltered.filter(r=>matches(sourceInvoice(r)))
  const pendingCount=rowsInScope.filter(r=>['unassigned','draft','duplicate'].includes(status(r))).length
  const unmatchedCount=sourceYearFiltered.filter(r=>!sourceInvoice(r)).length
  const ownershipControl=<><Tag color={pendingCount?'red':'green'}>本范围待归属/核对 {pendingCount} 张</Tag>{unmatchedCount>0&&<Tag color="red">待匹配 {unmatchedCount} 行</Tag>}<Select aria-label="归属状态" value={ownership} onChange={setOwnership} options={[{value:'all',label:'全部归属状态'},{value:'pending',label:'全部待处理'},...Object.entries(labels).map(([value,label])=>({value,label}))]} /></>
  function editor(record: InputRow) {
    const state=confirmed[projectKey(record)]
    const shares=sharesFor(state,record)
    const label=shares.map(s=>suggestions.find(p=>p.id===s.project_id)?.name??s.project_id).join(' / ')||(status(record)==='draft'?(suggestions.find(p=>p.id===projects[projectKey(record)])?.name??'旧归属待匹配'):'')
    // 后端按「发票本方名称」校验经营主体，名称没建档的票一定存不进去，先在这里标出来，别让人点进去才失败。
    const own=(direction==='input'?record.buyer:record.seller??'').trim()
    const entityMissing=entityNames.length>0&&own.length>0&&!entityNames.includes(own)
    return <div onDoubleClick={e=>e.stopPropagation()}><Tag color={colors[status(record)]}>{labels[status(record)]}</Tag>{label&&<span>{label}</span>}{entityMissing&&<Tag color="orange" title={`发票本方名称「${own}」未在经营主体建档`}>本方主体未建档</Tag>}<Button type="link" size="small" disabled={status(record)==='duplicate'||entityMissing} title={entityMissing?`发票本方名称「${own}」没有对应的经营主体，需先在基础档案建立主体`:'分配或更正项目归属'} onClick={()=>openAllocation(record)}>{shares.length?'更正 / 拆分':'分配归属'}</Button></div>
  }
  async function showPreview(record: InputRow) {
    setPreviewRow(record); setPreviewData(null); setPreviewLoading(true)
    try {
      const response = await fetch(`/api/invoices/preview/${encodeURIComponent(record.batchId)}/${record.row}`)
      if (!response.ok) throw new Error('预览失败')
      setPreviewData(await response.json())
    } catch { notice.error('无法读取发票原件，请检查本地存储') }
    finally { setPreviewLoading(false) }
  }

  async function upload(files: FileList | null) {
    if (!files?.length) return
    setLoading(true)
    let added = 0, duplicates = 0, last: string | undefined
    const errors: string[] = []
    for (const file of Array.from(files)) {
      const form = new FormData(); form.append('direction', direction); form.append('file', file)
      try {
        const response = await fetch('/api/invoices/import', { method: 'POST', body: form })
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || '导入失败')
        if (result.duplicate) duplicates++; else added++
        last = result.id
      } catch (error) { errors.push(`${file.name}：${error instanceof Error ? error.message : '导入失败'}`) }
    }
    try { await refresh(last) } catch { errors.push('无法刷新批次列表') }
    if (added || duplicates) notice.success(`新增 ${added} 个批次，已存在 ${duplicates} 个批次`)
    if (errors.length) notice.error(errors.join('；'), 10)
    setLoading(false)
    if (input.current) input.current.value = ''
  }

  return <>
    {context}
    {direction === 'input' ? <>
      <div className="invoice-toolbar invoice-toolbar-compact">
        <Button type="primary" icon={<UploadOutlined />} loading={loading} onClick={() => input.current?.click()}>导入取得发票 Excel</Button>
        <input ref={input} type="file" accept=".xlsx" multiple hidden onChange={event => upload(event.target.files)} />
        <label htmlFor="invoice-year">开票年份</label>
        <Select id="invoice-year" aria-label="开票年份" value={year} onChange={setYear} className="invoice-year" options={[{ value: 'all', label: '全部' }, ...(viewMode === 'details' ? sourceYears : years).map(value => ({ value, label: `${value} 年` })), ...((viewMode === 'details' ? sourceDates.some(date => !/^\d{4}/.test(date)) : hasUnknownYear) ? [{ value: 'unknown', label: '日期待核实' }] : [])]} />
        {viewMode === 'details' && <Button onClick={() => setColumnSettingsOpen(true)}>自定义列</Button>}{ownershipControl}<Select aria-label="列表视图" value={viewMode} onChange={setViewMode} options={[{value:"details",label:"原始明细"},{value:"invoices",label:"整票清单"}]} /><span>共 {viewMode === "details" ? `${sourceFiltered.length} 行明细` : `${filtered.length} 条发票`}</span>
        <span className="invoice-hint">原件保存在本地，不会自动过账</span>
        <Button type="link" onClick={openProjects}>项目档案</Button>
      </div>
      {suspiciousBatches.length > 0 && <Alert className="invoice-direction-warning" type="warning" showIcon message={`以下文件名显示为开具发票，但已导入取得发票，请核实：${suspiciousBatches.map(item => item.filename).join("、")}`} />}
      {viewMode === 'details' && sourceFiltered.some(row => row.invoice_row === null) && <Alert className="invoice-direction-warning" type="warning" showIcon message={`${sourceFiltered.filter(row => row.invoice_row === null).length} 行原始明细未能唯一匹配发票基础记录，暂不能关联项目或打开整票预览，请核对原始文件。`} />}
      <div className="invoice-content">
        {viewMode === 'details' ? <InvoiceSourceTable settingsOpen={columnSettingsOpen} closeSettings={() => setColumnSettingsOpen(false)} rows={sourceFiltered} direction="input" projectEditor={row => { const record = sourceInvoice(row); return record ? editor(record) : <Tag color="red">未归属 · 待匹配发票</Tag> }} openInvoice={row => { const record=sourceInvoice(row); if (record) showPreview(record) }} /> : <Table size="small" rowKey={record => `${record.batchId}-${record.row}`} dataSource={filtered} onRow={record => ({ onDoubleClick: () => showPreview(record) })} pagination={{ pageSize: 20, showSizeChanger: false }} scroll={{ x: 1400 }} columns={[
          { title: '项目归属', width: 260, render: (_, record) => editor(record) },
          { title: '发票号码', dataIndex: 'number', width: 200 },
          { title: '开票日期', dataIndex: 'date', width: 170 },
          { title: '销售方', dataIndex: 'seller', width: 240 },
          { title: '金额', dataIndex: 'net', width: 110 },
          { title: '税额', dataIndex: 'tax', width: 100 },
          { title: '价税合计', dataIndex: 'total', width: 120 },
          { title: '正数发票', dataIndex: 'positive', width: 100 },
          { title: '发票状态', dataIndex: 'invoice_status', width: 100 },
          { title: '来源文件', dataIndex: 'sourceFile', width: 150 },
        ]} />}
      </div>
    </> : <>
    <div className="invoice-toolbar">
      <Button type="primary" icon={<UploadOutlined />} loading={loading} onClick={() => input.current?.click()}>导入开具发票 Excel</Button>
      <input ref={input} type="file" accept=".xlsx" multiple hidden onChange={event => upload(event.target.files)} />
      <Select aria-label="列表视图" value={viewMode} onChange={setViewMode} options={[{value:'details',label:'原始明细'},{value:'invoices',label:'整票清单'}]} />
      {viewMode === 'details' && <Button onClick={() => setColumnSettingsOpen(true)}>自定义列</Button>}
      {ownershipControl}<p>原件保存在本地，导入数据仅供复核，不会自动过账。</p>
    </div>
    <div className="invoice-content">
      <label htmlFor="invoice-batch">导入批次</label>
      <Select id="invoice-batch" aria-label="导入批次" className="invoice-batch" placeholder="尚无导入批次" value={selected} onChange={setSelected} options={batches.map(item => ({ value: item.id, label: `${item.direction === 'input' ? '取得' : '开具'} · ${item.filename} · ${item.records.length} 张` }))} />
      {batch && <>
        <p><Tag color="blue">{batch.status}</Tag> {batch.direction === 'input' ? '取得发票' : '开具发票'} · {batch.records.length} 张 · 原始文件：{batch.filename}</p>
        {viewMode === 'details' ? <InvoiceSourceTable settingsOpen={columnSettingsOpen} closeSettings={() => setColumnSettingsOpen(false)} rows={sourceFiltered} direction="output" projectEditor={row => { const record=sourceInvoice(row); return record ? editor(record) : <Tag color="red">未归属 · 待匹配发票</Tag> }} openInvoice={row => { const record=sourceInvoice(row); if (record) showPreview(record) }} /> : <Table<Invoice> size="small" rowKey={record => String(record.row)} dataSource={batch.records.filter(r=>matches({...r,batchId:batch.id,sourceFile:batch.filename})).sort(invoiceDateNewestFirst)} onRow={record => ({ onDoubleClick: () => showPreview({ ...record, batchId: batch.id, sourceFile: batch.filename }) })} pagination={{ pageSize: 20, showSizeChanger: false }} scroll={{ x: 1400 }} columns={[
          { title: '项目归属', width: 320, render: (_, record) => editor({...record,batchId:batch.id,sourceFile:batch.filename}) },
          { title: '发票号码', dataIndex: 'number', width: 200 },
          { title: '开票日期', dataIndex: 'date', width: 170 },
          { title: batch.direction === 'input' ? '销售方' : '购买方', dataIndex: batch.direction === 'input' ? 'seller' : 'buyer', width: 240 },
          { title: '金额', dataIndex: 'net', width: 110 },
          { title: '税额', dataIndex: 'tax', width: 100 },
          { title: '价税合计', dataIndex: 'total', width: 120 },
          { title: '正数发票', dataIndex: 'positive', width: 100 },
          { title: '发票状态', dataIndex: 'invoice_status', width: 100 },
        ]} />}
      </>}
    </div>
    </>}
    {allocationRow&&<InvoiceAllocationModal key={projectKey(allocationRow)} invoice={allocationRow} state={confirmed[projectKey(allocationRow)]} draft={projects[projectKey(allocationRow)]} projects={suggestions} close={()=>setAllocationRow(null)} openProjects={openProjects} draftSaved={id=>{setProjects(current=>({...current,[projectKey(allocationRow)]:id}));notice.success("草稿已保存，仍待确认归属")}} saved={result=>{setConfirmed(current=>({...current,[projectKey(allocationRow)]:result}));notice.success(result.allocations?.length?"归属已确认，项目可见":"已撤回，待归属")}}/>}
    {previewRow && <InvoicePreview data={previewData} loading={previewLoading} close={() => setPreviewRow(null)} project={sharesFor(confirmed[projectKey(previewRow)],previewRow).map(a=>projectRegistry.find(p=>p.id===a.project_id)?.name??a.project_id).join(' / ')||labels[status(previewRow)]} />}
  </>
}
