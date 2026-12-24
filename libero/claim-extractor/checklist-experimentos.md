# Checklist de modelos executados

Este checklist registra as execuções preservadas no repositório. Os IDs correspondem ao [catálogo de modelos](claim-extractors-catalogo-e-protocolos.md). A entrada das execuções abaixo é a [transcrição em inglês](inputs/automatic.en.txt).

- [x] **03 — [Luimas Claim Extractor Qwen 3B](https://huggingface.co/Luimas/claim-extractor-qwen3b)**
  - 2026-12-17: 8 claims. [Output](benchmarks/automatic-en/claim-extractor-qwen3b/20261217/output.json) · [Metadados](benchmarks/automatic-en/claim-extractor-qwen3b/20261217/metadata.json).
  - 7 das 8 evidências são trechos literais da transcrição.
- [x] **E03 — [Detective Qwen 3B](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b)**
  - 2026-12-19, prompt original, limite de 768 tokens: resposta incompleta. [Output bruto](benchmarks/automatic-en/detective-qwen3b-gguf/20261219-default/output.raw) · [Metadados](benchmarks/automatic-en/detective-qwen3b-gguf/20261219-default/metadata.json).
  - 2026-12-19, prompt original, limite de 2048 tokens: 5 claims. [Output](benchmarks/automatic-en/detective-qwen3b-gguf/20261219-2048/output.json) · [Metadados](benchmarks/automatic-en/detective-qwen3b-gguf/20261219-2048/metadata.json).
  - 2026-12-19, prompt adaptado ao contexto de GLP-1, limite de 2048 tokens: 7 claims. [Output](benchmarks/automatic-en/detective-qwen3b-gguf/20261219-glp1-2048/output.json) · [Metadados](benchmarks/automatic-en/detective-qwen3b-gguf/20261219-glp1-2048/metadata.json). Um claim acrescenta a classificação GLP-1, que não está explícita na transcrição.

Para detalhes e limitações da comparação, consulte o [registro dos benchmarks](benchmarks/README.md). Marcar um modelo como executado indica que há resultado registrado; isso não avalia sua qualidade.
