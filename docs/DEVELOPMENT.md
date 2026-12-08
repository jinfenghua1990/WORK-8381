# 本地开发

本工程的前端和 API 由同一个 FastAPI 进程通过 8381 提供。工程根目录运行：

```powershell
cd D:\Work-OS-V3\frontend-studio
npm run dev
```

命令先构建前端，再启动服务。打开 http://127.0.0.1:8381/；健康检查为 http://127.0.0.1:8381/api/health。前端代码修改后需要重新运行 `npm run build`，再刷新浏览器；不使用独立 Vite 服务。健康检查不代表数据库或业务模块可用。

首次准备环境：运行 `npm ci`，然后在 backend 目录执行：

```powershell
& 'C:\Users\jinfe\AppData\Roaming\uv\python\cpython-3.12.13-windows-x86_64-none\python.exe' -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

验证：工程根目录运行 `npm run build`；后端目录运行 `.\.venv\Scripts\python -m unittest discover -s tests`。Python 3.12 是规范目标。业务涉及财务计算时使用 Decimal 和十进制字符串，业务规则与验收以 `SPECIFICATION.md` 为准。数据库启用后另行建立 PostgreSQL 18 和真实集成测试，不能用 SQLite 代替。
