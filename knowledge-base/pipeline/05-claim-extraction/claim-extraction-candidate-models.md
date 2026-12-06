# Claim Extraction — Modelos candidatos

## 1. Desenho experimental oficial A/B/C

- **A:** baseline com evidência científica / uso em trabalhos acadêmicos.
- **B:** open-model da comunidade especializado em claim extraction.
- **C:** modelo customizado para o domínio GLP-1, com treinamento/fine-tuning.

O D2 define os papéis, não os identificadores finais dos modelos. Não atribuir automaticamente um candidato a A/B/C sem validação.

## 2. Modelos candidatos

Os 11 candidatos permanecem em avaliação. O símbolo — indica informação não disponível. As associações bibliográficas seguem a bibliografia consolidada.

| Modelo (Hugging Face) | GitHub | Artigo científico | Validação |
| --- | --- | --- | --- |
| [Babelscape T5](https://huggingface.co/Babelscape/t5-base-summarization-claim-extractor) | [FENICE](https://github.com/Babelscape/FENICE) | Scirè et al. (2024) | TODO |
| [Gemma-7B-APS](https://huggingface.co/google/gemma-7b-aps-it) | — | Hosseini et al. (2024) | TODO |
| [detective-qwen3b](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b) | — | Não identificado | TODO |
| [Principled Intelligence 4B](https://huggingface.co/principled-intelligence/claim-extractor-4B-q-2605) | [Orbitals](https://github.com/Principled-Intelligence/orbitals) | Não identificado | TODO |
| [dongyru Mistral-7B](https://huggingface.co/dongyru/Mistral-7B-Claim-Extractor) | — | Não identificado | TODO |
| [Principled Intelligence 2B](https://huggingface.co/principled-intelligence/claim-extractor-2B-q-2605) | [Orbitals](https://github.com/Principled-Intelligence/orbitals) | Não identificado | TODO |
| [Gemma-2B-APS](https://huggingface.co/google/gemma-2b-aps-it) | — | Hosseini et al. (2024) | TODO |
| [FC-Claim-Det T5](https://huggingface.co/varadhbhatnagar/fc-claim-det-T5-base) | [FC-Claim-Det](https://github.com/varadhbhatnagar/FC-Claim-Det) | Bhatnagar et al. (2022) | TODO |
| [NewsScope-Llama-3.1-8B](https://huggingface.co/nidhipandya/NewsScope-lora) | [NewsScope](https://github.com/nidhip1611/NewsScope) | Pandya (2026) | TODO |
| [SAGESSE-EPFL Mistral-7B](https://huggingface.co/SAGESSE-EPFL/Mistral-7b-claims-extraction) | — | Almerge et al. (2025) | TODO |
| [ClaimPT/BERTimbau](https://huggingface.co/lfcc/bert-claimpt-chunk) | — | Campos et al. (2026) | TODO |

## 3. Implementações de referência adicionais

Implementações sem correspondência direta com os 11 checkpoints da tabela principal.

| Implementação | Artigo associado | Finalidade |
| --- | --- | --- |
| [AVeriTeC-DCE](https://github.com/Tswings/AVeriTeC-DCE) | Deng et al. (2024) | Pipeline document-level multimodelo |
| [FEVERFact](https://github.com/aic-factcheck/claim_extraction) | Ullrich et al. (2025) | Código e métricas de extração |
| [FACT-AI](https://github.com/man-in-deep/FACT-AI) | Inspirado em Claimify — Metropolitansky & Larson (2025) | Implementação comunitária |

## 4. Validação experimental

**Status: TODO**

O protocolo e as dimensões de comparação devem ser definidos em [Claim Extraction Evaluation](claim-extraction-evaluation-metrics.md). A seleção definitiva dos modelos e seu enquadramento em A/B/C dependem da revisão científica e dos testes. Não há contrato de saída definitivo.

## 5. Referências científicas

Consultar [Scientific References](../../literature/literature-scientific-references.md) para os dados bibliográficos completos. A ausência de artigo identificado não demonstra que não exista publicação associada ao modelo.
