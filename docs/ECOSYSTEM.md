# Document intelligence landscape

The upstream descriptions below identify where each project concentrates its engineering effort. The DocuMind column proposes a way to work alongside it. This is a product judgment, without comparative latency or quality measurements.

| Project | Upstream focus | Practical boundary for DocuMind |
| --- | --- | --- |
| [RAGFlow](https://github.com/infiniflow/ragflow) | Integrated RAG and context infrastructure | Export document/page identifiers and evaluate retrieval off-platform. |
| [Haystack](https://github.com/deepset-ai/haystack) | Configurable retrieval and generation pipelines | Score a component's ordered output without adopting its orchestration layer. |
| [LlamaIndex](https://github.com/run-llama/llama_index) | Document processing and AI applications | Map node metadata to stable physical pages. |
| [LangChain](https://github.com/langchain-ai/langchain) | Model and agent application framework | Test a retriever before adding agent planning. |
| [Dify](https://github.com/langgenius/dify) | Workflow authoring, RAG and model integrations | Provide a small external acceptance fixture for workflow revisions. |
| [Docling](https://github.com/docling-project/docling) | Document conversion for AI | Evaluate a future parser adapter for page fidelity before enabling OCR. |
| [Unstructured](https://github.com/Unstructured-IO/unstructured) | Document partitioning and ETL | Retain source-page metadata at the conversion boundary. |
| [Ragas](https://github.com/vibrantlabsai/ragas) | LLM application evaluation | Supply page-level evidence before performing answer-level evaluation. |
| [DeepEval](https://github.com/confident-ai/deepeval) | LLM testing and evaluation | Use deterministic page regressions as a cheap first test. |
| [Phoenix](https://github.com/Arize-ai/phoenix) | AI observability and evaluation | Attach case IDs and retrieval results to traces when a deployment warrants it. |
| [Open WebUI](https://github.com/open-webui/open-webui) | User interface for local and hosted models | Keep the reference UI focused on evidence inspection. |

A developer deciding whether to ship a parser or ranker change can use one frozen input, one ranked-page export and an ordinary diff. That workflow is feasible today. It requires no paid model, service account or shared tracing system. The small corpus limits its predictive value. Demand, adoption and willingness to pay remain unmeasured. A credible next validation is an independent contributor reproducing a retrieval regression with their own system.

Update, 2026-12-12: the evaluator is now packaged as [pagegold](../eval/README.md). Adapters for LangChain, LlamaIndex and Haystack result objects exist but are untested against installed versions of those frameworks; see [measured versus theoretical integrations](../eval/INTEGRATIONS.md).
