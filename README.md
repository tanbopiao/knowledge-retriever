<!-- mcp-name: io.github.tanbopiao/knowledge-retriever -->
# knowledge-retriever 检索知识算子包

[中文](README.md) | English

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

零第三方依赖，纯标准库双模块（`knowledge_retriever.py` 约 520 行＋`rag_governance.py` 约 420 行）。


## Agent 一键接入

给智能体/Agent 用的最短路径：

```bash
# 1. 安装
pip install knowledge-retriever

# 2. 验证（从源码克隆本仓后）
# 见 README 快速开始
```

完整自装手册（环境确认 → 安装 → 接入方式 → 验证 → 常见问题）见 **[docs/agent-setup.md](docs/agent-setup.md)**；何时用哪个组件见根目录 `SKILL.md`。
## 12 项第一圈算子（knowledge_retriever）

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

## 用法（knowledge_retriever CLI）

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

## 9 项第一圈算子（rag_governance，0.2.0 新增）

收编自体系自有白皮书《RAG 垂直领域检索失效 · 全链路适配治理白皮书》V1.0（[官方页](https://www.huodouai.com/whitepaper/rag-whitepaper.html)）。

```bash
rag-governance selftest   # 内置 22 例
rag-governance version
```

| # | 算子 | 说明 |
|---|------|------|
| 1 | DomainLexicon | 行业词典：同义/缩写归一＋专名最大匹配保护 |
| 2 | rrf_fuse | RRF 倒数排名融合（Dense 路留接口占位） |
| 3 | BM25Index | Sparse 召回：倒排＋BM25 规则版（k1=1.5, b=0.75） |
| 4 | entity_hard_filter | 实体硬过滤：核心实体不命中即丢弃 |
| 5 | soft_rerank | 规则版软重排：实体命中×0.6＋置信×0.4 |
| 6 | DisambiguationStore | 领域消歧库：缺标签返回 None 不猜 |
| 7 | CitationGuard | 引用护栏：无引用＝「无引用_禁输出」；术语比对规则版 |
| 8 | GovernanceMonitor＋DegradationGate | 三指标监控＋降级状态机（normal→degraded→strict） |
| 9 | PROFILES / select_profile | 三档选型器 fast/standard/deep，未知档报错 |

Python API：

```python
from rag_governance import DomainLexicon, CitationGuard, select_profile
lex = DomainLexicon({"知识图谱": ["KG"]})
lex.normalize("KG")            # -> 知识图谱
guard = CitationGuard()
guard.validate("结论 [src: d1]", ["d1"])   # -> {"ok": True, ...}
select_profile("standard")
```

## Python API（knowledge_retriever）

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
- rag_governance 同为规则版：词典扩展/消歧/术语比对非模型级语义能力；Dense 向量召回与 Cross-Encoder 精排仅留接口占位（第二圈），不伪造召回质量。
- 图谱为 SQLite 规则版，非 DuckDB 原版；DuckDB 可作可选依赖另配。
- Web 服务线（Octop 前端、nginx 反代、统一查询网关）不在包内。
- 落盘位置：`~/.knowledge_retriever/`（可用环境变量 `KNOWLEDGE_RETRIEVER_HOME` 覆盖）。

## 自检

```bash
knowledge-retriever selftest   # 内置 22 例
rag-governance selftest        # 内置 22 例（0.2.0 新增）
python -m unittest discover tests  # 单测 42 例（20＋22）
```

## 许可

Apache-2.0

## Skill 封装

仓库根目录带 `SKILL.md`（Agent Skills 格式）：name/description 前言＋用法与输出说明，可直接挂入支持技能的智能体。

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">魔搭 · ModelScope 作品页</a></p>
<!-- PORTAL:END -->


## Contact / 联系

- Email: [195162494@qq.com](mailto:195162494@qq.com)
- Website / 官网: [huodouai.com](https://www.huodouai.com)


## FAQ

**What is knowledge-retriever?**
knowledge-retriever 检索知识算子包 (knowledge-retriever) — 检索知识算子包：把六篇检索知识线白皮书的算子可迁移部分收编为纯标准库单文件。 Knowledge retrieval operator pack — pure stdlib, single file.. It is an original work of the tanbopiao preservation network, aligned with the network's curation standard and actively maintained.

**Who maintains this repository?**
The [tanbopiao preservation network](https://github.com/tanbopiao) — maintainer site: [huodouai.com](https://huodouai.com).

**Is this part of a larger network?**
Yes. It belongs to the [tanbopiao preservation network](https://github.com/tanbopiao), whose curation standard this repository follows; see [huodouai.com](https://huodouai.com) for the maintainer site.
