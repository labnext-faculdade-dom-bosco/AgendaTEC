# Alertas de inatividade no Moodle

## Objetivo

Permitir que a coordenação consulte alunos de uma disciplina que estão há mais de cinco dias sem acessar o Moodle, revise os destinatários e confirme o envio de um alerta individual por e-mail.

## Fluxo implementado

1. Uma pessoa autorizada acessa **Eventos → Alertas de inatividade** no painel administrativo.
2. Seleciona uma disciplina vinculada a um curso Moodle e solicita a consulta.
3. O AgendaTEC consulta os participantes pela `moodle-api`, aplica as regras de elegibilidade e apresenta uma prévia. A consulta não envia e-mails.
4. A pessoa revisa os destinatários e confirma o envio. Em modo de console, a tela informa que o envio será simulado.
5. Antes de enviar, o sistema verifica novamente a permissão do solicitante e consulta os participantes. Um aluno que voltou a acessar, deixou de constar como aluno ou teve o e-mail alterado não recebe o alerta daquela prévia.
6. O resultado fica registrado para cada destinatário e pode ser acompanhado na página do lote. A tela inicial mostra as últimas 20 consultas do próprio usuário.

Cada consulta cria um lote. Não há consulta periódica automática. A confirmação é feita por POST com proteção CSRF, e a transição de estado impede que o mesmo lote seja iniciado novamente por cliques ou execução repetida da tarefa.

## Critérios de inatividade

- O participante deve ter o papel Moodle com `shortname` igual a `student`.
- O campo `lastaccess` deve ser estritamente anterior ao horário da consulta menos cinco dias completos, ou 120 horas. Um acesso exatamente no limite não é elegível.
- O acesso considerado é à plataforma Moodle inteira, não à disciplina específica. A disciplina determina a lista de participantes consultada.
- Quem nunca acessou (`lastaccess` igual a zero), tem acesso indisponível ou inválido, ou não possui e-mail válido aparece entre os casos sem envio quando aplicável. Alunos com acesso mais recente não entram na lista de destinatários.
- A contagem para quem nunca acessou ainda precisa ser definida. Papéis personalizados diferentes de `student` também exigem definição.

Essas regras foram mantidas a partir do código anterior e ainda precisam ser confirmadas como requisitos de negócio.

## Integração com a moodle-api

O cliente em `event/moodle.py` consulta `GET /moodle/courses/{course_id}/users`. O curso é identificado pelo campo `moodle_course_id` da disciplina no AgendaTEC, correspondente ao número `id` na URL do curso Moodle. O código GVDASA é outro identificador.

Configure `MOODLE_API_BASE_URL` para apontar para o serviço da API e `MOODLE_TIMEOUT` se for necessário alterar o tempo de espera. O token do Moodle é configurado na própria `moodle-api`. Em Docker, a URL deve ser acessível de dentro dos containers da aplicação e do worker.

A rota atual da API não recebe opções de paginação ou filtro de matrícula ativa. O AgendaTEC processa a lista recebida e não pode garantir, por essa rota, que contenha somente matrículas ativas ou que esteja completa. É necessário validar a resposta e a disponibilidade de `id`, `roles`, `fullname` ou `username`, `email` e `lastaccess` na instalação utilizada. Erros de conexão, respostas incompatíveis e IDs duplicados impedem a criação da prévia.

## Permissões e menu

A migração `0008_coordinator_group` cria ou reutiliza o grupo **Coordenador** e associa a permissão `event.send_inactivity_alerts`. Uma pessoa deve estar ativa, ter acesso ao admin (`is_staff`) e possuir a permissão. Superusuários ativos com acesso ao admin também podem usar a funcionalidade. Cada solicitante visualiza apenas os próprios lotes.

O item aparece em **Eventos** porque o modelo `InactivityDashboard` pertence ao app `event` e está registrado no admin. O nome está definido no modelo e o ícone de sino está configurado nas opções do Jazzmin. A localização no menu reflete a implementação atual e não foi confirmada como regra de negócio.

