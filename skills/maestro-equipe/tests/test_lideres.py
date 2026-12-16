import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch
import destravar


class TestLideres(unittest.TestCase):
    nomes = {"Lider", "Autor", "Fonte", "Maestro"}

    def listagem(self):
        return 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n' + "".join(
            f'  - name: "{nome}"\n' for nome in self.nomes - {"Maestro"}
        )

    def rodar(self, raiz, *, conectar=(), destinos=None, enviar=None):
        despacho = raiz / "teste.md"
        listagem = self.listagem()
        with (
            patch.object(sys, "argv", ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--espera", "0"]),
            patch.object(batch, "maestri_exe", return_value="maestri"),
            patch.object(batch, "ler_list", return_value=("Maestro", self.nomes - {"Maestro"}, listagem)),
            patch.object(batch, "ler_cotas", return_value=([], [])),
            patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "sol"),
                         side_effect=destinos),
            patch.object(batch, "avisar_criterios"),
            patch.object(batch, "esperar_pronto", return_value=None),
            patch.object(batch, "garantir_effort", return_value=("", "medium")),
            patch.object(batch, "sondar_tela", return_value=""),
            patch.object(batch.subprocess, "run", side_effect=conectar) as cli,
            patch.object(batch, "enviar_tudo", side_effect=enviar) as enviar_mock,
            redirect_stdout(io.StringIO()) as saida,
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            codigo = batch.main()
        return codigo, saida.getvalue(), cli, enviar_mock

    def test_equipe_conecta_membros_registra_lider_e_injeta_rodape(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: lider\nTarefas: LID-1 (autoria, Lider, GPT)\nÚnica: teste\nConjunto: teste\n"
                "### Lider | LID-1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol medium | custo 12 | mínimo apto\n"
                "Equipe: Autor, Fonte | orçamento 80\nAção: implementar.\n", encoding="utf-8",
            )
            conectores = [
                subprocess.CompletedProcess([], 0, 'Connected "Lider" ↔ "Autor".\n'.encode(), b""),
                subprocess.CompletedProcess([], 0, 'Connected "Lider" ↔ "Fonte".\n'.encode(), b""),
            ]
            prompts = {}

            def enviar_tudo(exe, lote, timeout, **kwargs):
                prompts.update(lote)
                for arquivo, _ in kwargs["relatorios"].values():
                    arquivo.write_text("STATUS: pronto\n", encoding="utf-8")
                return {"Lider": ("ok", None)}

            codigo, saida, cli, _ = self.rodar(raiz, conectar=conectores, enviar=enviar_tudo)
            self.assertEqual(codigo, 0, saida)
            chamadas_connect = [c.args[0] for c in cli.call_args_list if c.args[0][1:2] == ["connect"]]
            self.assertEqual(chamadas_connect, [
                ["maestri", "connect", "Lider", "Autor"],
                ["maestri", "connect", "Lider", "Fonte"],
            ])
            dados = json.loads((raiz / ".maestri" / "lideres.json").read_text(encoding="utf-8"))["Lider"]
            self.assertEqual({k: dados[k] for k in ("id", "equipe", "orcamento")}, {
                "id": "LID-1", "equipe": ["Autor", "Fonte"], "orcamento": 80,
            })
            self.assertTrue(dados["criado"].endswith("+00:00"))
            log = [json.loads(x) for x in (raiz / ".maestri" / "canais.log").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(log), 2)
            rodape = prompts["Lider"]
            self.assertIn("LÍDER DE FRENTE", rodape)
            self.assertIn("Pronto quando: for each slice", rodape)
            self.assertIn("split the work by workstream and deliverable (one section per producer per workstream)", rodape)
            self.assertIn("Resend corrections as <slice>-C1 sections in the sub-round", rodape)
            self.assertNotIn("Use Ciclo direto", rodape)
            self.assertIn(str(Path(batch.__file__).resolve()), rodape)
            self.assertIn("LID-1-sub.md", rodape)
            self.assertIn("or below 80", rodape)

    def test_membro_ausente_nao_e_enviado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: lider\nTarefas: LID-2 (autoria, Lider, GPT)\nÚnica: teste\nConjunto: teste\n"
                "### Lider | LID-2\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol medium | custo 12\n"
                "Equipe: Ausente, Fonte | orçamento 10\n", encoding="utf-8",
            )
            despacho = raiz / "teste.md"
            with patch.object(sys, "argv", ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--mostrar"]), \
                 patch.object(batch, "ler_list", return_value=("Maestro", self.nomes - {"Maestro"}, self.listagem())), \
                 patch.object(batch, "maestri_exe", return_value="maestri"), \
                 patch.object(batch, "ler_cotas", return_value=([], [])), \
                 patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "sol")), \
                 patch.object(batch, "avisar_criterios"), \
                 redirect_stdout(io.StringIO()) as saida, patch.object(sys.stdout, "reconfigure", create=True):
                codigo = batch.main()
            self.assertEqual(codigo, 1)
            self.assertIn("Lider (LID-2): NÃO ENVIADO", saida.getvalue())
            self.assertIn("Ausente", saida.getvalue())
            self.assertFalse((raiz / ".maestri" / "lideres.json").exists())

    def test_batch_entrega_ao_destravador_o_registro_que_criou(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve()
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: lider\nTarefas: LID-1 (autoria, Lider, GPT)\nÚnica: teste\nConjunto: teste\n"
                "### Lider | LID-1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol medium\nEquipe: Autor, Fonte | orçamento 40\n",
                encoding="utf-8",
            )
            sub = raiz / ".maestri" / "despachos" / "LID-1-sub.md"
            script = Path(batch.__file__).resolve()

            def enviar_tudo(exe, lote, timeout, **kwargs):
                sub.parent.mkdir()
                sub.write_text("### Autor | T1\nTamanho: P\nRoteamento: Sol medium\n", encoding="utf-8")
                return {"Lider": ("ok", None)}

            def esperar(exe, pendentes, desde, minutos, *, autorizar_sub, **kwargs):
                self.assertTrue(autorizar_sub("Lider", "LID-1", str(script)))
                caminho = raiz / ".maestri" / "lideres.json"
                dados = json.loads(caminho.read_text(encoding="utf-8"))
                dados["Lider"]["orcamento"] = 80
                caminho.write_text(json.dumps(dados), encoding="utf-8")
                self.assertFalse(autorizar_sub("Lider", "LID-1", str(script)))
                pendentes["Lider"][0].write_text("STATUS: pronto\n", encoding="utf-8")
                return set()

            conexoes = [
                subprocess.CompletedProcess([], 0, f'Connected "Lider" ↔ "{nome}".\n'.encode(), b"")
                for nome in ("Autor", "Fonte")
            ]
            with patch.object(batch, "esperar_terminar", side_effect=esperar) as espera:
                codigo, saida, _, _ = self.rodar(raiz, conectar=conexoes, enviar=enviar_tudo)
            self.assertEqual(codigo, 0, saida)
            espera.assert_called_once()
            log = (raiz / ".maestri" / "alertas.log").read_text(encoding="utf-8")
            self.assertIn(" teste PERMISSAO_PENDENTE Lider LID-1: lideres.json alterado\n", log)

    def test_lideres_basico_e_pesado_nao_sao_enviados(self):
        for modelo, esperado in (("Neon medium", "pesado"), ("Luna high", "básico")):
            with self.subTest(modelo=modelo), tempfile.TemporaryDirectory() as pasta:
                raiz = Path(pasta)
                (raiz / "teste.md").write_text(
                    "## Plano\nPedido: lider\nTarefas: LID-X (autoria, Lider, GPT)\nÚnica: teste\nConjunto: teste\n"
                    f"### Lider | LID-X\nTamanho: P\nRoteamento: {modelo}\n"
                    "Equipe: Autor, Fonte | orçamento 10\n", encoding="utf-8",
                )
                with patch.object(sys, "argv", ["maestri_batch.py", str(raiz / "teste.md"), "--raiz", str(raiz), "--mostrar"]), \
                     patch.object(batch, "ler_list", return_value=("Maestro", self.nomes - {"Maestro"}, self.listagem())), \
                     patch.object(batch, "maestri_exe", return_value="maestri"), \
                     patch.object(batch, "ler_cotas", return_value=([], [])), \
                     patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "sol")), \
                     patch.object(batch, "avisar_criterios"), \
                     redirect_stdout(io.StringIO()) as saida, patch.object(sys.stdout, "reconfigure", create=True):
                    codigo = batch.main()
                self.assertEqual(codigo, 1)
                self.assertIn("Lider (LID-X): NÃO ENVIADO", saida.getvalue())
                self.assertIn(esperado, saida.getvalue())

    def test_sem_equipe_nao_acrescenta_bloco_lider(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            despacho = raiz / "teste.md"
            despacho.write_text(
                "## Plano\nPedido: lider\nTarefas: LID-3 (autoria, Lider, GPT)\nÚnica: teste\nConjunto: teste\n"
                "### Lider | LID-3\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol medium\nAção: executar.\n",
                encoding="utf-8",
            )
            with patch.object(sys, "argv", ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--mostrar"]), \
                 patch.object(batch, "ler_list", return_value=("Maestro", self.nomes - {"Maestro"}, self.listagem())), \
                 patch.object(batch, "maestri_exe", return_value="maestri"), \
                 patch.object(batch, "ler_cotas", return_value=([], [])), \
                 patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "sol")), \
                 patch.object(batch, "avisar_criterios"), \
                 redirect_stdout(io.StringIO()) as saida, patch.object(sys.stdout, "reconfigure", create=True):
                batch.main()
            self.assertNotIn("LÍDER DE FRENTE", saida.getvalue())
            caminho = raiz.resolve() / ".maestri" / "relatorios" / "LID-3.md"
            rodape = batch.RODAPE.replace(
                "---\nRELATORIO", f"---\n{batch.LINHA_GRAPHIFY_AUSENTE}\nRELATORIO", 1
            ).format(arquivo=caminho, id="LID-3", maestro="Maestro")
            self.assertIn(rodape, saida.getvalue())
            self.assertIn("Ação: executar.\n", saida.getvalue())


class TestSubRodada(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.maestri = self.raiz / ".maestri"
        self.maestri.mkdir()
        self.registros = self.maestri / "lideres.json"
        self.gravar_lider()

    def gravar_lider(self, orcamento=40, equipe=("Autor", "Fonte", "Outro")):
        dados = {"Lider": {"id": "LID-1", "equipe": list(equipe), "orcamento": orcamento}}
        self.registros.write_text(json.dumps(dados), encoding="utf-8")

    def rodar(self, corpo, *, arquivo="LID-1-sub.md", maestro=False, mostrar=True, flags=()):
        despacho = self.raiz / arquivo
        despacho.write_text(corpo, encoding="utf-8")
        marca = ", maestro: true" if maestro else ""
        listagem = (
            f'You:\n  - name: "Lider"{marca}\nConnected agents:\n'
            '  - name: "Maestro", maestro: true\n  - name: "Autor"\n  - name: "Fonte"\n'
            '  - name: "Outro"\n  - name: "Fora"\n  - name: "Pesado"\n'
        )
        destinos = {
            "Autor": ("Gemini", "Gemini Models", "hydrogen"),
            "Fonte": ("GPT", "Codex", "sol"),
            "Outro": ("GPT", "Codex", "terra"),
            "Pesado": ("GPT", "Codex", "astra"),
        }

        def destino(exe, linha, plano, medidores, comandos, telas, agente, **kwargs):
            return destinos.get(agente, ("GPT", "Codex", None))

        def enviar_lote(exe, prompts, timeout, *, relatorios, **kwargs):
            for caminho, _ in relatorios.values():
                caminho.write_text("STATUS: pronto\n", encoding="utf-8")
            return {nome: ("ok", None) for nome in prompts}

        argv = ["maestri_batch.py", str(despacho), "--raiz", str(self.raiz), *flags]
        if mostrar:
            argv.append("--mostrar")
        with (
            patch.object(sys, "argv", argv),
            patch.object(batch, "maestri_exe", return_value="maestri"),
            patch.object(batch.subprocess, "run", return_value=subprocess.CompletedProcess(
                ["maestri", "list"], 0, listagem.encode("utf-8"), b""
            )) as cli,
            patch.object(batch, "ler_cotas", return_value=([], [])),
            patch.object(batch, "destino_do_agente", side_effect=destino),
            patch.object(batch, "avisar_criterios"),
            patch.object(batch, "esperar_pronto", return_value=None),
            patch.object(batch, "garantir_effort", return_value=("", "medium")),
            patch.object(batch, "sondar_tela", return_value=""),
            patch.object(batch, "enviar_tudo", side_effect=enviar_lote) as enviar,
            redirect_stdout(io.StringIO()) as saida,
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            try:
                codigo = batch.main()
            except SystemExit as exc:
                codigo = exc.code
        cli.assert_called_once_with(["maestri", "list"], capture_output=True, stdin=subprocess.DEVNULL)
        return codigo, saida.getvalue(), enviar

    def test_sub_nega_terminal_sem_registro_mesmo_com_maestro_conectado(self):
        self.registros.unlink()
        codigo, saida, enviar = self.rodar("### Autor | T1\nTamanho: P\n")
        self.assertEqual(codigo, 1)
        self.assertIn("NÃO ENVIADO, 'Lider' não está registrado em lideres.json", saida)
        enviar.assert_not_called()

    def test_argumento_maestro_exige_marca_maestro_true_em_you(self):
        codigo, saida, enviar = self.rodar(
            "### Lider | LID-1\nPronto quando: teste concluido.\nTamanho: P\n", maestro=False,
            flags=("--maestro", "Lider"),
        )
        self.assertEqual(codigo, 2)
        self.assertIn(
            "não reconheci este terminal como Maestro no maestri list (falta maestro: true); confira com maestri list",
            saida,
        )
        enviar.assert_not_called()

    def test_sub_nega_nome_de_arquivo_diferente(self):
        codigo, saida, enviar = self.rodar("### Autor | T1\nTamanho: P\n", arquivo="outro-sub.md")
        self.assertEqual(codigo, 1)
        self.assertIn("NÃO ENVIADO, sub-rodada de 'Lider' exige o arquivo LID-1-sub.md", saida)
        enviar.assert_not_called()

    def test_sub_nega_destino_externo_e_equipe_aninhada(self):
        codigo, saida, enviar = self.rodar(
            "### Fora | T1\nTamanho: P\n"
            "### Autor | T2\nEquipe: Fonte, Outro | orçamento 20\n"
            "### Fonte | T3\nTamanho: P\nRoteamento: Sol low\n"
        )
        self.assertEqual(codigo, 1)
        self.assertIn("Fora (T1): NÃO ENVIADO, destino fora da equipe", saida)
        self.assertIn("Autor (T2): NÃO ENVIADO, Equipe:", saida)
        self.assertIn("===== Fonte", saida)
        enviar.assert_not_called()

    def test_sub_retem_pesado_justificado_ou_disfarcado_no_roteamento(self):
        self.gravar_lider(300, ("Autor", "Pesado"))
        codigo, saida, enviar = self.rodar(
            "### Autor | T1\nTamanho: P\nRoteamento: Neon low\nPesado: Conselho — justificar.\n"
            "### Pesado | T2\nTamanho: P\nRoteamento: Sol low\nPesado: Conselho — justificar.\n",
            mostrar=False,
        )
        self.assertEqual(codigo, 1)
        self.assertIn("RETIDO (modelo divergente): Autor roda hydrogen, não Neon.", saida)
        self.assertIn("RETIDO (modelo divergente): Pesado roda astra, não Sol.", saida)
        enviar.assert_not_called()

    def test_sub_retem_do_estouro_em_diante_e_registra_rodada_dos_alertas(self):
        rotas = (("Autor", "Hydrogen medium"), ("Fonte", "Sol low"), ("Outro", "Terra low"))
        corpo = "".join(f"### {nome} | T{i}\nTamanho: P\nRoteamento: {rota}\n"
                        for i, (nome, rota) in enumerate(rotas))
        codigo, saida, enviar = self.rodar(corpo, mostrar=False)
        self.assertEqual(codigo, 1, saida)
        self.assertIn("RETIDO (orçamento): 50/40 | Fonte | T1", saida)
        self.assertIn("RETIDO (orçamento): 60/40 | Outro | T2", saida)
        self.assertEqual(set(enviar.call_args.args[1]), {"Autor"})
        self.assertIn('maestri ask "Lider" "T0 pronto:', enviar.call_args.args[1]["Autor"])
        alertas = (self.maestri / "alertas.log").read_text(encoding="utf-8")
        self.assertIn(" LID-1-sub INICIO - -: 3 seções\n", alertas)
        self.assertIn(" LID-1-sub FIM - -:", alertas)

        self.gravar_lider(50)
        _, saida, _ = self.rodar(corpo)
        self.assertIn("===== Fonte", saida)
        self.assertIn("RETIDO (orçamento): 60/50 | Outro | T2", saida)

    def test_maestro_mantem_fluxo_sem_registro_ou_nome_especial_e_com_pesado_justificado(self):
        self.registros.unlink()
        codigo, saida, enviar = self.rodar(
            "## Plano\nPedido: pesado\nTarefas: T1 (autoria, Pesado, GPT)\nÚnica: teste\nConjunto: teste\n"
            "### Pesado | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Astra low\nPesado: Conselho — justificar.\n",
            maestro=True, arquivo="normal.md", mostrar=False,
        )
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(set(enviar.call_args.args[1]), {"Pesado"})
        self.assertNotIn("RETIDO", saida)

    def test_sub_retem_custo_indeterminado(self):
        self.gravar_lider(equipe=("Autor", "Fora"))
        codigo, saida, enviar = self.rodar("### Fora | T1\nTamanho: P\nRoteamento: Sol low\n", mostrar=False)
        self.assertEqual(codigo, 1)
        self.assertIn("RETIDO (orçamento): unknown cost | Fora | T1", saida)
        enviar.assert_not_called()

    def test_duas_sondagens_passam_o_terminal_do_lider_ao_destravador(self):
        comando = f'python "{Path(batch.__file__).resolve()}" .maestri/despachos/LID-1-sub.md'
        pedido = destravar.Pedido(comando, "Permission required", aprovar="1")
        terminou = Mock()
        terminou.wait.side_effect = [False, True]
        terminou.is_set.return_value = False
        alertas = Mock()
        alertas.envios_posteriores.return_value = {}
        with (
            patch.object(batch, "classificar_comando", wraps=destravar.classificar_comando) as classificar,
            patch.object(batch.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as cli,
            patch.object(batch, "sondar_tela", return_value="menu"),
            patch.object(batch, "pedido_permissao", return_value=pedido),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(batch.tratar_permissao(
                "maestri", "Lider", pedido, self.maestri / "permissoes.log", maestro="Maestro", tarefa="LID-1",
                autorizar_sub=lambda terminal, ident, script: (terminal, ident) == ("Lider", "LID-1"),
            ), "aprovado")
            batch.vigiar_envio("maestri", {"Lider": (self.raiz / "LID-1.md", None)}, 0,
                               {}, "Maestro", {}, alertas, terminou,
                               autorizar_sub=lambda terminal, ident, script: (terminal, ident) == ("Lider", "LID-1"))
        self.assertEqual([c.kwargs["terminal"] for c in classificar.call_args_list], ["Lider", "Lider"])
        self.assertEqual(cli.call_args.args[0], ["maestri", "ask", "Lider", "--raw", "1"])
        alertas.observar.assert_called_once_with("Lider", "LID-1", "menu", pedido, False)

    def test_autorizacao_do_maestro_valida_o_sub_e_recusa_registro_adulterado(self):
        arquivo = self.maestri / "despachos" / "LID-1-sub.md"
        arquivo.parent.mkdir()
        registro = {"id": "LID-1", "equipe": ["Autor", "Fonte", "Pesado"], "orcamento": 40}
        self.registros.write_text(json.dumps({"Lider": registro}), encoding="utf-8")
        alertas = batch.Alertas(self.maestri / "alertas.log", "LID-R1", 2, 10)
        modelos = {"Autor": "sol", "Fonte": "hydrogen", "Pesado": "astra"}

        def destino(agente):
            return "GPT", "Codex", modelos.get(agente)

        autorizar = batch.autorizador_sub(self.raiz.resolve(), {"Lider": registro}, destino, alertas)
        script = Path(batch.__file__).resolve()
        pedido = destravar.Pedido(f'python "{script}" .maestri/despachos/LID-1-sub.md',
                                  "Permission required", aprovar="1", negar="2")
        log = self.maestri / "permissoes.log"
        valido = "### Autor | T1\nTamanho: P\nRoteamento: Sol medium\n"
        casos = [
            (valido, "aprovado"),
            (valido.replace("Sol medium", "Sol"), "negado"),
            ("### Fora | T1\nTamanho: P\n", "negado"),
            (valido + "### Fonte | T2\nTamanho: P\nRoteamento: Sol medium\n", "negado"),
            ("### Pesado | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nPesado: Conselho — exemplo.\n", "negado"),
            (valido + "Equipe: Fonte, Pesado | orçamento 1\n", "negado"),
            ("Equipe: Fonte, Pesado | orçamento 1\n" + valido, "negado"),
        ]
        arquivo.write_text(valido, encoding="utf-8")
        raiz_relativa = Path(os.path.relpath(self.raiz, Path.cwd()))
        autorizar_relativo = batch.autorizador_sub(raiz_relativa, {"Lider": registro}, destino, alertas)
        self.assertTrue(autorizar_relativo("Lider", "LID-1", str(script)))
        with (patch.object(batch.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as cli,
              redirect_stdout(io.StringIO())):
            for texto, esperado in casos:
                with self.subTest(texto=texto):
                    arquivo.write_text(texto, encoding="utf-8")
                    self.assertEqual(batch.tratar_permissao(
                        "maestri", "Lider", pedido, log, autorizar_sub=autorizar,
                    ), esperado)
                    self.assertEqual(cli.call_args.args[0][-1], "1" if esperado == "aprovado" else "2")
            arquivo.write_text(valido + "### Fonte | T2\nTamanho: P\nRoteamento: Sol medium\n", encoding="utf-8")
            self.registros.write_text(json.dumps({"Lider": dict(registro, orcamento=100)}), encoding="utf-8")
            self.assertEqual(batch.tratar_permissao("maestri", "Lider", pedido, log, autorizar_sub=autorizar), "negado")
            self.assertEqual(cli.call_args.args[0][-1], "2")
        linha = alertas.caminho.read_text(encoding="utf-8")
        self.assertRegex(linha, r"^\d{2}:\d{2}:\d{2} LID-R1 PERMISSAO_PENDENTE Lider LID-1: lideres\.json alterado\n$")

    def test_autorizador_sub_recusa_arquivo_symlink(self):
        arquivo = self.maestri / "despachos" / "LID-1-sub.md"
        arquivo.parent.mkdir()
        arquivo.write_text("### Autor | T1\nTamanho: P\n", encoding="utf-8")
        registro = {"id": "LID-1", "equipe": ["Autor"], "orcamento": 40}
        self.registros.write_text(json.dumps({"Lider": registro}), encoding="utf-8")
        autorizar = batch.autorizador_sub(
            self.raiz.resolve(), {"Lider": registro}, lambda _: ("GPT", "Codex", "sol"), None,
        )
        with patch.object(Path, "is_symlink", autospec=True,
                          side_effect=lambda caminho: caminho.name == "LID-1-sub.md"):
            self.assertFalse(autorizar("Lider", "LID-1", str(Path(batch.__file__).resolve())))


if __name__ == "__main__":
    unittest.main()
