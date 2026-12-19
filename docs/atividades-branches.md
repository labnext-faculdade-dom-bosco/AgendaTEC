# Documentação das atividades nas branches

Esta documentação registra o estado encontrado no repositório em 20/11/2026. O foco é a implementação de alertas de inatividade, seguida das alterações no calendário e na interface administrativa. Ela descreve o código disponível, sem presumir implantação ou validação em produção.

## Situação das branches

| Branch                   | Trabalho identificado                                      | Situação no repositório local                                                                                        |
| ------------------------ | ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| `feat-inactivity`        | Alertas de inatividade e consulta de alunos no calendário. | A consulta de alunos está no commit `beadc79`; os alertas estão em arquivos alterados ou novos ainda não commitados. |
| `feat-calendar-students` | Consulta de alunos no calendário do professor.             | Aponta para o mesmo commit `beadc79` de `feat-inactivity`.                                                           |
| `calendar-students`      | Versão anterior reunindo calendário e alterações visuais.  | Commit `49d344f`.                                                                                                    |
| `ui-logo-icons`          | Logotipos e ícones do painel administrativo.               | Commit `26fd365`, presente em `origin/develop` pelo merge `d566ce0`.                                                 |

As referências remotas acima são as existentes localmente no momento da análise; não foi feita atualização das branches remotas. A situação de trabalho pode mudar após novos commits ou merges.

## Alertas de inatividade no Moodle

### Objetivo e acesso

Permitir que um coordenador consulte alunos de uma disciplina com mais de cinco dias completos sem acessar o Moodle, revise os possíveis destinatários e confirme o envio de mensagens individuais. A operação começa no admin em **Eventos → Alertas de inatividade**.

A migração `event/migrations/0008_coordinator_group.py` cria ou reaproveita o grupo **Coordenador** e associa a permissão `event.send_inactivity_alerts`. O usuário precisa estar ativo, ter acesso ao admin (`is_staff`) e possuir essa permissão. Superusuários ativos com acesso ao admin também passam pela verificação. Cada usuário autorizado acessa apenas os próprios lotes.

### Fluxo funcional

1. O coordenador seleciona uma disciplina que tenha o ID do curso no Moodle cadastrado.
2. O AgendaTEC consulta os participantes retornados pela API, filtra o papel Moodle `student` e prepara uma prévia dos destinatários elegíveis.
3. A página mostra os alunos elegíveis e os casos sem envio. A consulta não envia mensagens.
4. Após a confirmação por formulário POST, o lote é colocado na fila ou processado localmente, conforme a configuração.
5. Antes de enviar, o sistema verifica novamente a permissão do solicitante e consulta o Moodle. Participantes que deixaram a turma, acessaram o Moodle ou tiveram o e-mail alterado são ignorados.
6. Cada destinatário recebe sua própria mensagem. Os resultados são registrados no lote e podem ser consultados na tela.

Não existe agendamento periódico automático: cada nova consulta gera um novo lote. A confirmação e a execução usam mudanças de estado para evitar o reenvio do mesmo lote em cliques ou execuções repetidos.

### Regra de seleção

- O último acesso à **plataforma Moodle** (`lastaccess`) deve ser estritamente anterior ao horário da consulta menos cinco dias, ou seja, 120 horas. Exatamente cinco dias não é suficiente.
- A disciplina define os participantes consultados; o último acesso não é específico da disciplina (`lastcourseaccess`).
- Um valor `lastaccess` igual a zero indica que o aluno nunca acessou e aparece entre os casos sem envio. A origem da contagem para esses alunos ainda precisa ser definida.
- Último acesso ausente ou inválido e e-mail ausente ou inválido também impedem o envio e aparecem como exclusões. Um aluno com acesso mais recente simplesmente não entra na lista de elegíveis.
- O cliente identifica alunos pelo `shortname` de papel `student`; papéis personalizados exigem adaptação.

### Integração e configuração

O campo `Discipline.moodle_course_id` vincula a disciplina ao ID numérico do curso no Moodle, que pode ser obtido na URL `/course/view.php?id=...`. Ele é distinto do código GVDASA e deve ser único quando preenchido.

Configure `MOODLE_API_BASE_URL` com o endereço da moodle-api e, se necessário, `MOODLE_TIMEOUT`. O cliente consulta `GET /moodle/courses/{course_id}/users`. O token é configurado na moodle-api. A rota atual não oferece paginação nem filtro de matrículas ativas; valide os participantes e campos retornados na instalação real.

