import { useEffect, useState } from 'react'
import { Alert, Button, Input, Modal, Select, Table, Tag, message } from 'antd'
import InvoicePreview, { type PreviewData } from './InvoicePreview'
import type { Project } from './ProjectsPage'

type Item = { id:string; name:string }
type Invoice = { id:string; batch_id:string; row:number; direction:'input'|'output'; number:string; date:string; counterparty:string; net:string; tax:string; gross:string; item_id:string|null; source:string; allocation_count?:number }
type Inbox = { items:Item[]; invoices:Invoice[] }

async function request<T>(url:string, init?:RequestInit):Promise<T> {
  const response=await fetch(url,init)
  const result=await response.json()
  if (!response.ok) throw new Error(typeof result.detail==='string' ? result.detail : '请求失败')
  return result as T
}
const json = (method:string, body:unknown):RequestInit => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})

export default function ProjectInvoiceInbox({ project, close }:{project:Project; close:()=>void}) {
  const [data,setData]=useState<Inbox>({items:[],invoices:[]})
  const [direction,setDirection]=useState('all')
  const [classification,setClassification]=useState('all')
  const [name,setName]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [preview,setPreview]=useState<PreviewData|null>(null)
  const [previewOpen,setPreviewOpen]=useState(false)
  const [notice,context]=message.useMessage()
  const base=`/api/projects/${encodeURIComponent(project.id)}`
  async function refresh(){
    setData(await request<Inbox>(base+'/invoice-inbox')); setError('')
  }
  useEffect(()=>{refresh().catch(err=>setError(String(err)))},[project.id])
  async function add(){
    setBusy(true)
    try {await request(base+'/items',json('POST',{name:name.trim()}));setName('');await refresh()}
    catch(err){notice.error(String(err))} finally{setBusy(false)}
  }
  async function classify(invoice:Invoice,id:string|null){
    setBusy(true)
    try {await request(base+'/invoice-inbox/'+invoice.id+'/item',json('PUT',{item_id:id}));await refresh()}
    catch(err){notice.error(String(err))} finally{setBusy(false)}
  }
  async function openInvoice(invoice:Invoice){
    setPreviewOpen(true);setPreview(null)
    try{setPreview(await request<PreviewData>(`/api/invoices/preview/${encodeURIComponent(invoice.batch_id)}/${invoice.row}`))}
    catch(err){notice.error(String(err));setPreviewOpen(false)}
  }
  return <Modal open title={`${project.code ?? ''} · ${project.name} | 项目财务单据`} width={1100} onCancel={close} footer={<Button onClick={close}>关闭</Button>}>
    {context}
    <Alert showIcon type="info" message="本地确认归属，不代表正式入账。项目只管理内部事项，不修改财务原件与金额。" />
    {error && <Alert type="error" message={error} />}
    <div style={{display:'flex',gap:8,margin:'12px 0'}}>
      <Input placeholder="新增内部事项，例如 ZH-20261208-01-公立医院高质量发展" value={name} maxLength={80} onChange={e=>setName(e.target.value)} onPressEnter={add} />
      <Button type="primary" disabled={!name.trim()} loading={busy} onClick={add}>新增事项</Button>
      <Button onClick={()=>refresh().catch(err=>setError(String(err)))}>刷新</Button>
    </div>
    <div style={{marginBottom:8}}>{data.items.map(item=><Tag key={item.id}>{item.name}</Tag>)}<Tag color="orange">待归纳 {data.invoices.filter(a=>!a.item_id).length}</Tag><Select style={{width:130}} value={direction} onChange={setDirection} options={[{value:"all",label:"全部方向"},{value:"input",label:"取得发票"},{value:"output",label:"开具发票"}]} /><Select style={{width:130}} value={classification} onChange={setClassification} options={[{value:"all",label:"全部归纳"},{value:"pending",label:"待归纳"},{value:"done",label:"已归纳"}]} /></div>
    <Table<Invoice> size="small" rowKey="id" dataSource={data.invoices.filter(a=>(direction==="all"||a.direction===direction)&&(classification==="all"||(classification==="pending"?!a.item_id:!!a.item_id)))} pagination={{pageSize:20}} scroll={{x:1250}} locale={{emptyText:'暂无财务中心确认分配的发票'}} onRow={record=>({onDoubleClick:()=>openInvoice(record)})} columns={[
      {title:'方向',dataIndex:'direction',width:90,render:value=>value==='input'?'取得':'开具'},
      {title:'发票号码',dataIndex:'number',width:180},
      {title:'开票日期',dataIndex:'date',width:115},
      {title:'往来单位',dataIndex:'counterparty',width:220},
      {title:'未税金额',dataIndex:'net',width:100},
      {title:'税额',dataIndex:'tax',width:85},
      {title:'本项目含税金额',dataIndex:'gross',width:140,render:(v,record)=><>{v}{(record.allocation_count??1)>1&&<Tag color="blue">拆分</Tag>}</>},
      {title:'归纳状态',width:100,render:(_,r)=><Tag color={r.item_id?'green':'orange'}>{r.item_id?'已归纳':'待归纳'}</Tag>},
      {title:'内部事项',width:230,render:(_,record)=><div onDoubleClick={e=>e.stopPropagation()}><Select style={{width:'100%'}} placeholder="待归纳" allowClear disabled={busy} value={record.item_id??undefined} options={data.items.map(item=>({value:item.id,label:item.name}))} onChange={value=>classify(record,value??null)} /></div>},
      {title:'核算状态',width:110,render:()=> <Tag>未过账</Tag>},
      {title:'原件',width:90,render:(_,record)=><Button type="link" onClick={()=>openInvoice(record)}>查看</Button>}
    ]}/>
    {previewOpen && <InvoicePreview data={preview} loading={!preview} close={()=>setPreviewOpen(false)} project={project.name}/>}
  </Modal>
}
