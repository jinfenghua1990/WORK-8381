import { useState } from 'react'
import {
  ArrowRightOutlined, BankOutlined, BookOutlined, CalendarOutlined,
  DatabaseOutlined, FileSearchOutlined, FolderOpenOutlined, InboxOutlined,
  ProjectOutlined, ShoppingOutlined, StarFilled, StarOutlined,
} from '@ant-design/icons'
import { pageLinks } from './navigation'

export function PaperStack() {
  return (
    <div className="paper-stack" aria-hidden="true">
      <i className="file-back" />
      <i className="paper far" />
      <i className="paper near"><b /><b /><b /></i>
      <i className="file-front"><b /><b /></i>
      <i className="file-clip" />
    </div>
  )
}

const notebooks = [
  { label: '凭证与财务', rows: [
    { id: 'originals', icon: <FileSearchOutlined />, detail: '归档文件与关联单据' },
    { id: 'bank', icon: <BankOutlined />, detail: '账户交易与核销' },
    { id: 'invoice-input', icon: <BookOutlined />, detail: '查看取得发票' },
    { id: 'invoices', icon: <BookOutlined />, detail: '查看开具发票' },
    { id: 'ledger', icon: <FolderOpenOutlined />, detail: '分录、审核与过账' },
  ] },
  { label: '采购与销售', rows: [
    { id: 'purchases', icon: <InboxOutlined />, detail: '采购订单与实际到货' },
    { id: 'inventory', icon: <DatabaseOutlined />, detail: '库存批次与成本' },
    { id: 'sales', icon: <ShoppingOutlined />, detail: '平台订单与销售明细' },
    { id: 'receipts', icon: <InboxOutlined />, detail: '实际到货与采购成本' },
  ] },
  { label: '展会项目', rows: [
    { id: 'project-list', icon: <ProjectOutlined />, detail: '项目档案与进度' },
    { id: 'budgets', icon: <BookOutlined />, detail: '预算期间与费用额度' },
    { id: 'samples', icon: <InboxOutlined />, detail: '样品领用与处置' },
  ] },
]

type OverviewProps = {
  navigate: (id: string) => void
  pinned: string[]
  recent: string[]
  togglePin: (id: string) => void
}

export function Overview({ navigate, pinned, recent, togglePin }: OverviewProps) {
  const [book, setBook] = useState(0)
  const [showRecent, setShowRecent] = useState(false)
  const links = (showRecent ? recent : pinned).flatMap(id => pageLinks.filter(link => link.page.id === id))
  const today = new Intl.DateTimeFormat('zh-CN', {month:'long', day:'numeric', weekday:'long'}).format(new Date())
  return (
    <>
      <section className="overview-cover">
        <div className="cover-copy">
          <div className="cover-date"><CalendarOutlined />{today}</div>
          <h1>经营工作台</h1>
          <div className="cover-actions">
            <button type="button" onClick={() => navigate('todo')}>我的待办 <ArrowRightOutlined /></button>
            <button type="button" onClick={() => navigate('originals')}>查看原始凭证</button>
          </div>
        </div>
        <div className="cover-art"><PaperStack /></div>
      </section>
      <div className="desk-grid">
        <section className="desk-card">
          <div className="desk-heading"><span className="head-symbol"><BookOutlined /></span><h2>业务工作簿</h2></div>
          <div className="book-tabs" aria-label="业务类别">
            {notebooks.map((item,i) => <button key={item.label} aria-pressed={i === book} onClick={() => setBook(i)}>{item.label}</button>)}
          </div>
          <div className="book-list">
            {notebooks[book].rows.map(row => {
              const label = pageLinks.find(link => link.page.id === row.id)!.page.label
              const saved = pinned.includes(row.id)
              return <div key={row.id} className="book-row">
                <button className="book-open" onClick={() => navigate(row.id)}>
                  <span className="book-icon">{row.icon}</span><strong>{label}</strong><small>{row.detail}</small>
                </button>
                <button className="pin" aria-label={(saved ? '取消收藏' : '收藏') + label} aria-pressed={saved} onClick={() => togglePin(row.id)}>{saved ? <StarFilled /> : <StarOutlined />}</button>
              </div>
            })}
          </div>
        </section>
        <section className="desk-card personal-card">
          <div className="desk-heading"><span className="head-symbol ochre"><FolderOpenOutlined /></span><h2>我的工作区</h2></div>
          <div className="personal-tabs">
            <button aria-pressed={!showRecent} onClick={() => setShowRecent(false)}>常用入口</button>
            <button aria-pressed={showRecent} onClick={() => setShowRecent(true)}>最近访问</button>
          </div>
          {links.length ? <div className="saved-list">{links.map(({group,page}) => <button key={page.id} onClick={() => navigate(page.id)}>
            <span>{group.icon}</span><strong>{page.label}</strong><ArrowRightOutlined />
          </button>)}</div> : <p className="desk-empty">{showRecent ? '打开业务页面后，可在这里再次访问。' : '点击工作簿中的星标，将常用页面放在这里。'}</p>}
        </section>
      </div>
    </>
  )
}
