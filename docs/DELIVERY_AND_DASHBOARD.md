# Entrega de software e painel local

## Fluxo de entrega

O kernel mantém plano, DAG, revisões, atores, gates e evidências. O adaptador
externo `agents execute` pode receber uma configuração opcional `delivery` por
tarefa. O padrão continua sendo a proposta em leitura descrita em
[AGENT_TASKS.md](AGENT_TASKS.md).

```text
plano → auditoria independente → tentativa/worktree → patch estruturado
      → testes do operador → recibo e commit → integração isolada
      → validação independente → auditoria final → publicação explícita
```

Exemplo do item de tarefa na especificação confiável passada a `agents execute`:

```json
{
  "provider": "codex",
  "output": "receipts/T001.json",
  "timeout_seconds": 120,
  "delegated": true,
  "delivery": {
    "schema_version": "1",
    "max_files": 8,
    "max_patch_bytes": 65536,
    "verification": [
      {"argv": ["python", "-B", "-m", "pytest", "-q"], "timeout_seconds": 180}
    ]
  }
}
```

O plano deve permitir os arquivos de código e o recibo em `write_scope`, incluir
o recibo em `outputs` e autorizar `agent:codex` ou `agent:claude` em `allowed_tools`.
O operador escolhe os testes e seus limites antes do despacho. O modelo devolve
JSON `agent-patch`, com caminhos relativos, SHA-256 anterior e conteúdo UTF-8
novo (ou `null` para remoção). O adaptador verifica todos os caminhos antes de
escrever, aplica o patch e executa os testes sem shell. Arquivos binários,
executáveis, links, submódulos, mudanças de modo e caminhos conflitantes são
recusados. A configuração do provedor permanece em leitura.

O recibo `agent-delivery` registra contexto/tentativa/revisões, hashes, uso
observado e resultados dos testes. A ingestão verifica novamente seu vínculo e
os arquivos reais antes de aceitar o commit. Conteúdo do modelo e diagnósticos
dos testes são evidências locais potencialmente sensíveis. Sucesso da tentativa
não aprova os gates de integração, validação ou auditoria.

Depois da integração e das revisões reais exigidas pelo perfil, publique no
repositório de origem por uma ação explícita:

```bash
cordis --runs-dir .runs delivery publish RUN \
  --repository /caminho/repositorio --expected-head SHA_BASE --expected-branch main \
  --actor-id coordenador --reason 'Integrar o resultado revisado na main'
```

O comando exige a mesma origem configurada, branch simbólica existente, árvore
limpa, HEAD esperado e integração atual aprovada. Usa avanço rápido e registra
intenção antes do efeito Git. Se houver interrupção entre efeito e registro,
inspecione a origem e use explicitamente `--recover`: a recuperação reconcilia a
intenção e o HEAD, sem repetir silenciosamente a publicação. O comando não faz
push remoto nem deploy. A operação não autentica identidades locais; revisões e
aprovações humanas precisam existir fora das declarações do runtime.

Worktrees isolam alterações Git. Comandos de verificação são código confiável
do operador executado no host, com suas permissões, rede e credenciais. Esse
modo não oferece contenção de código hostil pelo sistema operacional. Chamadas
MCP opt-in mantêm a política específica existente; não ampliam essas permissões.

O exemplo [delivery](../examples/delivery/README.md) usa CLIs controladas e um
repositório descartável para demonstrar o fluxo sem consumir modelos pagos.

## Painel integrado à MCP Stack

O Cordis exporta um contrato de metadados. A Stack lê esse contrato; o MCP One
continua responsável pelo transporte, registry, roteamento e circuitos MCP.

```bash
cordis --runs-dir /caminho/.runs dashboard export \
  --output-dir /caminho/cordis-observations --watch --interval 2
```

O diretório de saída precisa ser dedicado e ficar fora do armazenamento de runs.
A exportação é atômica para `snapshot.json`; `--run RUN` pode ser repetido e
`--limit` seleciona de 1 a 50 runs. O observador não reconstrói projeções e não
modifica runs. Escritores ativos produzem um estado indisponível temporário.

Configure na Stack `dashboard.cordis_snapshot_dir` com o caminho absoluto desse
diretório e use o procedimento de renderização/inicialização documentado pela
Stack. Em Compose somente esse diretório de metadados é montado em leitura. O
painel padrão fica em `http://127.0.0.1:8766`; uma instância de desenvolvimento
pode usar outra porta. O processo exportador precisa permanecer ativo para
atualizar as observações.

O painel apresenta tarefas e dependências, tentativas de agentes, gates,
histórico, encaminhamento de falhas, chamadas MCP observadas, uso e referências
de evidência. As APIs de evidências fornecem metadados, sem servir os arquivos.
Objetivos, prompts, argumentos, stdout, conteúdo dos patches e justificativas
livres não são exportados. Valores desconhecidos ficam `null`; tokens ou custo
zero só aparecem se a fonte fornecer zero. Contadores de truncamento e estado
desatualizado ficam explícitos. `registration_only` confirma registro/tamanho,
sem afirmar verificação dos bytes do artefato. O painel conserva a última
observação válida em caso de arquivo inválido ou ausente e a marca como antiga.

Contrato canônico: `contracts/dashboard-snapshot.schema.json`; a cópia da Stack
precisa permanecer byte a byte igual. Limite de 2 MiB por snapshot, 50 runs,
128 tarefas, 64 tentativas, 128 gates, 80 eventos, 100 evidências, 64 chamadas e
64 falhas por run. O painel não inicia agentes, aprova gates ou publica código.
