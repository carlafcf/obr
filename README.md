# OBR – Modalidade Prática

Sistema para organizar as etapas estaduais e regionais da Modalidade Prática da Olimpíada Brasileira de Robótica:
eventos, equipes, cronogramas de rodadas e entrevistas, formulários de entrevista, pontuação e resultados.

## Como rodar (desenvolvimento)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py popular_demo    # opcional: dados de exemplo
python manage.py runserver
```

Acesse http://127.0.0.1:8000. Com os dados de exemplo, os usuários são `admin`, `organizador` e
`avaliador1`…`avaliador8`, todos com a senha `obr12345`.

Testes: `python manage.py test tests`

## Deploy na Vercel

1. Na Vercel: **Add New → Project** e importe este repositório.
2. Em **Storage**, crie um banco **Neon (Postgres)** e conecte ao projeto (ele cria `DATABASE_URL`/`POSTGRES_URL`).
3. Em **Settings → Environment Variables**, cadastre:

| Variável | Valor |
|---|---|
| `DJANGO_SECRET_KEY` | uma chave longa e aleatória |
| `DJANGO_ALLOWED_HOSTS` | domínios extras, separados por vírgula (os `*.vercel.app` já são aceitos) |
| `DJANGO_ADMIN_USUARIO` | usuário do primeiro administrador |
| `DJANGO_ADMIN_SENHA` | senha do primeiro administrador |
| `DJANGO_ADMIN_EMAIL` | (opcional) e-mail do administrador |

4. Faça o deploy (**Deployments → Redeploy**). A cada deploy, o build roda `migrate` e `criar_admin`
   (definidos em `pyproject.toml`, seção `[tool.vercel.scripts]`). A Vercel roda `collectstatic` sozinha.

Gerar uma chave: `python -c "import secrets; print(secrets.token_urlsafe(50))"`

## Perfis

| Perfil | O que faz |
|---|---|
| Administrador do sistema | Menu **Administração**: usuários (define quem é administrador ou organizador e aprova pedidos de organizador), formulários de entrevista e regras de nota final. |
| Organizador | Cria eventos, modalidades, arenas e salas, importa equipes e gera os cronogramas. No menu **Avaliadores**, marca quem pode avaliar e aprova pedidos de avaliador. |
| Avaliador(a) | Marcação feita por um organizador (vale junto com qualquer papel). Só pessoas marcadas aparecem nas salas de entrevista. Preenche entrevistas e pontuações (próximas fases). |

**Cadastro:** qualquer pessoa cria a conta em `/cadastro/` e diz se quer ser avaliador(a) ou organizador(a).
A conta nasce sem função; o pedido aparece para quem pode aprová-lo (com um aviso no menu).

O Django Admin continua disponível em `/django-admin/` para manutenção.

## Estrutura

```
config/        configurações do Django
core/          usuários, papéis, área de Administração, componentes comuns
eventos/       Evento, ModalidadeEvento (dia/horário/parâmetros), arenas/palcos, salas de entrevista
equipes/       equipes + importação de planilha .xlsx (com pré-visualização)
cronograma/    gerador de cronograma, validação de conflitos, ajuste manual, exportação Excel
entrevistas/   formulários de entrevista e perguntas (cadastrados pelo admin)
pontuacao/     regras de nota final (componentes, pesos, agregação, desempate)
avaliacoes/    avaliações preenchidas pelos avaliadores (entrevistas) e painel de resultados
rodadas/       fichas de rodada do Resgate (parâmetros, fórmula), pontuação pelos juízes e resultados
templates/     telas (Bootstrap 5 + tema próprio em static/css/tema.css; tudo servido localmente)
tests/         testes automatizados
```

## Conceitos principais

- **Modalidades por dia**: ao cadastrar as modalidades, a página do evento agrupa por dia e indica quais
  acontecem ao mesmo tempo. Arenas, salas e avaliadores são exclusivos de cada modalidade.
- **Cronograma**: algoritmo guloso. Primeiro agenda as N rodadas de cada equipe respeitando o intervalo mínimo,
  depois encaixa a entrevista sem conflitar com as rodadas (respeitando a folga). Pula a pausa de almoço.
  Após gerar, é possível ajustar horários manualmente; o sistema reavalia os conflitos.
- **Regra de nota final** (configurável pelo admin):
  `nota final = Σ peso × agregação(fonte)`, com fontes *rodadas*, *apresentação* e *entrevista*, agregações
  *soma/média de todas*, *soma/média das N melhores* ou *melhor nota*, e critérios de desempate em ordem.
  - Resgate (atual): somente rodadas; a entrevista é avaliada à parte.
  - Artística (atual): apresentação + entrevista, com pesos.
- **Avaliação das entrevistas** (menu *Avaliar*): o avaliador vê as salas dele, as equipes na ordem do cronograma
  e responde o formulário (pensado para celular). Pode salvar rascunho; ao **Enviar**, as perguntas obrigatórias
  são exigidas e o sistema abre a próxima equipe. As respostas também ficam guardadas no aparelho até serem salvas.
  A avaliação guarda o texto e os pontos de cada pergunta, então editar o formulário depois não muda o histórico.
- **Fichas de rodada (Resgate)** (Administração → Fichas de rodada): o admin cria os parâmetros de avaliação
  (ex.: Gap), cada um do tipo *completou ou não* ou *quantidade (+/−)*, com os pontos, o tempo máximo da rodada e
  uma fórmula opcional (`soma`, os pontos de cada parâmetro, `n_<parametro>` para a quantidade, `tempo`, `tempo_max`,
  `min`, `max`, `arred` e `se(condição, sim, não)`). A ficha pode ser copiada para outro ano.
- **Pontuação das rodadas**: cada arena tem juízes (pessoas marcadas como avaliador). O juiz abre a arena em
  *Avaliar*, escolhe a equipe/rodada e usa o cronômetro (crescente, com pausa e ajuste) e os botões. A nota é
  calculada ao vivo; ao salvar, aparece o cálculo para confirmar. Depois de salva, só os organizadores do evento
  (e o admin) alteram, e a alteração fica no histórico. O painel *Rodadas* da modalidade mostra todas as notas,
  como cada uma foi calculada e exporta para Excel.
- **Resultados das entrevistas** (botão *Entrevistas* na modalidade): progresso por sala, situação de cada
  avaliador por equipe, nota = média das avaliações enviadas, alerta quando os avaliadores divergem em 20 pontos
  percentuais ou mais, detalhe por pergunta, devolução para rascunho e exportação para Excel.

## Segurança

- **Liberação de aparelho por evento.** Juízes e avaliadores só abrem fichas e salvam notas em aparelhos liberados pelo organizador.
  - Em *Evento → Aparelhos e segurança → Projetar QR code*, o organizador projeta um QR code. O código muda a cada 30 s e só vale enquanto a tela estiver aberta.
  - O juiz, logado no próprio celular, lê o QR code ou digita o código de 6 dígitos.
  - Plano B: o juiz toca em *Pedir liberação* e mostra um código de 4 letras. O organizador confere e aprova na lista.
  - A liberação vale até o fim do evento, ou até a data e hora que o organizador escolher. O organizador pode revogar um aparelho, uma pessoa ou todos.
  - Os organizadores do evento não precisam liberar aparelho.
- **Verificação em duas etapas** para administradores e organizadores, com app autenticador.
  - É pedida a cada 30 dias por aparelho.
  - Na ativação aparecem 8 códigos de recuperação.
  - O administrador pode redefinir a verificação em *Administração → Segurança*, ou pelo terminal: `python manage.py desativar_2fa <login>`.
- **Limite de tentativas.** Depois de 5 senhas erradas em 15 minutos, aquele login fica bloqueado; vale o mesmo para os códigos. Administradores e organizadores precisam de senha com pelo menos 10 caracteres.
- **Registro de atividade.** Cada nota salva ou alterada registra pessoa, aparelho, IP e horário. Aparecem alertas para:
  - aparelho liberado há menos de 5 minutos;
  - outro aparelho da mesma pessoa usado nos últimos 30 minutos;
  - nota salva fora do horário da modalidade.
- **Janela de horário (opcional, por evento).** Juízes e avaliadores só lançam notas no dia e horário da modalidade, com uma margem. Fora disso, só o organizador.
- A variável `OBR_SEGURANCA=0` desliga a liberação de aparelho e a verificação em duas etapas. Os testes automáticos fazem isso.

## Dados e bibliotecas de terceiros

- Municípios: `eventos/dados/municipios.json`, gerado a partir do dataset
  [kelvins/municipios-brasileiros](https://github.com/kelvins/municipios-brasileiros) (MIT), baseado no IBGE.
- Bootstrap, Bootstrap Icons, Tom Select e a fonte Plus Jakarta Sans ficam em `static/vendor/` (licenças em cada pasta). O visual segue o padrão do RAP-LRE: cinzas "zinc", índigo como cor principal e destaques em degradê.

## Roadmap

- [x] **Fase 1** – usuários/papéis, Administração, eventos e modalidades, importação de equipes, cronogramas
- [x] **Fase 2** – preenchimento das entrevistas pelo avaliador, resultados de entrevista para o organizador
- [ ] **Fase 3** – fichas de pontuação do resgate e da artística, cálculo da nota final e ranking
- [ ] **Fase 4** – site público de resultados, envio dos resultados de entrevista às equipes
- [ ] **Fase 5** – modo offline para avaliadores, otimização avançada do cronograma
