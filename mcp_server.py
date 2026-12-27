#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""knowledge-retriever MCP stdio 服务入口（纯标准库，零依赖）

把知识检索算子包的只读能力暴露为 MCP 工具，协议实现为最小 JSON-RPC 2.0
stdio 循环（initialize / tools/list / tools/call / ping），不引入 mcp SDK，
维持「纯标准库、零依赖、不新增服务进程」的轻量化铁律。

只读边界：本入口只暴露检索与统计查询；入库/图谱写路径请通过库 API
（KnowledgeRetriever.add 等）在受控环境使用。

用法（MCP 客户端配置）：
  {
    "mcpServers": {
      "knowledge-retriever": {"command": "knowledge-retriever-mcp"}
    }
  }
或安装后直接运行：
  knowledge-retriever-mcp
"""
import json
import sys

from knowledge_retriever import META_CLASSES, KnowledgeRetriever

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "knowledge-retriever", "version": "1.0.0"}

_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "检索关键词（字面命中打分，非语义）"},
        "meta_class": {"type": "string", "enum": list(META_CLASSES),
                       "description": "九大元类过滤：公理/定理/方法/数据/案例/决策/创意/风险/协议"},
        "namespace": {"type": "string", "description": "命名空间前缀过滤"},
        "min_confidence": {"type": "number", "description": "最低置信度，默认 0.0"},
        "limit": {"type": "integer", "description": "返回条数，默认 10"},
    },
    "required": ["query"],
}

_EMPTY_SCHEMA = {"type": "object", "properties": {}}

TOOLS = [
    {"name": "kr_search",
     "description": "知识全文检索：关键词打分 + 元类/命名空间/置信度过滤（禁编造命中，只返回真实条目）",
     "inputSchema": _SEARCH_SCHEMA},
    {"name": "kr_stats",
     "description": "知识库统计：条目总数、九大元类分布、命名空间分布",
     "inputSchema": _EMPTY_SCHEMA},
    {"name": "kr_list_meta_classes",
     "description": "列出九大元类与置信度等级（静态说明）",
     "inputSchema": _EMPTY_SCHEMA},
]


def _run(tool, args):
    if tool == "kr_search":
        query = args.get("query", "")
        if not query.strip():
            return "缺少必填参数: query", True
        kr = KnowledgeRetriever()
        results = kr.search(
            query,
            meta_class=args.get("meta_class"),
            namespace=args.get("namespace"),
            min_confidence=float(args.get("min_confidence") or 0.0),
            limit=int(args.get("limit") or 10),
        )
        return json.dumps({"query": query, "count": len(results), "results": results},
                          ensure_ascii=False), False
    if tool == "kr_stats":
        kr = KnowledgeRetriever()
        entries = kr.entries
        by_class, by_ns = {}, {}
        for e in entries:
            by_class[e.get("meta_class", "?")] = by_class.get(e.get("meta_class", "?"), 0) + 1
            by_ns[e.get("namespace", "?")] = by_ns.get(e.get("namespace", "?"), 0) + 1
        return json.dumps({"total": len(entries), "by_meta_class": by_class,
                           "by_namespace": by_ns}, ensure_ascii=False), False
    if tool == "kr_list_meta_classes":
        return json.dumps({"meta_classes": list(META_CLASSES),
                           "confidence_levels": {"S": 0.95, "A": 0.85, "B": 0.70, "C": 0.40}},
                          ensure_ascii=False), False
    return "unknown tool: %s" % tool, True


def _handle(msg):
    """处理一条 JSON-RPC 请求；通知返回 None。"""
    method = msg.get("method", "")
    mid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        version = params.get("protocolVersion", PROTOCOL_VERSION)
        return _ok(mid, {
            "protocolVersion": version if str(version).startswith("2024-") else PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": TOOLS})
    if method == "tools/call":
        text, is_error = _run(params.get("name", ""), params.get("arguments") or {})
        return _ok(mid, {"content": [{"type": "text", "text": text}], "isError": is_error})
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": "method not found: %s" % method}}
    return None


def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    """stdio 主循环：每行一条 JSON-RPC 消息，响应单行 JSON 写回 stdout。"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = _handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
