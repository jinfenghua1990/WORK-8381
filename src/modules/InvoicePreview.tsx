import { Modal, Tag } from 'antd'

type Invoice = { number: string; code: string; date: string; seller: string; buyer: string; net: string; tax: string; total: string; positive: string; type: string; invoice_status: string }
type Line = { name: string; spec: string; unit: string; quantity: string; price: string; amount: string; rate: string; tax: string }
export type PreviewData = { record: Invoice; lines: Line[]; source: string; extra: { buyer_tax_id: string; seller_tax_id: string; issuer: string; remark: string } }

const display = (value: string | undefined) => value || '—'

export default function InvoicePreview({ data, loading, close, project }: { data: PreviewData | null; loading: boolean; close: () => void; project: string }) {
  return <Modal open onCancel={close} footer={null} width={1120} title="发票模拟预览" destroyOnHidden className="invoice-preview-modal">
    {loading ? <p>正在读取原始文件…</p> : !data ? <p>无法读取发票明细，请检查原始文件。</p> : <div className="invoice-preview">
      <div className="preview-notice"><strong>模拟票面 · 非税务原件</strong><span>根据 Excel 原始数据还原，原始文件：{data.source}</span></div>
      <div className="invoice-paper-scroll"><article className="invoice-paper" aria-label="发票模拟票面">
        <div className="invoice-paper-heading">
          <div className="invoice-watermark" aria-hidden="true">模拟预览</div>
          <h2>{data.record.type || '发票'}</h2><div className="invoice-title-rule" />
          <div className="invoice-paper-meta"><div>发票号码：<b>{display(data.record.number)}</b></div><div>开票日期：<b>{display(data.record.date)}</b></div>{data.record.code && <div>发票代码：<b>{data.record.code}</b></div>}</div>
        </div>
        <div className="invoice-party-grid">
          <div className="invoice-party"><div className="invoice-side-title">购买方信息</div><div className="invoice-party-content"><div><span>名称：</span><b>{display(data.record.buyer)}</b></div><div><span>纳税人识别号：</span><b>{display(data.extra.buyer_tax_id)}</b></div></div></div>
          <div className="invoice-party"><div className="invoice-side-title">销售方信息</div><div className="invoice-party-content"><div><span>名称：</span><b>{display(data.record.seller)}</b></div><div><span>纳税人识别号：</span><b>{display(data.extra.seller_tax_id)}</b></div></div></div>
        </div>
        <table className="invoice-paper-table"><colgroup><col className="col-item"/><col className="col-spec"/><col className="col-unit"/><col className="col-qty"/><col className="col-price"/><col className="col-amount"/><col className="col-rate"/><col className="col-tax"/></colgroup><thead><tr><th>项目名称</th><th>规格型号</th><th>单位</th><th>数量</th><th>单价</th><th>金额</th><th>税率</th><th>税额</th></tr></thead>
          <tbody>{data.lines.length ? data.lines.map((line,index) => <tr key={index}><td>{display(line.name)}</td><td>{display(line.spec)}</td><td>{display(line.unit)}</td><td>{display(line.quantity)}</td><td>{display(line.price)}</td><td>{display(line.amount)}</td><td>{display(line.rate)}</td><td>{display(line.tax)}</td></tr>) : <tr><td colSpan={8} className="invoice-no-lines">原始汇总表中未找到对应明细</td></tr>}</tbody>
          <tfoot><tr><th colSpan={5}>合计</th><td>{display(data.record.net)}</td><td></td><td>{display(data.record.tax)}</td></tr></tfoot>
        </table>
        <div className="invoice-grand-total"><span className="invoice-grand-label">价税合计</span><span className="invoice-total-value">{display(data.record.total)}</span><span className="invoice-status">发票状态：{display(data.record.invoice_status)}</span></div>
        <div className="invoice-remarks"><span className="invoice-side-title">备注</span><span>{display(data.extra.remark)}</span></div>
        <div className="invoice-paper-bottom">开票人：{display(data.extra.issuer)}</div>
      </article></div>
      <div className="preview-processing"><Tag color="blue">财务加工</Tag>项目归属：{project || '待归属'}</div>
    </div>}
  </Modal>
}
