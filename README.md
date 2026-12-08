# Chatbot Financeiro com ID3 e K-Means

> “Gastei 50 reais em gasolina.” Como um programa transforma essa frase em um registro financeiro? E como ele descobre quais semanas tiveram gastos parecidos?

Este projeto de Inteligência Artificial é um chatbot de terminal desenvolvido em **Python**. Ele permite registrar receitas e despesas, consultar os gastos do mês e comparar hábitos de consumo ao longo das semanas. As movimentações ficam armazenadas em um banco **SQLite** no computador.

Duas perguntas orientam o projeto:

| Pergunta | Algoritmo | Resultado |
|---|---|---|
| A qual categoria pertence esta despesa? | **ID3** | Sugere uma categoria a partir das palavras da descrição. |
| Quais semanas tiveram um perfil de gastos parecido? | **K-Means** | Agrupa semanas pela proporção gasta em cada categoria. |

## Da frase à categoria

Ao digitar `gastei 50 em gasolina`, a pessoa informa tanto o valor quanto a descrição da despesa. O chatbot identifica os **R$ 50,00** e usa o **ID3** para sugerir **Transporte**. Antes de salvar, a pessoa pode aceitar a sugestão ou escolher outra categoria.

O ID3 aprende com exemplos de despesas já categorizadas. Durante o treinamento, ele constrói uma **árvore de decisão** e escolhe, em cada etapa, a palavra cuja presença ou ausência melhor separa as categorias. Essa escolha usa o **ganho de informação**.

É possível acompanhar a decisão pelo terminal. O comando `explicar gastei 50 em gasolina` mostra as palavras verificadas e a categoria alcançada. Quando a árvore encontra pouca evidência, o chatbot explica o motivo e pede que a pessoa escolha a categoria.

## O que torna duas semanas parecidas?

Considere as três semanas disponíveis na demonstração:

| Semana | Alimentação | Transporte | Total |
|---|---:|---:|---:|
| 16/11/2026 | R$ 80 | R$ 20 | R$ 100 |
| 23/11/2026 | R$ 160 | R$ 40 | R$ 200 |
| 30/11/2026 | R$ 20 | R$ 80 | R$ 100 |

O **K-Means** agrupa as semanas de **16 e 23 de novembro**. Embora o gasto total tenha dobrado, as duas têm o mesmo perfil: **80% em alimentação e 20% em transporte**. Na terceira semana, o transporte concentra 80% das despesas, formando outro perfil.

Para fazer essa comparação, o programa calcula quanto cada categoria representa no total da semana. O K-Means usa esses percentuais para aproximar semanas com distribuições semelhantes.

## Dados e treinamento

A base contém **1.505 frases de treinamento**, com 215 exemplos em cada categoria: Alimentação, Transporte, Educação, Saúde, Lazer, Moradia e Outros. Outras **42 frases**, seis por categoria, foram reservadas para avaliar o ID3.

Os exemplos são sintéticos, gerados com auxílio de IA para o projeto. O campo `autor` identifica o integrante associado a cada bloco de frases. O cadastro de exemplos de treino é separado do registro de movimentações. Assim, confirmar uma compra atualiza o histórico financeiro, e cadastrar uma frase rotulada amplia a base de aprendizado.

## Integração opcional com o Gemini

O chatbot funciona localmente. Quando habilitada, a **API do Gemini** ajuda a interpretar pedidos em linguagem natural e a identificar qual operação a pessoa deseja realizar. O ID3 e o K-Means executam suas análises no computador, e os valores dos lançamentos vêm das informações fornecidas pelo usuário.

Com o Python 3 instalado, abra um terminal na pasta que contém `main.py`. No Windows, configure a chave e inicie o chatbot com os comandos abaixo.

```powershell
py -3 main.py --configurar-gemini
py -3 main.py
```

No Linux, macOS ou WSL, use `python3 main.py --configurar-gemini` e `python3 main.py`. Cole sua chave do Google AI Studio quando solicitado. Você pode voltar a abrir o chatbot em outro terminal com o comando normal de execução. O programa procura o arquivo `.env` ao lado de `main.py`.

Em outro computador, extraia o projeto e repita a configuração uma vez. A API precisa de uma chave válida e de conexão à internet. Mantenha o arquivo `.env` privado e compartilhe o projeto sem ele.

O modelo padrão é `gemini-3.5-flash-lite`. Para escolher outro modelo disponível na sua conta, adicione uma linha `GEMINI_MODEL=nome-do-modelo` ao `.env`. Variáveis de ambiente definidas no terminal têm prioridade sobre os valores do arquivo. O modo `--demo` usa apenas a interpretação local.

## Experimente no terminal

Na pasta que contém `main.py`, inicie a demonstração pelo PowerShell:

```powershell
py -3 main.py --demo
```

No Linux ou WSL, use `python3 main.py --demo`. A demonstração funciona sem chave de API e reinicia com os mesmos dados a cada execução.

| Digite no chatbot | O que você pode observar |
|---|---|
| `explicar gastei 50 em gasolina` | O caminho da árvore até a sugestão **Transporte**. |
| `semanas 16/11/2026` | As semanas que o K-Means reuniu com a semana de referência. |
| `avaliar` | Os acertos, erros e casos sem sugestão nas 42 frases de teste. |
| `ajuda` | Os comandos disponíveis para explorar o chatbot. |

## Equipe

Pedro Lucas · Pedro Sérgio · Ariel
