# Validação: entrega de software e painel — 2026-10-19

Escopo: itens 2 e 3 solicitados pelo operador, nas `main` existentes do Cordis
e da MCP Stack. Bases: Cordis `690ef886227cc1764b80b2fdc12ebb0a16d81795`,
Stack `016e08dd7e35012e6f209e8be1f66edf1cf6fe60`. MCP One permanece sem
alterações; o pin da Stack continua `4f1b54e563c12cd71f0ca3490d140b2e42b734ad`.

## Implementação e revisão

Provedores em leitura propõem patches JSON limitados. O adaptador aplica as
mudanças no worktree e executa verificações fixadas pelo operador. Recibos
canônicos vinculam patch, arquivos, resultados e tentativa real. A ingestão
revalida esses vínculos antes de aceitar o commit. A publicação na origem exige
branch/HEAD esperados, gates atuais e avanço rápido, com journal e recuperação
explícita; preserva arquivos locais ignorados. Não há push/deploy implícito.

O exportador Cordis escreve somente um snapshot de metadados em diretório
dedicado. O dashboard existente da Stack apresenta runs, dependências,
tentativas, falhas, gates, histórico, uso e evidências, sem APIs de execução ou
aprovação. Conteúdos de patches/testes/prompts ficam fora do snapshot.

Planejamento, revisão independente do plano, implementação delimitada, integração
e auditoria final foram realizados por agentes distintos. A auditoria final de
19 de outubro aceitou o escopo sem bloqueios. Durante a revisão foram corrigidos
conflitos de caminhos, preservação de permissões/arquivos ignorados, diagnóstico
de testes falhos, vínculo do recibo aceito, limites de leitura e encerramento do
observador. Identidades locais continuam declarações, sem autenticação humana.

## Evidências executadas

| Verificação | Resultado |
| --- | --- |
| Cordis: `python -m pytest -q` | 622 passaram, 7 pulados, 380,11 s |
| Exportador + regressão final de arquivos ignorados, após últimos ajustes | 12 passaram, 5,86 s, auditor independente |
| Publicação após propagação final do lease ao filho Git | 7 passaram, 13,51 s; regressão independente SIGKILL/FD também passou |
| Delivery/provedores/execução selecionados | 58 passaram, 32,94 s |
| Cordis: Ruff / formatação / mypy / schemas | sucesso; 198 arquivos formatados, 58 tipados, 19 contratos válidos |
| Stack: `make lint test test-template` | sucesso; 84 unitários/contratos + 1 template |
| Stack: integração MCP nativa | 9 passaram |
| Stack: E2E MCP nativo isolado | 6 passaram |
| Stack: Chromium isolado | 3 passaram, desktop e móvel |
| Stack: observador, revisão final independente | 16 passaram |
| Renderização e `docker compose config --quiet` | sucesso |
| Wheel e sdist | gerados; novos contratos, módulos e exemplo conferidos |

Os sete skips exigem imagem Docker, endpoint de capacidades ou interpretador MCP
One explicitamente configurados. Não são aprovações desses ambientes opcionais.
A Stack emitiu um aviso de depreciação de dependência Starlette/AnyIO.

O ajuste final de lease foi validado depois da suíte de 622 testes: um Git filho
real mantém o descritor/inode do bloqueio após SIGKILL do publicador, impede outro
dispatcher até encerrar e permite reconciliação explícita do HEAD publicado.
Logs: `publication-child-lease.log` e `publication-final-focused.log`.

O exemplo executável `examples/delivery/run.py` rodou com subprocessos
controlados: teste anterior falhou (exit 1), teste integrado passou (exit 0),
publicação explícita avançou a `main` do repositório descartável e o check final
aceitou conclusão. Revisores são explicitamente fixtures; chamadas pagas: zero.

O snapshot desse run real foi lido pelo observador e pelas APIs reais da Stack:
HTTP 200, uma tarefa/tentativa, cinco gates atuais, 26 eventos e 15 metadados de
evidências. Escrita foi recusada com 405, traversal com 404 e origem externa com
403. Um recibo posterior não aceito alegando 999999 tokens não substituiu os 8
tokens do recibo realmente aceito. Custo desconhecido permaneceu `null`.

As cópias do schema de observação são byte a byte iguais, SHA-256
`67a1abcdf23a174ea383314240a0be7362c1340ed4e00914969528a3caba8623`.

O Chromium também conferiu o servidor real `http://127.0.0.1:8767`: observação
atual, run `delivery-demo` concluído, detalhe da tarefa, consulta de metadados,
layout móvel sem rolagem horizontal e zero erros JavaScript. Essa instância usa
o gateway local existente e um exportador em modo watch; não reinicia a Stack.

Logs, plano e auditorias locais desta sessão:
`/tmp/cordis-delivery-dashboard-validation/`. Principais arquivos:
`cordis-full-tests.log`, `cordis-final-static.log`, `final-audit.md`,
`integration-review.md`, `real-export-stack-api.json`,
`actual-localhost-browser.json` e `screenshots/actual-localhost-*.png`.

## Limites

Worktrees não contêm código hostil: testes são comandos confiáveis no host.
Aceitação com modelos reais, benchmarks pagos, autenticação multiusuário,
contenção do sistema operacional e deploy de produção ficam fora desta entrega.
Falhas de threads asyncio no sandbox foram reproduzidas independentemente;
checks relevantes passaram após execução autorizada fora do sandbox.
O painel requer o exportador ativo para manter as observações atuais.

Resultados de CI remoto e hashes dos commits são verificados depois da
publicação; este relatório registra as evidências locais anteriores ao push.
