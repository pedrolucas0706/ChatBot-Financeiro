import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest.mock import patch

import main
import roteador
from database import abrir
from kmeans import agrupar, comparar, perfis_semanais


class TesteIntegracao(unittest.TestCase):
    def setUp(self):
        self.db = abrir(":memory:")
        self.addCleanup(self.db.close)

    def rodar(self, entradas, chave=""):
        saida = io.StringIO()
        with patch.dict("os.environ", {"OPENAI_API_KEY": chave}), patch("builtins.input", side_effect=entradas), redirect_stdout(saida):
            main.iniciar(self.db)
        return saida.getvalue()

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
        resposta = {"choices": [{"message": {"content": json.dumps({"acao": "despesa", "periodo": "", "categoria": ""})}}]}
        with patch("roteador.urlopen", return_value=io.BytesIO(json.dumps(resposta).encode())) as enviar:
            self.rodar(["Na padaria deixei 25 reais em 10/11/2026", "1", "s", "sair"], "teste")
        linha = self.db.execute("SELECT data,descricao,categoria,centavos FROM movimentos").fetchone()
        self.assertEqual(linha, (linha[0], "Na padaria deixei 25 reais em 10/11/2026", "Alimentação", 2500))
        self.assertTrue(linha[0].startswith("2026-11-10"))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM exemplos").fetchone()[0], 0)
        req = json.loads(enviar.call_args.args[0].data)
        self.assertEqual(req["messages"][-1]["content"], linha[1])

    def test_resposta_invalida_e_cancelamento(self):
        resposta = {"choices": [{"message": {"content": '{"acao":"despesa","periodo":"","categoria":"","valor":999}'}}]}
        with patch("roteador.urlopen", return_value=io.BytesIO(json.dumps(resposta).encode())):
            saida = self.rodar(["gastei 10 no lanche", "1", "n", "sair"], "teste")
        self.assertIn("interpretação local", saida)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM movimentos").fetchone()[0], 0)

    def test_consulta_remota_e_falha_de_rede(self):
        with patch("main.interpretar_api", side_effect=[("total", "2026-11", "Transporte"),
                                                        ValueError("Falha de rede.")]):
            saida = self.rodar(["Quanto saiu meu transporte em novembro?", "semanas 02/11/2026", "sair"], "teste")
        self.assertIn("2026-11 | Transporte | R$ 0,00", saida)
        self.assertIn("Sem despesas na semana de 02/11/2026", saida)

    def test_altera_data_antes_de_confirmar(self):
        self.rodar(["recebi 20 de bolsa", "01/11/2026", "s", "sair"])
        self.assertEqual(self.db.execute("SELECT substr(data,1,10) FROM movimentos").fetchone(), ("2026-11-01",))
