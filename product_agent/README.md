# 🤖 全链路产品迭代决策 Agent

> SaaS/电商产品团队的 AI 驱动需求闭环系统：从海量用户反馈 → 标准化 PRD → Jira 推送

---

## 架构概览

```
用户输入（产品 + 竞品 + 反馈样本）
         │
         ▼ WebSocket 实时推流
┌─────────────────────────────────────┐
│          FastAPI Backend            │
│                                     │
│  Stage 1: 舆情嗅探 Agent  📡        │
│    ├─ 联网搜索用户评价/社媒讨论       │
│    └─ 输出：结构化痛点矩阵            │
│              │                      │
│              ▼                      │
│  Stage 2: 竞品分析 Agent  🧠        │
│    ├─ 搜索竞品 Changelog/公告        │
│    ├─ 交叉比对痛点 × 竞品覆盖        │
│    └─ 输出：功能优先级 TOP5          │
│              │                      │
│  Stage 3: 产品经理 Agent  📋        │
│    ├─ 生成 TOP2 功能完整 PRD         │
│    ├─ 用户故事 + 验收标准(AC)        │
│    ├─ Mermaid 逻辑流程图             │
│    └─ Jira JSON 子任务拆解           │
│              │                      │
│  Stage 4: Jira 推送  🎯             │
└─────────────────────────────────────┘
```

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI + WebSocket |
| AI 引擎 | Anthropic Claude claude-sonnet-4-20250514 |
| 联网搜索 | Anthropic Web Search Tool (内置) |
| 前端 | 原生 HTML/CSS/JS + WebSocket |
| Markdown渲染 | marked.js (CDN) |

## 快速开始

### 1. 配置环境
```bash
cd product_agent
cp .env.example .env
# 编辑 .env，填入你的 ANTHROPIC_API_KEY
```

### 2. 安装依赖
```bash
pip install -r requirements.txt
```

### 3. 启动
```bash
# 方式 A：一键脚本
chmod +x start.sh && ./start.sh

# 方式 B：直接运行
python main.py
```

### 4. 访问
打开浏览器访问 [http://localhost:8000](http://localhost:8000)

## 使用说明

1. **产品名称**：填入你的产品名（如 "Notion"、"飞书文档"）
2. **监控竞品**：逗号分隔（如 "Confluence, ClickUp, Jira"）
3. **用户反馈样本**：可粘贴客服工单、应用商店评论、社区讨论等（留空则 Agent 自动联网采集）
4. 点击 **启动 Agent 流水线**，实时观看三个 Agent 协同工作
5. 每个 Agent 完成后，点击 **"渲染"** 按钮查看格式化的 Markdown 输出
6. 最终 PRD 草案和 Jira 推送摘要将自动生成

## 接入真实 Jira

在 `main.py` 中替换 Mock Jira Push 部分：

```python
# 在 run_pipeline 末尾，替换 mock 逻辑
import requests
from requests.auth import HTTPBasicAuth

def push_to_jira(jira_data: dict):
    base_url = os.environ.get("JIRA_BASE_URL")
    auth = HTTPBasicAuth(
        os.environ.get("JIRA_EMAIL"),
        os.environ.get("JIRA_API_TOKEN")
    )
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    
    for story in jira_data.get("stories", []):
        payload = {
            "fields": {
                "project": {"key": os.environ.get("JIRA_PROJECT_KEY", "PROD")},
                "summary": story["title"],
                "description": {"type": "doc", "version": 1, "content": [
                    {"type": "paragraph", "content": [{"type": "text", "text": story.get("description", "")}]}
                ]},
                "issuetype": {"name": story["type"]},
                "priority": {"name": story["priority"]},
                "story_points": story.get("story_points", 3),
            }
        }
        r = requests.post(f"{base_url}/rest/api/3/issue", json=payload, headers=headers, auth=auth)
        r.raise_for_status()
```

## 扩展方向

- **并联执行**：舆情嗅探中，多竞品搜索可用 `asyncio.gather()` 并行化
- **持久化**：接入 Redis/PostgreSQL 保存历史分析记录
- **Slack 通知**：Agent 完成后推送到 Slack/飞书 Channel
- **定时任务**：配合 APScheduler 实现竞品监控自动化巡检
- **RAG 增强**：接入内部知识库（历史 PRD、设计文档），提升 PRD 质量

## 文件结构

```
product_agent/
├── main.py          # FastAPI 主文件 + 3 Agent 流水线
├── static/
│   └── index.html   # 前端（WebSocket + 实时流式 UI）
├── requirements.txt
├── .env.example     # 环境变量模板
├── start.sh         # 一键启动脚本
└── README.md
```
