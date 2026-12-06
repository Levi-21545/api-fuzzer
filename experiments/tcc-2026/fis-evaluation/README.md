# Avaliação do FIS (Etapa 1)

Registros das duas avaliações de prioridade descritas no artigo. Nas duas,
três instâncias do mesmo modelo de linguagem classificaram cada família sem
ver a classificação do analisador nem o escore do FIS. Prevaleceu a maioria; as
famílias sem maioria foram decididas por uma quarta instância.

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
| `*/blind_families.json` | Fichas que os avaliadores receberam: contrato, requisição (credenciais ocultadas) e resposta. |
| `meilisearch/rater_{a,b,c}.json`, `desenvolvimento/family_rater_{a,b,c}.json` | Voto de cada instância: validade, prioridade, confiança e justificativa. |
| `meilisearch/adjudication*.json`, `desenvolvimento/family_adjudication.json` | Famílias sem maioria e a decisão da quarta instância. |
| `meilisearch/consensus.json` | Referência final e concordância entre as instâncias. |
| `meilisearch/private_family_map.json` | Liga cada ficha às assinaturas das cinco campanhas de onde ela veio. Os avaliadores não tiveram acesso a ele. |
| `meilisearch/confirmatory_analysis.json` | Escore do FIS e da regra de status por família, matrizes de confusão e métricas. |
| `meilisearch/supplementary_analysis.{py,json}` | Números complementares pedidos pela banca. Ver [abaixo](#números-complementares-do-meilisearch). |
| `desenvolvimento/analysis.json` | Consenso, previsões e métricas da avaliação de desenvolvimento. |

## Refazer as contas

```bash
# Meilisearch: refaz o consenso a partir dos votos (regrava os mesmos arquivos)
python3 experiments/tcc-2026/fis-evaluation/meilisearch/build_consensus.py

# Meilisearch: números complementares pedidos pela banca
python3 experiments/tcc-2026/fis-evaluation/meilisearch/supplementary_analysis.py

# Desenvolvimento: refaz fichas, consenso e métricas a partir dos pilotos publicados
.venv/bin/python experiments/tcc-2026/fis-evaluation/desenvolvimento/analyze_family_ratings.py
```

A saída do último comando deve ser idêntica a `desenvolvimento/analysis.json`.
As campanhas do Meilisearch da Etapa 1 não foram preservadas; por isso, os
escores do FIS desse conjunto estão em `confirmatory_analysis.json` como foram
gravados.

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
avaliador não sustentou) nunca conta como acerto. "Tudo LOW" é a linha de base
que prevê `LOW` para todas as famílias.

| Chave do JSON | Conteúdo | Famílias |
|---|---|---:|
| `supported` | Acertos do FIS, da regra só-status e do tudo LOW | 122 sustentadas pela referência |
| `groups` | A mesma contagem por contexto, status e status documentado ou não | 122, separadas |
| `without_credential` | A mesma contagem sem as famílias de credencial inválida | 38 |
| `medium` | A mesma contagem nas famílias que a referência classificou como `MEDIUM`, e as que o FIS errou | 6 |
| `raters` | Concordância de cada instância com o FIS e as prioridades que ela deu | 122 |
| `unanimously_supported`, `same_priority_among_unanimously_supported` | Famílias que as três instâncias sustentaram e, entre elas, quantas receberam a mesma prioridade das três | 134 |
| `human_check` | Concordância de cada pessoa com a referência, o FIS, a regra só-status, o tudo LOW, cada instância e as outras pessoas | 38 |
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
