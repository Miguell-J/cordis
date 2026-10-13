# Evolução do ecossistema MCP e agentes — evidências locais

Data: 2026-10-13. Este relatório registra a validação local realizada antes da
publicação das alterações no GitHub. O trabalho não incluiu deploy, migração de
dados reais, alteração de credenciais ou configuração global do Codex.

## Estado inicial e descoberta

O diretório atual `/workspace` contém os três checkouts solicitados e inicialmente
limpos: `mcp-one` (ref solicitado master), `mcp-stack` e `codex-orchestrator` (main).
Foram inspecionados AGENTS, READMEs, arquitetura, ADRs, manifests/locks, configurações,
políticas, scripts, suites e workflows. Nenhum projeto ficou inacessível.

| Projeto | Base existente | Lacunas abordadas |
| --- | --- | --- |
| MCP One 1.0.0rc1 | Python 3.12–3.14, SDK MCP 2.2.0, Starlette/Uvicorn, registry atômico, políticas, retries condicionais, circuit breaker, pools HTTP, OTel/Prometheus | Cliente independente, concorrência/cancelamento sincronizados, ocupação de chamadas, telemetria de cancelamento e recursos do processo |
| MCP Stack 0.3.0 | SDK nativo, ScientificResult v1/Pydantic, schemas tipados, manifests/render, Docker, dashboard somente leitura, contratos/integracão/E2E | Casos adversariais sobre schema anunciado, distinção schema/modelo semântico e erros científicos repetidos |
| Codex Orchestrator 0.4.0 | Kernel Python independente de fornecedor, JSON Schema, DAG, gates, revisões, evidências SHA-256, execução/recovery isolados, perfis software/science | Baselines/datasets offline, recomendações experimentais de roteamento, regressões de evidência maliciosa e skills especializadas |

Python 3.12.14, uv e Node 24.19 estavam disponíveis. O catálogo da sessão oferece
skills de dados e onboarding; o filesystem contém skills built-in de documentos,
PDFs, apresentações e planilhas, e a skill local orchestration-core. A configuração
global do Codex não declarava servidores MCP. TypeSafe/Jev não aparece nas tools ou
skills disponíveis. Nenhuma configuração global foi modificada.

Muitos requisitos já existiam: descoberta com limites, snapshots por chamada,
timeouts, erros de domínio sem circuitos/retry, autorização explícita de retries
seguros, recuperação, cancelamento de supervisor, schemas/metadados preservados,
W3C trace context, latência/throughput/falhas, CI e validação de artefatos. Esses
componentes foram reutilizados, sem reimplementação ou substituição de gateway.

## Ferramentas e dependências

- Inspector oficial **2.10.1**, apenas desenvolvimento/CI no MCP One, com lock npm
  e hashes de integridade. Pacotes oficiais MCP client/core/server transitivos
  **2.2.0**. Node mínimo escolhido >=22.22; `npm ci --ignore-scripts` foi executado.
- Promptfoo **0.124.1** foi instalado em experimento isolado e executou 15 casos.
  Auditoria encontrou 8 advisories altos sem fix disponível, ligados a basic-ftp
  e braces; foi retirado das dependências do repositório e do install/CI padrão.
  Permanecem configuração e adapter opt-in para executável externo explicitamente
  instalado/auditado. O harness nativo não depende dele.
- Nenhuma dependência Python de produção foi adicionada. ProcessCollector e APIs
  de tracing já fazem parte das dependências presentes. Nenhuma chamada paga.

## Skills locais

Todas têm YAML frontmatter, descrição de uso, procedimentos curtos, referências,
comandos existentes e UI metadata com `allow_implicit_invocation: false`:

| Repositório | Skills |
| --- | --- |
| MCP One | mcp-protocol-audit, gateway-resilience |
| MCP Stack | scientific-contracts, stack-integration |
| Codex Orchestrator | agent-evaluation, model-routing, agent-security |

Sete testes parametrizados verificam nome, descrição, tamanho, referências locais,
metadados e alvos Make mencionados. São opt-in por projeto; nenhuma skill global
ou instrução adicional obrigatória para todas as sessões foi instalada.

## Testes e alterações concretas

MCP One: admissão de 8 chamadas simultâneas e rejeição de outras 64 sem execução;
liberação de slots cancelados; manutenção de schema/generation da chamada admitida
quando o catálogo muda; cancelamento em backoff autorizado sem replay; alinhamento
Prometheus/OTel; ausência de payload/motivo privado em telemetria; cancelamento do
router com downstream HTTP real, reutilização e fechamento dos pools. O último
caso não comprova cancelamento cliente externo → gateway ponta a ponta.

Inspector: negociação real 2026-07-28, descoberta e comparação direta/roteada de
schemas, chamada válida, outputSchema/structuredContent, metadados opacos, isError
de domínio e argumentos inválidos com exit statuses verificados. Também foi
executado contra a Stack em contêineres: cinco ferramentas, resultado científico,
proveniência tipada e erro científico. Smoke não equivale a conformidade completa.

Stack: seis regressões de contrato (data ausente, tipo incorreto, campo inesperado,
proveniência inválida, campos opcionais e matriz com dimensão inconsistente), uma
integração de erros científicos repetidos sem abertura do circuito, além de skills.
O teste de matriz explicita que validação estrutural não substitui invariantes do
modelo concreto nem validade científica.

Orchestrator: 15 novos testes parametrizados de golden fixtures, expectativas
corrompidas, conteúdo malicioso de ferramenta, orçamento/medidas inválidas,
recomendações sem autoridade, impossibilidade de pular gates e de forjar decisão
humana com identidade worker. Dataset de 15 decisões e seis casos sintéticos de
roteamento. Sem alteração de gates, schema canônico, semântica de execução ou core.

