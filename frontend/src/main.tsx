import { demoMode } from "./demoApi"
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    {demoMode && <div role="status" className="flex flex-wrap items-center justify-between gap-2 bg-warning-soft px-5 py-3 text-sm text-ink"><span><strong>테스트 모드</strong> · 예시 데이터입니다. 새로고침하면 변경 내용이 초기화돼요.</span><a href="/login" className="font-bold text-brand underline">테스트 종료</a></div>}
    <App />
  </React.StrictMode>,
)
