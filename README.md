<!-- mcp-name: io.github.tanbopiao/knowledge-retriever -->
# knowledge-retriever 检索知识算子包

检索知识算子包：把六篇检索知识线白皮书的算子可迁移部分收编为纯标准库单文件。
Knowledge retrieval operator pack — pure stdlib, single file.

**官方发布页**：<https://www.huodouai.com/whitepaper/knowledge-retriever-whitepaper.html>

## 白皮书来源（互跳）

- [知识检索引擎 KNOWLEDGE-RETRIEVER](https://www.huodouai.com/whitepaper/knowledge-retriever-whitepaper.html)
- [全域知识关联引擎](https://www.huodouai.com/whitepaper/knowledge-association-engine-whitepaper.html)
- [知识图谱构建实录 V4](https://www.huodouai.com/whitepaper/knowledge-graph-construction.html)
- [P1 双通道按需检索引擎](https://www.huodouai.com/whitepaper/p1-dual-channel-indexing-engine-v1.0.html)
- [知识晶格化设计](https://www.huodouai.com/whitepaper/crystal-lattice.html)
- [Octop 知识中枢 P2 进化实录](https://www.huodouai.com/whitepaper/octop-agent-evolution.html)

## 安装

```bash
pip install knowledge-retriever
```

零第三方依赖，纯标准库单文件（`knowledge_retriever.py`，约 520 行）。

## 12 项第一圈算子

| # | 算子 | 说明 |
|---|------|------|
| 1 | 条目模型与落盘 | JSON 索引单文件；晶胞三维晶面指数（元类×命名空间×状态轴） |
| 2 | 全文检索 | 中英混合分词＋匹配度评分；禁编造命中 |
| 3 | 九大元类过滤 | 公理/定理/方法/数据/案例/决策/创意/风险/协议；入库强制带标签 |
| 4 | 标签聚类与关联推荐 | 标签重叠计算 |
| 5 | 索引管理四命令 | index / search / related / tags |
| 6 | 三元组图谱 | SQLite 落库＋8 类多跳查询（stats/predicate/2hop/3hop/ns/type/confidence/entity） |
| 7 | 三维晶格索引 | 元类 × 命名空间 × 时间 |
| 8 | 意图分类器 | 6 类意图关键词加权打分（规则版） |
| 9 | 缺口登记 | 检索全空落盘缺口；重建时生成「待补于」边 |
| 10 | 双通道装配 | 静态内核强制载入＋动态按需＋70% 上限＋装配审计 |
| 11 | 平移复用铁律 | 同 sha 锚定，禁止复制改造（AXIOM-REUSE-NO-REDO-001） |
| 12 | 注册四步校验 | metadata → index → graph → lock，缺一不落账 |

## 用法

```bash
knowledge-retriever add truth.demo.001 "结论：纯标准库路线可行" 决策 kernel.demo --tags 检索,标准库
knowledge-retriever search "标准库 检索"
knowledge-retriever related truth.demo.001
knowledge-retriever tags
knowledge-retriever graph stats            # 图谱规模
knowledge-retriever graph predicate        # 谓词分布
knowledge-retriever graph 2hop 确权于 属于  # 两跳
knowledge-retriever lattice --meta-class 方法
knowledge-retriever classify "图谱规模有多少三元组"
knowledge-retriever gap "体系目前有哪些对外协议"
knowledge-retriever assemble "标准库 检索"
knowledge-retriever register truth.demo.004 "注册四步全通验证" 协议 kernel.demo
knowledge-retriever selftest
```

Python API：

```python
from knowledge_retriever import KnowledgeRetriever
kr = KnowledgeRetriever()
kr.add("t.1", "结论：可行", "决策", "kernel.demo", tags=["检索"])
kr.search("可行")
kr.build_graph()
kr.graph_query("stats")
```

## 诚实边界

- 规则版检索/意图分类非模型级；语义检索为接口占位（预留向量检索对接面）。
- 图谱为 SQLite 规则版，非 DuckDB 原版；DuckDB 可作可选依赖另配。
- Web 服务线（Octop 前端、nginx 反代、统一查询网关）不在包内。
- 落盘位置：`~/.knowledge_retriever/`（可用环境变量 `KNOWLEDGE_RETRIEVER_HOME` 覆盖）。

## 自检

```bash
knowledge-retriever selftest   # 内置 22 例
python tests/test_knowledge_retriever.py  # 单测 20 例
```

## 许可

Apache-2.0

## Skill 封装

仓库根目录带 `SKILL.md`（Agent Skills 格式）：name/description 前言＋用法与输出说明，可直接挂入支持技能的智能体。
