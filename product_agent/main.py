"""
全链路产品迭代决策 Agent — Backend
舆情嗅探 → 竞品分析 → PRD 生成 → Jira 推送
"""
import asyncio
import json
import os
from datetime import datetime
from pathlib import Path

import anthropic
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

# ─── App Setup ────────────────────────────────────────────────────────────────
app = FastAPI(title="全链路产品迭代决策 Agent")
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

WEB_SEARCH_TOOL = [{"type": "web_search_20250305", "name": "web_search"}]
MODEL = "claude-sonnet-4-20250514"

# ─── Agent Prompts ─────────────────────────────────────────────────────────────
AGENTS = {
    "sentiment": {
        "name": "舆情嗅探 Agent",
        "icon": "📡",
        "system": """你是专业的「舆情嗅探 Agent」，专注从海量信息中提炼产品洞察。

核心任务：
1. 深度分析用户提供的原始反馈数据
2. 联网搜索：竞品应用商店评价、Reddit/Twitter/知乎/微博讨论、行业论坛投诉
3. 识别「长尾痛点」——出现频率不高但情感强度大、易导致用户流失的需求
4. 关注竞品获得好评的差异化功能

严格按以下 Markdown 格式输出：
## 🔍 数据采集范围
（简述搜索来源）

## 😤 核心痛点矩阵
| # | 痛点描述 | 影响群体 | 情感强度 | 出现频率 | 代表性引语 |
|---|---------|---------|---------|---------|----------|
（至少 5 条）

## 🎯 用户流失信号
（用户转向竞品的核心原因，3条）

## ⚡ 竞品差异化亮点
（竞品近期获得正面反馈的功能，3条）

## 📊 痛点热力总结
（2-3句话的综合判断）""",
        "user": """【待分析产品】{product}
【监控竞品】{competitors}

【用户原始反馈样本】
{feedback}

请搜索该产品及竞品的最新用户评价（重点：近3个月），系统提炼用户痛点。""",
    },

    "analysis": {
        "name": "竞品分析 Agent",
        "icon": "🧠",
        "system": """你是「竞品分析 Agent」，擅长长链因果推理和竞争战略分析。

核心任务：
1. 联网搜索竞品官方 Changelog、产品博客、AppStore 版本历史（近 6 个月）
2. 将用户痛点清单与竞品近期动作进行逐条交叉比对
3. 通过明确的推理链，推导出自身产品的功能迭代优先级
4. 量化「用户价值」与「竞争紧迫度」，生成优先级矩阵

推理格式要求（Chain of Thought）：
每个功能结论必须展示：观察 → 用户需求映射 → 竞品覆盖情况 → 机会判断 → 优先级评定

严格按以下格式输出：
## 🕵️ 竞品近期动作摘要
（各竞品关键更新，逐条）

## 🔗 交叉分析矩阵
| 用户痛点 | 自身现状 | 竞品A覆盖 | 竞品B覆盖 | 缺口判断 |
|---------|---------|---------|---------|---------|

## 🧩 推理链：功能迭代优先级
（TOP 5，每条附完整推理过程）

### 第1优先：[功能名]
**推理过程**：...
**用户价值**：X/10 | **竞争紧迫度**：X/10 | **综合评分**：X/10

（以此类推第2-5优先级）

## 📌 战略建议摘要""",
        "user": """【产品】{product} | 【竞品】{competitors}

【舆情 Agent 输出的痛点清单】
{pain_points}

请搜索竞品近6个月更新记录，进行深度交叉分析，输出功能优先级。""",
    },

    "pm": {
        "name": "产品经理 Agent",
        "icon": "📋",
        "system": """你是资深「产品经理 Agent」，输出符合行业标准的 PRD 文档。

为优先级 TOP 2 功能各生成完整 PRD，每份包含：
1. **功能概述**：一句话定义 + 战略背景 + 成功指标（OKR）
2. **目标用户画像**：主要/次要用户角色，各含使用场景
3. **用户故事**：As a [角色], I want [功能], so that [价值]（至少3条）
4. **验收标准（AC）**：Given/When/Then 格式，每功能至少4条
5. **核心流程图**：Mermaid flowchart/stateDiagram 语法
6. **非功能需求**：性能基线、安全要求、兼容性、埋点
7. **Jira 子任务拆解**：史诗→故事→任务层级

---文档末尾附 Jira Push JSON（严格 JSON 格式，无其他文字）---

```json
{
  "project": "PRODUCT",
  "epic": {
    "title": "...",
    "description": "...",
    "priority": "High"
  },
  "stories": [
    {
      "title": "...",
      "type": "Story",
      "story_points": 5,
      "priority": "High",
      "acceptance_criteria": ["...", "..."],
      "subtasks": ["...", "..."]
    }
  ]
}
```""",
        "user": """【产品】{product}

【分析 Agent 输出的功能优先级】
{priorities}

请为 TOP 2 功能生成完整专业 PRD，含 Mermaid 流程图和 Jira JSON。""",
    },
}


