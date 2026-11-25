<div align="center">

<img src="docs/assets/jobpilot-banner.svg" alt="JobPilot — AI-Powered Job Search &amp; Matching Assistant" width="100%" />

**本地运行的 AI 求职工作台 · 发现岗位，理解匹配，跟进机会**

<img src="https://img.shields.io/badge/status-MVP%20v0.1-2563eb?style=flat-square" alt="MVP v0.1" />
<img src="https://img.shields.io/badge/platform-Windows-0078d4?style=flat-square" alt="Windows" />
<img src="https://img.shields.io/badge/Python-3.11-3776ab?style=flat-square&amp;logo=python&amp;logoColor=white" alt="Python 3.11" />
<img src="https://img.shields.io/badge/React-TypeScript-3178c6?style=flat-square&amp;logo=react&amp;logoColor=white" alt="React + TypeScript" />

[功能亮点](#features) · [快速开始](#quick-start) · [使用流程](#workflow) · [技术架构](#architecture) · [开发计划](#roadmap) · [文档](#docs)

</div>

---

JobPilot 把 **BOSS 原生初筛、岗位与 JD 采集、简历解析、AI 匹配分析、精选岗位库与求职进度**放进同一个工作台，帮助你减少重复浏览，把时间花在值得跟进的机会里。

你负责登录、搜索和作出求职决定；JobPilot 负责整理信息、核对匹配依据、记录进展。操作由你手动触发，不自动打招呼、投递或发送简历。

> **当前为 MVP v0.1，持续开发中。** 已验证的开发环境是 Windows + Python 3.11 + Google Chrome。BOSS 页面结构和平台限制可能影响读取；当前不承诺全量历史同步或无人值守运行。

<a id="features"></a>

## ✨ 功能亮点

### 先用平台筛选，再逐条获取完整岗位

- **BOSS 原生初筛**：城市、行政区、求职类型、薪资、经验；支持复选与组合检索，读取前核对平台实际条件。
- **岗位与 JD 成对读取**：岗位 A → A 的 JD 并保存 → 岗位 B；当前批次完成后才加载下一批，重复链接不重复打开已取得的 JD。
- **信息可追溯**：展示薪资、地点、经验、学历、标签、JD、详细工作地址及可用链接，支持查看和复制脱敏 DOM 快照。缺失字段不编造。

### 让 AI 说明匹配依据

- **一份当前个人档案**：保留上传历史，只解析最新简历；成功后替换唯一生效档案，失败保留旧结果。
- **按实际要求复筛**：用教育、工作和项目经历核对 JD 中的技术栈、相关经验、学历专业及硬性要求。
- **可解释的排序**：模型给出逐项判断和依据，本地按规则计算 0–100 分；展示匹配点、差距与待确认项，软性描述不计分。
- **精选岗位入库**：仅保存评分高于阈值的岗位，默认 > 80 分；跨任务按链接去重，保存JD和评分依据。支持手动删除，避免之后自动加入；已有有效评分可直接整理，不重复调用模型。
- **模型服务可配置**：在页面填写 OpenAI 兼容服务的 Base URL、模型 ID 和 API Key；保存配置本身不调用模型。

### 把有进展的机会留下来

- **按公司与岗位管理**：同步简历交换、简历被查看及面试记录，普通沟通、索要简历和交换微信／电话不算简历交换。
- **数据库增量同步**：已检查且列表状态未变化的会话免读；新／变化会话才核验，保留手工填写的面试状态、结果和备注。
- **区分发送与查看**：只认明确的简历查看系统提示，不把聊天“已读”当成简历被打开。分别展示 BOSS 交换／查看时间，分组时间注明精度。
- **手动记录外部机会**：支持公司、岗位、渠道、面试时间、阶段、结果和备注，可继续编辑；无需连接BOSS，不消耗读取额度。
- **线上沟通、线下约面**：已有BOSS岗位也能手动更新为「已约面」，保留平台证据，不新增重复记录，后续同步不覆盖手动进度。

| 工作区 | 你可以做什么 |
| --- | --- |
| 筛选条件 | 设置原生初筛条件、读取批次，查看计划与剩余额度 |
| 采集结果 | 查看任务状态、岗位原文、JD、工作地址和来源 JSON |
| 简历上传 | 上传原件、解析最新版本、核对个人档案、回看历史文件 |
| AI 复筛 | 按匹配度排序，查看匹配依据和关键差距 |
| 精选岗位库 | 查看达标岗位，跨任务去重、搜索、手动删除并追溯评分来源 |
| 求职进度 | 增量同步发送／查看状态，手动记录其他渠道机会、面试时间及结果 |
| 配置 | 管理模型连接、精选入库阈值与本地每日读取上限 |

工作台采用轻量毛玻璃卡片与主次分明的布局，详细规则可按需展开。支持窄屏横向导航、键盘切换与减少动态效果；表单和长文本保持稳定。

<a id="quick-start"></a>

## 🚀 快速开始

### 1. 准备环境

| 依赖 | 要求 |
| --- | --- |
| 系统 | Windows，当前验证平台 |
| Python | 3.11，推荐使用独立 Conda 环境 |
| Node.js | ≥ 22.12.0，含 npm |
| 浏览器 | 已安装 Google Chrome，无需安装 Playwright 浏览器 |
| 模型服务 | 简历解析／AI 复筛需要 OpenAI 兼容 Chat API |

### 2. 安装依赖

在 PowerShell 中执行：

```powershell
git clone https://github.com/syl07061/JobPilot.git
cd JobPilot

conda create -n jobpilot python=3.11 -y
conda activate jobpilot

python -m pip install -r backend\requirements-dev.txt
npm.cmd --prefix frontend ci
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

已有环境时可跳过创建步骤；已有 `.env` 时保留现有配置。模型参数可以稍后在工作台「配置」页填写。

### 3. 一条命令启动

```powershell
.\start.bat
```

启动器准备专用 Chrome、后端和前端，并打开工作台。复用已运行的健康服务；无关服务占用端口时提示，不自动终止该进程。启动本身不会创建采集、同步或模型任务。

| 服务 | 默认地址 |
| --- | --- |
| JobPilot 工作台 | [http://127.0.0.1:5173](http://127.0.0.1:5173) |
| 后端 API 文档 | [http://127.0.0.1:8200/docs](http://127.0.0.1:8200/docs) |
| 专用 Chrome CDP | `127.0.0.1:9222` |

启动器识别已激活的 Conda 环境，也支持 `JOBPILOT_PYTHON` 指定解释器。所有 HTTP 服务和 CDP 限定本机。

<details>
<summary>开发时分别启动前后端</summary>

在项目根目录的两个终端中分别执行：

```powershell
python scripts\start_backend.py --reload
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_frontend.ps1
```

浏览器仍需通过一键启动器或手动配置为专用 CDP 实例。

</details>

<a id="workflow"></a>

## 🧭 从岗位发现到进度跟进

**① 登录与搜索** — 在 JobPilot 启动的专用 Chrome 手动登录 BOSS，输入关键词并打开搜索结果，只保留一个搜索结果标签页。

**② 设置初筛并采集** — 在「筛选条件」选择范围，确认额度后点击开始。首次建议 **1 组、1 批**。岗位及其 JD 逐条保存，整项任务结束后尝试切回 JobPilot。

**③ 上传并解析简历** — 在「配置」填写模型参数，上传简历并显式点击解析。支持文字版 PDF、DOCX；旧 DOC 可以保存原件，解析前需转换。核对个人档案后再用于复筛。

**④ 查看 AI 匹配分析** — 对已采集岗位启动复筛，按分数查看匹配点和差距。缺 JD、公司名称不明确或分析失败的记录不评分，单独列出原因。分数是辅助判断，不是录用概率。

**⑤ 查看精选岗位库** — AI复筛完成后，评分严格高于阈值的岗位自动入库；默认80分不入库，81分及以上可入库。已有有效评分可在岗位库中本地整理。阈值在「配置」修改，保存后重新整理，移出不达标记录但保留源任务。

不再考虑的岗位可在详情中手动删除，之后整理或复筛不会自动加入同一岗位；原采集任务与评分文件保留。目前不提供恢复入口。

**⑥ 同步求职进度** — 点击同步后自动进入 BOSS 消息页，已有标签复用，没有则新开。默认每次最多读取 **5 个新／变化会话**；按公司查看简历发送、被查看和面试进展。同步可能把打开的会话标为已读。

其他渠道的机会可以点击「手动添加机会」，记录公司、岗位、渠道、面试时间、阶段、结果及备注，之后可编辑。手动记录保存在本地数据库，无需连接BOSS或消耗额度，与同步记录区分来源。

通过BOSS添加微信后线下约面，可在原岗位的「更新求职进度」中直接设置「已约面」，补充时间与备注。无需等待BOSS出现面试卡片，不新增重复岗位，后续同步保留手动进度。

### 读取时需要注意

- **保留 BOSS 在前台可见。** 读取 JD 期间不要切换同一窗口的标签、最小化、遮挡或操作正在采集的页面。可用另一窗口／屏幕查看进度，确保 BOSS 仍可见。
- **额度是本地保护上限。** 岗位列表、JD、刷新和进度同步共用额度，失败尝试也计次。它不是 BOSS 官方配额；提高上限不清空已用量、不自动恢复任务。
- **“页”指加载批次。** 每批岗位数由 BOSS 决定，不保证固定条数。单任务列表总计划最多 20 批。
- **遇到限制就停止。** 登录失效、验证码、访问限制、页面变化或未确认加载时保留已得结果，不自动反复重试。

<a id="architecture"></a>

## 🏗️ 技术架构

```mermaid
flowchart LR
    UI[React 工作台] --> API[FastAPI 本地服务]
    API --> CDP[原生 CDP 适配层]
    CDP <--> Chrome[专用 Google Chrome / BOSS]
    API --> AI[配置的 OpenAI 兼容模型服务]
    API --> SQLite[(SQLite：精选岗位、简历与求职进度)]
    API --> JSON[本地 JSON：采集任务与复筛结果]
```

| 层级 | 技术与职责 |
| --- | --- |
| 前端 | React · TypeScript · Vite，任务状态与七个工作区 |
| 后端 | Python 3.11 · FastAPI · Pydantic，参数校验、任务与接口 |
| 浏览器 | Google Chrome · 原生 CDP/WebSocket，独立实现，保留采集适配器抽象 |
| AI | OpenAI 兼容 Chat API，结构化提取、逐项判断与本地加权评分 |
| 存储 | SQLAlchemy · SQLite；任务快照与报告使用 JSON |
| 测试 | pytest、HTTP/CDP 模拟与离线浏览器夹具 |

当前新任务**不依赖 BossHunter 服务、Node CDP Runtime 或数据库**；历史适配实现仅用于对照。前端构建需要 Node.js，当前浏览器读取器由 Python 直接使用 CDP。

<details>
<summary>项目目录与本地数据位置</summary>

```text
JobPilot/
├── backend/
│   ├── app/
│   │   ├── api/                 # HTTP 接口
│   │   ├── core/                # 配置与脱敏
│   │   ├── integrations/        # CDP 读取器及历史适配
│   │   ├── schemas/             # 参数、岗位与进度契约
│   │   └── services/            # 采集、简历、复筛与同步
│   └── tests/
├── frontend/src/                # 工作台页面、组件与 API 客户端
├── docs/                        # 架构、路线图与能力边界
├── scripts/                     # 启动与诊断工具
├── .env.example
└── start.bat
```

| 本地目录 | 内容 |
| --- | --- |
| `data/settings/` | 模型配置，含未加密 API Key |
| `data/resumes/` | 简历原件、版本与当前个人档案 |
| `data/progress/` | 求职进度 SQLite 与同步检查点 |
| `data/library/` | 仅保存达标岗位的SQLite与入库阈值 |
| `data/direct_tasks/`、`data/ai_reviews/` | 采集任务与 AI 复筛报告 |
| `.chrome-profile/` | Chrome 自行维护的专用用户配置 |
| `output/` | 本机运行日志及诊断产物 |

这些本地数据及 `.env` 均由 Git 忽略。完整目录与接口关系见[架构文档](docs/architecture.md)。

</details>

<a id="roadmap"></a>

## 🛠️ 当前状态与开发计划

| 已实现 | 正在完善 / WIP | 计划 / Planned |
| --- | --- | --- |
| 原生初筛、逐岗位 JD、详细地址与来源快照 | 更多 BOSS 页面形态与真实环境稳定性 | 岗位收藏与处理状态 |
| 最新简历解析、匹配分析与排序 | 简历经历细节保留、异常诊断 | 求职偏好管理与偏好参与复筛 |
| 精选岗位阈值入库、跨任务去重与手动删除 | 当前档案及评分来源的可追溯性 | 更完整的评分历史 |
| 进度数据库、增量检查点、简历查看状态 | 更广泛的模型服务兼容验证 | 有真实样本后自动识别面试邀请／确认 |
| 手动机会、已有岗位线下约面更新、时间与结果 | 平台事件时间关联与精度说明 | 更早会话／历史消息的受控加载 |

当前已有基础匹配评分和跨任务去重的精选岗位库；全量采集仍保留任务快照，低分不进精选数据库，偏好驱动的完整推荐流程尚未实现。面试分类先记为待确认，邀请／已确认目前由用户维护。详见[路线图](docs/roadmap.md)。

<a id="docs"></a>

## 📚 文档与验证

| 文档 | 内容 |
| --- | --- |
| [技术架构](docs/architecture.md) | 模块关系、数据流、存储与接口 |
| [原生初筛与额度](docs/native-prefilter.md) | 复选、组合检索、批次和额度语义 |
| [岗位字段分析](docs/boss-data-analysis.md) | 列表、JD、DOM 来源与缺失字段 |
| [模型配置](docs/model-configuration.md) | 模型参数、密钥保存与费用触发 |
| [简历上传](docs/resume-upload.md) · [简历解析](docs/resume-parsing.md) | 文件版本、文本提取、唯一档案与一致性 |
| [求职进度](docs/job-progress.md) | 增量同步、查看状态、时间精度与范围 |
| [精选岗位库](docs/job-library.md) | 严格评分阈值、跨任务去重、历史评分整理与API |
| [JD 问题排查](docs/jd-click-diagnosis.md) | 前台绘制、点击和岗位身份核验 |

```powershell
python -m pytest -q
npm.cmd --prefix frontend run build
```

**验证记录（2026-11-25）：223 项后端测试通过，TypeScript 检查与 Vite 构建通过。** 离线浏览器夹具覆盖工作台、手动机会添加／编辑、已有岗位线下约面更新、进度分类和精选岗位详情／阈值展示、删除确认／取消／失败保留；本机19个有效去重评分中，3个高于80的岗位已通过本地接口入库，没有重复调用模型。手动进度与删除使用合成数据验证，未修改真实岗位或会话。此前对真实会话标记做过只读核验；这些结果不代表所有 BOSS 页面与真实环境均已覆盖，尚无真实面试卡片样本。

界面另经桌面、768px与390px宽度的七个工作区离线检查，覆盖筛选清空、键盘导航、概览卡倾斜回正及减少动态效果。截图与运行夹具保存在Git忽略的`output/`，未公开个人页面或运行数据。

<a id="privacy"></a>

## 🔐 数据、隐私与运行边界

- **本地保存业务数据。** 简历原件、档案、进度和报告留在本机；Chrome 登录状态由专用浏览器自身维护，不导出网站 Cookie、Token 或认证数据。
- **模型调用有明确边界。** 解析会将简历提取文字发送给配置的服务；复筛会发送 JD 与教育／工作／项目经历。由用户触发，可能产生服务商费用；保存配置、上传原件与同步进度本身不调用模型。
- **求职进度不保存聊天正文。** 只导出公司、岗位及有限系统状态、时间和同步摘要。不会自动交换简历、回复面试或发送消息。
- **不要公开运行数据。** API Key 本地明文保存，不回传前端；分享问题时请移除凭证、简历、浏览器配置、个人消息与其他个人信息。保持服务仅监听 `127.0.0.1`。

<details>
<summary>常见问题</summary>

**为什么提示找不到 BOSS 搜索页？**

首页不是搜索结果页。请在专用 Chrome 手动搜索关键词，再回到 JobPilot 检查页面。求职进度的消息页会在点击同步时自动打开。

**为什么按钮变灰，或者读取中途停止？**

先看任务原因与剩余额度。剩余为零时可在「配置」调整本地上限；保存后刷新额度，不会自动继续任务。遇平台限制请停止，不要连续尝试。

**更新代码后为什么还是旧行为？**

启动器会复用健康服务。请在原启动窗口按 `Ctrl+C` 停止前后端，再运行 `start.bat`；只重新开一个终端可能仍复用旧后端。Chrome 会保留。

**简历“未见查看记录”是否代表 HR 从未打开？**

不代表。首版只读已加载的会话内容，可能没有覆盖更早的查看事件。只有明确系统提示才标为已查看；时间缺失、仅有分组或未给年份时按原文展示，不用同步时间回填。

**可以直接使用扫描版 PDF、旧 DOC，或者把档案当成完整原文吗？**

扫描件暂不支持 OCR；旧 DOC 先转换为 DOCX 或文字版 PDF。档案是模型整理后的结构化信息，可能精简描述，需要人工核对；原件仍保留。

</details>

## 🤝 反馈、致谢与许可

欢迎通过 [Issues](https://github.com/syl07061/JobPilot/issues) 反馈问题和功能建议，或提交聚焦单一问题的 Pull Request。报告问题时注明运行环境、操作步骤和脱敏错误码；改动前可先阅读[架构](docs/architecture.md)与[路线图](docs/roadmap.md)。

早期浏览器与采集架构验证参考了 [BossHunter](https://github.com/shengjidaguai-china/BossHunter)。感谢该项目，以及 FastAPI、Pydantic、SQLAlchemy、React、Vite、pytest 等基础项目。当前主流程采用 JobPilot 独立读取器，历史对照代码不作为运行依赖。

**本仓库尚未添加 LICENSE，项目许可方案待明确。** 第三方依赖及历史参考项目遵循各自许可。
