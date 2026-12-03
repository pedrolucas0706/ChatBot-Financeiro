# Chatbot financeiro com ID3 e K-Means

## Execução
Extraia o ZIP em uma pasta. Abra um terminal nessa pasta e execute `python main.py` (ou `python3 main.py` no Ubuntu/WSL). Requer Python 3.9 ou posterior, apenas com a biblioteca padrão. O programa cria financas.db junto ao código e conserva os dados entre sessões.

## Como preparar a base própria
1. Decidam quais das categorias oferecidas querem demonstrar. Coletem várias descrições diferentes de cada categoria escolhida. Cada integrante escreve as próprias frases e informa o autor ou apelido. Os valores podem ser fictícios.
2. Antes de treinar, separem as frases que serão usadas na avaliação. Reservem exemplos de cada categoria e evitem cópias ou paráfrases quase idênticas entre os grupos. Um integrante pode escrever as frases de teste sem consultar as de treino.
3. No programa, digitem **treino**, informem o autor e cadastrem uma frase e sua categoria por vez. Pressionem Enter no campo de frase para encerrar. Repitam com **teste** para as frases reservadas. O programa rejeita exemplos com o mesmo conjunto de palavras informativas em qualquer dos grupos.
4. Para cadastrar muitas frases de uma vez, preencham dados/treino.csv e dados/teste.csv (colunas frase;categoria;autor, UTF-8, separador ponto e vírgula) e usem **importar treino dados/treino.csv** e **importar teste dados/teste.csv**. O comando **base** mostra quantos exemplos há por categoria. O comando **explicar FRASE** mostra as perguntas feitas pela árvore e a folha alcançada.
5. Digitem **treinar**, **árvore** e **avaliar**. O treino requer pelo menos duas categorias. O programa também reconstrói a árvore ao iniciar e ao concluir um cadastro de treino. A avaliação mostra cada previsão, a acurácia (uma abstenção conta como erro), a precisão quando o bot sugere, a referência de sempre prever a categoria mais comum no treino e as confusões por categoria. Se alterarem o projeto a partir dos resultados, reservem um novo conjunto para a avaliação final.

## Demonstração no terminal
Com a base da equipe cadastrada, usem **recebi 500 de bolsa**, **limite 200** e **gastei 35 no almoço**. O bot sugere uma categoria quando tem evidência para classificar a despesa. É possível aceitar a previsão ou escolher a categoria antes de salvar. Usem **resumo** para ver o balanço do mês, **exportar** para gerar o histórico completo em CSV e **desfazer** para remover o último lançamento após confirmação.

## O que o modelo aprende
A função palavras em id3.py normaliza acentos, remove valores e palavras comuns. Cada termo presente na base de treino vira um atributo binário. O ID3 divide os exemplos entre presença e ausência do termo com maior ganho de informação. O ganho é a entropia das categorias antes da divisão menos a média ponderada das entropias depois da divisão. O processo é recursivo e para em uma categoria pura ou quando nenhum termo oferece ganho positivo. A folha prevê a categoria majoritária. O bot só sugere quando pelo menos uma pergunta da árvore teve resposta "sim" e a folha não está empatada. Caso contrário, pede a categoria. A constante EXIGIR_EVIDENCIA em id3.py liga e desliga essa regra, e **avaliar** mostra os resultados dos dois modos para a mesma base de teste. Um termo novo só pode contribuir para o modelo depois de aparecer em um exemplo de treino.

A equipe fornece os rótulos. O ID3 aprende apenas a categoria da despesa. Comandos e valores são interpretados por regras. A previsão é sempre apresentada para confirmação. Confirmar uma transação atualiza o histórico financeiro. O conjunto de treino só recebe exemplos cadastrados explicitamente como treino.

## Organização
- main.py contém a interface, o registro de movimentações, o relatório e a avaliação.
- id3.py implementa o algoritmo e exibe a árvore aprendida.
- database.py cria o banco SQLite. A tabela exemplos guarda frase, categoria, autor e grupo. As tabelas movimentos e limites guardam os lançamentos e os limites mensais.
- test_chatbot.py verifica o comportamento com dados fictícios isolados na memória. Execute `python -m unittest -v`.

## Pedidos em linguagem natural com a API da OpenAI
O programa usa a biblioteca padrão do Python. Para habilitar a interpretação de frases livres, configure uma chave da API no terminal em que executará o projeto. No PowerShell 7, use `$env:OPENAI_API_KEY = Read-Host -MaskInput "Chave da API"` e execute `python main.py`. No Bash ou WSL, use `read -rsp 'Chave da API: ' OPENAI_API_KEY`, pressione Enter, execute `export OPENAI_API_KEY` e depois `python3 main.py`. A chave precisa ter acesso ao modelo. O padrão é `gpt-4.1-mini`, configurável pela variável OPENAI_MODEL.

Cada pedido em linguagem natural envia a mensagem digitada à OpenAI. O roteador em roteador.py valida a operação devolvida e os filtros de consulta. O banco, os exemplos de treino e o histórico ficam no computador. O texto, o valor e a data que serão gravados vêm da entrada do usuário. Confira o lançamento e confirme com **s**. Você pode digitar uma data corrigida nessa etapa. Os comandos de administração e o cadastro de frases funcionam localmente. Se a chave estiver ausente ou o serviço falhar, use os comandos apresentados no terminal.

## Como demonstrar os dois algoritmos
1. Prepare e avalie o ID3 com frases da equipe, como descrito acima. Com a API ativa, experimente **Hoje deixei 25 reais na padaria. Pode anotar?**. A API identifica o pedido de registro. O ID3 sugere a categoria e você confirma o lançamento.
2. Registre despesas próprias em datas de várias semanas, usando **gastei 35 no almoço em DD/MM/AAAA**. Também são aceitas datas no formato AAAA-MM-DD e a palavra **ontem**. Use ao menos três semanas com distribuições diferentes para demonstrar duas semanas semelhantes e uma distinta.
3. Pergunte **Quais semanas tiveram gastos parecidos com os desta semana?** ou use **semanas DD/MM/AAAA** com uma data do seu histórico. O arquivo kmeans.py agrupa os lançamentos por semana iniciada na segunda-feira e calcula a fração das despesas em cada categoria. O K-Means usa distância euclidiana, associa cada semana ao centro mais próximo e recalcula as médias até estabilizar ou completar 100 iterações. Usa dois grupos quando há pelo menos dois perfis distintos. Com perfis idênticos, forma um grupo. A saída mostra os percentuais da referência e das demais semanas do mesmo grupo. Uma semana em andamento representa apenas os gastos já cadastrados.
4. Pergunte **Quanto gastei com transporte em novembro de 2026?** ou use **total transporte 2026-11**. O SQLite calcula o total das despesas confirmadas naquele mês e categoria.

Ao atualizar uma instalação existente, mantenha o arquivo financas.db ao lado de main.py para usar seus próprios dados. O ZIP contém apenas código, instruções e testes. A acurácia do ID3 deve ser medida com as frases reservadas da equipe. Os testes de integração simulam as respostas da API e não consomem créditos.
