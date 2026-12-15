# Claim Classification — Methodology

**Status:** etapa 6 ampliada por decisão do pesquisador: Human Classification e LLM Classification. A primeira serve de referência para a segunda; não foi definido um método específico de treinamento ou inferência.

## Objetivo e fluxo

Entrada: claims extraídos na etapa 5. A anotação por especialistas produz rótulos humanos de referência. A classificação por LLM utiliza essa referência para desenvolvimento e avaliação da classificação automatizada. Saída: claims classificados, com distinção entre rótulos humanos e predições automatizadas.

- [Human annotation](claim-classification-human-annotation.md): protocolo de anotação.
- [LLM inference](claim-classification-llm-inference.md): classificação automatizada.
- [Model training](claim-classification-model-training.md): alternativas de treinamento.
- [Evaluation metrics](claim-classification-evaluation-metrics.md): avaliação humana e automatizada.
## Golden Dataset

**Status: TODO — NOT DEFINED.** As classificações realizadas por especialistas humanos servirão como referência para a classificação automatizada por LLM. A estrutura, composição e metodologia de construção do Golden Dataset serão definidas posteriormente. Não existe schema definitivo neste momento.

## Taxonomia — proposta anterior, não definitiva

Os documentos anteriores distinguem classificação temática e verificação. Exemplo conceitual de classificação: `claim_type = FACTUAL_MEDICAL_CLAIM`, `topic = MECHANISM_OF_ACTION`. Também ilustram categorias como `ADVERSE_EFFECT` e `RISK_MINIMIZATION`. Esses exemplos não substituem a taxonomia a definir a partir da revisão metodológica, nem constituem rótulos validados. As guidelines devem distinguir as tarefas que os especialistas realizarão, incluindo eventual julgamento de veracidade, caso aprovado.

## Claim Verification — escopo a definir

Avaliar uma claim em relação a evidências externas, para determinar se é sustentada, contradita, enganosa ou se as evidências são insuficientes.

Exemplo de possíveis categorias (não definitivas):

- `ACCURATE`
- `FALSE`
- `MISLEADING`
- `NOT_ENOUGH_EVIDENCE`

As propostas também ilustram a relação entre `veracity` e `misinformation_type`, como `MISLEADING` e `RISK_MINIMIZATION`. Esses são exemplos conceituais e não conclusões médicas validadas.

## Fronteiras das tarefas

| Tarefa | Pergunta |
|---|---|
| Claim Extraction | O que foi afirmado? |
| Claim Classification | Que tipo de afirmação é essa? |
| Claim Verification | A afirmação é sustentada pelas evidências? |

A verificação não está explicitada como etapa separada na [pipeline principal](../research-pipeline-overview.md). O método de recuperação e avaliação das evidências, as classes e os procedimentos de validação ainda precisam de definição.

O [schema anterior](../../architecture/architecture-postgresql-schema.md) utiliza `label` como `TEXT` enquanto a taxonomia evolui. As propostas ilustram múltiplos atributos, mas não definem como serão persistidos no schema anterior.
