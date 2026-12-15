# Claim Classification — Evaluation Metrics

## Avaliação humana

O D2 detalhado requer concordância interavaliadores (ex.: κ/α conforme o desenho), distribuição das classes, taxa de discordância e resultado após adjudicação. O protocolo deve seguir a [anotação humana](claim-classification-human-annotation.md).

## Avaliação automatizada

A arquitetura histórica `pipeline.md` propõe métricas offline para o classificador. A referência será o referência humana (Golden Dataset a definir; ver [metodologia](claim-classification-methodology.md)), conforme decisão de utilizar a classificação humana como base para a classificação por LLM.

| Métrica ou controle | Finalidade |
|---|---|
| Accuracy | Acurácia global |
| Precision | Precisão da classificação |
| Recall | Recuperação das classes |
| F1-Score | Equilíbrio entre precision e recall |
| Confusion Matrix | Distribuição de erros entre classes |
| Confidence Calibration | Calibração da confiança |
| Consensus Calibration | Calibração do consenso |
| Type-Safe Enum Validation | Validação das categorias retornadas, se adotada |
| Quality Gate | Critérios mínimos de aprovação, ainda não definidos |

## Pendências

Definir protocolo de comparação com a referência humana, amostra, partições, medidas de concordância, fórmulas, agregação, thresholds e tratamento de casos ambíguos. Nenhum resultado foi fornecido. Essas métricas não substituem a [avaliação da extração](../05-claim-extraction/claim-extraction-evaluation-metrics.md).
