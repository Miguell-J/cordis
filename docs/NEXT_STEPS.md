# Próximos passos para os três projetos

## Situação atual — 2026-10-18

Cordis reúne execução por tarefa, MCP governado opt-in, catálogo de integrações,
plugins Codex/Claude e instalação automática. A entrega por patches estruturados,
testes do operador e publicação explícita com gates está descrita em
[DELIVERY_AND_DASHBOARD.md](DELIVERY_AND_DASHBOARD.md). O painel existente da
MCP Stack mostra observações Cordis; o MCP One preserva seu papel de gateway.

Próximos passos: aceitação com provedores reais e orçamento autorizado; benchmarks
comparáveis de qualidade/custo/latência; endurecimento da fronteira do host e
autenticação; distribuição/release com compatibilidade suportada. Esses pontos
não são comprovados pelos exemplos controlados. Os itens abaixo preservam o
planejamento histórico de 17 de outubro e não substituem o estado atual.

## Planejamento histórico

Atualização de 2026-10-17: o Cordis reúne as branches de avaliações offline,
permissões por tarefa e aceite local da v0.4. A
[validação da integração](VALIDATION_MERGE_2026_10_17.md) registra os checks atuais.
As branches do MCP One e da Stack citadas abaixo têm integração própria; este
merge consolida o Cordis. O primeiro incremento funcional agora conecta propostas
em leitura ao estado, às tentativas e às evidências das tarefas; veja
[AGENT_TASKS.md](AGENT_TASKS.md). Execução com escrita e chamadas MCP por agentes
ainda precisam de uma fronteira de permissões e validação próprias.

A prioridade passa a ser o Cordis, mas a integração envolve os três
projetos. O MCP One e a Stack já possuem o caminho MCP nativo e validações reais;
o Cordis tem um núcleo de controle confiável, mas ainda não fornece um
runtime completo que raciocina com agentes e governa suas chamadas MCP.

## 1. Integrar e estabilizar as mudanças atuais

Revisar as branches propostas e executar CI antes do merge. O trabalho local já
validou as suites, mas não substitui GitHub Actions. Promptfoo permanece fora da
instalação padrão até seus advisories transitivos serem corrigidos. Preservar os
contratos e APIs atuais; nenhum bump de versão é inferido desta documentação.

No MCP One, acrescentar teste de cancelamento iniciado por cliente MCP externo
até o gateway, verificando downstream, ocupação/circuito e liberação de recursos.
Após integração e revisão, publicar uma revisão upstream verificável. Só então
migrar o pin da Stack explicitamente e executar bootstrap, integração, Docker,
contratos e E2E contra essa revisão. A Stack não deve usar um checkout mutável nem
receber patches ocultos para incorporar as novas métricas.

## 2. Entregar um incremento v0.5 com permissões efetivas

Um piloto opcional já implementa autorização por tarefa e execução Docker para
artefatos; veja [CAPABILITIES.md](CAPABILITIES.md) e a ADR 0005. No executor legado,
`allowed_tools` continua declarativo e worktrees não isolam rede ou credenciais.
IDs de agentes continuam declarações locais, não autenticação multiusuário.

O piloto oferece um adapter externo ao kernel que resolve capacidades abstratas para
ferramentas MCP concretas, valida a permissão por tarefa e produz evidência
limitada dos resultados usando APIs públicas do SDK. O kernel continua
controlando estado, gates, revisões e evidências, sem importar SDKs MCP/modelos.
Não ampliar o contrato público sem ADR e análise de compatibilidade.

Ampliar agora o piloto para leases/recuperação e trabalho no repositório, preservando
a execução restrita atual. O desenho precisa impedir bypass da autorização, não apenas ocultar ferramentas
na lista: acesso direto ao gateway, credenciais compartilhadas ou shell arbitrário
podem contornar um wrapper. Escolher explicitamente a fronteira de execução que
enforce filesystem, rede, credenciais e comandos. Respeitar o limite real do
ambiente em vez de apresentar um worktree como sandbox.

Critério de sucesso: uma tarefa usa uma ferramenta demonstrativa permitida, uma
outra ferramenta é negada antes de executar, a falha fica registrada, uma saída
maliciosa não aumenta permissões e nenhum agente recebe credenciais de outro.
Decisões sensíveis permanecem nos gates humanos existentes. O gateway conserva
registry/roteamento/circuitos; a Stack conserva manifests e contratos científicos.

## 3. Conectar agentes reais ao fluxo de controle

Conectar o adaptador externo do Codex já existente aos contratos delimitados das
tarefas, aos papéis necessários e ao registro de resultados pelos comandos públicos
do runtime. Validar a compatibilidade da interface suportada antes de ampliar
o modo de leitura independente para execução governada.
Revisores devem ser independentes da execução; não usar identidades de fixture
como evidência de revisão real. Não inferir comandos privilegiados de texto livre.

Começar com um único cenário pequeno de engenharia: implementar uma alteração
com testes objetivos, registrar artefatos, integrar e obter validação/auditoria.
Demonstração de aceitação: descoberta → plano → auditoria → execução → integração
→ validação → auditoria final, retomada após uma falha controlada e bloqueio de
uma chamada não autorizada. Não avançar para autonomia multi-repositório antes
dessa demonstração.

## 4. Avaliar resultados reais e instrumentar o adapter

Usar os datasets/baselines offline como comparador inicial, depois acrescentar
candidatos reais e tarefas com artefatos objetivamente testáveis. Medir conclusão,
primeira aprovação, reparos, chamadas indevidas, qualidade dos artefatos e latência.
Separar falha de planejamento, falha de execução, indisponibilidade e rejeição de
política. CI padrão permanece offline; avaliações pagas exigem orçamento explícito.

Emitir OTel de run/task/attempt no adapter, correlacionando chamadas MCP e gates.
Guardar nomes/status/duração/referências de evidência, sem prompts ou conteúdos
completos por padrão. Registrar tokens/custo somente quando a fonte real fornece
esses valores; dados ausentes não são custo zero. Experimentar Langfuse apenas
quando houver tráfego real de agentes que justifique seu ambiente separado.

Roteamento de modelos vem após obter medições comparáveis de qualidade/custo/
latência/ disponibilidade. Os seis casos atuais são sintéticos, não benchmarks.
TypeSafe/Jev só entra se a API/plugin for identificado, acesso e orçamento estiverem
autorizados e uma comparação demonstrar vantagem sobre regras simples. Nenhum
fornecedor pode autorizar operações privilegiadas ou substituir gates humanos.

## Ordem recomendada

1. Revisão/CI e integração das branches atuais.
2. Cancelamento MCP E2E e atualização revisada do pin da Stack.
3. Orchestrator v0.5: resolução de capacidades e enforcement efetivo no adapter.
4. Uma execução Codex real com artefatos, revisões e recuperação demonstráveis.
5. Avaliações reais e observabilidade de agentes; fornecedores opcionais depois.

Referências: [Roadmap](ROADMAP.md), [limites de ferramentas](../policies/TOOL_ACCESS.md),
[avaliações](EVALUATIONS.md), [relatório de validação](ECOSYSTEM_EVOLUTION_REPORT.md).
