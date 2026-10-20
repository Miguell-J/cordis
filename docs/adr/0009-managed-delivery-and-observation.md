# ADR 0009: entrega por patch e observação entre repositórios

Status: accepted, 2026-10-18. Implementação incremental sobre ADRs 0007 e 0008.

## Decisão

Preservar os provedores em leitura e aceitar um patch JSON limitado, aplicado
pelo adaptador externo em worktree. Uma especificação confiável fixa os testes.
Revalidar recibo, contexto e arquivos na ingestão. Manter integração separada da
publicação explícita na branch existente da origem, condicionada aos gates atuais
e protegida por journal de intenção/recuperação.

Exportar uma observação canônica de metadados por substituição atômica em
diretório dedicado. Reutilizar o dashboard somente de leitura da Stack, com uma
cópia do schema e sem importar o runtime Cordis ou montar seus runs. Sinais
ausentes permanecem desconhecidos; o consumidor conserva a última observação
válida e indica atraso/erro.

## Alternativas e consequências

Permitir shell/escrita irrestrita ao modelo ampliaria a autoridade e dificultaria
conferir os arquivos alterados. O patch limita esta entrega a texto regular UTF-8
e recusa mudanças de permissões. Testes locais continuam confiáveis e worktrees
não são sandbox. Autenticação multiusuário e contenção do host ficam pendentes.

Servir o armazenamento completo pelo dashboard acoplaria projetos e exporia
conteúdos de evidência. O snapshot reduz o contrato e permite deploy separado,
ao custo de observações periódicas e truncamento explícito. Não oferece streaming
em tempo real, intervenção por UI nem verificação integral de cada artefato.

O gateway conserva seu roteamento e sua política; não recebe lógica de entrega
de software. Não há novo framework de agentes nem dependência de observabilidade
externa. A aceitação usa subprocessos controlados e navegador real; chamadas a
modelos pagos e benchmark de qualidade exigem um trabalho posterior autorizado.

Operação e limites: [entrega e painel](../DELIVERY_AND_DASHBOARD.md).
