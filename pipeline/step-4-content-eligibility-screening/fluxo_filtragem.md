# Fluxo de filtragem dos vídeos

Os vídeos passam por quatro filtros, em ordem. Cada filtro só exclui um vídeo
quando há evidência forte de que ele não serve. Na dúvida, o vídeo segue para o
filtro seguinte.

```mermaid
flowchart TD
    IN["Vídeos coletados no passo 2<br/>(videos.parquet)"]

    F1{"1. Pré-filtro de idioma<br/>título, descrição e metadados<br/>(em uso)"}
    F2{"2. Filtro de idioma do Whisper<br/>30 primeiros segundos do áudio<br/>(a implementar)"}
    F3{"3. Filtro de contexto<br/>termos do tema nos metadados<br/>e na transcrição do Whisper<br/>(piloto: uso a decidir)"}
    F4{"4. Filtro final<br/>anotadores + classificador<br/>(futuro)"}
    OUT(["Vídeos elegíveis"])

    X1["Excluído"]
    X2["Excluído"]
    X3["Excluído"]
    X4["Excluído"]

    IN --> F1
    F1 -->|"keep: vale A, B ou C"| F2
    F1 -->|"discard: nenhuma vale"| X1
    F2 -->|"português ou certeza baixa"| F3
    F2 -->|"outro idioma com certeza alta"| X2
    F3 -->|"menciona o tema"| F4
    F3 -->|"não menciona"| X3
    F2 -.->|"se o filtro 3 não for adotado"| F4
    F4 -->|"elegível"| OUT
    F4 -->|"fora do escopo"| X4

    classDef emUso fill:#d4edda,stroke:#2e7d32,color:#222
    classDef aImplementar fill:#fff3cd,stroke:#b8860b,color:#222
    classDef piloto fill:#dbe9f7,stroke:#1f5fa8,color:#222
    classDef futuro fill:#eeeeee,stroke:#888888,color:#222,stroke-dasharray: 5 5
    classDef excluido fill:#f8d7da,stroke:#a33333,color:#222

    class F1 emUso
    class F2 aImplementar
    class F3 piloto
    class F4 futuro
    class X1,X2,X3,X4 excluido
```

## 1. Pré-filtro de idioma (em uso)

Mantém o vídeo se qualquer uma destas condições for verdadeira:

- **A:** `default_language` ou `default_audio_language` é `pt` ou `pt-*`;
- **B:** o fastText (`lid.176.bin`) dá `P(pt) >= 0.05` para o título e a
  descrição limpos;
- **C:** o texto limpo tem menos de 20 caracteres, curto demais para o fastText.

O vídeo só é descartado quando nenhuma das três vale. Código em
`src/lang_prefilter/`, config em `prefilter/configs/prefiltro_idioma.yaml`. Os
vídeos mantidos ficam em `prefilter/output/kept_video_ids.parquet`. Detalhes no
[README](README.md#pré-filtragem-de-idioma).

## 2. Filtro de idioma do Whisper (a implementar)

Roda a detecção de idioma do Whisper nos áudios já baixados. O Whisper analisa só
os 30 primeiros segundos de cada vídeo e devolve o idioma mais provável, com a
probabilidade. O código é só `pt`, sem variante regional. O vídeo é excluído
quando o idioma detectado não é português e a certeza é alta. Os demais seguem.

Ainda falta definir o limiar de certeza e o que fazer com vídeos sem fala.

## 3. Filtro de contexto (piloto, uso a decidir)

Procura os termos do tema (as 16 queries da coleta, mais "caneta emagrecedora" e
"canetinha emagrecedora") nos metadados e na transcrição do Whisper. O código já
existe (`src/context_screen/`, `scripts/screen_context.py`). Ele vai rodar quando
as transcrições do Whisper terminarem.

Depois disso, o erro do filtro será medido numa amostra anotada à mão. Se o erro
for aceitável, o filtro entra no fluxo, e a regra (metadados OU transcrição, as
duas, ou só a transcrição) é escolhida nessa medição. Se não for, o filtro sai, e
os vídeos vão direto do filtro 2 para o filtro 4 (a seta tracejada). Detalhes e
resultados do piloto no [README](README.md#filtro-de-contexto-tema).

## 4. Filtro final (futuro)

Os anotadores humanos e o classificador decidem quais vídeos entram no corpus
final.
