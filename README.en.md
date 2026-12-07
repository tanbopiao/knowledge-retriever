# knowledge-retriever

[中文](README.md) | English

Knowledge retrieval operator pack — pure stdlib, single file.

**Official release page**: <https://www.huodouai.com/whitepaper/knowledge-retriever-whitepaper.html>

## Whitepaper sources (cross-links)

- [Knowledge Retrieval Engine KNOWLEDGE-RETRIEVER](https://www.huodouai.com/whitepaper/knowledge-retriever-whitepaper.html)
- [Global Knowledge Association Engine](https://www.huodouai.com/whitepaper/knowledge-association-engine-whitepaper.html)
- [Knowledge Graph Construction Log V4](https://www.huodouai.com/whitepaper/knowledge-graph-construction.html)
- [P1 Dual-Channel On-Demand Retrieval Engine](https://www.huodouai.com/whitepaper/p1-dual-channel-indexing-engine-v1.0.html)
- [Knowledge Crystallization Design](https://www.huodouai.com/whitepaper/crystal-lattice.html)
- [Octop Knowledge Hub P2 Evolution Log](https://www.huodouai.com/whitepaper/octop-agent-evolution.html)

## Installation

```bash
pip install knowledge-retriever
```

Zero third-party dependencies: two pure-stdlib modules (`knowledge_retriever.py`, ~520 lines, plus `rag_governance.py`, ~420 lines).

## 12 first-circle operators (knowledge_retriever)

| # | Operator | Description |
|---|----------|-------------|
| 1 | Entry model and persistence | Single-file JSON index; unit-cell 3D facet indices (meta-class × namespace × state axes) |
| 2 | Full-text search | Mixed Chinese-English tokenization + match scoring; fabricated hits are forbidden |
| 3 | Nine meta-class filter | Axiom / Theorem / Method / Data / Case / Decision / Idea / Risk / Protocol; tags mandatory on entry |
| 4 | Tag clustering and related recommendations | Tag overlap computation |
| 5 | Four index-management commands | index / search / related / tags |
| 6 | Triple graph | SQLite persistence + 8 multi-hop query types (stats/predicate/2hop/3hop/ns/type/confidence/entity) |
| 7 | 3D lattice index | Meta-class × namespace × time |
| 8 | Intent classifier | 6-class intent keyword weighted scoring (rule-based) |
| 9 | Gap registration | Persist gaps when search returns empty; "pending-fill" edges generated on rebuild |
| 10 | Dual-channel assembly | Static kernel force-loaded + dynamic on-demand + 70% cap + assembly audit |
| 11 | Translation-reuse iron rule | Same-sha anchoring; copy-and-modify is forbidden (AXIOM-REUSE-NO-REDO-001) |
| 12 | Four-step registration check | metadata → index → graph → lock; any missing step aborts registration |

## Usage (knowledge_retriever CLI)

```bash
knowledge-retriever add truth.demo.001 "结论：纯标准库路线可行" 决策 kernel.demo --tags 检索,标准库
knowledge-retriever search "标准库 检索"
knowledge-retriever related truth.demo.001
knowledge-retriever tags
knowledge-retriever graph stats            # graph size
knowledge-retriever graph predicate        # predicate distribution
knowledge-retriever graph 2hop 确权于 属于  # two hops (predicate names kept in Chinese)
knowledge-retriever lattice --meta-class 方法
knowledge-retriever classify "图谱规模有多少三元组"
knowledge-retriever gap "体系目前有哪些对外协议"
knowledge-retriever assemble "标准库 检索"
knowledge-retriever register truth.demo.004 "注册四步全通验证" 协议 kernel.demo
knowledge-retriever selftest
```

Note: command arguments in the examples above keep their original Chinese sample values (e.g. `"结论：纯标准库路线可行"` = "Conclusion: the pure-stdlib route is feasible", meta-class `决策` = Decision, predicate names `确权于`/`属于` = "is-conferred-by"/"belongs-to", tags `检索,标准库` = retrieval, stdlib).

## 9 first-circle operators (rag_governance, added in 0.2.0)

Collected from the in-house whitepaper "RAG Vertical-Domain Retrieval Failure · Full-Chain Adaptation Governance Whitepaper" V1.0 ([official page](https://www.huodouai.com/whitepaper/rag-whitepaper.html)).

```bash
rag-governance selftest   # 22 built-in cases
rag-governance version
```

| # | Operator | Description |
|---|----------|-------------|
| 1 | DomainLexicon | Domain lexicon: synonym/abbreviation normalization + longest-match protection for proper nouns |
| 2 | rrf_fuse | Reciprocal Rank Fusion (Dense path left as an interface placeholder) |
| 3 | BM25Index | Sparse recall: inverted index + rule-based BM25 (k1=1.5, b=0.75) |
| 4 | entity_hard_filter | Entity hard filter: drop results missing core entities |
| 5 | soft_rerank | Rule-based soft rerank: entity hit × 0.6 + confidence × 0.4 |
| 6 | DisambiguationStore | Domain disambiguation store: returns None when a tag is missing, never guesses |
| 7 | CitationGuard | Citation guard: no citation ⇒ "no-citation, output forbidden"; rule-based term comparison |
| 8 | GovernanceMonitor + DegradationGate | Three-metric monitoring + degradation state machine (normal→degraded→strict) |
| 9 | PROFILES / select_profile | Three-tier selector fast/standard/deep; unknown tier raises an error |

Python API:

```python
from rag_governance import DomainLexicon, CitationGuard, select_profile
lex = DomainLexicon({"知识图谱": ["KG"]})
lex.normalize("KG")            # -> 知识图谱 (i.e. "knowledge graph")
guard = CitationGuard()
guard.validate("结论 [src: d1]", ["d1"])   # -> {"ok": True, ...}
select_profile("standard")
```

## Python API (knowledge_retriever)

```python
from knowledge_retriever import KnowledgeRetriever
kr = KnowledgeRetriever()
kr.add("t.1", "结论：可行", "决策", "kernel.demo", tags=["检索"])
kr.search("可行")
kr.build_graph()
kr.graph_query("stats")
```

Note: sample values in the code above keep their original Chinese form (`"结论：可行"` = "Conclusion: feasible", meta-class `"决策"` = Decision, tag `"检索"` = retrieval).

## Honest boundaries

- Rule-based search/intent classification is not model-grade; semantic search is an interface placeholder (a vector-retrieval integration surface is reserved).
- rag_governance is likewise rule-based: lexicon expansion / disambiguation / term comparison are not model-grade semantic capabilities; Dense vector recall and Cross-Encoder reranking are interface placeholders only (second circle) — recall quality is never faked.
- The graph is a rule-based SQLite version, not the original DuckDB version; DuckDB can be added as an optional dependency separately.
- The web-service line (Octop frontend, nginx reverse proxy, unified query gateway) is not included in this pack.
- Persistence location: `~/.knowledge_retriever/` (overridable via the `KNOWLEDGE_RETRIEVER_HOME` environment variable).

## Self-test

```bash
knowledge-retriever selftest   # 22 built-in cases
rag-governance selftest        # 22 built-in cases (added in 0.2.0)
python -m unittest discover tests  # 42 unit tests (20 + 22)
```

## License

Apache-2.0

## Skill packaging

The repository root ships a `SKILL.md` (Agent Skills format): name/description front matter plus usage and output notes, ready to mount into any agent that supports skills.

<!-- PORTAL:START (auto portal links, do not remove) -->

---

<p align="center">🧩 <a href="https://www.modelscope.cn/profile/zongyuanroot">ModelScope profile</a></p>
<!-- PORTAL:END -->