# ─── WebSocket Message Helper ─────────────────────────────────────────────────
async def ws_send(ws: WebSocket, msg_type: str, agent: str, content: str, **extra):
    payload = {"type": msg_type, "agent": agent, "content": content}
    payload.update(extra)
    await ws.send_text(json.dumps(payload, ensure_ascii=False))


# ─── Core Agent Executor ──────────────────────────────────────────────────────
async def run_agent(
    ws: WebSocket,
    agent_id: str,
    system: str,
    user_msg: str,
    use_search: bool = True,
) -> str:
    """Stream agent output to WebSocket, return full text."""
    client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))

    kwargs: dict = dict(
        model=MODEL,
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    )
    if use_search:
        kwargs["tools"] = WEB_SEARCH_TOOL

    full_text = ""
    search_count = 0

    async with client.messages.stream(**kwargs) as stream:
        async for event in stream:
            etype = getattr(event, "type", "")

            if etype == "content_block_start":
                cb = getattr(event, "content_block", None)
                if cb and getattr(cb, "type", "") == "tool_use":
                    search_count += 1
                    await ws_send(ws, "searching", agent_id,
                                  f"🔍 第{search_count}次联网搜索中…")

            elif etype == "content_block_delta":
                delta = getattr(event, "delta", None)
                if delta and getattr(delta, "type", "") == "text_delta":
                    chunk = delta.text
                    full_text += chunk
                    await ws_send(ws, "stream", agent_id, chunk)

    return full_text


# ─── Main Pipeline ────────────────────────────────────────────────────────────
async def run_pipeline(ws: WebSocket, product: str, competitors: str, feedback: str):
    # ── Stage 1: Sentiment ──────────────────────────────────────────────────
    await ws_send(ws, "agent_start", "sentiment", AGENTS["sentiment"]["name"])
    pain_points = await run_agent(
        ws, "sentiment",
        AGENTS["sentiment"]["system"],
        AGENTS["sentiment"]["user"].format(
            product=product, competitors=competitors, feedback=feedback
        ),
        use_search=True,
    )
    await ws_send(ws, "agent_done", "sentiment", "")

    # ── Stage 2: Analysis ───────────────────────────────────────────────────
    await ws_send(ws, "agent_start", "analysis", AGENTS["analysis"]["name"])
    priorities = await run_agent(
        ws, "analysis",
        AGENTS["analysis"]["system"],
        AGENTS["analysis"]["user"].format(
            product=product, competitors=competitors, pain_points=pain_points
        ),
        use_search=True,
    )
    await ws_send(ws, "agent_done", "analysis", "")

    # ── Stage 3: PM / PRD ───────────────────────────────────────────────────
    await ws_send(ws, "agent_start", "pm", AGENTS["pm"]["name"])
    prd = await run_agent(
        ws, "pm",
        AGENTS["pm"]["system"],
        AGENTS["pm"]["user"].format(product=product, priorities=priorities),
        use_search=False,
    )
    await ws_send(ws, "agent_done", "pm", "")

    # ── Stage 4: Mock Jira Push ─────────────────────────────────────────────
    ticket_id = f"PRD-{datetime.now().strftime('%Y%m%d-%H%M')}"
    jira_url = f"https://your-jira.atlassian.net/browse/{ticket_id}"
    await ws_send(ws, "jira_push", "system", ticket_id, url=jira_url)
    await ws_send(ws, "complete", "system", "")


# ─── WebSocket Endpoint ───────────────────────────────────────────────────────
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        data = await ws.receive_json()
        product = data.get("product", "未命名产品").strip()
        competitors = ", ".join(
            c.strip() for c in data.get("competitors", []) if c.strip()
        )
        feedback = data.get("feedback", "").strip()

        if not product:
            await ws_send(ws, "error", "system", "请填写产品名称")
            return

        await run_pipeline(ws, product, competitors, feedback)

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await ws_send(ws, "error", "system", f"运行错误: {exc}")
        except Exception:
            pass


# ─── HTML Route ───────────────────────────────────────────────────────────────
@app.get("/")
async def root():
    html_path = STATIC / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
