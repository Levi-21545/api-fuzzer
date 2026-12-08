# Achados HIGH da coleta final

Evidência dos três IDs semânticos que receberam prioridade `HIGH` nas 25
campanhas finais. O script lê só o pacote publicado; a leitura do
código-fonte das APIs está [abaixo](#código-fonte-das-apis), como evidência
e não como veredito.

| API | Operação | Contexto | Resposta | Escore | Campanhas |
|---|---|---|---|---:|---:|
| Petclinic REST | `POST /owners` | caso-base | 500 `ConstraintViolationException` | 0,84 | 5/5 |
| Petclinic REST | `POST /users` | caso-base | 500 `IllegalArgumentException` | 0,84 | 5/5 |
| crAPI | `GET /workshop/api/shop/return_qr_code` | teste sem credencial | 200, imagem PNG de 7.189 bytes | 0,73 | 5/5 |

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| [`high_findings.py`](high_findings.py) | Seleciona os IDs `HIGH` em `final-analysis.json` e extrai, das cinco campanhas: identificação, requisição, resposta, entradas do FIS, escore, faixa e o que o contrato declara, com conferência campo a campo do corpo enviado. |
| [`high_findings.json`](high_findings.json) | Saída do script. Determinística. |

## Fontes

| Dado | Arquivo em [`../final/`](../final/README.md) |
|---|---|
| Seleção dos IDs, presença, origens por campanha | `final-analysis.json` |
| Requisição planejada | `<api>/<run>/data/execution_plan.json` |
| Resposta e tempo | `<api>/<run>/data/results.json` |
| Classificação, entradas do FIS, escore e faixa | `<api>/<run>/analysis/analysis_findings.json` |
| Casos agrupados na assinatura estrita | `<api>/<run>/analysis/findings_unique.json` |
| Contrato (conferido pelo SHA-256 do manifesto) | `contracts/petclinic-openapi.yml`, `contracts/crapi-openapi-spec.json` |

## Como rodar

```bash
.venv/bin/python experiments/tcc-2026/high-findings/high_findings.py
```

Usa o ambiente do projeto (importa `Endpoint` de `src/fuzzer/model/` para
aplicar a mesma regra de credencial do coletor). Não acessa rede nem alvos.

Dois limites do artefato:

- A crAPI respondeu com bytes PNG, que o coletor gravou como texto; bytes
  inválidos em UTF-8 viraram U+FFFD. O tamanho (7.189 bytes) e a assinatura
  PNG são legíveis, mas a imagem não pode ser reconstruída.
- O contrato da crAPI exige o cabeçalho `Accept`, e o plano não o contém. O
  executor usa `httpx`, que envia `Accept: */*` por padrão, mas os cabeçalhos
  efetivamente enviados não são registrados.

## Código-fonte das APIs

As campanhas registram a imagem Docker, não o commit.

No Petclinic REST, a imagem é `springcommunity/spring-petclinic-rest:4.0.2`,
fixada por digest. A tag `4.0.2` é a versão do projeto no `pom.xml`, que não
mudou entre fevereiro e julho de 2026, e não a tag `v4.0.2` do repositório.
A imagem responde em `/v2/owners` e `/v2/pets`, que entraram no código em
12/06/2026
([`28a1c2c`](https://github.com/spring-petclinic/spring-petclinic-rest/commit/28a1c2c));
logo, foi gerada depois dessa data. O código citado abaixo é o de
[`c7b5f5e`](https://github.com/spring-petclinic/spring-petclinic-rest/tree/c7b5f5e9e90af2e5b94a40dd77b2a53dc33f67bd)
(02/07/2026), commit de origem do contrato no
[`LICENSES.md`](../final/LICENSES.md). Os três arquivos citados não mudaram
entre 12/06/2026 e a coleta, em 24/09/2026.

Na crAPI, o código citado é o das versões
[v1.1.5](https://github.com/OWASP/crAPI/tree/2fdda54cc0826ad58a20badd10f919ac66ac1f15) e
[v1.1.6](https://github.com/OWASP/crAPI/tree/700f03d12a392d9e408260b4beae72ed02a4a1a4), que não diferem nos
trechos citados.

### Petclinic REST

| Operação | O contrato aceita | O servidor exige | Exceção (título da resposta) |
|---|---|---|---|
| `POST /owners` | telefone com 1 a 20 dígitos; foi enviado `"0"` | exatamente 10 dígitos ([`Owner.java#L46-L50`](https://github.com/spring-petclinic/spring-petclinic-rest/blob/c7b5f5e9e90af2e5b94a40dd77b2a53dc33f67bd/src/main/java/org/springframework/samples/petclinic/model/Owner.java#L46-L50)) | `ConstraintViolationException` |
| `POST /users` | só `username` obrigatório; `roles` opcional e não enviado | pelo menos um papel ([`UserServiceImpl.java#L20-L22`](https://github.com/spring-petclinic/spring-petclinic-rest/blob/c7b5f5e9e90af2e5b94a40dd77b2a53dc33f67bd/src/main/java/org/springframework/samples/petclinic/service/UserServiceImpl.java#L20-L22)) | `IllegalArgumentException` |

- Os demais campos enviados atendem ao contrato e ao servidor.
- Nenhuma das duas exceções tem tratador próprio: ambas caem no
  [tratador genérico](https://github.com/spring-petclinic/spring-petclinic-rest/blob/c7b5f5e9e90af2e5b94a40dd77b2a53dc33f67bd/src/main/java/org/springframework/samples/petclinic/rest/advice/ExceptionControllerAdvice.java#L80-L87),
  que responde 500. Só a validação feita a partir do contrato vira 400.
- Depois da coleta, um mantenedor registrou a divergência do telefone na
  [issue #372](https://github.com/spring-petclinic/spring-petclinic-rest/issues/372) (27/10/2026): o telefone aceito pelo contrato
  e recusado pelo servidor "ends up as a 500 instead of a 400". O
  [PR #393](https://github.com/spring-petclinic/spring-petclinic-rest/pull/393) (09/11/2026) passou o contrato para 10 dígitos.
  Não há issue sobre `roles`.

### crAPI: `GET /workshop/api/shop/return_qr_code`

- **Contrato.** Declara `security: [{}]`. Em OpenAPI, `[]` significa
  operação pública e `{}` significa "sem credencial" como forma aceita de
  acesso; logo, a operação aceita requisição sem credencial. É a única do
  contrato declarada assim; as outras nove públicas usam `[]`.
- **Coletor.** Trata como protegida toda operação com pelo menos um item em
  `security` ([`endpoint.py`](../../../src/fuzzer/model/endpoint.py)). Por
  isso só esta operação, entre as dez públicas, recebeu os testes sem
  credencial e com credencial inválida.
- **Código.** A view não verifica credencial e devolve sempre o mesmo arquivo,
  [`return-qr-code.png`](https://github.com/OWASP/crAPI/blob/2fdda54cc0826ad58a20badd10f919ac66ac1f15/services/workshop/utils/return-qr-code.png),
  de 7.189 bytes, o tamanho da resposta
  ([v1.1.5](https://github.com/OWASP/crAPI/blob/2fdda54cc0826ad58a20badd10f919ac66ac1f15/services/workshop/crapi/shop/views.py#L308-L320),
  [v1.1.6](https://github.com/OWASP/crAPI/blob/700f03d12a392d9e408260b4beae72ed02a4a1a4/services/workshop/crapi/shop/views.py#L344-L357)).
- **Desafios.** Nenhum desafio da crAPI cita este endpoint. O
  [desafio 14](https://github.com/OWASP/crAPI/blob/2fdda54cc0826ad58a20badd10f919ac66ac1f15/docs/challenges.md#challenge-14---find-an-endpoint-that-does-not-perform-authentication-checks-for-a-user)
  pede um endpoint sem verificação de autenticação, mas não diz qual, e o
  mesmo serviço tem outros nessa condição.
