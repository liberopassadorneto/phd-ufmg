# Ranking de claim extractors — transcrições de saúde / GLP-1

## Ranking por grupo

### Grupo 1 — CSI — identificação de spans

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 02 | ClaimPT Sentence | 70 | [Card](https://huggingface.co/lfcc/bert-claimpt-sent) | [GitHub](https://github.com/LIAAD/ClaimPT) | [arXiv](https://arxiv.org/abs/2601.19490) |
| 2 | E06 | ClaimPT Chunk | 70 | [Card](https://huggingface.co/lfcc/bert-claimpt-chunk) | [GitHub](https://github.com/LIAAD/ClaimPT) | [arXiv](https://arxiv.org/abs/2601.19490) |
| 3 | 38 | DABERTA / CURT | 61 | — | [GitHub](https://github.com/LCS2-IIITD/DABERTA-EMNLP-2022) | [Artigo](https://aclanthology.org/2022.emnlp-main.525/) |
| 4 | 09 | X-CLAIM mDeBERTa | 56 | — | [GitHub](https://github.com/mbzuai-nlp/x-claim) | [Artigo](https://aclanthology.org/2023.emnlp-main.236/) |
| 5 | 10 | X-CLAIM XLM-R | 56 | — | [GitHub](https://github.com/mbzuai-nlp/x-claim) | [Artigo](https://aclanthology.org/2023.emnlp-main.236/) |
| 6 | 11 | X-CLAIM mBERT | 56 | — | [GitHub](https://github.com/mbzuai-nlp/x-claim) | [Artigo](https://aclanthology.org/2023.emnlp-main.236/) |

### Grupo 2 — CSI — detecção e classificação de sentenças

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 35 | VeritaResearch BERT | 48 | — | [GitHub](https://github.com/VeritaResearch/claim-extraction) | [Artigo](https://aclanthology.org/2025.fever-1.6/) |
| 2 | 36 | VeritaResearch ModernBERT | 48 | — | [GitHub](https://github.com/VeritaResearch/claim-extraction) | [Artigo](https://aclanthology.org/2025.fever-1.6/) |
| 3 | 37 | VeritaResearch Llama 3.2 1B | 48 | — | [GitHub](https://github.com/VeritaResearch/claim-extraction) | [Artigo](https://aclanthology.org/2025.fever-1.6/) |
| 4 | 26 | ClaimGuard DistilBERT | 35 | [Card](https://huggingface.co/ClaimGuard/distilbert-finetuned-claim-extraction) | — | — |
| 5 | 25 | AkCh12 DeBERTa | 33 | [Card](https://huggingface.co/AkCh12/claim-extractor-deberta-v3) | — | — |

### Grupo 3 — Atomic Claim Extraction — modelos e checkpoints

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 03 | Luimas Claim Extractor Qwen 3B | 74 | [Card](https://huggingface.co/Luimas/claim-extractor-qwen3b) | — | — |
| 2 | E03 | Detective Qwen 3B | 74 | [Card](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b) | — | — |
| 3 | E01 | Gemma 2B APS | 70 | [Card](https://huggingface.co/google/gemma-2b-aps-it) | — | [arXiv](https://arxiv.org/abs/2406.19803) |
| 4 | 04 | Propositionizer mT5-Small | 70 | [Card](https://huggingface.co/liliplanet/propositionizer-mt5-small) | — | — |
| 5 | 19 | StanceMining Qwen3 0.6B EZStance | 70 | [Card](https://huggingface.co/bendavidsteel/Qwen3-0.6B-claim-extraction-ezstance) | [GitHub](https://github.com/bendavidsteel/stancemining) | [Artigo](https://aclanthology.org/2025.ijcnlp-demo.8/) |
| 6 | 01 | Propositionizer FLAN-T5-Large | 69 | [Card](https://huggingface.co/chentong00/propositionizer-wiki-flan-t5-large) | — | [Artigo](https://aclanthology.org/2024.emnlp-main.845/) |
| 7 | 17 | StanceMining Qwen3 1.7B EZStance | 68 | [Card](https://huggingface.co/bendavidsteel/Qwen3-1.7B-claim-extraction-ezstance) | [GitHub](https://github.com/bendavidsteel/stancemining) | [Artigo](https://aclanthology.org/2025.ijcnlp-demo.8/) |
| 8 | 18 | StanceMining Qwen3 1.7B Romain | 68 | [Card](https://huggingface.co/bendavidsteel/Qwen3-1.7B-claim-extraction-romain) | [GitHub](https://github.com/bendavidsteel/stancemining) | [Artigo](https://aclanthology.org/2025.ijcnlp-demo.8/) |
| 9 | 24 | VeriScore Mistral 7B | 67 | [Card](https://huggingface.co/SYX/mistral_based_claim_extractor) | [GitHub](https://github.com/Yixiao-Song/VeriScore) · [Alternativa escalável](https://github.com/facebookresearch/ScalableVeriScore) | [Artigo](https://aclanthology.org/2024.findings-emnlp.552/) |
| 10 | E02 | Gemma 7B APS | 66 | [Card](https://huggingface.co/google/gemma-7b-aps-it) | — | [arXiv](https://arxiv.org/abs/2406.19803) |
| 11 | E05 | Babelscape T5 / FENICE | 64 | [Card](https://huggingface.co/Babelscape/t5-base-summarization-claim-extractor) | [GitHub](https://github.com/Babelscape/FENICE) | [Artigo](https://aclanthology.org/2024.findings-acl.841/) |
| 12 | 29 | LiteHall Qwen3 1.7B | 63 | — | — | [Manuscrito](https://openreview.net/pdf?id=TRR4EUnKmD) · [Versão anterior](https://openreview.net/pdf?id=OZjLqxUfO3) |
| 13 | 05 | FEVERFact Mistral QLoRA | 63 | — | [GitHub](https://github.com/aic-factcheck/claim_extraction) | [arXiv](https://arxiv.org/abs/2502.04955) |
| 14 | 06 | FEVERFact T5-small concatenado | 61 | — | [GitHub](https://github.com/aic-factcheck/claim_extraction) | [arXiv](https://arxiv.org/abs/2502.04955) |
| 15 | 07 | FEVERFact T5-small diverse beam | 59 | — | [GitHub](https://github.com/aic-factcheck/claim_extraction) | [arXiv](https://arxiv.org/abs/2502.04955) |
| 16 | E11 | SAGESSE Mistral | 59 | [Card](https://huggingface.co/SAGESSE-EPFL/Mistral-7b-claims-extraction) | — | — |
| 17 | 30 | Distill and Align 8B | 47 | — | — | [Artigo](https://aclanthology.org/2026.findings-eacl.309/) · [arXiv](https://arxiv.org/abs/2602.21857) |

### Grupo 4 — Atomic Claim Extraction e Decontextualization — frameworks e métodos

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 12 | Claimify | 73 | — | [Implementação comunitária](https://github.com/deshwalmahesh/claimify) | [Artigo](https://aclanthology.org/2025.acl-long.348/) · [arXiv](https://arxiv.org/abs/2502.10855) |
| 2 | 41 | SAFE extraction + decontext | 73 | — | [GitHub](https://github.com/google-deepmind/long-form-factuality/tree/main/eval/safe) | [arXiv](https://arxiv.org/abs/2403.18802) |
| 3 | 48 | FACT-AI / Claimify | 73 | — | [GitHub](https://github.com/man-in-deep/FACT-AI) | [Artigo Claimify](https://aclanthology.org/2025.acl-long.348/) |
| 4 | 42 | DnDScore | 71 | — | [Implementação comunitária](https://github.com/joseporiolayats/factifier) | [Artigo](https://aclanthology.org/2025.emnlp-main.1205/) |
| 5 | 40 | FActScore atomic generator | 71 | — | [GitHub](https://github.com/shmsw25/FActScore) | [Artigo](https://aclanthology.org/2023.emnlp-main.741/) |
| 6 | 16 | ReClaim | 70 | — | [GitHub](https://github.com/stat-ml/reclaim/blob/main/README.md) | — |
| 7 | 44 | FacTool | 65 | — | [GitHub](https://github.com/GAIR-NLP/factool) | [arXiv](https://arxiv.org/abs/2307.13528) |
| 8 | 47 | Context-Efficient Retrieval factual decomposition | 53 | — | — | [Artigo](https://aclanthology.org/2025.naacl-short.16/) · [arXiv](https://arxiv.org/abs/2503.19574) |
| 9 | 46 | WiCE decomposition | 51 | — | — | [Artigo](https://aclanthology.org/2023.emnlp-main.470/) · [arXiv](https://arxiv.org/abs/2303.01432) |

### Grupo 5 — Extração de claims e intents em conversação

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | E08 | Principled 2B | 58 | [Card](https://huggingface.co/principled-intelligence/claim-extractor-2B-q-2605) | [GitHub](https://github.com/Principled-Intelligence/orbitals) | — |
| 2 | E07 | Principled 4B | 56 | [Card](https://huggingface.co/principled-intelligence/claim-extractor-4B-q-2605) | [GitHub](https://github.com/Principled-Intelligence/orbitals) | — |

### Grupo 6 — Extração de claims centrais e document-level

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 39 | PT-AFC UFG/AKCIT | 63 | — | [GitHub](https://github.com/AKCIT-FN/pt_afc) | [Artigo](https://aclanthology.org/2025.fever-1.3/) |
| 2 | 31 | LLM-CED | 58 | — | — | [Artigo](https://doi.org/10.3390/app16199496) |
| 3 | 13 | AVeriTeC-DCE | 56 | — | [GitHub](https://github.com/Tswings/AVeriTeC-DCE) | [Artigo](https://aclanthology.org/2024.acl-long.645/) |
| 4 | E04 | NewsScope Llama 8B | 56 | [Card](https://huggingface.co/nidhipandya/NewsScope-lora) | [GitHub](https://github.com/nidhip1611/NewsScope) | — |

### Grupo 7 — Normalização de claims

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 08 | AKCIT Mono PTT5 Base | 53 | — | [GitHub](https://github.com/AKCIT-FN/checkthat2025_normalization) | [Artigo](https://ceur-ws.org/Vol-4038/paper_79.pdf) |
| 2 | 33 | UmuTeam FLAN-T5 mono PT | 50 | — | — | [Artigo](https://ceur-ws.org/Vol-4038/paper_64.pdf) |
| 3 | 34 | UmuTeam FLAN-T5 multi | 47 | — | — | [Artigo](https://ceur-ws.org/Vol-4038/paper_64.pdf) |
| 4 | E10 | FC Claim Detection T5 | 46 | [Card](https://huggingface.co/varadhbhatnagar/fc-claim-det-T5-base) | [GitHub](https://github.com/varadhbhatnagar/FC-Claim-Det) | [Artigo](https://aclanthology.org/2022.coling-1.259/) |
| 5 | 15 | CACN | 45 | — | [GitHub](https://github.com/LCS2-IIITD/CACN-EMNLP-2023) | [Artigo](https://aclanthology.org/2023.findings-emnlp.439/) |
| 6 | 32 | UNH FLAN-T5 | 41 | — | — | [Artigo](https://www.cs.unh.edu/~dietz/papers/wilder2025unh.pdf) |

### Grupo 8 — Extração biomédica — triples e QA

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 21 | MedRAGChecker Med42 Llama3 8B | 66 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/med42-llama3-8b-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 2 | 22 | MedRAGChecker Meditron | 66 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/meditron-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 3 | 23 | MedRAGChecker Qwen2-med 7B | 66 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/qwen2-med-7b-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 4 | 20 | MedRAGChecker PMC-LLaMA 13B | 64 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/PMC_LLaMA_13B-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |

### Grupo 9 — Extração acoplada à verificação ou granularidade dinâmica

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 45 | AFEV / Facts in Fragments | 49 | — | — | [arXiv](https://arxiv.org/abs/2506.07446) |
| 2 | 43 | DyDecomp | 44 | — | [GitHub](https://github.com/yining610/dynamic-decomposition) | [Artigo](https://aclanthology.org/2025.acl-long.254/) |
| 3 | 28 | VeriFastScore Llama 3.1 8B | 39 | [Card](https://huggingface.co/rishanthrajendhran/VeriFastScore) | [GitHub](https://github.com/RishanthRajendhran/VeriFastScore) | [Artigo](https://aclanthology.org/2025.findings-emnlp.491/) · [arXiv](https://arxiv.org/abs/2505.16973) |

### Grupo 10 — Métodos auxiliares e controles exploratórios

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | E12 | Mistral Instruct v0.2 | 50 | [Card](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.2) | — | — |
| 2 | 14 | QACG | 50 | — | [Fork](https://github.com/aic-factcheck/automated-fact-checking) | [Artigo](https://aclanthology.org/2021.acl-short.61/) · [arXiv](https://arxiv.org/abs/2105.14682) |
| 3 | E09 | Dongyru Mistral 7B | 37 | [Card](https://huggingface.co/dongyru/Mistral-7B-Claim-Extractor) | — | — |

### Grupo 11 — Pendência de identidade — possível duplicata

| Rank no grupo | ID | Modelo / ferramenta / framework | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---|---|---|
| 1 | 27 | Principled claim-extraction | Pendente | [Card](https://huggingface.co/principled-intelligence/claim-extraction) | [SDK relacionado](https://github.com/Principled-Intelligence/orbitals) | — |

## Ranking global

| Rank global | ID | Modelo / ferramenta / framework | Grupo | Pontuação heurística / 100 | Model card | GitHub | Artigo científico |
|---:|---|---|---:|---:|---|---|---|
| 1 | 03 | Luimas Claim Extractor Qwen 3B | 3 | 74 | [Card](https://huggingface.co/Luimas/claim-extractor-qwen3b) | — | — |
| 2 | E03 | Detective Qwen 3B | 3 | 74 | [Card](https://huggingface.co/Luimas/claim-extractor-detective-qwen3b) | — | — |
| 3 | 12 | Claimify | 4 | 73 | — | [Implementação comunitária](https://github.com/deshwalmahesh/claimify) | [Artigo](https://aclanthology.org/2025.acl-long.348/) · [arXiv](https://arxiv.org/abs/2502.10855) |
| 4 | 41 | SAFE extraction + decontext | 4 | 73 | — | [GitHub](https://github.com/google-deepmind/long-form-factuality/tree/main/eval/safe) | [arXiv](https://arxiv.org/abs/2403.18802) |
| 5 | 48 | FACT-AI / Claimify | 4 | 73 | — | [GitHub](https://github.com/man-in-deep/FACT-AI) | [Artigo Claimify](https://aclanthology.org/2025.acl-long.348/) |
| 6 | 42 | DnDScore | 4 | 71 | — | [Implementação comunitária](https://github.com/joseporiolayats/factifier) | [Artigo](https://aclanthology.org/2025.emnlp-main.1205/) |
| 7 | 40 | FActScore atomic generator | 4 | 71 | — | [GitHub](https://github.com/shmsw25/FActScore) | [Artigo](https://aclanthology.org/2023.emnlp-main.741/) |
| 8 | E01 | Gemma 2B APS | 3 | 70 | [Card](https://huggingface.co/google/gemma-2b-aps-it) | — | [arXiv](https://arxiv.org/abs/2406.19803) |
| 9 | 04 | Propositionizer mT5-Small | 3 | 70 | [Card](https://huggingface.co/liliplanet/propositionizer-mt5-small) | — | — |
| 10 | 19 | StanceMining Qwen3 0.6B EZStance | 3 | 70 | [Card](https://huggingface.co/bendavidsteel/Qwen3-0.6B-claim-extraction-ezstance) | [GitHub](https://github.com/bendavidsteel/stancemining) | [Artigo](https://aclanthology.org/2025.ijcnlp-demo.8/) |
| 11 | 16 | ReClaim | 4 | 70 | — | [GitHub](https://github.com/stat-ml/reclaim/blob/main/README.md) | — |
| 12 | 02 | ClaimPT Sentence | 1 | 70 | [Card](https://huggingface.co/lfcc/bert-claimpt-sent) | [GitHub](https://github.com/LIAAD/ClaimPT) | [arXiv](https://arxiv.org/abs/2601.19490) |
| 13 | E06 | ClaimPT Chunk | 1 | 70 | [Card](https://huggingface.co/lfcc/bert-claimpt-chunk) | [GitHub](https://github.com/LIAAD/ClaimPT) | [arXiv](https://arxiv.org/abs/2601.19490) |
| 14 | 01 | Propositionizer FLAN-T5-Large | 3 | 69 | [Card](https://huggingface.co/chentong00/propositionizer-wiki-flan-t5-large) | — | [Artigo](https://aclanthology.org/2024.emnlp-main.845/) |
| 15 | 17 | StanceMining Qwen3 1.7B EZStance | 3 | 68 | [Card](https://huggingface.co/bendavidsteel/Qwen3-1.7B-claim-extraction-ezstance) | [GitHub](https://github.com/bendavidsteel/stancemining) | [Artigo](https://aclanthology.org/2025.ijcnlp-demo.8/) |
| 16 | 18 | StanceMining Qwen3 1.7B Romain | 3 | 68 | [Card](https://huggingface.co/bendavidsteel/Qwen3-1.7B-claim-extraction-romain) | [GitHub](https://github.com/bendavidsteel/stancemining) | [Artigo](https://aclanthology.org/2025.ijcnlp-demo.8/) |
| 17 | 24 | VeriScore Mistral 7B | 3 | 67 | [Card](https://huggingface.co/SYX/mistral_based_claim_extractor) | [GitHub](https://github.com/Yixiao-Song/VeriScore) · [Alternativa escalável](https://github.com/facebookresearch/ScalableVeriScore) | [Artigo](https://aclanthology.org/2024.findings-emnlp.552/) |
| 18 | E02 | Gemma 7B APS | 3 | 66 | [Card](https://huggingface.co/google/gemma-7b-aps-it) | — | [arXiv](https://arxiv.org/abs/2406.19803) |
| 19 | 21 | MedRAGChecker Med42 Llama3 8B | 8 | 66 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/med42-llama3-8b-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 20 | 22 | MedRAGChecker Meditron | 8 | 66 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/meditron-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 21 | 23 | MedRAGChecker Qwen2-med 7B | 8 | 66 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/qwen2-med-7b-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 22 | 44 | FacTool | 4 | 65 | — | [GitHub](https://github.com/GAIR-NLP/factool) | [arXiv](https://arxiv.org/abs/2307.13528) |
| 23 | E05 | Babelscape T5 / FENICE | 3 | 64 | [Card](https://huggingface.co/Babelscape/t5-base-summarization-claim-extractor) | [GitHub](https://github.com/Babelscape/FENICE) | [Artigo](https://aclanthology.org/2024.findings-acl.841/) |
| 24 | 20 | MedRAGChecker PMC-LLaMA 13B | 8 | 64 | [Card](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor) · [Adapter](https://huggingface.co/JoyDaJun/Medragchecker-Student-Extractor/tree/main/adapters/PMC_LLaMA_13B-sft) | [GitHub](https://github.com/JoyDajunSpaceCraft/MedicalRagChecker) | [Artigo](https://aclanthology.org/2026.findings-emnlp.399/) |
| 25 | 29 | LiteHall Qwen3 1.7B | 3 | 63 | — | — | [Manuscrito](https://openreview.net/pdf?id=TRR4EUnKmD) · [Versão anterior](https://openreview.net/pdf?id=OZjLqxUfO3) |
| 26 | 05 | FEVERFact Mistral QLoRA | 3 | 63 | — | [GitHub](https://github.com/aic-factcheck/claim_extraction) | [arXiv](https://arxiv.org/abs/2502.04955) |
| 27 | 39 | PT-AFC UFG/AKCIT | 6 | 63 | — | [GitHub](https://github.com/AKCIT-FN/pt_afc) | [Artigo](https://aclanthology.org/2025.fever-1.3/) |
| 28 | 06 | FEVERFact T5-small concatenado | 3 | 61 | — | [GitHub](https://github.com/aic-factcheck/claim_extraction) | [arXiv](https://arxiv.org/abs/2502.04955) |
| 29 | 38 | DABERTA / CURT | 1 | 61 | — | [GitHub](https://github.com/LCS2-IIITD/DABERTA-EMNLP-2022) | [Artigo](https://aclanthology.org/2022.emnlp-main.525/) |
| 30 | 07 | FEVERFact T5-small diverse beam | 3 | 59 | — | [GitHub](https://github.com/aic-factcheck/claim_extraction) | [arXiv](https://arxiv.org/abs/2502.04955) |
| 31 | E11 | SAGESSE Mistral | 3 | 59 | [Card](https://huggingface.co/SAGESSE-EPFL/Mistral-7b-claims-extraction) | — | — |
| 32 | 31 | LLM-CED | 6 | 58 | — | — | [Artigo](https://doi.org/10.3390/app16199496) |
| 33 | E08 | Principled 2B | 5 | 58 | [Card](https://huggingface.co/principled-intelligence/claim-extractor-2B-q-2605) | [GitHub](https://github.com/Principled-Intelligence/orbitals) | — |
| 34 | 13 | AVeriTeC-DCE | 6 | 56 | — | [GitHub](https://github.com/Tswings/AVeriTeC-DCE) | [Artigo](https://aclanthology.org/2024.acl-long.645/) |
| 35 | E07 | Principled 4B | 5 | 56 | [Card](https://huggingface.co/principled-intelligence/claim-extractor-4B-q-2605) | [GitHub](https://github.com/Principled-Intelligence/orbitals) | — |
| 36 | E04 | NewsScope Llama 8B | 6 | 56 | [Card](https://huggingface.co/nidhipandya/NewsScope-lora) | [GitHub](https://github.com/nidhip1611/NewsScope) | — |
| 37 | 09 | X-CLAIM mDeBERTa | 1 | 56 | — | [GitHub](https://github.com/mbzuai-nlp/x-claim) | [Artigo](https://aclanthology.org/2023.emnlp-main.236/) |
| 38 | 10 | X-CLAIM XLM-R | 1 | 56 | — | [GitHub](https://github.com/mbzuai-nlp/x-claim) | [Artigo](https://aclanthology.org/2023.emnlp-main.236/) |
| 39 | 11 | X-CLAIM mBERT | 1 | 56 | — | [GitHub](https://github.com/mbzuai-nlp/x-claim) | [Artigo](https://aclanthology.org/2023.emnlp-main.236/) |
| 40 | 47 | Context-Efficient Retrieval factual decomposition | 4 | 53 | — | — | [Artigo](https://aclanthology.org/2025.naacl-short.16/) · [arXiv](https://arxiv.org/abs/2503.19574) |
| 41 | 08 | AKCIT Mono PTT5 Base | 7 | 53 | — | [GitHub](https://github.com/AKCIT-FN/checkthat2025_normalization) | [Artigo](https://ceur-ws.org/Vol-4038/paper_79.pdf) |
| 42 | 46 | WiCE decomposition | 4 | 51 | — | — | [Artigo](https://aclanthology.org/2023.emnlp-main.470/) · [arXiv](https://arxiv.org/abs/2303.01432) |
| 43 | E12 | Mistral Instruct v0.2 | 10 | 50 | [Card](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.2) | — | — |
| 44 | 14 | QACG | 10 | 50 | — | [Fork](https://github.com/aic-factcheck/automated-fact-checking) | [Artigo](https://aclanthology.org/2021.acl-short.61/) · [arXiv](https://arxiv.org/abs/2105.14682) |
| 45 | 33 | UmuTeam FLAN-T5 mono PT | 7 | 50 | — | — | [Artigo](https://ceur-ws.org/Vol-4038/paper_64.pdf) |
| 46 | 45 | AFEV / Facts in Fragments | 9 | 49 | — | — | [arXiv](https://arxiv.org/abs/2506.07446) |
| 47 | 35 | VeritaResearch BERT | 2 | 48 | — | [GitHub](https://github.com/VeritaResearch/claim-extraction) | [Artigo](https://aclanthology.org/2025.fever-1.6/) |
| 48 | 36 | VeritaResearch ModernBERT | 2 | 48 | — | [GitHub](https://github.com/VeritaResearch/claim-extraction) | [Artigo](https://aclanthology.org/2025.fever-1.6/) |
| 49 | 37 | VeritaResearch Llama 3.2 1B | 2 | 48 | — | [GitHub](https://github.com/VeritaResearch/claim-extraction) | [Artigo](https://aclanthology.org/2025.fever-1.6/) |
| 50 | 30 | Distill and Align 8B | 3 | 47 | — | — | [Artigo](https://aclanthology.org/2026.findings-eacl.309/) · [arXiv](https://arxiv.org/abs/2602.21857) |
| 51 | 34 | UmuTeam FLAN-T5 multi | 7 | 47 | — | — | [Artigo](https://ceur-ws.org/Vol-4038/paper_64.pdf) |
| 52 | E10 | FC Claim Detection T5 | 7 | 46 | [Card](https://huggingface.co/varadhbhatnagar/fc-claim-det-T5-base) | [GitHub](https://github.com/varadhbhatnagar/FC-Claim-Det) | [Artigo](https://aclanthology.org/2022.coling-1.259/) |
| 53 | 15 | CACN | 7 | 45 | — | [GitHub](https://github.com/LCS2-IIITD/CACN-EMNLP-2023) | [Artigo](https://aclanthology.org/2023.findings-emnlp.439/) |
| 54 | 43 | DyDecomp | 9 | 44 | — | [GitHub](https://github.com/yining610/dynamic-decomposition) | [Artigo](https://aclanthology.org/2025.acl-long.254/) |
| 55 | 32 | UNH FLAN-T5 | 7 | 41 | — | — | [Artigo](https://www.cs.unh.edu/~dietz/papers/wilder2025unh.pdf) |
| 56 | 28 | VeriFastScore Llama 3.1 8B | 9 | 39 | [Card](https://huggingface.co/rishanthrajendhran/VeriFastScore) | [GitHub](https://github.com/RishanthRajendhran/VeriFastScore) | [Artigo](https://aclanthology.org/2025.findings-emnlp.491/) · [arXiv](https://arxiv.org/abs/2505.16973) |
| 57 | E09 | Dongyru Mistral 7B | 10 | 37 | [Card](https://huggingface.co/dongyru/Mistral-7B-Claim-Extractor) | — | — |
| 58 | 26 | ClaimGuard DistilBERT | 2 | 35 | [Card](https://huggingface.co/ClaimGuard/distilbert-finetuned-claim-extraction) | — | — |
| 59 | 25 | AkCh12 DeBERTa | 2 | 33 | [Card](https://huggingface.co/AkCh12/claim-extractor-deberta-v3) | — | — |
| 60 | 27 | Principled claim-extraction | 11 | Pendente | [Card](https://huggingface.co/principled-intelligence/claim-extraction) | [SDK relacionado](https://github.com/Principled-Intelligence/orbitals) | — |
