import { useState } from 'react'
import { Input, Modal } from 'antd'
import {
  StarFilled, StarOutlined,

  InboxOutlined,
  LogoutOutlined,
  RightOutlined,
  SearchOutlined,
  SettingOutlined,
  UserOutlined,
} from '@ant-design/icons'
import { accountIcon, groups, pageLinks, shortcuts } from './navigation'
import type { WorkspacePage } from './navigation'

import { Overview } from './Overview'
import InvoicePage from './modules/InvoicePage'
import ProjectsPage from './modules/ProjectsPage'
import EntitiesPage from './modules/EntitiesPage'
import type { Business } from './modules/ProjectsPage'
import OriginalsPage from './modules/OriginalsPage'
import CostPage from './modules/coffee/CostPage'
import ItemsPage from './modules/coffee/ItemsPage'
import PurchasesPage from './modules/coffee/PurchasesPage'
import SalesPage from './modules/coffee/SalesPage'

function readPageIds(key: string): string[] {
  try {
    const items: unknown = JSON.parse(localStorage.getItem(key) ?? 'null')
    if (Array.isArray(items)) return items.filter(id => pageLinks.some(link => link.page.id === id))
  } catch { /* Browser storage may be unavailable in private mode. */ }
  return key === 'studio-pins' ? ['imports', 'bank', 'inventory'] : []
}

function savePageIds(key: string, items: string[]) {
  try { localStorage.setItem(key, JSON.stringify(items)) } catch { /* Keep in-memory state. */ }
}

type Navigate = (pageId: string) => void

const financeSections = [
  { id: 'funds', label: '资金管理', pages: ['bank', 'payments'] },
  { id: 'invoice', label: '发票管理', pages: ['invoice-input', 'invoices'] },
  { id: 'balances', label: '往来管理', pages: ['receivables', 'payables'] },
  { id: 'costs', label: '费用管理', pages: ['expenses', 'advances'] },
  { id: 'accounting', label: '会计与税务', pages: ['ledger', 'tax', 'periods'] },
  { id: 'reports', label: '报表', pages: ['financial-reports'] },
] as const