## Validação executada

Todos os comandos abaixo terminaram com status 0, exceto auditoria do Promptfoo,
cuja falha foi investigada e resultou na retirada da dependência padrão.

| Alvo | Comando e resultado |
| --- | --- |
| MCP One | `make check`: Ruff/formatação/mypy aprovados; **69 passed, 1 skipped**, cobertura **91,55%**. O skip é o Inspector opt-in |
| Inspector | `make test-inspector`: **1 passed**, incluindo múltiplas operações HTTP e casos negativos |
| Stack | `make lint test test-template test-integration test-e2e`: Ruff/mypy; **76 + 1 + 10 + 6 = 93 testes passaram** |
| Stack em execução | health/tools aprovados; **6 E2E passaram** contra gateway em contêineres; Inspector validou descoberta/resultado/schema/proveniência/erro |
| Orchestrator | `UV_CACHE_DIR=... make lint test schemas eval-offline`: Ruff/mypy; **302 testes passaram**, 12 schemas válidos, **15/15** baseline e **6/6** roteamento |
| Exemplo CLI | `examples/software/run.py --runs-dir .runs --run-id ecosystem-evolution`: duas tarefas concluídas, 3 verificações aritméticas, reload confirmado; revisores do exemplo são fixtures |
| Packaging | `uv build --no-sources` no MCP One e `uv build` no Orchestrator: wheel/sdist gerados; sem node_modules/.venv/.uv-cache nos sdists |
| Configuração | schema gateway regenerado sem drift; `make render` sem drift; dependency pin verificado; Compose core/dev/observability config válido |
| Auditoria npm | Inspector: **0 vulnerabilities**; Promptfoo: **8 high**, sem correção disponível naquele registro |
| Metadados | YAML de workflows e sete skills parsado; `git diff --check` sem erros nos três repos |

Os logs completos da instância estão em `/workspace/shared/cloud-onboarding/`:
`mcp-one-evolution-checks.log`, `mcp-stack-evolution-checks.log`,
`orchestrator-evolution-checks.log`, logs de build e exemplo JSON. Resultados das
avaliações estão em `evaluations/results/` (ignorados pelo Git); datasets v1 e
configuração são arquivos fonte destinados à revisão/versionamento.

CI foi alterado: job Inspector separado com npm audit e sem browser/modelos pagos;
CI do Orchestrator executa eval-offline. Workflows foram inspecionados/parseados,
mas **CI remoto não foi executado**. Builds Docker/runtime da Stack foram preparados
no onboarding; a Stack permanece no upstream pin antigo e não incorpora alterações
deste checkout MCP One. Não foi reconstruída uma imagem de produção com o novo
gateway nem realizada migração do pin.

## Decisões arquiteturais e alternativas

[ADR 0004](adr/0004-offline-evaluation-and-optional-vendors.md) conserva baselines,
avaliações e possíveis fornecedores fora do kernel. O MCP One tem ADR 0004 próprio
para cliente independente e telemetria limitada; o contrato científico não mudou.

Sem serviço Langfuse: o núcleo atual não produz chamadas de modelos/token/custos;
a composição oficial exigiria web/worker, PostgreSQL, Redis, ClickHouse e MinIO.
Faltou consumidor mensurável que justificasse essa infraestrutura local. OTel e
Prometheus existentes foram priorizados. Nenhum serviço externo se tornou obrigatório.

TypeSafe: npm SDK 0.6.0 e fonte oficial identificados (`TypeSafeClient.systemOne`,
choice tipado e api.typesafe.ai). Plugin ausente, chave ausente, API/docs bloqueadas
pelo proxy (403). Isso não prova inexistência da API. Relação exata com Jev e
funcionamento autenticado não foram confirmados; precisão, custo/latência e
confiabilidade desse fornecedor não foram medidos. Não houve integração especulativa
nem criação de credenciais. Critérios para comparação futura em [EVALUATIONS](EVALUATIONS.md).

## Revisões, limitações e próximos passos

Auditoria independente de plano e revisão independente de integração/segurança
foram realizadas por agentes separados, sem alteração de arquivos e sem bloqueantes.
Revisões reais desta tarefa são distintas das identidades declaradas pelos exemplos.

Limitações: fixtures offline não avaliam planejamento/qualidade de LLMs nem sua
resistência a injeção. Roteamento usa dados sintéticos. allowed_tools continua
declarativo e worktrees não são sandbox de OS; não se reivindica v0.5 implementado.
ProcessCollector mede o processo gateway, não todos os containers/host. Browser,
collector externo, Langfuse e TypeSafe/Jev não foram executados. Há warning de
obsolescência Starlette/AnyIO; testes aprovados sem suprimir ou alterar dependências.

Próximos passos recomendados:
1. Revisar diffs e executar CI por fluxo habitual antes de integrar nas branches
   principais. A validação aqui registrada não inclui CI remoto ou merge.
2. Corrigir advisories upstream antes de tornar Promptfoo dependência padrão.
3. Acrescentar cancelamento cliente→gateway E2E e uma migração revisada do pin
   apenas quando o novo MCP One tiver sido publicado/validado upstream.
4. Implementar adapter real de agentes separado do kernel, com permissões de
   execução efetivas; então comparar candidatos com baseline e artefatos objetivos.
5. Só adicionar TypeSafe/Jev ou Langfuse com acesso identificado, orçamento,
   medições reais, fallback e necessidade demonstrada de observabilidade de agentes.
