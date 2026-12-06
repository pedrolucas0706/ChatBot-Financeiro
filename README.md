# Chatbot financeiro — apresentação

## Iniciar no PowerShell

Extraia a pasta do ZIP e abra o terminal onde está main.py.

```powershell
py -3 main.py --demo
```

O modo de demonstração usa uma cópia em memória de seis despesas fictícias e da base rotulada. Cada nova execução começa do mesmo ponto. A interpretação dos comandos é local, inclusive se houver uma chave de API configurada.

## Roteiro de apresentação

1. Digite `base` para mostrar as sete categorias, os 215 exemplos de treino e os seis de teste por categoria.
2. Digite `avaliar`. O ID3 acertou 25 das 42 frases reservadas (59,5%), errou duas e pediu seleção manual em 15. Entre as 27 sugestões feitas, 25 estavam corretas (92,6%). As seis frases de Alimentação ficaram sem sugestão. A base de treino usa muitos modelos de frase e o ID3 só sugere quando há uma resposta positiva no caminho e uma categoria predominante. Estes resultados descrevem este conjunto sintético.
3. Digite `explicar gastei 50 em gasolina`. Mostre a pergunta sobre gasolina no caminho e a folha Transporte. O ID3 escolhe os termos que melhor separam as categorias pelo ganho de informação.
4. Digite `semanas 16/11/2026`. Compare com `semanas 30/11/2026`. Em 16/11 foram R$ 80 em alimentação e R$ 20 em transporte. Em 23/11, R$ 160 e R$ 40. As duas semanas têm o mesmo vetor de proporções. Em 30/11 foram R$ 20 e R$ 80, formando o outro grupo. O K-Means calcula distâncias entre essas proporções e os centros dos grupos.
5. Digite `paguei 625 reais numa bolsa em 17/11/2026`. Nesta base acessórios pessoais entram em Outros. Confirme com `s` para aceitar a sugestão e novamente com `s` para salvar. Digite `total outros 2026-11` e confira R$ 625,00. Faça esse lançamento **depois** do agrupamento, pois ele altera o perfil daquela semana durante o ensaio.
6. Digite `gastei 12 em zorbiflex` para ver o motivo de uma abstenção por vocabulário desconhecido. Digite `cancelar` na escolha da categoria e `sair` para encerrar.

## Dados e uso normal

A equipe do projeto é formada por Pedro Lucas, Pedro Sérgio e Ariel. A amostra fornecida é sintética, gerada por IA. Os nomes nos lotes identificam a distribuição entre os integrantes. A pasta dados/demonstracao contém o treino original (1.400), o treino adicional (105), o teste reservado (42) e o banco do ensaio. As frases de teste estão separadas por chave de palavras informativas. As seis despesas de novembro são fictícias.

Para uso persistente, execute `py -3 main.py`. O financas.db incluído contém os mesmos exemplos rotulados e começa sem movimentações. Os comandos `treino` e `teste` permitem que cada integrante cadastre frases de sua autoria. Para avaliar uma base inteiramente escrita pela equipe, extraia o projeto em outra pasta, renomeie o financas.db **dessa cópia nova** antes da primeira execução e cadastre os dois conjuntos. O programa criará um novo banco. Separem o teste antes do treino.

O ID3 classifica a descrição da despesa. O grupo confirma a categoria e o valor antes de gravar. O K-Means calcula os perfis a partir das movimentações confirmadas. `resumo` mostra o mês corrente. Para consultar um mês específico por categoria, use, por exemplo, `total transporte 2026-11`.

A API da OpenAI é opcional no uso normal. Com OPENAI_API_KEY configurada, o roteador pode enviar a frase para identificar a operação e os filtros. O banco é local e os registros de treino exigem cadastro ou importação explícita. Os testes da integração simulam as respostas do serviço. Para executar a suíte, use `py -3 -m unittest -v`.
