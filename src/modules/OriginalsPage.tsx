import { useEffect, useState } from 'react'
import { Alert, Table, Tag } from 'antd'

type Batch = { id: string; filename: string; direction: 'input' | 'output'; imported_at: string; records: unknown[] }

export default function OriginalsPage({ direction }: { direction?: 'input' | 'output' }) {
  const [batches, setBatches] = useState<Batch[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  useEffect(() => {
    fetch('/api/invoices/batches')
      .then(response => { if (!response.ok) throw new Error(); return response.json() })
      .then((data: Batch[]) => setBatches(data))
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [])
  return <div className="originals-content">
    <p>查看已导入的原始文件。发票原件与财务中心的导入批次关联。</p>
    {error && <Alert type="error" showIcon message="无法读取原始文件，请检查本机服务。" />}
    <Table<Batch> rowKey="id" loading={loading} dataSource={direction ? batches.filter(batch => batch.direction === direction) : batches} pagination={{ pageSize: 20, showSizeChanger: false }} scroll={{ x: 750 }} locale={{ emptyText: '暂无已导入的原始文件' }} columns={[
      { title: '文件名称', dataIndex: 'filename' },
      { title: '分类', render: (_, row) => <Tag>{row.direction === 'input' ? '取得发票' : '开具发票'}</Tag> },
      { title: '导入时间', dataIndex: 'imported_at', render: (value: string) => new Date(value).toLocaleString('zh-CN') },
      { title: '发票记录', render: (_, row) => `${row.records.length} 条` },
      { title: '操作', render: (_, row) => <a href={`/api/invoices/originals/${encodeURIComponent(row.id)}`}>下载原件</a> },
    ]} />
  </div>
}
