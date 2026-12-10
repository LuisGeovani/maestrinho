import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bastao
import maestri_batch as batch
import passar_bastao


def _listagem(you_nome, *, you_maestro=True, conectados=()):
    marca_you = ", maestro: true" if you_maestro else ""
    linhas = ["You:", f'  - name: "{you_nome}"{marca_you}', "Connected agents:"]
    for nome, eh_maestro in conectados:
        marca = ", maestro: true" if eh_maestro else ""
        linhas.append(f'  - name: "{nome}"{marca}')
    return "\n".join(linhas) + "\n"


def _escrever_bastao(raiz: Path, ativo="Maestro Claude", anterior="-", geracao=1, utc="2026-12-09T12:00:00Z"):
    arq = bastao.caminho_bastao(raiz)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_bytes(bastao.formatar_bastao(ativo, anterior, geracao, utc).encode("utf-8"))
    return arq


class TestBastaoFormato(unittest.TestCase):
    def test_parsear_e_formatar_valido(self):
        texto = bastao.formatar_bastao("Maestro Claude", "-", 1, "2026-12-09T12:00:00Z")
        dados = bastao.parsear_bastao(texto.encode("utf-8"))
        self.assertEqual(dados, {
            "versao": 1,
            "ativo": "Maestro Claude",
            "anterior": "-",
            "geracao": 1,
            "atualizado_em": "2026-12-09T12:00:00Z",
        })

    def test_bastao_invalido_recusado(self):
        casos = [
            b"\xef\xbb\xbfVers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 1\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\r\nAtivo: Maestro\r\nAnterior: -\r\nGera\xc3\xa7\xc3\xa3o: 1\r\nAtualizado em: 2026-12-09T12:00:00Z\r\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 1\nAtualizado em: 2026-12-09T12:00:00Z",
            b"\xff\xfe",
            b"Vers\xc3\xa3o: 2\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 1\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 0\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 01\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: Outro\nGera\xc3\xa7\xc3\xa3o: 1\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 2\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: Maestro\nGera\xc3\xa7\xc3\xa3o: 2\nAtualizado em: 2026-12-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: Maestro\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 1\nAtualizado em: 2026-13-09T12:00:00Z\n",
            b"Vers\xc3\xa3o: 1\nAtivo: -\nAnterior: -\nGera\xc3\xa7\xc3\xa3o: 1\nAtualizado em: 2026-12-09T12:00:00Z\n",
        ]
        for bruto in casos:
            with self.subTest(bruto=bruto):
                with self.assertRaises(ValueError) as ctx:
                    bastao.parsear_bastao(bruto)
                self.assertEqual(str(ctx.exception), bastao.ERRO_BASTAO_INVALIDO)


