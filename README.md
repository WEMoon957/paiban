# 钉钉门店排班服务

基于钉钉 **AI 听记（会议记录）** 驱动的门店自动排班服务。会议结束后自动提取参会人员、匹配职务、生成排班，并**直接写入钉钉考勤系统**，方便后续工资核算。

## 工作原理

```
钉钉会议结束 → AI听记生成完成
    ↓ Stream 事件推送（长连接，钉钉主动连接本服务）
本服务接收事件
    ↓ 自动排班
① 提取参会人员（AI听记转写发言人）
② 匹配职务（通讯录）
③ 生成排班（排班引擎）
④ 写入考勤系统（排班制考勤组）
    ↓
钉钉自动统计考勤 → 工资核算
```

## 前置条件

在开始部署前，需完成以下钉钉后台配置：

1. **创建企业内部应用**：登录 [钉钉开放平台](https://open-dev.dingtalk.com/) → 应用开发 → 企业内部开发 → 创建应用，记录 `AppKey` 和 `AppSecret`
2. **申请权限**：应用管理 → 权限管理，申请
   - 通讯录个人信息读权限
   - 通讯录部门信息读权限
   - 考勤组管理权限（核心）
   - AI 听记读取权限
3. **创建排班制考勤组**：钉钉管理后台 → 工作台 → 考勤，创建考勤组，类型选「排班制」，加入门店员工，并设置管理员
4. **创建班次**：在考勤中创建早班/晚班/全天班等班次（班次名需含「早」「晚」「全」等关键词，供自动匹配）
5. **记录门店名**：程序会根据门店名自动解析部门ID、考勤组ID、班次ID、操作人ID，无需手动查后台。只需确保：
   - 部门名 = 门店名（如「南京路店」）
   - 考勤组名包含门店名（如「南京路店考勤组」）

## 一键部署

### Linux

```bash
# 1. 进入项目目录
cd dingtalk-scheduling

# 2. 一键部署（首次会自动从 .env.example 创建 .env 并引导填写）
chmod +x deploy.sh
./deploy.sh

# 若首次运行提示填写配置，先编辑 .env：
vim .env   # 填入钉钉凭证 + 门店名
./deploy.sh
```

### Windows

```bat
:: 1. 进入项目目录
cd dingtalk-scheduling

:: 2. 复制 .env.example 为 .env 并编辑，填入真实配置

:: 3. 运行部署脚本
deploy.bat
```

### 手动部署（等价命令）

```bash
cp .env.example .env          # 编辑 .env 填入配置
docker compose up -d --build  # 构建并启动
```

## 配置说明

核心配置在 `.env` 文件中：

| 变量 | 必填 | 说明 |
|------|:----:|------|
| `DINGTALK_APP_KEY` | ✅ | 应用 AppKey（Stream 连接凭证） |
| `DINGTALK_APP_SECRET` | ✅ | 应用 AppSecret（Stream 连接凭证） |
| `DINGTALK_TOKEN` | — | 仅 HTTP 回调模式需要，Stream 模式可留空 |
| `DINGTALK_AES_KEY` | — | 仅 HTTP 回调模式需要，Stream 模式可留空 |
| `DINGTALK_APP_ID` | — | 仅 HTTP 回调模式需要，Stream 模式可留空 |
| `STORE_NAME` | ✅ | **门店名**（自动解析部门/考勤组/班次/操作人） |
| `SCHEDULE_START` | — | 排班开始日期（留空默认明天） |
| `SCHEDULE_DAYS` | — | 排班天数（默认 7） |
| `TRANSCRIBE_WAIT_SECONDS` | — | 会议结束后听记转写等待时间（秒，默认 60） |
| `MAX_CONCURRENT_SCHEDULES` | — | 并发排班任务上限（默认 3，多会议同时结束时排队） |
| `API_TOKEN` | — | 手动触发接口鉴权令牌（公网部署务必设置） |
| `OP_USER_ID` 等 | — | 手动覆盖项，留空则自动解析 |

> **密钥安全**：`AppKey/AppSecret` 只从环境变量（`.env`）注入，仓库内 `config/config.yaml` 仅存占位符。请勿将密钥写入任何提交到版本库的文件。

> **自动解析**：只需填 `STORE_NAME`（门店名），程序会自动解析部门ID、考勤组ID、班次ID、操作人ID，无需手动查钉钉后台。

## 配置钉钉事件订阅（Stream 模式）

本服务使用钉钉 **Stream 模式**（长连接）接收事件，无需公网 IP、无需配置回调地址、无需回调加解密。

1. 进入钉钉开放平台 → 你的应用 → 开发管理 → 事件订阅
2. 事件订阅方式选择 **Stream 模式**
3. 订阅事件：`meeting_complete`（会议结束）、`minutes_completed`（听记生成完成）
4. 保存后，本服务启动时会主动建立长连接接收事件

> **注意**：应用必须已在钉钉开放平台启用 Stream 模式并完成权限申请，否则长连接建立失败，可在日志中看到 `open connection failed` 提示。

## 验证部署

```bash
# 健康检查
curl http://localhost:8080/health

# 查看日志
docker compose logs -f scheduling

# 手动触发排班（传入听记 task_id）
curl -X POST http://localhost:8080/trigger/<task_id>
```

## 目录结构

```
dingtalk-scheduling/
├── Dockerfile              # 多阶段构建，非root最小镜像
├── docker-compose.yml      # 资源限制、健康检查、优雅关停
├── deploy.sh               # Linux/macOS 一键部署
├── deploy.bat              # Windows 一键部署
├── requirements.txt
├── .env.example            # 环境变量模板
├── config/
│   └── config.yaml         # 配置文件（非 docker 运行时使用）
├── src/
│   ├── server.py           # FastAPI 服务 + Stream 事件订阅启动
│   ├── stream_client.py    # 钉钉 Stream 模式客户端（长连接订阅事件）
│   ├── config.py           # 配置加载
│   ├── dingtalk_api/
│   │   ├── token.py        # access_token 管理
│   │   ├── contact.py      # 通讯录（姓名+职务+部门搜索）
│   │   ├── minutes.py      # AI听记（会议记录）
│   │   ├── attendance.py   # 考勤组/班次查询 + 排班写入（核心）
│   │   └── crypto.py       # 回调加解密（AES-256-CBC + SHA1签名）
│   └── agent/
│       ├── extractor.py    # 提取参会人员
│       ├── resolver.py     # 自动解析门店配置（门店名→ID）
│       ├── planner.py      # 排班决策引擎
│       └── writer.py       # 写入考勤系统
└── logs/
```

## 排班规则（可自定义）

默认排班规则见 `src/agent/planner.py`：

- 店长/经理：工作日全天班，周末休息
- 其他员工：早班/晚班轮换
- 周末轮休

如需调整规则，编辑 `planner.py` 中的 `_decide_shift` 方法。

## 注意事项

1. **排班写入后钉钉自动生效**：员工在钉钉考勤中可见排班，按排班打卡，考勤数据自动汇总
2. **听记生成延迟**：会议结束后 AI 听记转写需 1-5 分钟，代码默认等待 60 秒
3. **排班制考勤组**：必须是「排班制」类型，固定班制无法写入排班
4. **Stream 模式**：事件通过长连接推送，无需公网 IP / 回调地址；仅需在钉钉开放平台将事件订阅切换为 Stream 模式并订阅会议/听记事件
5. **接口调用量**：钉钉标准版接口约 1 万次/月，排班写入会消耗调用量，量大建议升级专业版
