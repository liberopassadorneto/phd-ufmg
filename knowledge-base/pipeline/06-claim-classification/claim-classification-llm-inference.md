# Claim Classification — LLM Inference

**Status:** classificação automatizada integra a etapa 6, conforme decisão do pesquisador. Modelo, prompt, parâmetros e protocolo ainda não definidos.

## Entrada e saída

Entrada: claims da etapa 5 e a referência humana, utilizada conforme o protocolo experimental. Saída: classificação por LLM, distinta das anotações humanas. A metodologia anterior contempla classe atribuída, confiança e justificativa quando aplicável; esses campos não constituem contrato definitivo.

## Procedimento

O classificador analisa cada claim individualmente. Diferentes modelos, versões, prompts e configurações devem ser tratados como execuções experimentais independentes. O significado das classes deve seguir a [taxonomia](claim-classification-methodology.md). A proposta anterior menciona Type-Safe Enums; sua adoção depende da taxonomia final.

## Pendências

Definir modelos, versões, prompts, parâmetros, formato de saída, tratamento de incerteza e como a referência humana será utilizada. O uso de exemplos humanos na inferência ou de modelos treinados é uma possibilidade a avaliar, não uma decisão já tomada.

Ver [treinamento](claim-classification-model-training.md), [avaliação](claim-classification-evaluation-metrics.md) e [schema PostgreSQL](../../architecture/architecture-postgresql-schema.md).
