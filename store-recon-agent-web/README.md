# 门店经营数据归集与勾稽校验助手

基于 CodeBuddy Agent SDK 构建的 Web Agent 应用，用于**自动归集各门店经营数据、生成合并报表，并运用规则引擎进行勾稽校验、快速定位异常项**。

## 业务场景

零售 / 连锁企业日常需要把分散在各门店的经营数据（销售、成本、库存、收银流水、会员消费、退款等）汇总上来，做合并报表并交叉核对，以发现漏报、错录、丢数乃至舞弊。本应用把这套「归集 → 合并 → 勾稽 → 异常定位」流程封装为一个对话式 Agent：

- **数据归集**：读取工作目录下的门店数据文件（CSV / Excel / JSON），统一口径、清洗去重、补齐缺失字段。
- **合并报表**：门店维度汇总表、损益合并表、收银与销售勾对表、进销存对账表，含同比 / 环比。
- **规则引擎勾稽校验**：收银流水=销售台账、期初+入库-出库-销售=期末库存、会员消费≤总销售、退款≤原销售、成本率 / 毛利率波动阈值、收款占比异常、大额预警等。
- **异常定位**：对未通过校验的项输出清单（门店、日期、科目、偏差金额、偏差率、原因分类、优先级）。

## 特性

- 💬 **流式对话** - 实时显示 AI 回复与归集 / 校验过程
- 🔧 **工具调用** - 可视化展示 Agent 读取文件、执行校验等工具使用
- 🔒 **权限控制** - 支持多种权限模式（默认 / 自动编辑 / 仅规划 / 全部允许）
- 📝 **会话管理** - 多会话切换和持久化（SQLite）
- 🎨 **主题切换** - 支持深色 / 浅色主题
- 🤖 **自定义 Agent** - 可在设置页创建更多专用 Agent 配置

## 技术栈

- **后端**: Node.js + Express + TypeScript
- **前端**: React 18 + TypeScript + Vite
- **UI**: TDesign React 组件库
- **AI**: CodeBuddy Agent SDK
- **数据库**: SQLite (better-sqlite3)

## 快速开始

### 1. 安装依赖

```bash
npm install
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入你的 CodeBuddy 认证信息（API Key 或 Auth Token）：

```bash
PORT=3000
CODEBUDDY_API_KEY=your_api_key
```

### 3. 启动开发服务器

```bash
npm run dev
```

这会同时启动前端（端口 5173）和后端（端口 3000）

### 4. 访问应用

打开浏览器访问 http://localhost:5173

> 提示：开始对话时可在「工作目录」处指定存放门店数据文件的目录，Agent 会优先读取该目录下的数据进行归集与勾稽校验。

## 项目结构

```
web-agent/
├── server/                    # 后端服务
│   ├── index.ts              # Express 服务器
│   └── db.ts                 # 数据库操作
├── src/                      # 前端源码
│   ├── components/           # React 组件
│   ├── hooks/                # 自定义 Hooks
│   ├── pages/                # 页面组件
│   ├── types.ts              # 类型定义
│   ├── config.ts             # 应用配置
│   └── App.tsx               # 应用入口
├── data/                     # 数据存储
│   └── chat.db               # SQLite 数据库
├── package.json
├── tsconfig.json
├── vite.config.ts
├── README.md                 # 项目说明
└── DEVELOPMENT.md            # 二次开发指南
```

## 核心功能

### Agent SDK 集成

- 使用 `query()` API 发送消息并接收流式响应
- 使用 `unstable_v2_createSession()` 创建和管理 Agent 会话
- 使用 `unstable_v2_authenticate()` 处理身份认证
- 支持会话恢复（使用 `resume` 参数）

### 权限控制

支持四种权限模式：
- `default` - 每次工具调用需要确认
- `acceptEdits` - 自动接受编辑类操作
- `plan` - 计划模式（只读）
- `bypassPermissions` - 跳过所有权限检查

### 流式响应

使用 Server-Sent Events (SSE) 实现实时流式响应：
- 文本内容流式输出
- 工具调用实时展示
- 权限请求实时弹窗

### 数据持久化

使用 SQLite 存储：
- 会话信息和配置
- 消息历史记录
- Agent SDK 的 session_id（用于恢复对话）

## API 端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/api/health` | GET | 健康检查 |
| `/api/check-login` | GET | 检查 CodeBuddy 登录状态 |
| `/api/models` | GET | 获取可用模型列表 |
| `/api/sessions` | GET | 获取所有会话 |
| `/api/sessions` | POST | 创建新会话 |
| `/api/sessions/:id` | GET | 获取单个会话 |
| `/api/sessions/:id` | PATCH | 更新会话 |
| `/api/sessions/:id` | DELETE | 删除会话 |
| `/api/chat` | POST | 发送消息（SSE 流式响应） |
| `/api/permission-response` | POST | 响应权限请求 |

## 环境要求

- Node.js 18+
- npm 或 yarn

## 配置

### 方式一：环境变量配置

创建 `.env` 文件：

```bash
PORT=3000
CODEBUDDY_API_KEY=your_api_key
CODEBUDDY_AUTH_TOKEN=your_auth_token
CODEBUDDY_BASE_URL=https://api.example.com
CODEBUDDY_INTERNET_ENVIRONMENT=external
```

### 方式二：使用 CodeBuddy CLI 登录

```bash
# 登录 CodeBuddy
codebuddy login

# 启动应用（会自动使用 CLI 的登录信息）
npm run dev
```

### 方式三：Web UI 配置

在应用的设置页面中配置环境变量（仅在当前服务器进程有效）。

## 开发

```bash
# 开发模式（同时启动前后端）
npm run dev

# 单独启动后端
npm run dev:server

# 单独启动前端
npm run dev:client

# 构建生产版本
npm run build

# 运行生产版本
npm start
```

## 二次开发

如果你想基于这个模板进行定制化开发，请查看 [DEVELOPMENT.md](./DEVELOPMENT.md) 获取详细指南，包括：

- 项目架构详解
- 核心功能实现原理
- 10+ 常见定制场景示例
- API 完整参考
- 调试和部署指南

## License

MIT
