# OpenAPI Contract Fuzzer

Ferramenta de teste *black-box* para APIs REST guiada por contratos OpenAPI. O
projeto interpreta o contrato, gera casos-base e mutações estruturadas, executa
as requisições e registra divergências entre a resposta observada e o
comportamento documentado. Os achados são deduplicados e recebem uma prioridade
técnica auditável por meio de um sistema de inferência fuzzy Mamdani.

O objetivo é apoiar a descoberta e a triagem de inconsistências contratuais,
problemas de robustez e comportamentos de controle de acesso. Um achado não é,
por si só, uma causa raiz, um defeito confirmado ou uma vulnerabilidade.

O repositório oficial do trabalho é o do
[Forge URI](https://www.forge.uricer.edu.br/edersonszlachta/tcc-103495-levi).
O [GitHub](https://github.com/Levi-21545/api-fuzzer) é um espelho.

## Escopo e limitações

- suporte intencional a um subconjunto de OpenAPI usado pelo projeto, sem
  pretensão de implementar integralmente a especificação;
- execução externa à aplicação, sem instrumentação ou cobertura de código;
- geração *stateless* por operação, com suporte parcial a autenticação e sem
  sequenciamento *stateful* geral;
- sem fluxos completos de OAuth2, teste de carga ou confirmação automática de
  impacto de segurança;
- resultados limitados às aplicações, contratos, versões e configurações
  avaliados.

Referências locais recursivas são preservadas na validação das respostas. Na
geração e no percurso das mutações, cada schema pode aparecer até duas vezes
por ramo; isso não limita a profundidade validada da resposta. A geração encerra
ramos opcionais ou usa arrays vazios quando permitido. Se não conseguir gerar
um valor finito, falha explicitamente, sem enviar um caso-base inválido.
Ciclos formados apenas por aliases de `$ref` ou por herança recursiva `allOf`
são recusados; isso não acrescenta suporte geral a `oneOf` ou `anyOf`.

## Arquitetura

O fluxo interno separa interpretação do contrato, geração, execução, análise,
priorização e persistência. O analisador decide se uma resposta deve produzir
um achado; o sistema fuzzy atua somente depois dessa decisão.

![Arquitetura interna do fuzzer](docs/Diagrams/system-architecture.svg)

As campanhas reproduzíveis usam um runner específico para cada aplicação. O
runner prepara um alvo descartável, aguarda sua disponibilidade, executa o
fuzzer, captura a proveniência do ambiente e encerra a infraestrutura mesmo em
caso de falha. A deduplicação ocorre depois da captura dos dados brutos.

![Ciclo de uma execução experimental](docs/Diagrams/experimental-architecture.svg)

As fontes D2 estão em [`docs/Diagrams/`](docs/Diagrams/). Os SVGs podem ser
regenerados com D2 e o layout ELK:

```bash
d2 --layout elk --pad 32 \
  docs/Diagrams/system-architecture.d2 \
  docs/Diagrams/system-architecture.svg

d2 --layout elk --pad 32 \
  docs/Diagrams/experimental-architecture.d2 \
  docs/Diagrams/experimental-architecture.svg
```

O diretório também contém diagramas específicos da
[rastreabilidade](docs/Diagrams/run-traceability.svg) e da
[priorização fuzzy](docs/Diagrams/fuzzy-prioritization.svg).

## Instalação e verificações locais

Requisitos: Python 3.10 ou superior e `pip`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e ".[dev]"
```

```bash
pytest -v
```

Os testes verificam o núcleo do projeto sem iniciar as aplicações-alvo. As
campanhas com runners exigem Docker e dependências próprias das aplicações-alvo.

## Execução direta pelo CLI

```text
python -m fuzzer.main CONTRATO [opções]
```

`CONTRATO` é o caminho do OpenAPI 3 em YAML. O CLI não sobe nem derruba a
API: ela precisa estar no ar antes.

```bash
python -m fuzzer.main openapi.yml --base-url http://127.0.0.1:8000 --all
```

Exemplo com mais casos, uma requisição por vez:

```bash
python -m fuzzer.main openapi.yml \
  --base-url http://127.0.0.1:8000 \
  --all \
  --level 2 \
  --max 20 \
  --max-pairs 10 \
  --concurrency 1 \
  --delay 250 \
  --timeout 10
```

### Alvo e seleção

| Opção | Padrão | Efeito |
|---|---|---|
| `--base-url URL` | 1º `servers` do contrato | URL da API testada |
| `--all` | desligado | Todas as operações do contrato |
| `--limit N` | 10 | Primeiras N operações (ignorado com `--all`) |
| `--path GLOB` | — | Só caminhos que casam com o glob, ex. `/users/*` |
| `--exclude-path GLOB` | — | Remove caminhos; pode repetir |

Sem `--all`, `--limit` ou `--path`, só as 10 primeiras operações rodam.
Use `--exclude-path` para rotas destrutivas, como as que reiniciam o banco.

### Geração

| Opção | Padrão | Efeito |
|---|---|---|
| `--level 0` | | Só o caso-base válido pelo contrato |
| `--level 1` | ✓ | Caso-base + uma mutação por requisição |
| `--level 2` | | Nível 1 + pares de mutações compatíveis |
| `--max N` | 10 | Máximo de mutações isoladas por payload |
| `--max-pairs N` | 10 | Máximo de pares por payload (só nível 2) |

Os limites são tetos: o contrato define quantas mutações existem. Em
contratos pequenos, aumentá-los pode não gerar nenhum caso novo.

### Execução

| Opção | Padrão | Efeito |
|---|---|---|
| `--concurrency N` | 5 | Requisições simultâneas |
| `--delay MS` | 0 | Pausa entre requisições, em milissegundos |
| `--timeout S` | 10 | Tempo limite de cada requisição, em segundos |

Concorrência alta pode gerar 5xx por sobrecarga, que não são defeito do
contrato. Para resultados comparáveis, use `--concurrency 1`.

### Autenticação

| Opção | Efeito |
|---|---|
| `--auth arquivo.yaml` | Injeta cabeçalhos fixos ou obtidos por uma requisição de login |
| `--auto-auth` | Acha `register`/`signup` e `login`/`signin`/`token` no contrato, cria um usuário aleatório e usa o token devolvido |
| `--auth-probe` | Repete cada operação protegida sem token e com token inválido |

[`auth.yaml`](auth.yaml) traz os dois formatos aceitos por `--auth`.
`--auth-probe` só tem efeito quando há credencial (`--auth` ou `--auto-auth`).
Tokens e cabeçalhos de autenticação são redigidos antes de gravar.

### Saída

| Opção | Padrão | Efeito |
|---|---|---|
| `--output-dir DIR` | `output` | Pasta onde a run é criada |
| `--run-id ID` | data e hora | Nome da pasta da run; não pode existir |
| `--experiment-id ID` | — | Agrupa runs de um mesmo experimento no manifesto |
| `--target-id ID` | nome do contrato | Nome da aplicação no manifesto e no visualizador |
| `--run-number N` | — | Número da repetição; exigido para montar pacotes |
| `--no-deduplicate` | desligado | Pula a deduplicação ao final |

O resultado fica em `DIR/ID/` (ver [Artefatos](#artefatos-e-pós-processamento)).
`python -m fuzzer.main --help` lista as mesmas opções.

## Reprodução por runners

Os runners abaixo administram a infraestrutura local. Eles verificam
pré-condições, iniciam e preparam a aplicação, chamam o runner comum
[`run_experiment.sh`](scripts/experiments/run_experiment.sh), coletam logs e
metadados, encerram o alvo e executam a deduplicação. Não é necessário subir ou
derrubar os contêineres manualmente.

Todos usam `.venv/bin/python` por padrão e aceitam `PYTHON_BIN` para outro
interpretador. Os checkouts externos são procurados em `../mock-projects`, a
menos que as variáveis indicadas abaixo sejam definidas.

| Alvo | Runner | Pré-requisitos e configuração externa |
|---|---|---|
| VAmPI | [`run_vampi_pilot.sh`](scripts/experiments/run_vampi_pilot.sh) | Docker, `curl` e contrato em `$MOCK_ROOT/VAmPI` |
| Spring Petclinic REST | [`run_petclinic_pilot.sh`](scripts/experiments/run_petclinic_pilot.sh) | Docker, `curl` e checkout em `$PETCLINIC_ROOT` |
| OWASP crAPI | [`run_crapi_pilot.sh`](scripts/experiments/run_crapi_pilot.sh) | Docker Compose, `curl` e checkout em `$CRAPI_ROOT` |
| RealWorld/Conduit | [`run_realworld_pilot.sh`](scripts/experiments/run_realworld_pilot.sh) | Docker Compose, `curl`, `jq`, contrato em `$REALWORLD_SPEC_ROOT`, backend em `$REALWORLD_BACKEND_ROOT` no commit fixado e build local (abaixo) |
| Meilisearch | [`run_meilisearch_experiment.sh`](scripts/experiments/run_meilisearch_experiment.sh) | Docker, `curl`, `jq`, `shasum` e acesso para baixar o contrato oficial fixado |

Exemplo de uma run L2 identificada, usando a VAmPI:

```bash
EXPERIMENT_ID=TCC-EXEMPLO-001 \
LEVEL=2 \
MAX_MUTATIONS=20 \
MAX_PAIRS=10 \
bash scripts/experiments/run_vampi_pilot.sh
```

Os runners das quatro aplicações de desenvolvimento aceitam as mesmas
variáveis de nível e orçamento. O runner do Meilisearch fixa a configuração
confirmatória em L2, 20 mutações isoladas e 10 pares; `REPETITIONS` controla a
quantidade de execuções:

```bash
EXPERIMENT_ID=TCC-EXEMPLO-001 \
REPETITIONS=1 \
bash scripts/experiments/run_meilisearch_experiment.sh
```

`RUN_ID` e `OUTPUT_ROOT` permitem identificar a execução e alterar o destino
dos artefatos. `HOST_PORT` também está disponível em VAmPI, Petclinic,
RealWorld e Meilisearch; o runner da crAPI usa a porta 8888 definida por sua
stack. Um diretório de run existente nunca é sobrescrito.

### Imagens e builds dos alvos

Petclinic, VAmPI e Meilisearch usam referências por digest. Na crAPI,
[`crapi-images.yaml`](scripts/experiments/crapi-images.yaml) complementa o
Compose original apenas com as nove imagens usadas pelo runner e a plataforma
`linux/amd64` do Mongo. O serviço opcional de gateway do Compose original não
é iniciado pelo runner. Os digests preservam as imagens das verificações locais;
não representam atualização das aplicações.

#### RealWorld

O backend do RealWorld não tem imagem publicada. Ele é construído uma vez, a
partir do checkout `realworld-django-ninja` no commit `04ef47c`, e todas as
repetições usam essa mesma imagem. O runner não faz build.

```bash
export REALWORLD_BACKEND_ROOT="${REALWORLD_BACKEND_ROOT:-../mock-projects/realworld-django-ninja}"
test "$(git -C "$REALWORLD_BACKEND_ROOT" rev-parse HEAD)" = \
  04ef47ced437ee8795a13bdcbc2eff2be19e33bd
test -z "$(git -C "$REALWORLD_BACKEND_ROOT" status --porcelain)"

docker build \
  --tag api-fuzzer-realworld:04ef47c \
  --label org.opencontainers.image.revision=04ef47ced437ee8795a13bdcbc2eff2be19e33bd \
  "$REALWORLD_BACKEND_ROOT"
```

O runner exige a tag `api-fuzzer-realworld:04ef47c` com esse rótulo de commit,
resolve a tag para o ID da imagem antes de subir o alvo e grava esse ID em
`inputs.target_image` do manifesto e em `data/target_images.json`. Se a imagem
for reconstruída entre repetições, o ID muda e `analyze_final.py` recusa a
campanha por metadados divergentes.

O Dockerfile do backend parte de `python:3.12-slim-bookworm` e instala as
dependências sem versões fixas, então cada build pode gerar um executável
diferente:

| | Imagem | Python | Construída em |
|---|---|---|---|
| Coleta publicada | `sha256:3bb0bcd5f84c…` | 3.12.14 | 04/09/2026 |
| Build novo | ID registrado em cada campanha | o da época do build | data do build |

A imagem da coleta publicada não está mais disponível. Campanhas com um build
novo são uma coleta nova, não uma reexecução da publicada; a análise publicada
continua verificável sem as aplicações (ver
[`experiments/tcc-2026/final/README.md`](experiments/tcc-2026/final/README.md)).

## Artefatos e pós-processamento

Cada execução cria `output/experiments/<experimento>/<alvo>/<run-id>/` quando
iniciada por um runner, ou `output/<run-id>/` na execução direta padrão. A
estrutura principal é:

```text
<run-id>/
├── run_manifest.json
├── data/
│   ├── execution_plan.json
│   ├── results.json
│   └── ... proveniência específica do alvo
└── analysis/
    ├── analysis_findings.json
    ├── analysis_report.md
    ├── findings_unique.json
    ├── metrics.json
    └── deduplication_report.md
```

O manifesto registra configuração, revisão do código, hashes, horários,
contagens e estado da execução. `case_id` correlaciona plano, requisição,
resposta e achado. A deduplicação usa uma assinatura operacional *black-box*
para reunir observações equivalentes sem tratá-las como a mesma causa raiz.

O CLI deduplica automaticamente uma execução concluída. Os runners usam
`--no-deduplicate`, capturam primeiro a proveniência do alvo e chamam depois o
pós-processador. Uma run também pode ser processada novamente sem executar a
API:

```bash
PYTHONPATH=src python scripts/experiments/deduplicate_run.py \
  output/experiments/<experimento>/<alvo>/<run-id>
```

## Priorização fuzzy

O modelo atual (`mamdani-behavior-evidence-access-v3`) recebe três antecedentes:

- contradição entre o comportamento observado e o contrato;
- força da evidência disponível para o achado;
- exposição observada em testes de controle de acesso.

Seis regras Mamdani produzem um score entre 0 e 1, convertido nas faixas `LOW`,
`MEDIUM` e `HIGH`. Cada achado preserva os valores de entrada, graus de
pertinência, regras ativadas e eventual uso do fallback, permitindo auditar a
classificação.

O score expressa **prioridade técnica para triagem**. Ele não estima
explorabilidade, impacto real ou gravidade de segurança e não substitui a
análise humana do achado. O desenho do modelo está resumido no
[diagrama de priorização](docs/Diagrams/fuzzy-prioritization.svg).

## Estado experimental

A coleta final executou 25 campanhas, cinco por API. Runs, resultados e
contratos estão em [`experiments/tcc-2026/final/`](experiments/tcc-2026/final/README.md).

Os [oito pilotos canônicos](experiments/tcc-2026/pilots/README.md) e a confirmação
histórica do Meilisearch tiveram papéis próprios no desenvolvimento e na
avaliação do FIS. Os [registros das duas avaliações do FIS](experiments/tcc-2026/fis-evaluation/README.md)
(fichas, votos, consenso e métricas) também estão publicados.

## Visualização dos resultados

O diretório [`viewer/`](viewer/README.md) contém uma interface local, somente
leitura, para navegar pelo pacote final e por campanhas avulsas: da API ao ID
semântico, à assinatura estrita e ao caso, com requisição, resposta e FIS lado
a lado. Ela não recalcula nenhum número; cada valor exibido vem de um arquivo
publicado. Não há dependências além do Python:

```bash
python3 viewer/serve.py
```

Depois, abra `http://127.0.0.1:8765/`. O [README do visualizador](viewer/README.md)
traz o mapa das telas, o significado de cada contagem e as opções para incluir
campanhas locais.

### Montar um pacote

[`build_package.py`](scripts/experiments/build_package.py) junta campanhas
quaisquer, feitas pelo CLI ou pelos runners, num pacote que o visualizador abre
com os agregados por API. Recebe o destino e as pastas das campanhas (ou pastas
que as contenham):

```bash
PYTHONPATH=src .venv/bin/python scripts/experiments/build_package.py \
  output/packages/meu-pacote output/vampi-r1 output/vampi-r2 output/realworld-r1
```

| Regra | Motivo |
|---|---|
| a API de cada campanha é o `target_id` do manifesto (no CLI, `--target-id` ou o nome do contrato) | agrupar as campanhas |
| campanhas da mesma API têm `--run-number` distintos | numerar a presença dos IDs semânticos |
| campanhas da mesma API têm o mesmo contrato, alvo e configuração | comparar as repetições |
| todas vêm do mesmo commit do fuzzer, sem alterações locais | proveniência |

Nível, orçamento e quantidade de campanhas são livres. O pacote não traz
`results.md`; o pacote do artigo continua sendo gerado e validado por
`analyze_final.py`, que exige o protocolo final.

```bash
python3 viewer/serve.py --include-output
```

## Estrutura do código

- `src/fuzzer/parser/`: interpretação do contrato OpenAPI;
- `src/fuzzer/generator/` e `src/fuzzer/mutator/`: casos-base e mutações;
- `src/fuzzer/orchestrator/`: autenticação, plano e coordenação da execução;
- `src/fuzzer/executor/`: cliente HTTP assíncrono e resultados brutos;
- `src/fuzzer/analysis/`: detecção, priorização fuzzy e deduplicação;
- `src/fuzzer/utils/`: manifesto, persistência, redação e utilitários;
- `scripts/experiments/`: runners e pós-processamento experimental;
- `experiments/tcc-2026/`: pilotos e coleta final;
- `viewer/`: visualizador local dos artefatos, somente leitura;
- `docs/`: artigo e fontes dos diagramas.
