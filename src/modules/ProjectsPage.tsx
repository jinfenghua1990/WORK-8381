import { useEffect, useState } from 'react'
import { Button, Input, Modal, Select, Table, Tag, message } from 'antd'
import ProjectInvoiceInbox from './ProjectInvoiceInbox'
import type { Entity } from './EntitiesPage'

export type Business = 'coffee' | 'exhibition' | 'bicycle' | 'common'
export type Project = { id: string; name: string; business: Business; code?: string; entity_id?: string }
const labels: Record<Business, string> = { coffee: '咖啡', exhibition: '展会', bicycle: '自行车', common: '公共业务' }

export default function ProjectsPage({ business, active }: { business?: Business; active: boolean }) {
  const [selectedProject, setSelectedProject] = useState<Project | null>(null)
  const [projects, setProjects] = useState<Project[]>([])
  const [entities, setEntities] = useState<Entity[]>([])
  const [code, setCode] = useState('')
  const [entityId, setEntityId] = useState<string>()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [kind, setKind] = useState<Business>(business ?? 'coffee')
  const [busy, setBusy] = useState(false)
  const [notice, context] = message.useMessage()
  async function refresh() {
    const [response, entityResponse] = await Promise.all([fetch('/api/projects'), fetch('/api/entities')])
    if (!response.ok || !entityResponse.ok) throw new Error('读取失败')
    setProjects(await response.json()); setEntities(await entityResponse.json())
  }
  useEffect(() => { if (active) refresh().catch(() => notice.error('无法读取项目档案')) }, [active])
  async function add() {
    if (!name.trim() || !code.trim() || !entityId) { notice.warning('请填写项目编号、名称并选择经营主体'); return }
    setBusy(true)
    try {
      const response = await fetch('/api/projects', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name:name.trim(), business:kind, entity_id:entityId, code:code.trim()}) })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || '保存失败')
      setName(''); setCode(''); setEntityId(undefined); setOpen(false); await refresh(); notice.success('项目已建立')
    } catch (error) { notice.error(error instanceof Error ? error.message : '保存失败') }
    finally { setBusy(false) }
  }
  const rows = business ? projects.filter(project => project.business === business) : projects
  return <div className="projects-content">
    {context}
    <div className="projects-toolbar"><Button type="primary" onClick={() => { setKind(business ?? 'coffee'); setOpen(true) }}>新增项目</Button><span>本地项目：双击查看财务中心确认分配的发票；尚未正式入账。</span></div>
    <Table<Project> size="small" rowKey="id" dataSource={rows} onRow={record => ({onDoubleClick:()=>setSelectedProject(record)})} pagination={{ pageSize: 20, showSizeChanger: false }} locale={{ emptyText: '暂无项目，请先新增项目' }} columns={[
      { title:'项目编号',dataIndex:'code',render:(value: string | undefined) => value || '待完善' }, { title:'项目名称',dataIndex:'name' }, { title:'经营主体',render:(_, record) => entities.find(item => item.id === record.entity_id)?.name ?? '待完善' }, { title:'所属业务',render:(_, record) => <Tag>{labels[record.business]}</Tag> },
      { title:'项目财务单据',render:(_,record) => <Button type="link" onClick={()=>setSelectedProject(record)}>查看及归纳</Button> },
      { title:'成本核算',render:() => '待建设' },
    ]} />
    {selectedProject && <ProjectInvoiceInbox key={selectedProject.id} project={selectedProject} close={()=>setSelectedProject(null)} />}
    <Modal open={open} title="新增项目" onCancel={() => setOpen(false)} onOk={add} confirmLoading={busy} okText="保存" cancelText="取消" destroyOnHidden>
      <div className="project-form"><label htmlFor="project-code">项目编号（全局唯一）</label><Input id="project-code" maxLength={40} value={code} onChange={event => setCode(event.target.value)} placeholder="例如 PRJ-001" /><label htmlFor="project-entity">经营主体</label><Select id="project-entity" value={entityId} onChange={setEntityId} placeholder={entities.length ? "选择经营主体" : "请先在基础档案建立经营主体"} options={entities.map(item => ({value:item.id,label:`${item.code} · ${item.name}`}))} /><label htmlFor="project-name">项目名称</label><Input id="project-name" maxLength={80} value={name} onChange={event => setName(event.target.value)} placeholder="输入实际项目名称" />
      <label htmlFor="project-business">所属业务</label><Select id="project-business" value={kind} disabled={Boolean(business)} onChange={setKind} options={Object.entries(labels).map(([value,label]) => ({value,label}))} /></div>
    </Modal>
  </div>
}