class TestTravaBatch(unittest.TestCase):
    def _despacho_minimo(self, raiz: Path, agente="Autor", ident="T1"):
        arq = raiz / "despacho.md"
        arq.write_text(
            f"## Plano\nPedido: teste\nTarefas: {ident} (autoria, {agente}, GPT)\nÚnica: x\nConjunto: y\n"
            f"### {agente} | {ident}\nPronto quando: concluído.\nTamanho: P\nRoteamento: Luna low\nAção: fazer.\n",
            encoding="utf-8",
        )
        return arq

    def _rodar_batch(self, raiz: Path, argv_extra, listagem, *, enviar=None, stdin_texto=None):
        achado, conectados, _ = None, set(), None
        you_nome, _, _ = bastao.maestros_na_listagem(listagem)
        conectados = batch.agentes_list(listagem)
        argv = ["maestri_batch.py", *argv_extra, "--raiz", str(raiz), "--espera", "0"]
        stdout = io.StringIO()
        stderr = io.StringIO()
        patches = [
            patch.object(sys, "argv", argv),
            patch.object(batch, "maestri_exe", return_value="maestri"),
            patch.object(batch, "ler_list", return_value=(you_nome, conectados, listagem)),
            patch.object(batch, "ler_cotas", return_value=([], [])),
            patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "luna")),
            patch.object(batch, "avisar_criterios"),
            patch.object(batch, "esperar_pronto", return_value=None),
            patch.object(batch, "garantir_effort", return_value=("", "low")),
            patch.object(batch, "sondar_tela", return_value=""),
            patch.object(batch, "enviar_tudo", side_effect=enviar) if enviar else patch.object(batch, "enviar_tudo", return_value={"Autor": ("ok", None)}),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
            patch.object(sys.stdout, "reconfigure", create=True),
        ]
        if stdin_texto is not None:
            fake_stdin = io.TextIOWrapper(io.BytesIO(stdin_texto.encode("utf-8")), encoding="utf-8")
            patches.append(patch.object(sys, "stdin", fake_stdin))

        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9], patches[10], patches[11]:
            with patch.object(sys.stdout, "reconfigure", create=True):
                if stdin_texto is not None:
                    with patches[13]:
                        codigo = batch.main()
                else:
                    codigo = batch.main()
        return codigo, stdout.getvalue(), stderr.getvalue()

    def test_maestro_ativo_passa_e_usa_you_no_rodape(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude")
            despacho = self._despacho_minimo(raiz)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False)])
            enviados = {}

            def enviar(exe, lote, timeout, **kwargs):
                enviados.update(lote)
                for arq, _ in kwargs["relatorios"].values():
                    arq.write_text("STATUS: pronto\n", encoding="utf-8")
                return {"Autor": ("ok", None)}

            codigo, out, err = self._rodar_batch(raiz, [str(despacho)], listagem, enviar=enviar)
            self.assertEqual(codigo, 0, out + err)
            self.assertIn('maestri ask "Maestro Claude"', enviados["Autor"])

    def test_maestro_inativo_recusado_com_mensagem_exata_sem_alertas(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro GPT")
            despacho = self._despacho_minimo(raiz)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False), ("Maestro GPT", True)])
            with patch.object(batch, "enviar_tudo") as enviar_mock:
                codigo, out, err = self._rodar_batch(raiz, [str(despacho)], listagem, enviar=enviar_mock)
            self.assertEqual(codigo, 2)
            self.assertEqual(err.strip(), "ERRO: despacho recusado: Maestro Claude não é o Maestro ativo (Maestro GPT).")
            self.assertFalse((raiz / ".maestri" / "alertas.log").exists())
            enviar_mock.assert_not_called()

    def test_override_forjado_recusado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro GPT")
            despacho = self._despacho_minimo(raiz)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False)])
            codigo, _, err = self._rodar_batch(raiz, [str(despacho), "--maestro", "Maestro GPT"], listagem)
            self.assertEqual(codigo, 2)
            self.assertEqual(err.strip(), bastao.ERRO_IDENTIDADE_MAESTRO)

    def test_despachante_nao_maestro_passa_inalterado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude")
            (raiz / ".maestri").mkdir(parents=True, exist_ok=True)
            despacho = raiz / "LID-1-sub.md"
            despacho.write_text(
                "### Autor | SUB-1\nPronto quando: feito.\nTamanho: P\nRoteamento: Luna low\nAção: rodar.\n",
                encoding="utf-8",
            )
            (raiz / ".maestri" / "lideres.json").write_text(
                json.dumps({"Lider": {"id": "LID-1", "equipe": ["Autor"], "orcamento": 50}}),
                encoding="utf-8",
            )
            listagem = _listagem("Lider", you_maestro=False, conectados=[("Autor", False)])

            def enviar(exe, lote, timeout, **kwargs):
                for arq, _ in kwargs["relatorios"].values():
                    arq.write_text("STATUS: pronto\n", encoding="utf-8")
                return {"Autor": ("ok", None)}

            codigo, out, err = self._rodar_batch(raiz, [str(despacho)], listagem, enviar=enviar)
            self.assertEqual(codigo, 0, out + err)

    def test_bastao_ausente_mantem_modo_legado_inclusive_mostrar_offline(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            despacho = self._despacho_minimo(raiz)
            argv = ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--mostrar", "--maestro", "Maestro"]
            stdout = io.StringIO()
            with (
                patch.object(sys, "argv", argv),
                patch.object(batch, "maestri_exe", return_value="maestri"),
                patch.object(batch, "ler_list", return_value=(None, set(), "")),
                patch.object(batch, "ler_cotas", return_value=([], [])),
                patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "luna")),
                patch.object(batch, "avisar_criterios"),
                redirect_stdout(stdout),
                patch.object(sys.stdout, "reconfigure", create=True),
            ):
                codigo = batch.main()
            self.assertEqual(codigo, 0, stdout.getvalue())

    def test_bastao_invalido_recusado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            arq = bastao.caminho_bastao(raiz)
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text("corrompido\n", encoding="utf-8")
            despacho = self._despacho_minimo(raiz)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False)])
            codigo, _, err = self._rodar_batch(raiz, [str(despacho)], listagem)
            self.assertEqual(codigo, 2)
            self.assertEqual(err.strip(), bastao.ERRO_BASTAO_INVALIDO)

    def test_mostrar_e_stdin_passam_pela_trava(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro GPT")
            despacho = self._despacho_minimo(raiz)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False)])

            codigo_mostrar, _, err_mostrar = self._rodar_batch(raiz, [str(despacho), "--mostrar"], listagem)
            self.assertEqual(codigo_mostrar, 2)
            self.assertIn("Maestro Claude não é o Maestro ativo (Maestro GPT)", err_mostrar)

            conteudo_stdin = despacho.read_text(encoding="utf-8")
            codigo_stdin, _, err_stdin = self._rodar_batch(raiz, ["-"], listagem, stdin_texto=conteudo_stdin)
            self.assertEqual(codigo_stdin, 2)
            self.assertIn("Maestro Claude não é o Maestro ativo (Maestro GPT)", err_stdin)

    def test_sem_rodape_passa_pela_trava_com_bastao_presente(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro GPT")
            despacho = raiz / "sem_rodape.md"
            despacho.write_text("### Autor\nAção: aviso simples.\n", encoding="utf-8")

            listagem_inativo = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False)])
            codigo_in, _, err_in = self._rodar_batch(raiz, [str(despacho), "--sem-rodape"], listagem_inativo)
            self.assertEqual(codigo_in, 2)
            self.assertIn("Maestro Claude não é o Maestro ativo (Maestro GPT)", err_in)

            listagem_ativo = _listagem("Maestro GPT", you_maestro=True, conectados=[("Autor", False)])
            codigo_at, out_at, err_at = self._rodar_batch(
                raiz, [str(despacho), "--sem-rodape", "--mostrar"], listagem_ativo
            )
            self.assertEqual(codigo_at, 0, out_at + err_at)

    def test_bastao_ilegivel_diretorio_utf8_invalido_e_symlink_quebrado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            arq = bastao.caminho_bastao(raiz)
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.mkdir()
            despacho = self._despacho_minimo(raiz)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Autor", False)])
            codigo_dir, _, err_dir = self._rodar_batch(raiz, [str(despacho)], listagem)
            self.assertEqual(codigo_dir, 2)
            self.assertEqual(err_dir.strip(), bastao.ERRO_BASTAO_INVALIDO)

            arq.rmdir()
            arq.write_bytes(b"\xff\xfe\xfd")
            codigo_utf8, _, err_utf8 = self._rodar_batch(raiz, [str(despacho)], listagem)
            self.assertEqual(codigo_utf8, 2)
            self.assertEqual(err_utf8.strip(), bastao.ERRO_BASTAO_INVALIDO)

            arq.unlink()
            try:
                os.symlink(raiz / "inexistente.md", arq)
            except OSError:
                return
            codigo_sym, _, err_sym = self._rodar_batch(raiz, [str(despacho)], listagem)
            self.assertEqual(codigo_sym, 2)
            self.assertEqual(err_sym.strip(), bastao.ERRO_BASTAO_INVALIDO)