function RecordTable({ columns, label, emptyText }: {
  columns: readonly string[]
  label: string
  emptyText: string
}) {
  return (
    <div className="table-scroll">
      <table aria-label={label} className="record-table">
        <thead>
          <tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr>
        </thead>
        <tbody>
          <tr>
            <td colSpan={columns.length}>
              <div className="table-empty">
                <span className="empty-icon"><InboxOutlined /></span>
                <span>{emptyText}</span>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

function PageSearch({ open, close, navigate }: {
  open: boolean
  close: () => void
  navigate: Navigate
}) {
  const [query, setQuery] = useState('')
  const keyword = query.trim().toLowerCase()
  const results = keyword
    ? pageLinks.filter(({ group, page }) => (group.label + page.label).toLowerCase().includes(keyword))
    : pageLinks.filter(({ page }) => shortcuts.some(({ pageId }) => pageId === page.id))

  const dismiss = () => {
    setQuery('')
    close()
  }

  const pick = (pageId: string) => {
    navigate(pageId)
    dismiss()
  }

  return (
    <Modal open={open} onCancel={dismiss} footer={null} width={480} title="查找功能" destroyOnHidden>
      <Input
        autoFocus
        prefix={<SearchOutlined />}
        placeholder="输入模块或功能名称"
        aria-label="搜索模块或功能"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onPressEnter={() => { if (results[0]) pick(results[0].page.id) }}
      />
      <div className="search-results">
        {results.length === 0 && <p className="search-empty">没有找到匹配的功能。</p>}
        {results.map(({ group, page }) => (
          <button className="search-result" type="button" key={page.id} onClick={() => pick(page.id)}>
            <span>{group.icon} {page.label}</span>
            <small>{group.label}</small>
          </button>
        ))}
      </div>
    </Modal>
  )
}

function PageBody({ id, page, active, navigate }: {
  id: string
  page: WorkspacePage
  active: boolean
  navigate: Navigate
}) {
  if (id === 'items') return <ItemsPage active={active} />
  if (id === 'sales') return <SalesPage active={active} />
  if (id === 'purchases') return <PurchasesPage active={active} />
  if (id === 'cost-analysis') return <CostPage active={active} />
  if (id === 'entities') return <EntitiesPage active={active} />
  const business: Business | undefined | null = id === 'coffee-overview' ? 'coffee'
    : id === 'project-list' ? 'exhibition'
      : id === 'bike-projects' ? 'bicycle'
        : id === 'project-records' ? undefined : null
  if (business !== null) return <ProjectsPage business={business} active={active} />
  if (id === 'originals' || id === 'invoice-originals' || id === 'invoice-output-originals') {
    return <OriginalsPage direction={id === 'originals' ? undefined : id === 'invoice-originals' ? 'input' : 'output'} />
  }
  if (id === 'invoices' || id === 'invoice-input') {
    return <InvoicePage direction={id === 'invoices' ? 'output' : 'input'} active={active} openProjects={() => navigate('project-records')} />
  }
  return <RecordTable columns={page.columns ?? []} label={page.label} emptyText={page.reserved ? '接口预留，暂未对接' : '功能待建设，暂无业务数据'} />
}

export default function Workspace({ onExit }: { onExit: () => void }) {
  const [openTabs, setOpenTabs] = useState<string[]>(() => {
    const saved = readPageIds('studio-tabs')
    return ['overview', ...saved.filter(id => id !== 'overview')]
  })
  const [pageId, setPageId] = useState(() => {
    try {
      const active = localStorage.getItem('studio-active-tab')
      return active && readPageIds('studio-tabs').includes(active) ? active : 'overview'
    } catch { return 'overview' }
  })
  const [openSections, setOpenSections] = useState<string[]>(() => financeSections.map(section => section.id))
  const [pinned, setPinned] = useState(() => readPageIds('studio-pins'))
  const [recent, setRecent] = useState(() => readPageIds('studio-recent'))
  const navigate = (id: string) => {
    setPageId(id)
    setOpenTabs(current => {
      const next = current.includes(id) ? current : [...current, id]
      savePageIds('studio-tabs', next)
      return next
    })
    try { localStorage.setItem('studio-active-tab', id) } catch { /* Keep in-memory state. */ }
    const section = financeSections.find(item => (item.pages as readonly string[]).includes(id))
    if (section) setOpenSections(current => current.includes(section.id) ? current : [...current, section.id])
    if (id === 'overview') return
    const next = [id, ...recent.filter(item => item !== id)].slice(0, 6)
    setRecent(next)
    savePageIds('studio-recent', next)
  }
  const closeTab = (id: string) => {
    if (id === 'overview') return
    const index = openTabs.indexOf(id)
    const next = openTabs.filter(item => item !== id)
    setOpenTabs(next)
    savePageIds('studio-tabs', next)
    if (pageId === id) navigate(next[Math.max(0, index - 1)] ?? 'overview')
  }
  const togglePin = (id: string) => {
    const next = pinned.includes(id) ? pinned.filter(item => item !== id) : [...pinned, id]
    setPinned(next)
    savePageIds('studio-pins', next)
  }
  const [searchOpen, setSearchOpen] = useState(false)
  const { group, page } = pageLinks.find((link) => link.page.id === pageId) ?? pageLinks[0]

  return (
    <div className="workspace">
      <header className="topbar">
        <div className="top-brand"><span className="brand-mark" aria-hidden>W</span><b>Work-OS</b></div>
        <nav className="top-navigation" aria-label="一级菜单">
          {groups.filter(item => item.id !== 'settings').map((item) => (
            <button
              key={item.id}
              type="button"
              className="top-link"
              aria-current={item.id === group.id ? 'true' : undefined}
              onClick={() => { if (item.id !== group.id) navigate(item.pages[0].id) }}
            >
              {item.icon}<span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="top-actions">
          <button className="top-action" type="button" onClick={() => navigate('users')} aria-label="系统设置" title="系统设置" aria-current={group.id === 'settings' ? 'page' : undefined}>
            <SettingOutlined />
          </button>
          <button className="top-action search-action" type="button" onClick={() => setSearchOpen(true)} aria-label="查找功能" title="查找功能">
            <SearchOutlined />
          </button>
          <button className="top-action exit-action" type="button" onClick={onExit} aria-label="退出预览" title="退出预览">
            <span className="account-avatar"><UserOutlined /></span>
            <span className="account-name">预览用户</span>
            <LogoutOutlined className="account-logout" />
          </button>
        </div>
      </header>

      <div className="workspace-body">
        <aside className="sidebar">
          <div className="sidebar-heading"><span className="section-icon">{group.icon}</span><strong>{group.label}</strong></div>
          <nav className="side-navigation" aria-label="二级菜单">
            {group.id === 'finance' ? <>
              <button type="button" className="side-link" aria-current={page.id === 'finance-overview' ? 'page' : undefined} onClick={() => navigate('finance-overview')}>
                财务总览<RightOutlined aria-hidden />
              </button>
              {financeSections.map(section => {
                const isOpen = openSections.includes(section.id)
                return <div key={section.id} className="side-section">
                  <button type="button" className="side-link side-section-toggle" aria-expanded={isOpen} onClick={() => setOpenSections(current => isOpen ? current.filter(id => id !== section.id) : [...current, section.id])}>
                    {section.label}<RightOutlined aria-hidden className={isOpen ? 'section-arrow-open' : undefined} />
                  </button>
                  {isOpen && <div className="side-submenu">{section.pages.map(id => {
                    const item = group.pages.find(candidate => candidate.id === id)!
                    return <button key={id} type="button" className="side-link side-sub-link" aria-current={id === page.id ? 'page' : undefined} onClick={() => navigate(id)}>{item.label}</button>
                  })}</div>}
                </div>
              })}
            </> : group.pages.map((item) => (
              <button key={item.id} type="button" className="side-link" aria-current={item.id === page.id ? 'page' : undefined} onClick={() => navigate(item.id)}>
                {item.label}<RightOutlined aria-hidden />
              </button>
            ))}
          </nav>
          <div className="sidebar-foot">
            <span aria-hidden>{accountIcon}</span>
            <span>经营主体未选择</span>
          </div>
        </aside>

        <main className="main-area">
          <div className="workspace-tabs" aria-label="已打开页面">
            {openTabs.map(id => {
              const link = pageLinks.find(item => item.page.id === id)
              if (!link) return null
              return <div className="workspace-tab" key={id} data-active={id === pageId}>
                <button type="button" className="workspace-tab-open" aria-current={id === pageId ? 'page' : undefined} onClick={() => navigate(id)}>{link.page.label}</button>
                {id !== 'overview' && <button type="button" className="workspace-tab-close" aria-label={`关闭${link.page.label}`} onClick={() => closeTab(id)}>×</button>}
              </div>
            })}
          </div>
          <div className="page-bar">
            <div className="breadcrumb"><span>{group.label}</span><RightOutlined /><b>{page.label}</b></div>
            <div className="page-bar-actions">
              {page.columns && <button className="favorite-page" aria-pressed={pinned.includes(page.id)} onClick={() => togglePin(page.id)}>
                {pinned.includes(page.id) ? <StarFilled /> : <StarOutlined />}
                {pinned.includes(page.id) ? '已收藏' : '收藏页面'}
              </button>}
              <span className="local-status" title="当前为本机预览"><i />本机预览</span>
            </div>
          </div>
          {openTabs.map(id => {
            const tabPage = pageLinks.find(link => link.page.id === id)?.page
            if (!tabPage) return null
            return <div key={id} className="page-content" hidden={id !== pageId}>
              {tabPage.columns ? <section className="panel module-panel">
                <PageBody id={id} page={tabPage} active={id === pageId} navigate={navigate} />
              </section> : <Overview navigate={navigate} pinned={pinned} recent={recent} togglePin={togglePin} />}
            </div>
          })}
        </main>
      </div>

      <PageSearch open={searchOpen} close={() => setSearchOpen(false)} navigate={navigate} />
    </div>
  )
}
