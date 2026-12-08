import { useEffect, useState } from 'react'
import { Alert, Button, Input, Modal, Select, Space, Tag } from 'antd'
import type { Project } from './ProjectsPage'

export type Share = { project_id:string; net:string; tax:string }
export type Confirmed = { project_id?:string|null; revision?:number; allocations?:Share[] }
export type AllocationInvoice = { batchId:string; row:number; number:string; net:string; tax:string; total:string }
type Version = { revision:number; reason:string; created_at:string; allocations:Share[] }
export function sharesFor(state:Confirmed|undefined, invoice:AllocationInvoice):Share[] {
  return state?.allocations ?? (state?.project_id ? [{project_id:state.project_id,net:invoice.net,tax:invoice.tax}] : [])
}
const businessLabels = {coffee:'咖啡',bicycle:'自行车',exhibition:'展会',common:'公共业务'}
export default function InvoiceAllocationModal({invoice,state,draft,projects,close,saved,draftSaved,openProjects}:{invoice:AllocationInvoice;state?:Confirmed;draft?:string;projects:Project[];close:()=>void;saved:(result:Confirmed)=>void;draftSaved:(id:string)=>void;openProjects:()=>void}) {
  const existing=sharesFor(state,invoice)
  const [shares,setShares]=useState<Share[]>(existing.length?existing:[{project_id:state?'':draft??'',net:invoice.net??'',tax:invoice.tax??''}])
  const [reason,setReason]=useState('')
  const [history,setHistory]=useState<Version[]>([])
  const [historyReady,setHistoryReady]=useState(false)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const base=`/api/invoices/${encodeURIComponent(invoice.batchId)}/${invoice.row}`
  const options=Object.entries(businessLabels).map(([key,label])=>({label,options:projects.filter(p=>p.business===key).map(p=>({value:p.id,label:`${p.code} · ${p.name}`}))}))
  // 版本号一律以服务端历史条数为准。原来靠本地状态推算，先存草稿再确认会算出 0 而服务端是 1，必然报「归属已变更，请刷新后重试」且刷新也不会好。
  useEffect(()=>{
    let alive=true
    setHistoryReady(false)
    fetch(base+'/allocation-history').then(async r=>{if(!r.ok)throw new Error('历史读取失败');const data:Version[]=await r.json();if(alive){setHistory(data);setHistoryReady(true)}})
      .catch(e=>{if(alive){setError(e instanceof Error?e.message:String(e));setHistoryReady(true)}})
    return ()=>{alive=false}
  },[base])
  function update(i:number,field:keyof Share,value:string){setShares(old=>old.map((s,j)=>i===j?{...s,[field]:value}:s))}
  async function saveDraft(){
    const project=projects.find(p=>p.id===shares[0]?.project_id)
    if(!project||shares.length!==1)return
    setBusy(true);setError('')
    try{
      const response=await fetch(`/api/invoices/projects/${encodeURIComponent(invoice.batchId)}/${invoice.row}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:project.id,business_line_id:project.business.toUpperCase()})})
      const result=await response.json()
      if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'草稿保存失败')
      draftSaved(result.project);close()
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  }
  async function submit(revoke:boolean){
    setBusy(true);setError('')
    try{
      const response=await fetch(base+'/allocation',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({allocations:revoke?[]:shares,expected_revision:history.length,reason})})
      const result=await response.json()
      if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'请求失败')
      saved(result);close()
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  }
  const noProject=projects.length===0
  return <Modal open title="发票归属分配（取得 / 开具通用）" width={800} onCancel={close} closable={!busy} maskClosable={!busy} footer={<Space><Button onClick={close} disabled={busy}>取消</Button>{existing.length>0&&<Button danger disabled={!reason.trim()||busy} loading={busy} onClick={()=>submit(true)}>撤回至未归属</Button>}{!state&&<Button disabled={busy||noProject||shares.length!==1||!shares[0].project_id||shares[0].net!==invoice.net||shares[0].tax!==invoice.tax} loading={busy} onClick={saveDraft}>保存整票归属草稿</Button>}<Button type="primary" loading={busy} disabled={busy||!historyReady||noProject||shares.some(s=>!s.project_id||!s.net.trim()||!s.tax.trim())||Boolean(state&&!reason.trim())} onClick={()=>submit(false)}>确认归属</Button></Space>}>
    <Alert type="info" showIcon message={`原票 ${invoice.number} | 未税 ${invoice.net} | 税额 ${invoice.tax} | 含税 ${invoice.total}`} description="财务仅选择业务接收项目；具体会议、合同或内部事项由项目自行归纳。金额拆分仅用于内部管理，不生成会计凭证。" />
    {noProject&&<Alert type="warning" showIcon style={{marginTop:8}} message="还没有可用的接收项目" description="接收项目必须同时填写项目编号并选择经营主体，否则不能分配发票。" action={<Button size="small" onClick={()=>{close();openProjects()}}>去项目档案</Button>} />}
    {!noProject&&shares.some(s=>!s.project_id)&&<Alert type="warning" showIcon style={{marginTop:8}} message="请先为每一份额选择业务接收项目" description="选好项目后「确认归属」才可点击；未税金额与税额各自相加必须等于原票。" />}
    {error&&<Alert type="error" showIcon style={{marginTop:8}} message={error}/>}
    <div style={{margin:'12px 0'}}>{shares.map((share,i)=><Space key={i} style={{display:'flex',marginBottom:8}} wrap>
      <Select style={{width:270}} showSearch optionFilterProp="label" placeholder="选择业务 / 接收项目" options={options} value={share.project_id||undefined} onChange={v=>update(i,'project_id',v)}/>
      <Input style={{width:120}} aria-label="分配未税金额" placeholder="未税金额" value={share.net} onChange={e=>update(i,'net',e.target.value)}/>
      <Input style={{width:120}} aria-label="分配税额" placeholder="税额" value={share.tax} onChange={e=>update(i,'tax',e.target.value)}/>
      <Button disabled={shares.length===1||busy} onClick={()=>setShares(old=>old.filter((_,j)=>j!==i))}>移除</Button>
    </Space>)}</div>
    <Space><Button disabled={shares.length>=30||busy} onClick={()=>setShares(s=>[...s,{project_id:'',net:'0.00',tax:'0.00'}])}>＋ 拆分至其他项目</Button><Button type="link" disabled={busy} onClick={()=>{close();openProjects()}}>项目档案</Button></Space>
    <p>所有项目的未税金额及税额分别相加，必须等于原票。未完整分配不得确认。</p>
    {state&&<Input.TextArea value={reason} maxLength={500} placeholder="必填：归属更正或撤回原因" onChange={e=>setReason(e.target.value)} rows={2}/>}
    {history.length>0&&<div style={{marginTop:12}}><strong>归属历史</strong>{history.map(v=><div key={v.revision}><Tag>版本 {v.revision}</Tag>{v.created_at} · {v.reason||'首次确认'} · {v.allocations.length?v.allocations.map(a=>`${projects.find(p=>p.id===a.project_id)?.name??a.project_id}：${a.net} + ${a.tax}`).join('；'):'未归属'}</div>)}</div>}
  </Modal>
}