class TestPassarBastao(unittest.TestCase):
    def _rodar_cli(self, argv, listagem):
        you_nome, _, _ = bastao.maestros_na_listagem(listagem)
        conectados = batch.agentes_list(listagem)
        out = io.StringIO()
        err = io.StringIO()
        with (
            patch.object(passar_bastao, "maestri_exe", return_value="maestri"),
            patch.object(passar_bastao, "ler_list", return_value=(you_nome, conectados, listagem)),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            codigo = passar_bastao.main(argv)
        return codigo, out.getvalue(), err.getvalue()

    def test_bootstrap_iniciar_cria_quadro_pendencias_e_bastao(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            listagem = _listagem("Maestro Claude", you_maestro=True)
            codigo, out, err = self._rodar_cli(
                ["--para", "Maestro Claude", "--motivo", "Início do Conselho", "--raiz", str(raiz), "--iniciar"],
                listagem,
            )
            self.assertEqual(codigo, 0, err)
            self.assertEqual(out.strip(), "Bastão g1: - → Maestro Claude.")
            dados = bastao.ler_bastao(raiz)
            self.assertEqual(dados["ativo"], "Maestro Claude")
            self.assertEqual(dados["anterior"], "-")
            self.assertEqual(dados["geracao"], 1)
            pend = (raiz / ".maestri" / "quadro" / "pendencias.md").read_text(encoding="utf-8")
            self.assertIn("- Bastão g1 | ", pend)
            self.assertIn(" | - → Maestro Claude | Início do Conselho", pend)

    def test_transferencia_normal_preserva_pendencias(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude", anterior="-", geracao=1)
            pend_arq = raiz / ".maestri" / "quadro" / "pendencias.md"
            pend_arq.write_text("# Pendências\n\n- Item existente\n", encoding="utf-8")
            listagem = _listagem(
                "Maestro Claude",
                you_maestro=True,
                conectados=[("Maestro GPT", True), ("Autor", False)],
            )
            codigo, out, err = self._rodar_cli(
                ["--para", "Maestro GPT", "--motivo", "Cota Claude em 82%", "--raiz", str(raiz)],
                listagem,
            )
            self.assertEqual(codigo, 0, err)
            self.assertEqual(out.strip(), "Bastão g2: Maestro Claude → Maestro GPT.")
            dados = bastao.ler_bastao(raiz)
            self.assertEqual(dados["ativo"], "Maestro GPT")
            self.assertEqual(dados["anterior"], "Maestro Claude")
            self.assertEqual(dados["geracao"], 2)
            pend = pend_arq.read_text(encoding="utf-8")
            self.assertTrue(pend.startswith("# Pendências\n\n- Item existente\n\n- Bastão g2 | "))
            self.assertIn("Maestro Claude → Maestro GPT | Cota Claude em 82%", pend)

    def test_recusa_de_nao_titular(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude", anterior="-", geracao=1)
            (raiz / ".maestri" / "quadro" / "pendencias.md").write_text("# Pendências\n", encoding="utf-8")
            listagem = _listagem(
                "Maestro GPT",
                you_maestro=True,
                conectados=[("Maestro Claude", True), ("Maestro Gemini", True)],
            )
            codigo, _, err = self._rodar_cli(
                ["--para", "Maestro Gemini", "--motivo", "Tentativa indevida", "--raiz", str(raiz)],
                listagem,
            )
            self.assertEqual(codigo, 2)
            self.assertIn("Maestro GPT não é o Maestro ativo (Maestro Claude)", err)
            self.assertEqual(bastao.ler_bastao(raiz)["ativo"], "Maestro Claude")

    def test_forcar_recuperacao_marca_forcado_em_pendencias(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude", anterior="-", geracao=1)
            pend_arq = raiz / ".maestri" / "quadro" / "pendencias.md"
            pend_arq.write_text("# Pendências\n", encoding="utf-8")
            listagem = _listagem("Maestro GPT", you_maestro=True, conectados=[("Maestro Gemini", True)])
            codigo, out, err = self._rodar_cli(
                ["--para", "Maestro GPT", "--motivo", "Sessão Claude perdida", "--raiz", str(raiz), "--forcar"],
                listagem,
            )
            self.assertEqual(codigo, 0, err)
            self.assertEqual(out.strip(), "Bastão g2: Maestro Claude → Maestro GPT.")
            dados = bastao.ler_bastao(raiz)
            self.assertEqual(dados["ativo"], "Maestro GPT")
            self.assertEqual(dados["anterior"], "Maestro Claude")
            self.assertEqual(dados["geracao"], 2)
            pend = pend_arq.read_text(encoding="utf-8")
            self.assertIn("Maestro Claude → Maestro GPT | Sessão Claude perdida (forçado)", pend)

    def test_forcar_por_outro_maestro_e_recusa_sucessor_desconectado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude", anterior="-", geracao=1)
            pend_arq = raiz / ".maestri" / "quadro" / "pendencias.md"
            pend_arq.write_text("# Pendências\n", encoding="utf-8")

            listagem_descon = _listagem("Maestro Gemini", you_maestro=True, conectados=[("Autor", False)])
            codigo_descon, _, err_descon = self._rodar_cli(
                ["--para", "Maestro GPT", "--motivo", "Sessão perdida", "--raiz", str(raiz), "--forcar"],
                listagem_descon,
            )
            self.assertEqual(codigo_descon, 2)
            self.assertIn("Maestro GPT não está conectado como Maestro", err_descon)

            listagem_ok = _listagem("Maestro Gemini", you_maestro=True, conectados=[("Maestro GPT", True)])
            codigo_ok, out_ok, err_ok = self._rodar_cli(
                ["--para", "Maestro GPT", "--motivo", "Recuperação pelo Gemini", "--raiz", str(raiz), "--forcar"],
                listagem_ok,
            )
            self.assertEqual(codigo_ok, 0, err_ok)
            self.assertEqual(out_ok.strip(), "Bastão g2: Maestro Claude → Maestro GPT.")
            self.assertIn("Recuperação pelo Gemini (forçado)", pend_arq.read_text(encoding="utf-8"))

    def test_transferencia_normal_recusa_pendencias_ausente(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude", anterior="-", geracao=1)
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Maestro GPT", True)])
            codigo, _, err = self._rodar_cli(
                ["--para", "Maestro GPT", "--motivo", "Sem pendências", "--raiz", str(raiz)],
                listagem,
            )
            self.assertEqual(codigo, 2)
            self.assertIn("quadro/pendencias.md ausente", err)

    def test_pendencias_com_bom_remove_bom_e_utf8_invalido_sai_1(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            _escrever_bastao(raiz, ativo="Maestro Claude", anterior="-", geracao=1)
            pend_arq = raiz / ".maestri" / "quadro" / "pendencias.md"
            pend_arq.write_bytes(b"\xef\xbb\xbf# Pend\xc3\xaancias\n")
            listagem = _listagem("Maestro Claude", you_maestro=True, conectados=[("Maestro GPT", True)])

            codigo_ok, _, err_ok = self._rodar_cli(
                ["--para", "Maestro GPT", "--motivo", "Limpa BOM", "--raiz", str(raiz)],
                listagem,
            )
            self.assertEqual(codigo_ok, 0, err_ok)
            self.assertFalse(pend_arq.read_bytes().startswith(b"\xef\xbb\xbf"))

            pend_arq.write_bytes(b"\xff\xfe\xfd")
            codigo_err, _, err_utf8 = self._rodar_cli(
                ["--para", "Maestro Claude", "--motivo", "UTF-8 ruim", "--raiz", str(raiz)],
                _listagem("Maestro GPT", you_maestro=True, conectados=[("Maestro Claude", True)]),
            )
            self.assertEqual(codigo_err, 1)
            self.assertIn("ERRO: falha ao transferir bastão:", err_utf8)


class TestResolverRaiz(unittest.TestCase):
    def _rodar_batch_sem_raiz(self, cwd: Path, despacho: Path, listagem: str, env_extra: dict):
        you_nome, _, _ = bastao.maestros_na_listagem(listagem)
        conectados = batch.agentes_list(listagem)
        argv = ["maestri_batch.py", str(despacho), "--espera", "0"]
        stdout = io.StringIO()
        stderr = io.StringIO()
        old_cwd = Path.cwd()
        os.chdir(cwd)
        try:
            with (
                patch.dict(os.environ, env_extra, clear=False),
                patch.object(sys, "argv", argv),
                patch.object(batch, "maestri_exe", return_value="maestri"),
                patch.object(batch, "ler_list", return_value=(you_nome, conectados, listagem)),
                patch.object(batch, "ler_cotas", return_value=([], [])),
                patch.object(batch, "destino_do_agente", return_value=("GPT", "Codex", "luna")),
                patch.object(batch, "avisar_criterios"),
                patch.object(batch, "esperar_pronto", return_value=None),
                patch.object(batch, "garantir_effort", return_value=("", "low")),
                patch.object(batch, "sondar_tela", return_value=""),
                patch.object(batch, "enviar_tudo") as enviar_mock,
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                with patch.object(sys.stdout, "reconfigure", create=True):
                    codigo = batch.main()
        finally:
            os.chdir(old_cwd)
        return codigo, stdout.getvalue(), stderr.getvalue(), enviar_mock

    def test_env_var_vence(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta).resolve()
            proj_env = base / "proj-env"
            proj_cwd = base / "proj-cwd"
            proj_arg = base / "proj-arg"
            arq_invalido = base / "arquivo.txt"
            (proj_env / ".maestri").mkdir(parents=True)
            (proj_cwd / ".maestri").mkdir(parents=True)
            (proj_arg / ".maestri").mkdir(parents=True)
            arq_invalido.write_text("x", encoding="utf-8")
            with patch.dict(os.environ, {"MAESTRO_PROJETO": str(proj_env), "MAESTRI_WORKSPACE_PATH": ""}):
                self.assertEqual(bastao.resolver_raiz(cwd=proj_cwd), proj_env)
                self.assertEqual(bastao.resolver_raiz(str(proj_arg), cwd=proj_cwd), proj_arg)
            with patch.dict(os.environ, {"MAESTRO_PROJETO": str(arq_invalido), "MAESTRI_WORKSPACE_PATH": ""}):
                self.assertEqual(bastao.resolver_raiz(cwd=proj_cwd), proj_cwd)
            with patch.dict(os.environ, {"MAESTRO_PROJETO": str(base / "inexistente"), "MAESTRI_WORKSPACE_PATH": str(proj_env)}):
                self.assertEqual(bastao.resolver_raiz(cwd=proj_cwd), proj_cwd)

    def test_home_com_maestri_nunca_e_raiz(self):
        with tempfile.TemporaryDirectory() as pasta:
            fake_home = Path(pasta).resolve() / "home"
            pasta_gpt = fake_home / ".maestri" / "maestro-gpt"
            pasta_gpt.mkdir(parents=True)
            real_marker = Path.home().resolve() / ".maestri"
            real_is_dir = Path.is_dir

            def isolated_is_dir(path, *args, **kwargs):
                return path != real_marker and real_is_dir(path, *args, **kwargs)

            with (
                patch.dict(os.environ, {"MAESTRO_PROJETO": "", "MAESTRI_WORKSPACE_PATH": ""}),
                patch.object(Path, "home", return_value=fake_home),
                patch.object(Path, "is_dir", isolated_is_dir),
            ):
                resolvida = bastao.resolver_raiz(cwd=pasta_gpt)
                self.assertNotEqual(resolvida, fake_home)
                self.assertEqual(resolvida, pasta_gpt)

    def test_git_invalido_nao_e_raiz_usa_maestri(self):
        with tempfile.TemporaryDirectory() as pasta:
            proj = Path(pasta).resolve() / "workspace"
            sub = proj / "sub" / "item"
            (proj / ".maestri").mkdir(parents=True)
            sub.mkdir(parents=True)
            (sub.parent / ".git").write_text("gitdir: invalido\n", encoding="utf-8")
            with patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
                self.assertEqual(bastao.resolver_raiz(cwd=sub), proj)

    def test_pasta_papel_em_workspace_sem_git_resolve_para_workspace_e_aplica_trava(self):
        with tempfile.TemporaryDirectory() as pasta:
            proj = Path(pasta).resolve() / "workspace-sem-git"
            papel = proj / ".maestri" / "roles" / "abc"
            papel.mkdir(parents=True)
            _escrever_bastao(proj, ativo="Maestro Claude")
            despacho = TestTravaBatch()._despacho_minimo(proj)
            listagem = _listagem("Maestro GPT", you_maestro=True, conectados=[("Autor", False), ("Maestro Claude", True)])
            with patch.dict(os.environ, {"MAESTRO_PROJETO": "", "MAESTRI_WORKSPACE_PATH": ""}):
                self.assertEqual(bastao.resolver_raiz(cwd=papel), proj)
            codigo, _, err, enviar_mock = self._rodar_batch_sem_raiz(
                papel, despacho, listagem, {"MAESTRO_PROJETO": "", "MAESTRI_WORKSPACE_PATH": ""}
            )
            self.assertEqual(codigo, 2)
            self.assertEqual(err.strip(), "ERRO: despacho recusado: Maestro GPT não é o Maestro ativo (Maestro Claude).")
            enviar_mock.assert_not_called()

    def test_pasta_global_com_maestro_projeto_recusa_nao_titular(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta).resolve()
            fake_home = base / "home"
            pasta_gpt = fake_home / ".maestri" / "maestro-gpt"
            pasta_gpt.mkdir(parents=True)
            proj = base / "outro-projeto"
            proj.mkdir()
            _escrever_bastao(proj, ativo="Maestro Claude")
            despacho = TestTravaBatch()._despacho_minimo(proj)
            listagem = _listagem("Maestro GPT", you_maestro=True, conectados=[("Autor", False), ("Maestro Claude", True)])
            with patch.object(Path, "home", return_value=fake_home):
                codigo, _, err, enviar_mock = self._rodar_batch_sem_raiz(
                    pasta_gpt, despacho, listagem, {"MAESTRO_PROJETO": str(proj), "MAESTRI_WORKSPACE_PATH": ""}
                )
            self.assertEqual(codigo, 2)
            self.assertEqual(err.strip(), "ERRO: despacho recusado: Maestro GPT não é o Maestro ativo (Maestro Claude).")
            enviar_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
