# Chatbot financeiro com ID3 e K-Means

Registrar um gasto no momento da compra e entender como os gastos mudam de uma semana para outra são duas tarefas de organização financeira. Neste projeto da disciplina de Inteligência Artificial, Pedro Lucas, Pedro Sérgio e Ariel exploram essas duas questões em um chatbot de terminal escrito em Python.

## Como o chatbot interpreta uma despesa

Quando alguém escreve “gastei 50 em gasolina”, por exemplo, o chatbot identifica o lançamento e o valor. A árvore de decisão ID3 analisa as palavras da descrição e sugere **Transporte**. Durante o treinamento, a árvore aprende quais palavras ajudam a distinguir as sete categorias de despesa. A pessoa pode aceitar a sugestão ou escolher outra categoria antes de salvar o lançamento. Se a árvore não encontrar evidência suficiente, o chatbot explica o motivo e pede a categoria.

## Como o chatbot compara semanas

O K-Means agrupa semanas pela proporção dos gastos em cada categoria. Na demonstração, uma semana tem R$ 80 em alimentação e R$ 20 em transporte. Outra tem R$ 160 e R$ 40, respectivamente. O total dobrou, mas a distribuição de 80% e 20% aproxima as duas semanas no mesmo grupo. Uma terceira semana, com 80% dos gastos em transporte, forma um perfil diferente.

## Dados do projeto

A base inicial reúne 1.400 frases, com 200 exemplos por categoria. Outras 105 descrições complementam o treino e 42 frases ficam reservadas para avaliar as previsões. Os exemplos são sintéticos, gerados com auxílio de IA. O campo `autor` identifica o integrante associado a cada bloco de frases.

O SQLite armazena localmente os exemplos rotulados e as movimentações confirmadas. A integração opcional com a OpenAI ajuda a interpretar pedidos em linguagem natural. A classificação das despesas e o agrupamento das semanas são executados no computador pelos algoritmos do projeto.
