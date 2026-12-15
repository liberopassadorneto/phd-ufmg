# Claim Extraction — Methodology

**Status:** etapa 5 oficial. A decomposição interna V1 abaixo é uma proposta científica anterior compatível em objetivos gerais, mas não foi fixada como sequência obrigatória no D2.

## Contrato oficial da etapa

Responsável: Libero. Entrada: transcrições da etapa 4 (Whisper). Saída: claims atômicos e decontextualizados, vinculados à transcrição de origem. Documentar base model, versão, prompt, parâmetros, fine-tuning e dados de treinamento quando aplicável. Comparação A/B/C em [Modelos](claim-extraction-candidate-models.md) e critérios em [Avaliação](claim-extraction-evaluation-metrics.md).

## Definição e motivação

Um claim é uma afirmação declarativa extraída do transcript com conteúdo potencialmente verificável. Saudações e marcadores discursivos não são necessariamente claims relevantes. Claim Extraction identifica e estrutura o que foi afirmado, sem corrigir cientificamente a afirmação nem determinar sua veracidade.

O Claim Dataset reúne claims de uma coleção de transcripts, com proveniência, permitindo auditoria e avaliação em granularidade de proposições. Um exemplo conceitual nos documentos considera 100 vídeos, sem fixar aqui o tamanho da amostra.

## FEVERFact e one-to-many

O **FEVERFact** é um dataset proposto por Ullrich, Mlynář & Drchal (2025) para a tarefa de **Claim Extraction for Fact-Checking**.

Sua estrutura considera a transformação de textos contextualizados em múltiplos **atomic factual claims**.

```text
Contextualized Text
        ↓
Claim Extraction
        ↓
Atomic Claim 1
Atomic Claim 2
Atomic Claim 3
...
Atomic Claim N
```

### Exemplo conceitual

Input:

```text
"Ozempic é usado para diabetes tipo 2,
reduz o apetite e pode provocar náuseas."
```

Output:

```text
C001 — Ozempic é utilizado no tratamento do diabetes tipo 2.

C002 — Ozempic reduz o apetite.

C003 — Ozempic pode provocar náuseas.
```

---

### Relação entre FEVERFact e esta pesquisa

A estrutura é próxima do problema que queremos estudar:

```text
Transcript de vídeo
        ↓
Claim Extractor
        ↓
Conjunto de claims atômicos
        ↓
CLAIM DATASET
```

A principal diferença está na fonte dos dados:

```text
FEVERFact
↓
texto contextualizado
```

```text
Nossa pesquisa
↓
transcrição de vídeos do YouTube
```

O FEVERFact é particularmente relevante para aspectos como:

```text
definição da tarefa de Claim Extraction
↓
representação one-to-many
↓
atomicidade
↓
avaliação de claims extraídos
↓
comparação entre estratégias de extração
```

---

### One-to-many

No contexto de Claim Extraction, **one-to-many** significa que uma única entrada pode produzir múltiplos claims.

```text
1 input
  ↓
N claims
```

Exemplo:

```text
"O medicamento reduz o apetite,
ajuda a perder peso
e pode provocar náuseas."
```

Pode resultar em:

```text
C001 — O medicamento reduz o apetite.

C002 — O medicamento pode promover perda de peso.

C003 — O medicamento pode provocar náuseas.
```

Isso significa que não devemos assumir a equivalência:

```text
1 sentença = 1 claim
```

Podemos encontrar situações como:

```text
1 sentença → 0 claims

1 sentença → 1 claim

1 sentença → N claims

N sentenças → 1 claim contextualizado
```

**Base científica:**
Ullrich, Mlynář & Drchal (2025), FEVERFact.

## Pipeline V1 interna proposta (documentos anteriores; não congelada pelos D2)

```text
Transcript elegível
   ↓
Transcript Processing + Source Provenance
   ↓
Context Window
   ↓
Claim Span Identification
   ↓
Atomic Claim Decomposition
   ↓
Claim Normalization
   ↓
Decontextualization
   ↓
Faithfulness Validation
   ↓
Deduplication / Consolidation
   ↓
Claim Dataset
```

A proposta resumida encapsula essas operações em Transcript Processing. A ordem acima é a sequência conceitual proposta, não uma confirmação de que cada etapa será implementada como um modelo independente.

## Processos e fundamentação científica

### 1. Transcript Processing + Source Provenance

Preservar o texto original e a relação entre claim, vídeo, timestamp e trecho de origem para auditoria, revisão manual e reprodução. FEVER (Thorne et al., 2018) fornece a base conceitual, adaptada ao domínio dos vídeos. O contrato atual de persistência e suas limitações estão em [Data Architecture](../../architecture/architecture-postgresql-schema.md).

### 2. Context Window

Fornecer sentenças ou tokens ao redor do trecho-alvo para resolver referências como “ele”, “ela”, “isso” ou “esse medicamento”. A dimensão da janela ainda precisa ser definida experimentalmente (por exemplo, uma sentença anterior e posterior, ou duas de cada lado). Base: Choi et al. (2021); Deng et al. (2024).

