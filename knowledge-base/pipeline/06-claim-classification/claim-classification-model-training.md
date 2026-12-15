# Claim Classification — Model Training

**Status:** proposta experimental derivada da arquitetura histórica `pipeline.md`, adaptada à decisão de que a referência humana é constituída por claims, não por transcrições inteiras. Fine-tuning não é uma decisão metodológica definitiva.

## Estratégia proposta nas fontes

O desenho original considera curadoria humana, Golden Dataset e fine-tuning de um LLM base (exemplo: Llama), além de avaliação offline. Nesta organização, o Golden Dataset (a definir; ver [metodologia](claim-classification-methodology.md)) fornece a referência humana; a [inferência](claim-classification-llm-inference.md) e a [avaliação](claim-classification-evaluation-metrics.md) têm protocolos próprios.

## Decisões em aberto

- Definir se haverá fine-tuning e qual será o modelo base.
- Definir composição dos dados de treinamento, separação train/validation/test e parâmetros.
- Definir como as anotações humanas serão utilizadas na comparação das estratégias.
- Registrar versões de modelo, código, dados e parâmetros para reprodutibilidade, conforme [revisão de proveniência (TODO)](../../architecture/architecture-postgresql-schema.md#data-provenance-and-auditability).

Não há resultados, hiperparâmetros ou modelo selecionado nas fontes.
