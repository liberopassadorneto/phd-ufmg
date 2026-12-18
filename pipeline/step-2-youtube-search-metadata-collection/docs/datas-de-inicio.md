# Datas de início das queries da coleta v2

Esta nota explica como foram sugeridas as datas de início das 16 queries da coleta v2.
As datas finais ficam em [configs/coleta_v2.yaml](../configs/coleta_v2.yaml). Os números vêm
da coleta v1, feita no servidor entre 29/09 e 03/10/2026, com 47.933 vídeos publicados
de ago/2017 a ago/2026.

## 1. Para que serve a data de início

Na coleta v2, cada query é buscada mês a mês, do mês da sua data de início até o fim da
coleta. A data de início evita buscar o termo num período em que ele ainda não circulava.
Nesse período, a busca do YouTube não volta vazia: ela preenche a janela com vídeos
vagamente relacionados. Na v1, a query Mounjaro trouxe 762 vídeos publicados antes de 2022,
e só 0,3% deles citam o termo.

Os dois erros possíveis têm custos diferentes:

- **Começar cedo demais** custa algumas páginas de busca por mês e traz vídeos
  irrelevantes. Esses vídeos podem ser identificados depois, pela citação do termo nos
  metadados.
- **Começar tarde demais** perde vídeos de forma definitiva. Nenhuma etapa posterior
  recupera um vídeo que a busca não trouxe.

Por isso, quando a evidência é ambígua, o critério deve favorecer a data mais cedo.

## 2. Critério adotado

A data sugerida é o **primeiro mês de presença contínua** do termo nos vídeos da v1. A
partir desse mês, todo mês até ago/2026 tem pelo menos um vídeo da v1 que cita o termo.

Detalhes da medida:

- **Onde se procura o termo:** título, descrição e tags do vídeo, em minúsculas e sem
  acentos.
- **Como o termo é comparado:** por trecho de texto. Para os princípios ativos, usa-se o
  radical, como `semaglutid`, que cobre "semaglutida" e "semaglutide".
- **Quais vídeos contam:** os vídeos de qualquer query da v1, em qualquer idioma. Um vídeo
  sobre semaglutida encontrado pela query Ozempic também conta. O objetivo é medir quando o
  termo passou a circular no YouTube, não o que uma query específica encontrou.
- **Mês:** o mês da data de publicação do vídeo, em UTC.

## 3. Por que presença contínua, e não a primeira menção

A primeira menção de um termo nos metadados é um sinal pouco confiável, por dois motivos.

**Homônimos.** A comparação por trecho de texto encontra outras palavras que contêm o
termo. Os casos verificados incluem:

- "Olire" aparece desde 2018, em hashtags como `#olire` em vídeos de jogos e de bebês, e
  na palavra romena "golirea". O medicamento só passa a ter presença contínua em mar/2025.
- "Extensior" aparece desde 2018 como erro de digitação de "extensor", em vídeos de
  fisioterapia e de unhas. A presença contínua só começa em out/2025.

**Descrições editadas depois da publicação.** A descrição de um vídeo pode ser alterada a
qualquer momento, mas a data de publicação não muda. Um vídeo publicado em 2020 cita o
Zepbound, que só foi lançado em 2023. Por isso a primeira menção de tirzepatida e de
Mounjaro aparece em 2017, antes de os nomes circularem.

A presença contínua exige que o termo apareça em todos os meses seguintes. Menções
esporádicas, como as desses dois casos, não bastam para satisfazê-la.

## 4. Resultado

As colunas de ano mostram a fração dos resultados *da própria query* que citam o termo.
Valores baixos indicam que a busca devolveu principalmente vídeos não relacionados.

| Query | Data sugerida | Primeira menção na v1 | Vídeos que citam o termo antes da data sugerida (em português) | Citam o termo em 2021 | 2023 | 2025 |
|---|---|---|---|---|---|---|
| semaglutida | 2019-05-01 | 2017-08 | 41 (2) | 19% | 80% | 54% |
| liraglutida | 2018-04-01 | 2017-08 | 36 (2) | 36% | 22% | 44% |
| tirzepatida | 2021-03-01 | 2017-12 | 17 (1) | 7% | 46% | 87% |
| dulaglutida | 2020-06-01 | 2017-10 | 39 (12) | 31% | 18% | 26% |
| retatrutida | 2023-05-01 | 2021-09 | 42 (7) | 4% | 37% | 90% |
| Ozempic | 2017-08-01 | 2017-08 | início da v1 | 65% | 100% | 100% |
| Wegovy | 2021-01-01 | 2017-08 | 6 (1) | 37% | 100% | 100% |
| Rybelsus | 2020-06-01 | 2019-08 | 15 (1) | 9% | 56% | 79% |
| Poviztra | 2025-10-01 | 2022-01 | 1 (1) | 0% | 0% | 14% |
| Extensior | 2025-10-01 | 2018-12 | 21 (1) | 6% | 3% | 3% |
| Ozivy | 2026-05-01 | 2024-02 | 1 (0) | 0% | 0% | 0% |
| Saxenda | 2017-08-01 | 2017-08 | início da v1 | 20% | 97% | 93% |
| Victoza | 2017-08-01 | 2017-08 | início da v1 | 12% | 62% | 35% |
| Olire | 2025-03-01 | 2018-06 | 92 (28) | 6% | 5% | 31% |
| Mounjaro | 2021-12-01 | 2017-12 | 17 (2) | 0% | 86% | 100% |
| Trulicity | 2019-04-01 | 2017-08 | 49 (5) | 18% | 82% | 59% |

