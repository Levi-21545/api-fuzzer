# Avaliação do FIS (Etapa 1)

Registros das duas avaliações de prioridade descritas no artigo. Nas duas,
três instâncias de modelos de linguagem (GPT-5.6 Sol e GPT-5.6 Terra)
classificaram cada família sem ver a classificação do analisador nem o escore
do FIS. Prevaleceu a maioria; as famílias sem maioria foram decididas por uma
quarta instância. A seção [Avaliadores](#avaliadores) diz qual modelo fez o
quê.

| Avaliação | Pasta | Famílias | Números do artigo |
|---|---|---:|---|
| Desenvolvimento (pilotos L2 de VAmPI, Petclinic, crAPI e RealWorld) | [`desenvolvimento/`](desenvolvimento/) | 161 | Seções 6.1 e 6.2: 99/59/3, acurácia 0,298, macro-F1 0,254, erro ordinal 0,702, modelo revisado 1,000 |
| Validação externa no Meilisearch v1.45.1 | [`meilisearch/`](meilisearch/) | 134 | Seção 6.3: 122 sustentadas, 120/122 contra 4/122 e a tabela de métricas |

As 25 campanhas finais não passaram por essa avaliação; estão em
[`../final/`](../final/README.md).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| [`rubric.md`](rubric.md) | Critérios entregues aos avaliadores do Meilisearch, sem alterações. O `blind_families.json` citado nela é `meilisearch/blind_families.json`. |
| [`mensagens-de-tarefa.md`](mensagens-de-tarefa.md) | Texto que cada instância recebeu ao ser acionada, incluindo os critérios do desenvolvimento. |
| `*/blind_families.json` | Fichas que os avaliadores receberam: contrato, requisição (credenciais ocultadas) e resposta. |
| `meilisearch/rater_{a,b,c}.json`, `desenvolvimento/family_rater_{a,b,c}.json` | Voto de cada instância: validade, prioridade, confiança e justificativa. |
| `meilisearch/adjudication*.json`, `desenvolvimento/family_adjudication.json` | Famílias sem maioria e a decisão da quarta instância. |
| `meilisearch/consensus.json` | Referência final e concordância entre as instâncias. |
| `meilisearch/private_family_map.json` | Liga cada ficha às assinaturas das cinco campanhas de onde ela veio. Os avaliadores não tiveram acesso a ele. |
| `meilisearch/confirmatory_analysis.json` | Escore do FIS e da regra de status por família, matrizes de confusão e métricas. |
| `meilisearch/supplementary_analysis.{py,json}` | Números complementares pedidos pela banca. Ver [abaixo](#números-complementares-do-meilisearch). |
| `meilisearch/human_check.py` | Conferência humana às cegas. Ver [abaixo](#conferência-humana-às-cegas). |
| `fis_vs_rule_table.{py,json}` | FIS comparado com uma tabela de regras sem lógica *fuzzy*. Ver [abaixo](#fis-e-tabela-de-regras). |
| `desenvolvimento/analysis.json` | Consenso, previsões e métricas da avaliação de desenvolvimento. |

## Refazer as contas

```bash
# Meilisearch: refaz o consenso a partir dos votos (regrava os mesmos arquivos)
python3 experiments/tcc-2026/fis-evaluation/meilisearch/build_consensus.py

# Meilisearch: números complementares pedidos pela banca
python3 experiments/tcc-2026/fis-evaluation/meilisearch/supplementary_analysis.py

# FIS comparado com a tabela de regras sem lógica fuzzy
.venv/bin/python experiments/tcc-2026/fis-evaluation/fis_vs_rule_table.py

# Desenvolvimento: refaz fichas, consenso e métricas a partir dos pilotos publicados
.venv/bin/python experiments/tcc-2026/fis-evaluation/desenvolvimento/analyze_family_ratings.py
```

A saída do último comando deve ser idêntica a `desenvolvimento/analysis.json`.
As campanhas do Meilisearch da Etapa 1 não foram preservadas; por isso, os
escores do FIS desse conjunto estão em `confirmatory_analysis.json` como foram
gravados.

## Avaliadores

Levantado dos logs locais do Codex das sessões de 01/08/2026. Os logs não
foram publicados. O modelo de cada instância aparece duas vezes nesses logs, no
pedido da sessão principal e no registro da própria instância, e as duas fontes
coincidem. Horários de Brasília.

| Avaliação | Papel | Arquivo de votos | Modelo | Início |
|---|---|---|---|---|
| Desenvolvimento | A | `family_rater_a.json` | GPT-5.6 Sol | 19:04 |
| Desenvolvimento | B | `family_rater_b.json` | GPT-5.6 Terra | 19:04 |
| Desenvolvimento | C | `family_rater_c.json` | GPT-5.6 Sol | 19:05 |
| Desenvolvimento | Adjudicação | `family_adjudication.json` | GPT-5.6 Terra | 19:13 |
| Meilisearch | A | `rater_a.json` | GPT-5.6 Terra | 22:40 |
| Meilisearch | B | `rater_b.json` | GPT-5.6 Terra | 22:40 |
| Meilisearch | C | `rater_c.json` | GPT-5.6 Sol | 22:40 |
| Meilisearch | Adjudicação | `adjudication.json` | GPT-5.6 Sol | 22:47 |

| Condição | Valor |
|---|---|
| Ferramenta | Codex 0.146.0-alpha.9.2; cada instância foi um sub-agente criado pela sessão principal |
| Identificadores | `gpt-5.6-sol` e `gpt-5.6-terra`, sem *snapshot* datado. Na lista de modelos da ferramenta, Sol aparece como "Latest frontier agentic coding model" e Terra como "Balanced agentic coding model for everyday work" |
| Raciocínio | `high` em todas as instâncias |
| Temperatura | Não definida; valor padrão da ferramenta |
| Critérios e fichas | Meilisearch: `rubric.md` e `meilisearch/blind_families.json`; os logs mostram que as instâncias leram os dois. Desenvolvimento: os critérios estavam na própria mensagem de tarefa |
| Mensagem de tarefa | Recuperada em 06/12/2026 e publicada em [`mensagens-de-tarefa.md`](mensagens-de-tarefa.md), com o método e a conferência |
| Contexto no Meilisearch | Os avaliadores A, B e C não começaram do zero: reutilizaram as instâncias que haviam sido a adjudicação, o B e o C do desenvolvimento. A adjudicação do Meilisearch foi uma instância nova |
| Isolamento | Os avaliadores não receberam os votos uns dos outros nem as saídas do FIS. A adjudicação do desenvolvimento recebeu os três votos de cada uma das sete famílias que decidiu; a do Meilisearch, só as fichas. As instâncias rodaram no repositório com permissão de leitura; os registros não mostram leitura do código do analisador |

No Meilisearch, o avaliador B não julgou ficha a ficha: gerou os 134 votos com
um único comando `jq`, que atribui a prioridade conforme o contexto do teste e o
status observado. Por isso ele deu `MEDIUM` às 84 famílias de credencial
inválida.

Versões anteriores do artigo citavam GPT-5.6 Luna nas duas avaliações; os logs
mostram Sol e Terra. Votos, consenso e números não mudam.

## Números complementares do Meilisearch

`meilisearch/supplementary_analysis.py` responde ao e-mail da banca de
05/12/2026. Ele recalcula, a partir dos arquivos publicados nesta pasta, cada
número citado no e-mail e confere um por um. Se houver conferências humanas às
cegas (`human_rater_*.json`), compara-as também. Usa só a biblioteca padrão do
Python e não executa o fuzzer nem o FIS.

### Fontes

| Arquivo | O que o script usa |
|---|---|
| `blind_families.json` | Contexto do teste, status observado e se esse status está documentado no contrato |
| `consensus.json` | Referência: validade e prioridade final de cada família |
| `confirmatory_analysis.json` | Prioridade do FIS e da regra só-status de cada família, como foram gravadas |
| `rater_{a,b,c}.json` | Votos de cada instância |
| `../rubric.md` | Só o hash, para garantir que a conferência humana usou a mesma rubrica |
| `human_rater_*.json` | Opcional: conferências humanas |

### O que calcula

Acerto é a prioridade igual à da referência. Prioridade nula (família que o
avaliador não sustentou) nunca conta como acerto. A classe majoritária é a
linha de base que prevê `LOW` para todas as famílias.

| Chave do JSON | Conteúdo | Famílias |
|---|---|---:|
| `supported` | Acertos do FIS, da regra só-status e da classe majoritária | 122 sustentadas pela referência |
| `groups` | A mesma contagem por contexto, status e status documentado ou não | 122, separadas |
| `without_credential` | A mesma contagem sem as famílias de credencial inválida | 38 |
| `medium` | A mesma contagem nas famílias que a referência classificou como `MEDIUM`, e as que o FIS errou | 6 |
| `raters` | Concordância de cada instância com o FIS e as prioridades que ela deu | 122 |
| `unanimously_supported`, `same_priority_among_unanimously_supported` | Famílias que as três instâncias sustentaram e, entre elas, quantas receberam a mesma prioridade das três | 134 |
| `human_check` | Concordância de cada pessoa com a referência, o FIS, as linhas de base, cada instância e as outras pessoas | 38 |
| `human_check.*.agrees_with_reference`, `disagrees_with_reference` | Acertos do FIS e das linhas de base nas famílias em que a pessoa e a referência deram a mesma faixa, e nas demais | 38, separadas |
| `email_check` | Cada número citado no e-mail ao lado do valor calculado | — |
| `inputs_sha256` | Hash de cada arquivo lido | — |

A concordância das instâncias com o FIS é contada sobre as 122 famílias
sustentadas pela referência. É a única leitura que reproduz os valores 120, 36 e
119 citados no e-mail.

### Uso

```bash
python3 experiments/tcc-2026/fis-evaluation/meilisearch/supplementary_analysis.py
```

O comando grava `supplementary_analysis.json` na mesma pasta e imprime uma linha
por número do e-mail (`ok` ou `MISMATCH`), além do resumo de cada conferência
humana. A saída é a mesma a cada execução. `--dir PASTA` lê e grava em outra
pasta com os mesmos arquivos.

O terminal mostra só totais. Os detalhes por família ficam no JSON; quem for
fazer a conferência humana não deve abri-lo antes de terminar.

O script ignora, com aviso, conferências humanas sem `finished_at`. Ele recusa
as que têm hash de fichas ou de rubrica diferente e as que não cobrem
exatamente as 38 famílias.

## Conferência humana às cegas

`meilisearch/human_check.py` conduz uma classificação humana das mesmas fichas,
para comparar com a referência dos modelos e com o FIS. Cada pessoa gera o
próprio arquivo, sem ver as respostas das outras.

### Famílias

São as 38 famílias que a referência sustenta e que não são de credencial
inválida. As 84 de credencial inválida ficam de fora porque são quase iguais
entre si e concentram a diferença entre o FIS e a regra só-status.

### Procedimento

1. O programa mostra `rubric.md` e as instruções das fichas. A pessoa digita
   `sim` para começar.
2. As 38 fichas aparecem uma de cada vez, em ordem aleatória. A semente fica
   gravada no arquivo.
3. Cada ficha é o registro de `blind_families.json`, igual ao que os modelos
   receberam. Não há escore, faixa, classificação do analisador nem voto de
   outro avaliador.
4. Para cada ficha, o programa pergunta:
   - a validade: sustentada, não sustentada ou indeterminada;
   - a prioridade (LOW, MEDIUM ou HIGH), só se a família for sustentada;
   - a evidência que falta, só se for indeterminada;
   - a confiança, de 0 a 100;
   - uma justificativa curta, obrigatória.
5. Cada resposta é gravada na hora e não pode ser alterada. Se o programa for
   interrompido, o mesmo comando retoma da ficha seguinte.

```bash
python3 experiments/tcc-2026/fis-evaluation/meilisearch/human_check.py --rater NOME
```

O resultado vai para `meilisearch/human_rater_NOME.json`. `--output` grava em
outro caminho. `--seed` fixa a ordem e só vale ao começar. Depois de concluir,
`supplementary_analysis.py` inclui a conferência na chave `human_check`.

### Arquivo gerado

| Campo | Conteúdo |
|---|---|
| `rater` | Nome informado em `--rater` |
| `selection` | Critério de escolha das 38 famílias |
| `seed`, `order` | Semente e ordem em que as fichas apareceram |
| `blind_families_sha256`, `rubric_sha256` | Hash das fichas e da rubrica mostradas |
| `started_at`, `finished_at` | Início e fim, em UTC. `finished_at` fica nulo até a última resposta |
| `ratings` | Uma resposta por ficha: `blind_id`, `validity`, `priority`, `confidence` (0 a 1), `rationale`, `missing_evidence` e `answered_at` |

### Limites

- A pessoa não vê as saídas, mas pode conhecer o FIS. É o caso do autor, que
  desenhou as regras.
- Quem for avaliar não deve abrir antes `consensus.json`,
  `confirmatory_analysis.json`, `supplementary_analysis.json` nem os votos dos
  modelos.
- As 38 famílias foram escolhidas pela validade da referência. Quem avalia
  sabe, por este texto, que os modelos consideraram todas sustentadas, mas
  responde à validade mesmo assim.

## FIS e tabela de regras

Na banca, perguntou-se se a melhora sobre o modelo inicial veio da lógica
*fuzzy* ou das novas informações usadas nas entradas do FIS.
`fis_vs_rule_table.py` separa as duas coisas: compara o FIS com uma tabela de
regras que usa as mesmas informações, mas decide a faixa sem lógica *fuzzy*.

### A tabela de regras

É a função `_rubric_candidate_prediction`, em
[`desenvolvimento/analyze_family_ratings.py`](desenvolvimento/analyze_family_ratings.py).
Ela foi escrita na avaliação de desenvolvimento como uma das variantes
comparadas, ao lado do modelo inicial (`v2`), da regra de status
(`status_only`) e do FIS (`v3`). No desenvolvimento, acertou 156 das 161
famílias.

A função lê da ficha da família o contexto do teste, o status, se o status
está documentado, se o corpo segue o esquema e quantas vezes o achado
ocorreu. Com uma sequência de `if`, leva cada caso direto a uma faixa. Ela não
tem pertinências, regras ponderadas nem escore. O script a importa sem
alterá-la.

### Tabela verdade

Para cada situação que o fuzzer distingue, o script monta uma ficha mínima e
passa pela tabela de regras. As mesmas situações vão pelo FIS de
`src/fuzzer/analysis/fuzzy_engine.py`, com as entradas que o código atribui.
O escore depende só das entradas, então é o mesmo em qualquer campanha e em
qualquer API.

| Caso | Resposta | Entradas do FIS¹ | Escore | Faixa do FIS | Tabela de regras |
|---|---|---|---:|---|---|
| Deveria ser rejeitado² | 5xx ou sem resposta | 1,0 / 0,5 / 0 | 0,5 | MEDIUM | MEDIUM |
| Deveria ser rejeitado² | rejeitado (3xx ou 4xx) | 0,15 / 0,5 / 0 | 0,16 | LOW | LOW |
| Mutação inválida | 2xx (aceita) | 0,7 / 0,5 / 0 | 0,5 | MEDIUM | MEDIUM |
| Teste de credencial | 2xx com credencial inválida | 0,7 / 0,5 / 0,6 | 0,5 | MEDIUM | MEDIUM |
| Teste de credencial | 2xx sem credencial | 0,7 / 0,5 / 1,0 | 0,73 | HIGH | HIGH |
| Válido | 5xx ou sem resposta, 3 vezes ou mais | 1,0 / 1,0 / 0 | 0,84 | HIGH | HIGH |
| Válido | 5xx, menos de 3 vezes | 1,0 / 0,5 / 0 | 0,5 | MEDIUM | MEDIUM |
| Válido | sem resposta, menos de 3 vezes | 1,0 / 0,5 / 0 | 0,5 | MEDIUM | **HIGH** |
| Válido | 2xx com corpo fora do esquema | 0,65 / 0,5 / 0 | 0,5 | MEDIUM | MEDIUM |
| Válido | 400 não documentado, em operação com corpo | 0,6 / 0,5 / 0 | 0,5 | MEDIUM | **LOW** |
| Válido | 2xx não documentado | 0,25 / 0,5 / 0 | 0,17 | LOW | LOW |
| Válido | outros 3xx e 4xx | 0,2 / 0,5 / 0 | 0,16 | LOW | LOW |
| Válido | 2xx documentado e corpo conforme | 0 / 0,5 / 0 | 0,16 | LOW | LOW |

¹ Contradição / força da evidência / exposição de acesso.
² Mutação inválida ou teste de credencial.

As duas só divergem em duas situações. Um 400 não documentado a uma requisição
válida, em operação com corpo, tem linha própria no FIS (`MEDIUM`); na tabela
de regras, cai em "outros 3xx e 4xx" (`LOW`). Uma requisição válida sem
resposta vai a `HIGH` na tabela de regras já na primeira vez; no FIS, só a
partir da terceira.

### Resultado no Meilisearch

Acertos de cada abordagem contra a referência, nos mesmos recortes de
[`supplementary_analysis.py`](#números-complementares-do-meilisearch):

| Recorte | Famílias | FIS | Tabela de regras | Somente status | Classe majoritária |
|---|---:|---:|---:|---:|---:|
| Todas as famílias sustentadas | 122 | 120 | 118 | 4 | 116 |
| Sem credencial inválida | 38 | 36 | 34 | 4 | 32 |
| `MEDIUM` na referência | 6 | 4 | 2 | 4 | 0 |
| Consenso entre a referência e o autor | 33 | 33 | 33 | 0 | 32 |

O FIS e a tabela de regras só divergem em duas famílias, ambas mutações
válidas rejeitadas com 400 não documentado:

| Operação | Referência | FIS | Tabela de regras |
|---|---|---|---|
| `PATCH /indexes/{index_uid}/settings/chat` | MEDIUM | MEDIUM | LOW |
| `POST /dynamic-search-rules` | MEDIUM | MEDIUM | LOW |

Os cinco erros da tabela de regras no desenvolvimento foram do mesmo tipo
(400 não documentado a casos válidos da crAPI), segundo
`rubric_candidate_mismatches` em `desenvolvimento/analysis.json`. A diferença
entre as duas vem dessa regra, e não da inferência *fuzzy*.

### Escores que o FIS produz

Nas situações da tabela verdade, o FIS produz cinco escores: 0,16, 0,17, 0,5,
0,73 e 0,84. Outras seis combinações dos mesmos valores de entrada dariam
0,31, 0,34, 0,54, 0,69, 0,7 e 0,71, mas o fuzzer nunca as atribui. Todas
exigem exposição de acesso acima de 0 junto com uma contradição diferente de
0,7. O código só atribui exposição quando um teste de credencial recebe 2xx, e
nesse caso a contradição é sempre 0,7.

### Uso

```bash
.venv/bin/python experiments/tcc-2026/fis-evaluation/fis_vs_rule_table.py
```

O terminal mostra um relatório em quatro seções, com as mesmas tabelas deste
README, as porcentagens de acerto e um resumo no fim. A saída é a mesma a cada
execução. O resultado completo vai para `fis_vs_rule_table.json`:

| Chave | Conteúdo |
|---|---|
| `truth_table` | Cada situação: entradas do FIS, escore, faixa do FIS e faixa da tabela de regras |
| `meilisearch.hits` | Acertos de cada abordagem por recorte |
| `meilisearch.fis_and_rule_table_differ` | Famílias sustentadas em que o FIS e a tabela de regras divergem |
| `fis_scores.produced_by_the_fuzzer` | Escores das situações da tabela verdade |
| `fis_scores.only_in_combinations_never_assigned` | Escores que só surgiriam em combinações que o fuzzer não atribui, com um exemplo de entradas |