Para os e-mails, o padrão é o backend de console, que registra uma **simulação**. Para usar SMTP, configure `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` e `DEFAULT_FROM_EMAIL`. O estado **Enviado** indica aceitação pelo transporte, não confirmação de recebimento. `INACTIVITY_TASK_EAGER=True` executa essa tarefa no processo local; com `False`, é necessário o worker Celery e o broker configurados. Consulte [a documentação da funcionalidade](feat/alertas-de-inatividade.md) e `.env.example` para detalhes.

### Implementação e estados

| Componente                                                   | Responsabilidade                                                                        |
| ------------------------------------------------------------ | --------------------------------------------------------------------------------------- |
| `event/moodle.py`                                            | Consulta à moodle-api e tratamento de erros.                                            |
| `event/inactivity.py`                                        | Permissão, seleção dos alunos, criação da prévia e entrega com nova validação.          |
| `event/admin.py`                                             | Formulário de consulta, detalhe do lote e confirmação do envio.                         |
| `event/models.py` e migrações `0007` e `0008`                | ID Moodle, lote, destinatários e permissão do coordenador.                              |
| `message/tasks.py`                                           | Tarefa Celery que chama o processamento do lote.                                        |
| `templates/event/inactivity_*.html` e `inactivity_email.txt` | Telas administrativas e conteúdo da mensagem.                                           |
| `event/test_inactivity.py` e `event/test_moodle.py`          | Testes da regra, permissões, processamento e cliente Moodle com dependências simuladas. |

Os lotes passam por **Aguardando envio**, **Na fila**, **Enviando**, **Concluído** ou **Falha**. Cada destinatário tem estado próprio, incluindo **Enviado**, **Simulado**, **Falha** e **Não enviado: dados alterados**. Um lote concluído pode conter falhas individuais: é preciso consultar os destinatários. Não há repetição automática após falha de e-mail; um lote interrompido em **Enviando** precisa de inspeção antes de uma nova tentativa para evitar duplicidade.

### Validação e pendências

Os testes existentes cobrem, entre outros casos, o limite de cinco dias, exclusões, permissões, privacidade do lote, reconsulta, proteção contra envio duplicado e erros da API. Para executá-los em um ambiente configurado:

```powershell
docker compose exec web python manage.py migrate
docker compose exec web python manage.py test event
```

A existência dos testes não comprova execução nesta análise. Antes de uso real, ainda é necessário validar as credenciais, permissões e campos retornados pela instalação Moodle, a configuração de e-mail e o funcionamento do worker, além de decidir como tratar alunos que nunca acessaram.

### Relação com o PDF de referência

O arquivo **Tracking Moodle Documentado.pdf**, fornecido como referência, descreve rotas de uma aplicação FastAPI para consultar informações do Moodle, incluindo participantes de cursos e `lastaccess`, além de conclusão, notas e tentativas de questionários. Esta branch consulta a rota FastAPI de participantes. A documentação do PDF ajuda a entender os dados disponíveis, mas não demonstra que conclusão, notas ou tentativas já estejam integradas ao AgendaTEC.

## Consulta de alunos no calendário

O commit `beadc79` adiciona ao modal de eventos o botão **Alunos** para usuários do grupo `Professor` que não pertençam ao grupo `Aluno`. A consulta é feita sob demanda ao endpoint `GET /api/events/<id>/students/`, que exige login e restringe o evento a uma disciplina cujo professor seja o usuário autenticado. A resposta lista os alunos vinculados à disciplina no AgendaTEC, ordenados por nome, com fallback para o nome de usuário.

O campo de conclusão retorna `null`, e a interface informa que a situação ainda não está disponível. Essa consulta usa o relacionamento local `Discipline.students`; ela não consulta o Moodle nem calcula progresso. O modal também trata carregamento, lista vazia, erro, cancelamento de requisição e fechamento pela tecla Escape. Os testes correspondentes estão em `event/tests.py`.

## Identidade visual do admin

O commit `26fd365` atualiza as configurações do Jazzmin para logotipos e ícones, adiciona os arquivos SVG da marca e uma versão do CSS de personalização. O commit `49d344f` contém essa linha de trabalho junto da funcionalidade de consulta de alunos; os commits posteriores a separam nas branches específicas.
