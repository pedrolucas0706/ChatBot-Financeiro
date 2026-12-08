"""Testes do chatbot. Execute com python -m unittest -v."""
import csv
import io
import json
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import main
import configuracao
from algoritmos import agrupar, caminho, entropia, perfis_semanais, prever, treinar
from financas import abrir, exemplos
from roteador import interpretar_api, local

def resposta_gemini(dados):
    texto = json.dumps(dados)
    partes = [{"thought": True, "text": "Análise do pedido."}, {"text": texto}]
    candidato = {"content": {"parts": partes}, "finishReason": "STOP"}
    return io.BytesIO(json.dumps({"candidates": [candidato]}).encode())


class TesteChatbot(unittest.TestCase):
    def setUp(self):
        self.db = abrir(":memory:")
        self.addCleanup(self.db.close)

    def rodar_db(self, db, entradas, chave=""):
        saida = io.StringIO()
        with patch.dict("os.environ", {"GEMINI_API_KEY": chave}), patch("builtins.input", side_effect=entradas), redirect_stdout(saida):
            main.iniciar(db)
        return saida.getvalue()

    def rodar(self, entradas, chave=""):
        return self.rodar_db(self.db, entradas, chave)

    def test_chave_e_modelo_persistem_fora_do_terminal(self):
        with tempfile.TemporaryDirectory() as pasta, patch.dict("os.environ", {}, clear=True):
            arquivo = Path(pasta) / ".env"
            with patch.object(configuracao, "ARQUIVO_GEMINI", arquivo):
                self.assertEqual(configuracao.chave_gemini(), "")
                self.assertEqual(configuracao.modelo_gemini(), "gemini-3.5-flash-lite")
                arquivo.write_text("GEMINI_MODEL=gemini-modelo-do-arquivo\n", encoding="utf-8")
                configuracao.salvar_chave_gemini("chave-de-teste")
                saida = io.StringIO()
                with patch("builtins.input", side_effect=["sair"]), redirect_stdout(saida):
                    main.iniciar(self.db)
                self.assertIn("Chave do Gemini configurada", saida.getvalue())
                self.assertEqual(configuracao.chave_gemini(), "chave-de-teste")
                self.assertEqual(configuracao.modelo_gemini(), "gemini-modelo-do-arquivo")
                with patch.dict("os.environ", {"GEMINI_API_KEY": "outra-chave", "GEMINI_MODEL": "gemini-outro"}):
                    self.assertEqual(configuracao.chave_gemini(), "outra-chave")
                    self.assertEqual(configuracao.modelo_gemini(), "gemini-outro")

    def test_ganho_de_informacao(self):
        dados = [("cafe quente", "A"), ("cafe gelado", "A"),
                 ("suco quente", "B"), ("suco gelado", "B")]
        modelo = treinar(dados)
        self.assertAlmostEqual(entropia(["A", "B"]), 1)
        self.assertIn(modelo[0].termo, {"cafe", "suco"})
        self.assertEqual(prever(modelo, "café especial"), "A")
        self.assertIsNone(prever(modelo, "palavra desconhecida"))

    def test_dinheiro(self):
        self.assertEqual(main.valor("paguei R$ 1.234,56"), 123456)
        self.assertEqual(main.reais(-123456), "-R$ 1.234,56")
        for frase in ("gastei zero", "gastei 0", "gastei 10 e 20"):
            with self.assertRaises(ValueError):
                main.valor(frase)

    def test_fluxo_completo(self):
        db = self.db
        interacao = ["treino", "Autor A", "paguei ônibus", "2", "paguei almoço", "1", "",
                     "teste", "Autor B", "paguei almoço", "1", "almoço coletivo", "1", "",
                     "treinar", "árvore", "avaliar", "limite 40", "recebi 100 de bolsa",
                     "s", "gastei 35 no almoço", "s", "s", "resumo", "exportar", "desfazer", "s", "sair"]
        with tempfile.TemporaryDirectory() as pasta:
            with patch.object(main, "__file__", str(Path(pasta) / "main.py")):
                saida = self.rodar(interacao)
            arquivo, = Path(pasta).glob("*.csv")
            with arquivo.open(encoding="utf-8-sig", newline="") as f:
                linhas = list(csv.reader(f, delimiter=";"))
            self.assertEqual(linhas[-1][-2:], ["35,00", "Alimentação"])
        self.assertEqual(len(exemplos(db, "treino")), 2)
        self.assertEqual(len(exemplos(db, "teste")), 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM movimentos").fetchone()[0], 1)
        for trecho in ("Acurácia: 1/1", "Saldo do mês R$ 65,00", "80%"):
            self.assertIn(trecho, saida)

    def test_evidencia_positiva_e_modo_classico(self):
        dados = [("almoço restaurante", "Alimentação"), ("pão padaria", "Alimentação"),
                 ("ônibus passagem", "Transporte"), ("gasolina posto", "Transporte")]
        modelo = treinar(dados)
        # “Gasolina” faz parte do treino, mas nenhuma pergunta deste caminho testa essa palavra.
        self.assertIsNone(prever(modelo, "gasolina carro"))
        self.assertEqual(prever(modelo, "gasolina carro", exigir_evidencia=False), "Transporte")
        previsto, motivo, trilha = caminho(modelo, "almoço escola")
        self.assertEqual(previsto, "Alimentação")
        self.assertEqual(trilha, [("almoco", True)])
        self.assertIn("nenhuma palavra", caminho(modelo, "gasolina carro")[1])

    def test_importar_avaliar_e_explicar(self):
        with tempfile.TemporaryDirectory() as pasta:
            treino, teste = Path(pasta) / "treino.csv", Path(pasta) / "teste.csv"
            treino.write_text("frase;categoria;autor\nalmoço restaurante;Alimentação;Ana\npão padaria;alimentacao;Ana\n"
                              "ônibus passagem;Transporte;Bia\ngasolina posto;Transporte;Bia\n"
                              "categoria errada;Nada;Bia\nalmoço restaurante;Alimentação;Ana\n", encoding="utf-8")
            teste.write_text("frase;categoria;autor\nalmoço escola;Alimentação;Caio\ngasolina carro;Transporte;Caio\n"
                             "tarifa;Transporte;Caio\n", encoding="utf-8")
            saida = self.rodar([f"importar treino {treino}", f"importar teste {teste}", "base", "avaliar",
                                "explicar pão fresco", "sair"])
        self.assertEqual(len(exemplos(self.db, "treino")), 4)
        self.assertEqual(len(exemplos(self.db, "teste")), 3)
        for trecho in ("4 exemplos importados em treino; 2 rejeitados", "Acurácia: 1/3", "Sem sugestão: 2",
                       "Precisão quando sugere: 1/1", "Sem exigir evidência positiva: acurácia 2/3",
                       "Referência", "Contém", "Resultado: sem sugestão"):
            self.assertIn(trecho, saida)

    def test_perfis_por_proporcao(self):
        for dia, categoria, valor in [(2, "Transporte", 200), (3, "Alimentação", 800),
                                      (9, "Transporte", 400), (10, "Alimentação", 1600),
                                      (16, "Transporte", 900), (17, "Alimentação", 100)]:
            self.db.execute("INSERT INTO movimentos(data,categoria,centavos,tipo,descricao) VALUES (?,?,?,'Despesa','')",
                            (f"2026-11-{dia:02}", categoria, valor))
        perfis = perfis_semanais(self.db, main.CATEGORIAS)
        grupos = agrupar(perfis)
        a, b, c = sorted(grupos)
        self.assertEqual(grupos[a], grupos[b])
        self.assertNotEqual(grupos[a], grupos[c])
        saida = self.rodar(["semanas 03/11/2026", "total alimentação 2026-11", "sair"])
        self.assertIn("Semana semelhante | 09/11/2026", saida)
        self.assertIn("R$ 25,00", saida)

    def test_api_traduz_e_lancamento_vem_da_frase(self):
        resposta = resposta_gemini({"acao": "despesa", "periodo": "", "categoria": ""})
        with patch.dict("os.environ", {"GEMINI_MODEL": "gemini-3.1-flash-lite"}), patch("roteador.urlopen", return_value=resposta) as enviar:
            self.rodar(["Na padaria deixei 25 reais em 10/11/2026", "1", "s", "sair"], "teste")
        linha = self.db.execute("SELECT data,descricao,categoria,centavos FROM movimentos").fetchone()
        self.assertEqual(linha, (linha[0], "Na padaria deixei 25 reais em 10/11/2026", "Alimentação", 2500))
        self.assertTrue(linha[0].startswith("2026-11-10"))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM exemplos").fetchone()[0], 0)
        requisicao = enviar.call_args.args[0]
        self.assertEqual(requisicao.full_url, "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent")
        self.assertEqual(requisicao.get_header("X-goog-api-key"), "teste")
        req = json.loads(requisicao.data)
        self.assertEqual(req["contents"][0]["parts"][0]["text"], linha[1])
        self.assertEqual(req["generationConfig"]["responseMimeType"], "application/json")

    def test_resposta_invalida_e_cancelamento(self):
        resposta = resposta_gemini({"acao": "despesa", "periodo": "", "categoria": "", "valor": 999})
        with patch("roteador.urlopen", return_value=resposta):
            saida = self.rodar(["gastei 10 no lanche", "1", "n", "sair"], "teste")
        self.assertIn("interpretação local", saida)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM movimentos").fetchone()[0], 0)

    def test_frase_da_bolsa_com_gemini_e_em_modo_local(self):
        frase = "fui a loja da chanel e gastei 300 reais com bolsa"
        intencao = {"acao": "despesa", "periodo": "", "categoria": ""}
        for chave, resposta, erro in (
            ("", None, None),
            ("teste", resposta_gemini(intencao), None),
            ("teste", resposta_gemini({**intencao, "acao": "desconhecido"}), None),
            ("teste", io.BytesIO(b'{"candidates": []}'), None),
            ("teste", None, HTTPError("", 429, "Limite", None, None)),
        ):
            with self.subTest(chave=chave, resposta=resposta, erro=erro), closing(abrir(":memory:")) as db:
                with patch("roteador.urlopen", return_value=resposta, side_effect=erro):
                    self.rodar_db(db, [frase, "1", "s", "sair"], chave)
                linha = db.execute("SELECT descricao,centavos FROM movimentos").fetchone()
                self.assertEqual(linha, (frase, 30000))

    def test_contexto_local_distingue_compra_de_pergunta_e_negacao(self):
        self.assertEqual(local("passei no centro e recebi 300 reais")[0], "receita")
        self.assertEqual(local("quanto gastei com bolsa?")[0], "total")
        self.assertEqual(local("fui na loja e gastei 300 reais?")[0], "desconhecido")
        self.assertEqual(local("fui na loja e não gastei 300 reais")[0], "desconhecido")

    def test_cartao_de_terceiro_com_gemini_e_com_falha_temporaria(self):
        frase = "Meu irmão passou o meu cartão no supermercado e gastou 100 reais"
        intencao = {"acao": "despesa", "periodo": "2026-12-08", "categoria": "Alimentação"}
        falha = HTTPError("", 503, "Indisponível", None, None)
        for resposta, erro in ((resposta_gemini(intencao), None), (None, falha)):
            with self.subTest(erro=erro), closing(abrir(":memory:")) as db:
                with patch("roteador.urlopen", return_value=resposta, side_effect=erro):
                    saida = self.rodar_db(db, [frase, "1", "s", "sair"], "teste")
                self.assertEqual(db.execute("SELECT descricao,centavos FROM movimentos").fetchone(),
                                 (frase, 10000))
                self.assertEqual("interpretação local" in saida, erro is not None)
        self.assertEqual(local("Meu irmão passou o cartão dele e gastou 100 reais")[0], "desconhecido")
        self.assertEqual(local("Meu irmão passou o meu cartão e gastou 100 reais?")[0], "desconhecido")
        self.assertEqual(local("Meu irmão usou meu cartão e não gastou 100 reais")[0], "desconhecido")

    def test_diagnostico_da_resposta_do_gemini(self):
        frase = "gastei 100 no supermercado"
        for dados, mensagem in (
            ({"candidates": []}, "sem candidatos"),
            ({"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}}, "bloqueou"),
            ({"candidates": [{"finishReason": "MAX_TOKENS"}]}, "MAX_TOKENS"),
            ({"candidates": [{"content": {"parts": []}}]}, "resposta vazia"),
            ({"candidates": [{"content": {"parts": [{"text": "inválido"}]}}]}, "JSON válido"),
        ):
            resposta = io.BytesIO(json.dumps(dados).encode())
            with self.subTest(dados=dados), patch("roteador.urlopen", return_value=resposta):
                with self.assertRaisesRegex(ValueError, mensagem):
                    interpretar_api(frase, "teste")

    def test_consulta_remota_e_falha_de_rede(self):
        with patch("main.interpretar_api", side_effect=[("total", "2026-11", "Transporte"),
                                                        ValueError("Falha de rede.")]):
            saida = self.rodar(["Quanto saiu meu transporte em novembro?", "semanas 02/11/2026", "sair"], "teste")
        self.assertIn("2026-11 | Transporte | R$ 0,00", saida)
        self.assertIn("Sem despesas na semana de 02/11/2026", saida)

    def test_altera_data_antes_de_confirmar(self):
        self.rodar(["recebi 20 de bolsa", "01/11/2026", "s", "sair"])
        self.assertEqual(self.db.execute("SELECT substr(data,1,10) FROM movimentos").fetchone(), ("2026-11-01",))

    def test_valor_com_escala(self):
        with closing(abrir(":memory:")) as db:
            self.rodar_db(db, ["gastei 2 mil reais em gasolina", "Transporte", "s", "sair"])
            self.assertEqual(db.execute("SELECT centavos FROM movimentos").fetchone(), (200000,))
        self.assertEqual(main.valor("limite 1,5 mil"), 150000)
        self.assertEqual(main.valor("paguei 50 centavos"), 50)
        for frase in ("paguei 2 mil e quinhentos", "paguei mil e 50", "paguei 2 mil e 30"):
            with self.subTest(frase=frase), self.assertRaises(ValueError):
                main.valor(frase)

    def test_consultas_com_filtros(self):
        ontem = (date.today() - timedelta(days=1)).isoformat()
        with closing(abrir(":memory:")) as db:
            db.executemany("INSERT INTO movimentos(data,tipo,descricao,centavos,categoria) VALUES(?,?,?,?,?)", [
                ("2020-11-16", "Despesa", "Gastei em Gasolina", 14000, "Transporte"),
                ("2020-11-23", "Despesa", "ônibus", 6000, "Transporte"),
                ("2020-11-30", "Despesa", "padaria", 20000, "Alimentação"),
                (ontem, "Despesa", "ônibus", 700, "Transporte"),
                (ontem, "Receita", "reembolso", 900, "Renda"),
                (date.today().isoformat(), "Despesa", "outro", 100, "Outros"),
            ])
            saida = self.rodar_db(db, [
                "quanto gastei com gasolina em novembro de 2020?", "total transporte 2020-11",
                "quanto gastei ontem?", "total onibus " + ontem, "total 2020-11", "sair",
            ])
            for linha in ("gasolina | R$ 140,00", "Transporte | R$ 200,00",
                          f"{ontem} | Todas as categorias | R$ 7,00", "onibus | R$ 7,00",
                          "2020-11 | Todas as categorias | R$ 400,00"):
                self.assertIn(linha, saida)
        with self.assertRaises(ValueError):
            local("quanto gastei entre ontem e hoje?")

    def test_filtro_de_descricao_da_api(self):
        frase = "Quanto saiu a gasolina de ontem?"
        dia = (date.today() - timedelta(days=1)).isoformat()
        for filtro in ("gasolina", "querosene"):
            dados = {"acao": "total", "periodo": dia, "categoria": filtro}
            resposta = resposta_gemini(dados)
            with self.subTest(filtro=filtro), patch("roteador.urlopen", return_value=resposta):
                if filtro == "gasolina":
                    self.assertEqual(interpretar_api(frase, "teste"), ("total", dia, filtro))
                else:
                    with self.assertRaises(ValueError):
                        interpretar_api(frase, "teste")

    def test_bloqueio_e_nova_tentativa(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "teste.db"
            with closing(abrir(caminho)) as leitor, closing(abrir(caminho)) as editor:
                leitor.execute("PRAGMA busy_timeout=0")
                editor.execute("BEGIN IMMEDIATE")
                def entradas():
                    yield "recebi 20"
                    yield "s"
                    self.assertEqual(leitor.execute("SELECT COUNT(*) FROM movimentos").fetchone(), (0,))
                    editor.rollback()
                    yield "recebi 20"
                    yield "s"
                    yield "sair"
                saida = self.rodar_db(leitor, entradas())
                self.assertIn("Banco ocupado", saida)
                self.assertEqual(leitor.execute("SELECT centavos FROM movimentos").fetchall(), [(2000,)])


if __name__ == "__main__":
    unittest.main()