## Envio e estados

O texto do alerta está em `templates/event/inactivity_email.txt`. O envio usa o mecanismo de e-mail do Django, com uma mensagem por destinatário. A tarefa `message.tasks.send_inactivity_batch` executa o processamento diretamente em modo local ou pelo Celery, conforme `INACTIVITY_TASK_EAGER`.

O backend padrão é o de console. Nesse modo, a interface identifica o envio como **Simulado** e a mensagem fica no log. Com `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, o botão passa a oferecer o envio por e-mail. O estado **Enviado** significa que o transporte aceitou a mensagem, sem confirmação de entrega na caixa de entrada.

Para SMTP, configurar `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` e `DEFAULT_FROM_EMAIL`, além do backend. As credenciais devem permanecer fora do controle de versão. Em produção, configurar `INACTIVITY_TASK_EAGER=False` e disponibilizar Redis e worker Celery com acesso às mesmas configurações de API e e-mail.

Os lotes podem ficar aguardando envio, na fila, em envio, concluídos ou com falha. Os destinatários têm estado individual, incluindo simulado, enviado, falha e não enviado por alteração de dados. Um lote concluído pode conter falhas individuais. Não há repetição automática de e-mails: uma falha de conexão pode ocorrer depois de o servidor aceitar a mensagem. Um lote interrompido em envio precisa de inspeção antes de uma nova tentativa.

## Estrutura alterada

| Componente | Responsabilidade |
| --- | --- |
| `event/moodle.py` | Consulta de participantes e validação básica da resposta da API. |
| `event/inactivity.py` | Permissão, critérios de elegibilidade, prévia e entrega. |
| `event/models.py` | ID Moodle da disciplina, lotes, destinatários e modelo do painel. |
| `event/admin.py` | Consulta, revisão, confirmação e acompanhamento dos lotes. |
| `event/migrations/0007_inactivity_alerts.py` | Campo de vínculo, modelos e permissão. |
| `event/migrations/0008_coordinator_group.py` | Grupo Coordenador e associação da permissão. |
| `event/migrations/0009_alter_discipline_code.py` | Sincronização do texto de ajuda do campo GVDASA com o modelo. |
| `message/tasks.py` | Tarefa Celery que processa um lote. |
| `templates/event/inactivity_dashboard.html` e `inactivity_batch.html` | Telas de consulta e revisão. |
| `templates/event/inactivity_email.txt` | Conteúdo da mensagem individual. |
| `core/settings.py`, `.env.example` e `docker-compose.yml` | Configuração da integração, e-mail e worker. |
| `event/test_inactivity.py` e `event/test_moodle.py` | Testes das regras, permissões, processamento e cliente da API. |

## Validação realizada

Os 32 testes de `event` passaram no ambiente local. A verificação de migrações retornou `No changes detected`, e a migração `0009` foi aplicada ao banco local.

Também foi criado um Moodle local com o curso **AgendaTEC - Inatividade (Teste)** e um aluno fictício com último acesso há sete dias. Uma disciplina separada no AgendaTEC foi vinculada ao curso. A consulta percorreu AgendaTEC, `moodle-api` e Moodle e gerou uma prévia com um destinatário elegível. Os dados de teste são locais e não fazem parte das migrações.

O recebimento de e-mail real ainda não foi testado. A configuração de SMTP, o endereço de teste e a confirmação das regras de negócio permanecem pendentes. Também é necessário validar o conjunto de participantes e os campos retornados pelo Moodle de destino.

## Outras alterações presentes na branch

A branch também contém uma consulta de alunos no calendário do professor. Ela usa os vínculos locais de disciplina e aluno do AgendaTEC e apresenta a conclusão como indisponível. Essa funcionalidade é separada dos alertas de inatividade.
