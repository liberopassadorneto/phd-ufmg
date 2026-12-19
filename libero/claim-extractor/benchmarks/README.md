# Comparação de extração de claims

Cada pasta de entrada reúne execuções de modelos sobre a mesma transcrição. Para cada modelo, preserve a saída nativa sem alterações em `<entrada>/<modelo>/<execução>/output.*`, acompanhada de `metadata.json`. Use identificadores distintos para novas execuções; não sobrescreva resultados anteriores. Formatos diferentes devem ser preservados, sem convertê-los silenciosamente para o esquema de outro modelo.

## Transcrição `automatic-en`

Entrada: [`inputs/automatic.en.txt`](../inputs/automatic.en.txt). SHA-256: `9880b647a35a54115e4ac4c64a307d36acc73c171008590cf64194e481dba494`. A comparação abaixo é exploratória; contagem de claims e validade do JSON não são medidas de qualidade ou veracidade.

| Modelo | Execução | Claims | Observações |
| --- | --- | ---: | --- |
| [Luimas/claim-extractor-qwen3b](https://huggingface.co/Luimas/claim-extractor-qwen3b) | [2026-12-17](automatic-en/claim-extractor-qwen3b/20261217/) | 8 | JSON válido; 7 de 8 evidências são trechos literais da entrada. |
| [Luimas/claim-extractor-detective-qwen3b](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b) | [2026-12-19, 768 tokens](automatic-en/detective-qwen3b-gguf/20261219-default/) | — | Resposta incompleta no limite publicado; saída bruta preservada. |
| [Luimas/claim-extractor-detective-qwen3b](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b) | [2026-12-19, 2048 tokens](automatic-en/detective-qwen3b-gguf/20261219-2048/) | 5 | JSON válido; 5 de 5 evidências literais; 3 perguntas por claim. Limite de saída ampliado para concluir a resposta. |
| [Luimas/claim-extractor-detective-qwen3b](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b) | [2026-12-19, prompt GLP-1, 2048 tokens](automatic-en/detective-qwen3b-gguf/20261219-glp1-2048/) | 7 | JSON válido; 7 de 7 evidências literais; 3 perguntas por claim. O claim 1 acrescenta a classe GLP-1, não explícita na transcrição. |

Os protocolos diferem: cada modelo usa seu próprio prompt e sua gramática; o Detective usa chat template, temperatura zero e limite de saída diferente. Os resultados não constituem comparação controlada de qualidade.

Para acrescentar modelos, registre a identidade e revisão do checkpoint, hash da entrada, parâmetros efetivos, hardware, versão do runtime, resultado e limitações verificadas. Compare cobertura, evidência e fidelidade por avaliação explícita; nem todos os modelos retornam os mesmos campos.
