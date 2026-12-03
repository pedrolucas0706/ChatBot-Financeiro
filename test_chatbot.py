import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main
from database import abrir, exemplos
from id3 import entropia, prever, treinar


class TesteChatbot(unittest.TestCase):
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
        db = abrir(":memory:")
        self.addCleanup(db.close)
        interacao = ["treino", "Autor A", "paguei ônibus", "2", "paguei almoço", "1", "",
                     "teste", "Autor B", "paguei almoço", "1", "almoço coletivo", "1", "",
                     "treinar", "árvore", "avaliar", "limite 40", "recebi 100 de bolsa",
                     "s", "gastei 35 no almoço", "s", "s", "resumo", "exportar", "desfazer", "s", "sair"]
        saida = io.StringIO()
        with tempfile.TemporaryDirectory() as pasta:
            with patch("builtins.input", side_effect=interacao), redirect_stdout(saida), patch.object(main, "__file__", str(Path(pasta)/"main.py")):
                with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
                    main.iniciar(db)
            arquivo, = Path(pasta).glob("*.csv")
            with arquivo.open(encoding="utf-8-sig", newline="") as f:
                linhas = list(csv.reader(f, delimiter=";"))
            self.assertEqual(linhas[-1][-2:], ["35,00", "Alimentação"])
        self.assertEqual(len(exemplos(db, "treino")), 2)
        self.assertEqual(len(exemplos(db, "teste")), 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM movimentos").fetchone()[0], 1)
        for trecho in ("Acurácia: 1/1", "Saldo do mês R$ 65,00", "80%"):
            self.assertIn(trecho, saida.getvalue())


if __name__ == "__main__":
    unittest.main()