"Em português" conta os vídeos mantidos pelo pré-filtro de idioma da v1.

## 5. Casos que pedem atenção

**Termos presentes desde o início da v1: Ozempic, Saxenda e Victoza.** O termo já aparecia
em ago/2017, o primeiro mês da v1. Os dados não mostram quando ele começou a circular, e a
data sugerida é o próprio início da v1. Começar antes é possível, mas a v1 não dá evidência
para isso. No caso do Ozempic, só 3% a 4% dos resultados da própria query citavam o termo
em 2017 e 2018. As primeiras janelas devem trazer muito ruído.

**Medicamentos de baixo volume que já existiam: dulaglutida e Trulicity.** Para termos
pouco buscados, um único mês sem nenhum vídeo quebra a continuidade, mesmo que o
medicamento já estivesse no mercado. Nesses dois casos, há conteúdo real antes da data
sugerida: 12 vídeos em português de dulaglutida e 5 de Trulicity. Uma alternativa
conservadora é recuar até a primeira menção, que custa poucas páginas de busca.

**Nomes comerciais recentes: Poviztra, Extensior, Ozivy e Olire.** A presença contínua só
começa entre 2025 e 2026. Mesmo depois disso, a fração de resultados que cita o termo
continua baixa. Extensior fica em 3% em 2025 e 18% em 2026, e Olire fica entre 21% e 31%.
A data de início não resolve esse ruído. Ele precisa ser tratado depois, pela citação do
termo nos metadados.

## 6. Por que não usar o Google Trends

O Google Trends foi considerado como critério alternativo e descartado como critério de
corte, por cinco motivos.

- **Mede procura, não oferta.** O Trends mostra quantas pessoas buscaram o termo. A data
  de início precisa refletir quando existiam vídeos publicados sobre ele.
- **Os valores são relativos ao pico.** A escala vai de 0 a 100 em relação ao maior valor
  do período consultado. Abaixo de um volume mínimo, o Google mostra zero. Com um pico
  muito alto em 2026, o interesse dos anos anteriores fica arredondado para zero.
- **A medição muda ao longo do tempo.** As linhas "Observação" do gráfico marcam mudanças
  no sistema de coleta do próprio Google, que podem produzir saltos artificiais.
- **É difícil de reproduzir.** Os valores vêm de amostras e mudam entre consultas e
  conforme o período escolhido.
- **Não cobre todas as queries.** Termos pouco buscados podem não ter dados, e o critério
  não se aplicaria às 16 queries.

O caso da semaglutida mostra o efeito. No Trends do YouTube, o interesse fica em zero até
2022. Na v1, porém, há 451 vídeos publicados antes de 2022 que citam o termo, e 100 deles
passam no pré-filtro de português. Entre eles estão "Ozempic | Semaglutida | Muito
promissor", de abr/2021, com 290 mil visualizações, e "Ozempic (Semaglutida) pode causar
Diabetes?", de abr/2021, com 180 mil. Começar em 2022 cortaria esses vídeos.

No Trends da pesquisa na web, a primeira busca registrada de semaglutida é de mar/2019,
perto da presença contínua na v1, que começa em mai/2019. O Trends pode servir como
contexto, para descrever quando o interesse público surgiu e explicar picos da série
temporal. Se for usado, convém registrar a data da consulta e os parâmetros, e guardar o
CSV exportado.

## 7. Limitações

- **A própria v1 é incompleta.** Muitas janelas da v1 foram cortadas pela API. Um mês sem
  nenhum vídeo na v1 pode ser um mês que a busca não trouxe, e não um mês sem conteúdo.
  Isso tende a empurrar a presença contínua para depois do início real.
- **Só metadados.** Um vídeo que fala do termo sem citá-lo no título, na descrição ou nas
  tags não conta.
- **Todos os idiomas contam.** A continuidade pode vir de vídeos em inglês ou espanhol
  antes de o termo circular em português. Essa escolha leva a datas mais cedo, o que é
  coerente com a seção 1.
- **O período da v1 começa em ago/2017.** Para termos já presentes nesse mês, os dados não
  indicam a data real de início.

## 8. Reprodução

O cálculo usa o dataset derivado da v1, com as colunas `title`, `description`, `tags` e
`published_at`.

```python
import unicodedata
import pandas as pd

df = pd.read_parquet("coletas/v1/derived/videos.parquet")


def norm(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


df["txt"] = (
    df.title.fillna("") + " " + df.description.fillna("") + " "
    + df.tags.map(lambda t: " ".join(t) if t is not None else "")
).map(norm)
df["ym"] = df.published_at.str[:7]
months = list(pd.period_range("2017-08", "2026-08", freq="M").astype(str))


def start_month(term):
    t = norm(term)
    stem = t[:-1] if t.endswith("a") else t  # "semaglutida" -> "semaglutid"
    present = set(df.loc[df.txt.str.contains(stem, regex=False), "ym"])
    first = min(present) if present else None
    continuous = next((m for i, m in enumerate(months) if all(x in present for x in months[i:])), None)
    return first, continuous


print(start_month("semaglutida"))  # ('2017-08', '2019-05')
```
