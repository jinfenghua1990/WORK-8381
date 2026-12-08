import { useEffect, useState } from 'react'
import { Button, Input, Modal, Table, message } from 'antd'
export type Entity = { id:string; code:string; name:string; status:string }

export default function EntitiesPage({ active }: { active:boolean }) {
  const [items,setItems]=useState<Entity[]>([]); const [open,setOpen]=useState(false)
  const [code,setCode]=useState(''); const [name,setName]=useState(''); const [busy,setBusy]=useState(false)
  const [notice, context]=message.useMessage()
  async function refresh() { const r=await fetch('/api/entities'); if (!r.ok) throw new Error('读取失败'); setItems(await r.json()) }
  useEffect(() => { if(active) refresh().catch(() => notice.error('无法读取经营主体')) },[active])
  async function save() {
    if(!code.trim() || !name.trim()) { notice.warning('请填写主体编号和名称'); return }
    setBusy(true)
    try { const r=await fetch('/api/entities',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code,name})}); const d=await r.json(); if(!r.ok) throw new Error(d.detail || '保存失败'); setOpen(false); setCode('');setName('');await refresh();notice.success('经营主体已保存') }
    catch(e) { notice.error(e instanceof Error ? e.message : '保存失败') } finally { setBusy(false) }
  }
  return <div className="projects-content">{context}<div className="projects-toolbar"><Button type="primary" onClick={() => setOpen(true)}>新增经营主体</Button><span>本地资料，仅填写真实经营主体。</span></div>
    <Table<Entity> size="small" rowKey="id" dataSource={items} pagination={{pageSize:20,showSizeChanger:false}} locale={{emptyText:'暂无经营主体'}} columns={[{title:'主体编号',dataIndex:'code'},{title:'主体名称',dataIndex:'name'},{title:'状态',render:() => '启用'}]} />
    <Modal title="新增经营主体" open={open} onCancel={() => setOpen(false)} onOk={save} confirmLoading={busy} okText="保存" cancelText="取消" destroyOnHidden>
      <div className="project-form"><label htmlFor="entity-code">主体编号</label><Input id="entity-code" value={code} onChange={e => setCode(e.target.value)} placeholder="例如 ENT-001" /><label htmlFor="entity-name">主体名称</label><Input id="entity-name" maxLength={80} value={name} onChange={e => setName(e.target.value)} placeholder="输入实际主体名称" /></div>
    </Modal></div>
}