### 3. Claim Span Identification

Identificar a região textual que contém semanticamente a afirmação relevante, sem assumir que toda sentença é um claim. Por exemplo, no trecho “Pessoal, eu uso Ozempic há meses e posso dizer que ele não apresenta nenhum efeito colateral sério”, o span ilustrativo é “ele não apresenta nenhum efeito colateral sério”. Saudações, histórias, propaganda, perguntas e comentários devem ser analisados quanto à presença de proposições relevantes. Base: Sundriyal et al. (2022); Mittal et al. (2023).

### 4. Atomic Claim Decomposition

Decompor trechos compostos em claims atômicos, cada qual contendo uma proposição factual principal relativamente independente. Isso permite que partes de uma sentença recebam valores de veracidade diferentes e facilita classificação, verificação e análise de erros. Base: Min et al. (2023), FActScore; Ullrich et al. (2025), FEVERFact.

### 5. Claim Normalization

Remover hesitações, repetições, marcadores discursivos e ruído da fala espontânea, preservando o significado. Exemplo original das propostas: “Gente, esse negócio aí faz emagrecer demais” → “Esse medicamento promove perda de peso”. A preservação da intensidade e da identidade da entidade nesse exemplo precisa ser avaliada. Base: Sundriyal, Chakraborty & Nakov (2023).

### 6. Decontextualization

Transformar um claim dependente de contexto em uma afirmação compreensível isoladamente. Exemplo: contexto “Estamos falando da semaglutida”; claim “Ela reduz bastante o apetite” → “Semaglutida reduz bastante o apetite”. Não adicionar conhecimento externo, corrigir cientificamente, inventar entidades ou relações causais nem alterar significado. Base: Choi et al. (2021); Deng et al. (2024).

### 7. Faithfulness Validation

Verificar se o claim preserva o que a fonte afirmou, sem avaliar ainda se está correto cientificamente. Não introduzir inferências externas. Os critérios de avaliação estão em [Claim Extraction Evaluation](claim-extraction-evaluation-metrics.md). Base: Choi et al. (2021); Ullrich et al. (2025).

### 8. Deduplication / Consolidation

Identificar claims repetidos ou semanticamente equivalentes. Um Canonical Claim é uma representação padronizada para agrupar formulações que expressam essencialmente a mesma proposição. Exemplo das propostas: “Esse remédio é seguro”, “Ele não apresenta risco”, “Pode usar porque não faz mal”. A equivalência depende do contexto; a estratégia de consolidação e a preservação das ocorrências precisam ser definidas e testadas. Base: Ullrich et al. (2025). Isso é diferente das constraints de unicidade do banco.

## Exemplo de processamento (ilustrativo)

### Input

```text
"Hoje eu quero falar para vocês sobre Ozempic.

Ele reduz muito o apetite e faz a pessoa emagrecer.

Na minha opinião, esse medicamento não oferece risco nenhum."
```

### Claim Span Identification

```text
Span 1:
"Ele reduz muito o apetite e faz a pessoa emagrecer."
```

```text
Span 2:
"esse medicamento não oferece risco nenhum."
```

### Atomic Claim Decomposition

```text
C001 — Ele reduz muito o apetite.

C002 — Ele faz a pessoa emagrecer.

C003 — Esse medicamento não oferece risco nenhum.
```

### Decontextualization

```text
C001 — Ozempic reduz muito o apetite.

C002 — Ozempic promove perda de peso.

C003 — Ozempic não oferece riscos à saúde.
```

### Faithfulness Validation

```text
C001 → faithful_to_source = true

C002 → faithful_to_source = true

C003 → faithful_to_source = true
```

Ainda não estamos avaliando:

```text
TRUE
FALSE
MISLEADING
```

Essa avaliação pertence à fase posterior de Claim Verification.

As marcações de faithfulness acima são exemplos das fontes, não resultados de validação real. A perda do marcador “Na minha opinião” deve ser examinada na avaliação de fidelidade.

## Claim Extraction Output

Uma transcrição poderá produzir zero, uma ou múltiplas claims. Execuções com modelos/configurações distintas são independentes.

### Output Schema

**Status: TODO — NOT DEFINED.**

Definir a estrutura de saída somente após revisar os artigos e datasets científicos de referência e executar os testes com os modelos candidatos. Avaliar a capacidade dos modelos de preservar o significado, o contexto, a rastreabilidade e os requisitos de avaliação. Os exemplos deste documento são conceituais e não definem campos, tipos ou um contrato de dados obrigatório.

- [Candidate Models](claim-extraction-candidate-models.md)
- [Evaluation Metrics](claim-extraction-evaluation-metrics.md)
- [Claim Classification](../06-claim-classification/claim-classification-methodology.md)
- [Scientific References](../../literature/literature-scientific-references.md)
