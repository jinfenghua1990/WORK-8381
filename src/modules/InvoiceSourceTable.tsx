import { useEffect, useState, type ReactNode } from 'react'
import { Button, Checkbox, Modal, Table, Tag, message } from 'antd'

export type SourceRow = { batch_id: string; filename: string; source_row: number; invoice_row: number | null; fields: Record<string, string> }
const fields = ['序号','发票代码','发票号码','数电发票号码','销方识别号','销方名称','购方识别号','购买方名称','开票日期','税收分类编码','特定业务类型','货物或应税劳务名称','规格型号','单位','数量','单价','金额','税率','税额','价税合计','发票来源','发票票种','发票状态','是否正数发票','发票风险等级','开票人','备注']
const wide = new Set(['销方名称','购买方名称','货物或应税劳务名称','备注','发票来源','发票票种'])
const numbers = new Set(['数量','单价','金额','税额','价税合计'])
const PROJECT = '__project__', SOURCE = '__source__', MATCH = '__match__'
type ColumnChoice = { key: string; visible: boolean }

function defaults(_direction:'input'|'output'): ColumnChoice[] {
  return [PROJECT, ...fields, SOURCE, MATCH].map(key => ({key,visible:true}))
}
function label(key:string) { return key === PROJECT ? '项目归属' : key === SOURCE ? '来源文件' : key === MATCH ? '关联状态' : key }
function storageKey(direction:'input'|'output') { return `work-os-invoice-columns-v1-${direction}` }
function readChoices(direction:'input'|'output'): ColumnChoice[] {
  const base=defaults(direction); const valid=new Set(base.map(item=>item.key))
  try {
    const value:unknown=JSON.parse(localStorage.getItem(storageKey(direction)) ?? 'null')
    if (!Array.isArray(value)) return base
    const seen=new Set<string>(); const saved:ColumnChoice[]=[]
    for (const item of value) {
      if (typeof item?.key === 'string' && valid.has(item.key) && !seen.has(item.key) && typeof item.visible === 'boolean') { seen.add(item.key); saved.push({key:item.key,visible:item.visible}) }
    }
    const result=[...saved,...base.filter(item=>!seen.has(item.key))]
    return result.some(item=>item.visible) ? result : base
  } catch { return base }
}

export default function InvoiceSourceTable({ rows, direction, projectEditor, openInvoice, settingsOpen, closeSettings }: {
  rows: SourceRow[]; direction:'input'|'output'; projectEditor: (row:SourceRow) => ReactNode; openInvoice: (row:SourceRow) => void;
  settingsOpen: boolean; closeSettings: () => void
}) {
  const [choices,setChoices]=useState<ColumnChoice[]>(() => readChoices(direction))
  const [draft,setDraft]=useState<ColumnChoice[]>(choices)
  const [notice,context]=message.useMessage()
  useEffect(() => { if(settingsOpen) setDraft(choices.map(item=>({...item}))) }, [settingsOpen,choices])
  function move(index:number, delta:number) {
    const next=[...draft]; const target=index+delta
    if(target<0 || target>=next.length) return
    ;[next[index],next[target]]=[next[target],next[index]]; setDraft(next)
  }
  function save() {
    if(!draft.some(item=>item.visible)) { notice.warning('请至少保留一列'); return }
    const next=draft.map(item=>({...item}))
    try { localStorage.setItem(storageKey(direction),JSON.stringify(next)) }
    catch { notice.error('浏览器无法保存列设置，请检查本地存储'); return }
    setChoices(next); closeSettings()
  }
  const visible=choices.filter(item=>item.visible||item.key===PROJECT)
  const widthOf=(key:string) => key===PROJECT ? 360 : key===SOURCE ? 160 : key===MATCH ? 110 : key==='序号' ? 70 : wide.has(key) ? 230 : key.includes('号码') || key.includes('识别号') || key==='税收分类编码' ? 190 : key==='开票日期' ? 170 : 110
  return <>{context}<Table<SourceRow> size="small" rowKey={row => `${row.batch_id}:${row.source_row}`} dataSource={rows} onRow={row => ({ onDoubleClick: () => { if (row.invoice_row !== null) openInvoice(row) } })} pagination={{ pageSize:20, showSizeChanger:false }} scroll={{ x: Math.max(750, visible.reduce((sum,item)=>sum+widthOf(item.key),0)) }} locale={{emptyText:'暂无原始明细'}} columns={visible.map(({key}) => ({
    title:label(key), key, width:widthOf(key), align:numbers.has(key) ? 'right' as const : 'left' as const,
    render: (_:unknown,row:SourceRow) => key===PROJECT ? (row.invoice_row===null ? <Tag color="red">未归属 · 待匹配</Tag> : projectEditor(row)) : key===SOURCE ? row.filename : key===MATCH ? (row.invoice_row===null ? '待匹配' : '已匹配') : row.fields[key] || '—',
  }))} />
  <Modal open={settingsOpen} title="自定义发票明细列" onCancel={closeSettings} onOk={save} okText="保存设置" cancelText="取消" width={520} destroyOnHidden>
    <div className="invoice-column-settings"><div className="invoice-column-intro">勾选需要显示的字段，用箭头调整顺序。设置保存在当前浏览器。</div>
      <div className="invoice-column-actions"><Button size="small" onClick={() => setDraft(current=>current.map(item=>({...item,visible:true})))}>全部显示</Button><Button size="small" onClick={() => setDraft(defaults(direction))}>恢复默认</Button></div>
      <div className="invoice-column-list">{draft.map((item,index) => <div className="invoice-column-item" key={item.key}>
        <Checkbox checked={item.key===PROJECT||item.visible} disabled={item.key===PROJECT} onChange={event => setDraft(current=>current.map(entry=>entry.key===item.key ? {...entry,visible:event.target.checked} : entry))}>{label(item.key)}</Checkbox>
        <div><Button size="small" aria-label={`上移${label(item.key)}`} disabled={index===0} onClick={() => move(index,-1)}>↑</Button><Button size="small" aria-label={`下移${label(item.key)}`} disabled={index===draft.length-1} onClick={() => move(index,1)}>↓</Button></div>
      </div>)}</div>
    </div>
  </Modal></>
}
