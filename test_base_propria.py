import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main
from database import abrir, exemplos
from id3 import caminho, prever, treinar


class TesteBasePropria(unittest.TestCase):
    def setUp(self):
        self.db = abrir(":memory:")
        self.addCleanup(self.db.close)

    def rodar(self, entradas):
        saida = io.StringIO()
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}), patch("builtins.input", side_effect=entradas), redirect_stdout(saida):
            main.iniciar(self.db)
        return saida.getvalue()

    def test_evidencia_positiva_e_modo_classico(self):
        dados = [("almoço restaurante", "Alimentação"), ("pão padaria", "Alimentação"),
                 ("ônibus passagem", "Transporte"), ("gasolina posto", "Transporte")]
        modelo = treinar(dados)
        # A árvore aprendeu 'almoço' e 'padaria'; Transporte é o resto. 'gasolina' é conhecida,
        # mas nenhuma pergunta da árvore teve resposta 'sim': sem evidência positiva.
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


if __name__ == "__main__":
    unittest.main()
