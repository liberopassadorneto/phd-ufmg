# Claim Classification — Human Annotation

**Status:** componente humano da etapa 6. As guidelines e a taxonomia final ainda devem ser definidas.

## Protocolo de anotação humana
**Responsável:** Libero  
**Ferramenta:** Labelbox / plataforma de anotação

**Input**  
Claims extraídos na Etapa 5.

**Processamento**  
Especialistas da área da saúde anotam os claims segundo guidelines explícitas. Definir taxonomia de classes, estratégia de amostragem/randomização, número de anotadores, treinamento dos anotadores e adjudicação de conflitos.

**Output**  
Dataset de claims rotulados + metadados de anotação.  
**Classes finais:** a definir a partir da revisão metodológica.

## Referência e controle de qualidade

A anotação humana serve de base para a classificação por LLM. As métricas de concordância e adjudicação estão em [Evaluation Metrics](claim-classification-evaluation-metrics.md). A estrutura do Golden Dataset ainda será definida. A taxonomia é definida em [Methodology](claim-classification-methodology.md).

A fonte histórica também menciona pesos e justificativas na curadoria humana; sua adoção e estrutura são pendentes.
