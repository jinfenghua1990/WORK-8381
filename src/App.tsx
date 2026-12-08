import { useState } from 'react'
import { Button, ConfigProvider } from 'antd'
import { ArrowRightOutlined } from '@ant-design/icons'
import { PaperStack } from './Overview'
import Workspace from './Workspace'

const previewKey = 'work-os-studio-preview'

function Login({ onEnter }: { onEnter: () => void }) {
  return (
    <main className="login">
      <section className="login-brand" aria-label="Work-OS">
        <div className="login-brand-inner">
          <div className="login-wordmark"><span className="brand-mark" aria-hidden>W</span>Work-OS</div>
          <PaperStack />
          <div className="login-intro"><p>经营与财务工作台</p></div>
        </div>
      </section>
      <section className="login-side">
        <div className="login-box">
          <h1>进入工作台</h1>
          <p className="login-hint">在本机浏览工作簿，收藏常用业务入口。</p>
          <Button type="primary" size="large" block onClick={onEnter} className="enter-button">
            进入工作台预览 <ArrowRightOutlined />
          </Button>
        </div>
      </section>
    </main>
  )
}

export default function App() {
  const [entered, setEntered] = useState(() => sessionStorage.getItem(previewKey) === '1')

  const changePreview = (next: boolean) => {
    if (next) sessionStorage.setItem(previewKey, '1')
    else sessionStorage.removeItem(previewKey)
    setEntered(next)
  }

  return (
    <ConfigProvider theme={{
      token: {
        colorPrimary: '#3557b6',
        colorText: '#1c2a3c',
        fontFamily: 'Segoe UI, Microsoft YaHei UI, PingFang SC, sans-serif',
        fontSize: 14,
        borderRadius: 7,
        controlHeight: 34,
        controlHeightLG: 42,
      },
    }}>
      {entered ? <Workspace onExit={() => changePreview(false)} /> : <Login onEnter={() => changePreview(true)} />}
    </ConfigProvider>
  )
}
