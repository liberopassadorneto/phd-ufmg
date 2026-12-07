# Claim Extraction — Evaluation

**Status:** protocolo de avaliação exigido na etapa 5 do D2 atualizado; implementação das métricas, thresholds e resultados não fornecidos.

## Requisitos oficiais

Comparar A vs B vs C com:

- **FEVERFact:** Atomicity, Faithfulness, Fluency, Focus, Coverage, F_fact, Redundancy.
- **Claimify:** Entailment, Element Coverage, Decontextualization.
- **Validação humana.**

As definições abaixo foram preservadas das propostas anteriores. F_fact e as três métricas Claimify aparecem no D2, mas suas fórmulas e parâmetros ainda devem ser revisados nos trabalhos originais (Ullrich et al., 2025; Metropolitansky & Larson, 2025). Não atribuir fórmulas por inferência. Definir amostra de referência, protocolo humano, critérios de inclusão, cálculo e comparação entre os modelos.

## Dimensões documentadas anteriormente

| Dimensão | Pergunta / definição | Base indicada |
|---|---|---|
| Atomicity | O claim contém somente uma proposição factual principal? | Min et al. (2023); Ullrich et al. (2025) |
| Faithfulness | O claim representa aquilo que a fonte realmente afirmou, incluindo qualificadores? | Choi et al. (2021); Ullrich et al. (2025) |
| Coverage | Os claims relevantes da fonte foram recuperados? | Ullrich et al. (2025) |
| Focus | Os outputs são claims relevantes, sem conteúdo irrelevante ou ruído? | Ullrich et al. (2025) |
| Redundancy | Quanto da saída repete semanticamente outros claims? | Ullrich et al. (2025) |
| Fluency | O claim é linguisticamente bem formado e compreensível? | Ullrich et al. (2025) |

Decontextualization é também uma métrica explicitamente exigida no D2 atualizado (Claimify). A métrica formal deverá ser revisada no artigo original; o schema de saída permanece indefinido.

## Exemplos

#### Exemplo

Não atômico:

```text
"Semaglutida reduz o apetite e causa perda de peso."
```

Atômicos:

```text
"Semaglutida reduz o apetite."
```

```text
"Semaglutida pode promover perda de peso."
```

Pergunta de avaliação:

```text
"Este claim contém apenas uma proposição factual principal?"
```

### Faithfulness versus veracity

Um claim que reproduz literalmente uma afirmação falsa pode ser fiel à fonte. A veracidade exige evidências externas e pertence à [verificação contra evidências](../06-claim-classification/claim-classification-methodology.md).

### Coverage

#### Definição

**Coverage** mede se o conjunto de claims extraídos representa adequadamente os claims relevantes presentes no texto de origem.

#### Exemplo

Transcript:

```text
"O medicamento reduz o apetite,
provoca náusea e pode causar vômito."
```

Extrator produz apenas:

```text
"O medicamento reduz o apetite."
```

Nesse caso foram omitidos:

```text
"O medicamento pode provocar náusea."

"O medicamento pode provocar vômito."
```

Portanto, a cobertura estaria incompleta.

**Base científica:**
Ullrich et al. (2025).

---

### Focus

#### Definição

**Focus** mede se os outputs produzidos pelo extrator realmente correspondem a claims relevantes, em vez de incluir conteúdo irrelevante ou ruído.

#### Exemplo

Input:

```text
"Oi gente, sejam bem-vindos.
Hoje vamos falar de Ozempic.
Ozempic reduz o apetite."
```

Saída adequada:

```text
"Ozempic reduz o apetite."
```

Saída com baixo Focus:

```text
"O apresentador dá boas-vindas."

"O vídeo é sobre Ozempic."

"Ozempic reduz o apetite."
```

**Base científica:**
Ullrich et al. (2025).

---

### Redundancy

#### Definição

**Redundancy** mede quanto da saída produzida pelo Claim Extractor repete semanticamente informações já representadas por outros claims.

#### Exemplo

```text
C001 — Ozempic reduz o apetite.

C002 — Ozempic diminui a fome.

C003 — Ozempic faz a pessoa sentir menos fome.
```

Dependendo do contexto, essas três formulações podem representar essencialmente a mesma proposição.

**Base científica:**
Ullrich et al. (2025).

---

### Fluency

#### Definição

**Fluency** mede se o claim produzido é linguisticamente bem formado e compreensível.

#### Exemplo

Baixa fluência:

```text
"Semaglutida ele perda peso apetite."
```

Boa fluência:

```text
"Semaglutida reduz o apetite."
```

**Base científica:**
Ullrich et al. (2025).

As referências às propriedades são as citadas nos arquivos de origem, não uma validação externa da nomenclatura das métricas. Ver [bibliografia](../../literature/literature-scientific-references.md).
