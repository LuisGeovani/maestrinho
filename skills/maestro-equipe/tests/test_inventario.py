import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import inventario
import magi_estado


class TestGraphifyInventario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_graphify_imprime_versao_e_detecta_skill_ou_plugin_das_quatro_ferramentas(self):
        for rel in (
            ".claude/skills/graphify",
            ".codex/skills/graphify",
            ".config/opencode/plugins",
            ".gemini/config/skills/graphify",
        ):
            (self.home / rel).mkdir(parents=True, exist_ok=True)
        (self.home / ".config/opencode/plugins/graphify.js").write_text("plugin", encoding="utf-8")
        with patch.object(inventario.shutil, "which", return_value="graphify"), \
             patch.object(inventario, "versao", return_value="0.9.123"):
            linha, faltam = inventario.graphify_status(self.home)
        self.assertEqual(
            linha,
            "Graphify: 0.9.123 | skill em claude/codex/opencode/antigravity: sim/sim/sim/sim",
        )
        self.assertEqual(faltam, [])

    def test_graphify_avisa_quando_cli_ou_skills_estao_ausentes(self):
        user_base = self.home / "user-base"
        scripts = user_base / f"Python{sys.version_info.major}{sys.version_info.minor}" / "Scripts"
        scripts.mkdir(parents=True)
        (scripts / "graphify.exe").write_text("fake", encoding="utf-8")
        with patch.object(inventario.shutil, "which", return_value=None), \
             patch.object(inventario.site, "USER_BASE", str(user_base)), \
             patch.object(inventario, "versao", return_value="?") as obter_versao:
            linha, faltam = inventario.graphify_status(self.home)
        obter_versao.assert_called_once()
        self.assertIn("skill em claude/codex/opencode/antigravity: não/não/não/não", linha)
        self.assertEqual(faltam, ["graphify CLI", "claude", "codex", "opencode", "antigravity"])

    def _init_git(self, pasta: Path, *, gitignore: str | None = None, exclude: str | None = None):
        import subprocess
        subprocess.run(["git", "init"], cwd=pasta, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=pasta, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=pasta, check=True)
        if gitignore is not None:
            (pasta / ".gitignore").write_text(gitignore, encoding="utf-8")
        if exclude is not None:
            (pasta / ".git" / "info" / "exclude").write_text(exclude, encoding="utf-8")
        (pasta / "app.py").write_text("print(1)\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=pasta, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=pasta, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def test_graphify_projeto_fresco_e_ignorado_no_git(self):
        import os
        proj = self.home / "proj-ok"
        proj.mkdir()
        self._init_git(proj, gitignore="graphify-out/\n")
        grafo = proj / "graphify-out" / "graph.json"
        grafo.parent.mkdir()
        grafo.write_text(json.dumps({"nodes": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
        mt_app = (proj / "app.py").stat().st_mtime
        os.utime(grafo, (mt_app + 10, mt_app + 10))

        linhas = inventario.graphify_projeto(proj)
        texto = "\n".join(linhas)
        self.assertEqual(linhas[0], "== Graphify")
        self.assertIn("ok (2 nós)", texto)
        self.assertIn("graphify-out/ ignorado pelo git: sim", texto)
        self.assertNotIn("graphify update", texto)

    def test_graphify_projeto_desatualizado_e_exclude_git(self):
        import os
        proj = self.home / "proj-stale"
        proj.mkdir()
        self._init_git(proj, exclude="graphify-out/\n")
        grafo = proj / "graphify-out" / "graph.json"
        grafo.parent.mkdir()
        grafo.write_text(json.dumps({"nodes": [{"id": "a"}]}), encoding="utf-8")
        mt_grafo = grafo.stat().st_mtime
        os.utime(proj / "app.py", (mt_grafo + 10, mt_grafo + 10))

        linhas = inventario.graphify_projeto(proj)
        texto = "\n".join(linhas)
        self.assertIn("desatualizado (1 nós)", texto)
        self.assertIn("graphify-out/ ignorado pelo git: sim", texto)
        self.assertIn(f'graphify update "{proj.resolve()}"', texto)
        self.assertIn("AST", texto)

    def test_graphify_projeto_ausente_em_git_sem_ignore(self):
        proj = self.home / "proj-missing"
        proj.mkdir()
        self._init_git(proj)

        linhas = inventario.graphify_projeto(proj)
        texto = "\n".join(linhas)
        self.assertIn("FALTA", texto)
        self.assertIn("graphify-out/ ignorado pelo git: não", texto)
        self.assertIn(f'graphify update "{proj.resolve()}"', texto)
        self.assertIn("AST", texto)

    def test_graphify_projeto_fora_de_git(self):
        import os
        proj = self.home / "proj-nongit"
        proj.mkdir()
        src = proj / "main.py"
        src.write_text("x = 1\n", encoding="utf-8")
        grafo = proj / "graphify-out" / "graph.json"
        grafo.parent.mkdir()
        grafo.write_text(json.dumps({"nodes": [{"id": "n1"}, {"id": "n2"}, {"id": "n3"}]}), encoding="utf-8")
        mt_grafo = grafo.stat().st_mtime
        os.utime(src, (mt_grafo - 10, mt_grafo - 10))
        rel = proj / ".maestri" / "relatorios" / "R1.md"
        rel.parent.mkdir(parents=True)
        rel.write_text("STATUS: pronto\n", encoding="utf-8")
        os.utime(rel, (mt_grafo + 20, mt_grafo + 20))

        linhas_ok = inventario.graphify_projeto(proj)
        texto_ok = "\n".join(linhas_ok)
        self.assertIn("ok (3 nós)", texto_ok)
        self.assertIn("graphify-out/ ignorado pelo git: n/a (não é repositório git)", texto_ok)

        os.utime(src, (mt_grafo + 10, mt_grafo + 10))
        linhas = inventario.graphify_projeto(proj)
        texto = "\n".join(linhas)
        self.assertIn("desatualizado (3 nós)", texto)
        self.assertIn("graphify-out/ ignorado pelo git: n/a (não é repositório git)", texto)
        self.assertIn(f'graphify update "{proj.resolve()}"', texto)

    def test_graphify_projeto_git_inclui_nao_rastreado_e_ignora_maestri(self):
        import os
        proj = self.home / "proj-untracked"
        proj.mkdir()
        self._init_git(proj, gitignore="graphify-out/\n*.log\n")
        grafo = proj / "graphify-out" / "graph.json"
        grafo.parent.mkdir()
        grafo.write_text(json.dumps({"nodes": [{"id": "a"}]}), encoding="utf-8")
        mt_app = (proj / "app.py").stat().st_mtime
        mt_grafo = mt_app + 10
        os.utime(grafo, (mt_grafo, mt_grafo))

        # Newer .maestri or ignored file must NOT mark graph stale
        rel = proj / ".maestri" / "quadro" / "pendencias.md"
        rel.parent.mkdir(parents=True)
        rel.write_text("pendente\n", encoding="utf-8")
        os.utime(rel, (mt_grafo + 20, mt_grafo + 20))
        ign_log = proj / "debug.log"
        ign_log.write_text("log\n", encoding="utf-8")
        os.utime(ign_log, (mt_grafo + 20, mt_grafo + 20))
        self.assertIn("ok (1 nós)", "\n".join(inventario.graphify_projeto(proj)))

        # Newer untracked non-ignored source file MUST mark graph stale
        novo = proj / "novo.py"
        novo.write_text("y = 2\n", encoding="utf-8")
        os.utime(novo, (mt_grafo + 30, mt_grafo + 30))
        texto = "\n".join(inventario.graphify_projeto(proj))
        self.assertIn("desatualizado (1 nós)", texto)
        self.assertIn(f'graphify update "{proj.resolve()}"', texto)


class TestPresetsInventario(unittest.TestCase):
    def linhas_do_preset_codex(self, *, omitir=None):
        variaveis = (
            "MAESTRI_CLI", "MAESTRI_DATA_DIR", "MAESTRI_PIPE", "MAESTRI_TERMINAL_ID", "MAESTRI_WORKSPACE_ID",
        )
        opcoes = " ".join(f'-c "shell_environment_policy.set.{nome}=x"' for nome in variaveis if nome != omitir)
        with patch.object(inventario, "rodar", side_effect=[
            ('Presets:\n"Codex"\n', ""),
            (f"Command: codex {opcoes}\n", ""),
        ]):
            return inventario.presets_com_caminho_fixo("maestri", "Pro")

    def test_codex_com_todas_as_variaveis_maestri(self):
        self.assertIn('  "Codex" → Codex → Codex | MAESTRI_* presentes', self.linhas_do_preset_codex())

    def test_codex_avisa_qual_variavel_maestri_falta(self):
        linhas = self.linhas_do_preset_codex(omitir="MAESTRI_WORKSPACE_ID")
        self.assertIn('  "Codex" → Codex → Codex | aviso: missing MAESTRI_WORKSPACE_ID', linhas)

    def test_presets_nao_verificados_fora_do_maestro(self):
        with patch.object(inventario, "rodar", return_value=(None, "not the Maestro")) as rodar:
            linhas = inventario.presets_com_caminho_fixo("maestri", "Pro")
        self.assertEqual(linhas, ["Presets: não verificado (só o terminal Maestro lê os presets)"])
        rodar.assert_called_once_with(["maestri", "preset", "list"], timeout=20)

    def test_lista_presets_basicos_sem_sugerir_pares_effort_e_indica_recrutar(self):
        with patch.object(inventario, "rodar", side_effect=[
            ('Presets:\n"Codex"\n"OpenCode Gratis"\n', ""),
            ('Command: codex -c "shell_environment_policy.set.MAESTRI_PIPE=x"\n', ""),
            ("Command: opencode --model deepseek-v4.1-flash-free\n", ""),
        ]):
            linhas = inventario.presets_com_caminho_fixo("maestri", "Pro")

        texto = "\n".join(linhas)
        self.assertIn('"Codex" → Codex → Codex', texto)
        self.assertIn('"OpenCode Gratis" → OpenCode → grátis', texto)
        self.assertIn("scripts/recrutar.py", texto)
        self.assertNotIn("Preset sugerido", texto)
        self.assertNotIn("Codex Luna", texto)
        self.assertNotIn("Agy Flash", texto)


class TestCatalogoInventario(unittest.TestCase):
    def test_novo_modelo_e_sumido_detectados(self):
        cat = inventario.catalogo_modelos()
        vivos = {
            "claude": list(inventario.CLAUDE_ALIASES),
            "agy": sorted((cat["agy"] - {"gemini-4-carbon"}) | {"gemini-pro-orchestrator-teste"}),
            "codex": sorted(cat["codex"] | {"gpt-7-sol"}),
        }
        linhas = inventario.comparar_catalogo(vivos, catalogo=cat)
        texto = "\n".join(linhas)
        self.assertIn("== Catálogo", linhas)
        self.assertIn("fora do catálogo:", texto)
        self.assertIn("Antigravity: gemini-pro-orchestrator-teste", texto)
        self.assertIn("Codex: gpt-7-sol", texto)
        self.assertIn("sumidos: Antigravity: gemini-4-carbon", texto)

    def test_cli_indisponivel_nao_acusa_sumido(self):
        cat = inventario.catalogo_modelos()
        vivos = {"claude": list(inventario.CLAUDE_ALIASES)}
        linhas = inventario.comparar_catalogo(vivos, indisponiveis=["Antigravity", "Codex"], catalogo=cat)
        texto = "\n".join(linhas)
        self.assertNotIn("sumidos:", texto)
        self.assertIn("listagem indisponível: Antigravity, Codex", texto)

    def test_opencode_filtra_pagos_e_excluidos_por_politica(self):
        cat = inventario.catalogo_modelos()
        gratis, pagos = inventario._extrair_opencode(
            "86 modelos; grátis: opencode/deepseek-v4.1-flash-free, opencode/big-pickle, opencode/modelo-teste-free"
        )
        self.assertEqual(pagos, 83)
        vivos = {"opencode": gratis}
        linhas = inventario.comparar_catalogo(vivos, pagos_opencode=pagos, opencode_listado=True, catalogo=cat)
        texto = "\n".join(linhas)
        self.assertIn("OpenCode: opencode/modelo-teste-free", texto)
        self.assertNotIn("fora do catálogo: OpenCode: opencode/big-pickle", texto)
        self.assertIn("OpenCode: 83 pagos ignorados; excluído por política: opencode/big-pickle", texto)

    def test_claude_compara_apenas_aliases_e_ok_sem_divergencia(self):
        cat = inventario.catalogo_modelos()
        self.assertEqual(cat["claude"], {"fable", "opus", "sonnet", "haiku"})
        vivos = {k: sorted(cat[k]) for k in ("claude", "agy", "codex", "opencode")}
        linhas = inventario.comparar_catalogo(vivos, catalogo=cat)
        self.assertEqual(linhas, ["== Catálogo", "ok"])

    def test_falha_import_ou_leitura_catalogo_preserva_saida_e_codigo_zero(self):
        saida = io.StringIO()
        with (
            patch.object(sys, "argv", ["inventario.py", "--rapido"]),
            patch.object(inventario, "ler_cotas", return_value=([], [])),
            patch.object(inventario.shutil, "which", return_value=None),
            patch.object(inventario, "graphify_status", return_value=("Graphify: ok", [])),
            patch.dict(sys.modules, {"maestri_batch": None}),
            redirect_stdout(saida),
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            codigo = inventario.main()
        self.assertEqual(codigo, 0)
        texto = saida.getvalue()
        self.assertIn("== CLIs", texto)
        self.assertIn("== Catálogo\ncomparação indisponível:", texto)
        self.assertIn("== Cotas", texto)

        with patch.object(inventario, "catalogo_modelos", side_effect=OSError("sem acesso")):
            linhas = inventario.comparar_catalogo({"claude": ["opus"]})
        self.assertEqual(linhas, ["== Catálogo", "comparação indisponível: OSError: sem acesso"])

    def test_codex_sem_niveis_nao_gera_fora_nem_sumido(self):
        cat = inventario.catalogo_modelos()
        extraidos = inventario._extrair_codex("gpt-6.2-sol[], gpt-6.2-astra[low..high]")
        self.assertEqual(extraidos, ["gpt-6.2-sol", "gpt-6.2-astra"])
        vivos = {"codex": sorted((cat["codex"] - {"gpt-6.2-sol"}) | set(extraidos))}
        linhas = inventario.comparar_catalogo(vivos, catalogo=cat)
        self.assertEqual(linhas, ["== Catálogo", "ok"])

    def test_codex_suprime_legados_tolerados_e_alerta_slug_novo(self):
        cat = inventario.catalogo_modelos()
        self.assertEqual(cat["codex_legados"], {"gpt-6-astra", "gpt-6-sol", "gpt-6.1-sol"})
        vivos_legados = {"codex": sorted(cat["codex"] | cat["codex_legados"])}
        self.assertEqual(inventario.comparar_catalogo(vivos_legados, catalogo=cat), ["== Catálogo", "ok"])

        vivos_novo = {"codex": sorted(cat["codex"] | cat["codex_legados"] | {"gpt-7-sol"})}
        linhas = inventario.comparar_catalogo(vivos_novo, catalogo=cat)
        self.assertEqual(linhas, ["== Catálogo", "fora do catálogo: Codex: gpt-7-sol"])


class TestWorkspaceEFormacaoInventario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.raiz = self.base / "projeto"
        (self.raiz / ".maestri").mkdir(parents=True)

    def _gravar_workspace(self, ws_id, working_dir, nodes):
        ws_dir = self.home / ".maestri" / "workspaces" / ws_id
        ws_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "id": ws_id,
            "name": "Geral",
            "workingDirectory": str(working_dir),
            "lastOpenedAt": "2026-12-09T00:00:00Z",
            "nodes": [{"content": {"terminal": {"_0": n}}} for n in nodes],
        }
        (ws_dir / "workspace.json").write_text(
            json.dumps({"schemaVersion": 1, "type": "workspace", "payload": payload}),
            encoding="utf-8",
        )

    def test_detecta_produtor_sem_role_e_add_dir_fora_da_raiz(self):
        outro_proj = self.base / "outro"
        self._gravar_workspace("ws-geral", self.raiz, [
            {"name": "Maestro", "isManager": True, "status": "stopped", "command": "claude", "workingDirectory": ""},
            {"name": "Cinza", "isManager": False, "status": "running", "command": "agy --model gemini-4-hydrogen-low --add-dir ../../..", "workingDirectory": str(self.raiz)},
            {"name": "Copiado", "isManager": False, "status": "running", "assignedRoleId": "ROLE-1", "command": "codex --add-dir ../../..", "workingDirectory": str(outro_proj)},
            {"name": "Neblina", "isManager": False, "status": "running", "assignedRoleId": "ROLE-2", "command": "agy --add-dir ../../..", "workingDirectory": str(self.raiz)},
            {"name": "Parado", "isManager": False, "status": "stopped", "command": "agy --add-dir ../../..", "workingDirectory": str(self.raiz)},
        ])
        linhas = inventario.verificar_produtores_workspace(
            self.raiz, agentes=["Cinza", "Copiado", "Neblina"], casa=self.home, workspace_id="",
        )
        texto = "\n".join(linhas)
        self.assertEqual(len(linhas), 3)
        self.assertTrue(linhas[0].startswith("FALTA:"))
        self.assertIn("Cinza (sem roleId, --add-dir ../../.. != raiz)", linhas[0])
        self.assertIn("Copiado (--add-dir ../../.. != raiz)", linhas[0])
        self.assertIn("references/setup.md", linhas[0])
        self.assertNotIn("Maestro", texto)
        self.assertNotIn("Neblina", texto)
        self.assertNotIn("Parado", texto)
        self.assertIn('maestri check "Cinza" (ocioso)', linhas[1])
        self.assertIn('criar_papel.py "Cinza" ... --aplicar', linhas[1])
        self.assertIn('recrutar.py "Cinza" --replace --papel "Cinza" --ferramenta agy --modelo gemini-4-hydrogen --effort low', linhas[1])
        self.assertIn('recrutar.py "Copiado" --replace --papel "Copiado" --ferramenta codex', linhas[2])

    def test_workspace_id_de_outro_projeto_avisa_e_faz_fallback_para_raiz(self):
        outro_proj = self.base / "outro-proj"
        outro_proj.mkdir()
        self._gravar_workspace("ws-geral", outro_proj, [
            {"name": "Pena", "isManager": False, "status": "running", "command": "codex -m gpt-6.1-terra", "workingDirectory": str(outro_proj)},
        ])
        self._gravar_workspace("ws-raiz", self.raiz, [
            {"name": "Neblina", "isManager": False, "status": "running", "assignedRoleId": "ROLE-2", "command": "agy --add-dir ../../..", "workingDirectory": str(self.raiz)},
        ])
        linhas = inventario.verificar_produtores_workspace(
            self.raiz, agentes=["Neblina"], casa=self.home, workspace_id="ws-geral",
        )
        self.assertEqual(len(linhas), 1)
        self.assertIn("aviso: MAESTRI_WORKSPACE_ID=ws-geral", linhas[0])
        self.assertIn("usando workspace da raiz", linhas[0])
        self.assertNotIn("Pena", "\n".join(linhas))

    def test_workspace_com_papeis_e_add_dir_corretos_nao_gera_alarme(self):
        self._gravar_workspace("ws-ok", self.raiz, [
            {"name": "Maestro", "isManager": True, "status": "stopped", "command": "claude", "workingDirectory": ""},
            {"name": "Neblina", "isManager": False, "status": "running", "assignedRoleId": "ROLE-2", "command": "agy --add-dir ../../..", "workingDirectory": str(self.raiz)},
            {"name": "Musgo", "isManager": False, "status": "running", "assignedRoleId": "ROLE-3", "command": "opencode --standalone", "workingDirectory": str(self.raiz)},
        ])
        linhas = inventario.verificar_produtores_workspace(
            self.raiz, agentes=["Neblina", "Musgo"], casa=self.home, workspace_id="ws-ok",
        )
        self.assertEqual(linhas, [])

    def test_alerta_formacao_sem_perfil_volume_e_aceita_quando_presente(self):
        equipe = self.raiz / ".maestri" / "equipe.md"
        equipe.write_text(
            "| Terminal | Ferramenta | Modelo | Família | Perfis |\n"
            "|---|---|---|---|---|\n"
            "| Cinza | Antigravity | Gemini 4 Hydrogen | Gemini | Batedor, Revisor |\n"
            "| Pena | Codex | GPT-6.1 Terra | GPT | Revisor |\n",
            encoding="utf-8",
        )
        linhas = inventario.verificar_formacao_equipe(equipe)
        self.assertEqual(len(linhas), 1)
        self.assertIn("Volume", linhas[0])
        self.assertIn("references/setup.md", linhas[0])

        equipe.write_text(
            "| Terminal | Ferramenta | Modelo | Família | Perfis |\n"
            "|---|---|---|---|---|\n"
            "| Cinza | Antigravity | Gemini 4 Hydrogen | Gemini | Batedor, Revisor |\n"
            "| Seixo | Codex | GPT-6.1 Terra | GPT | Volume: texto, Revisor |\n",
            encoding="utf-8",
        )
        self.assertEqual(inventario.verificar_formacao_equipe(equipe), [])

    def test_main_emite_alertas_curtos_com_fixture_geral(self):
        self._gravar_workspace("ws-geral", self.raiz, [
            {"name": "Cinza", "isManager": False, "status": "running", "command": "agy --add-dir ../../..", "workingDirectory": str(self.raiz)},
        ])
        equipe = self.raiz / ".maestri" / "equipe.md"
        equipe.write_text(
            "| Terminal | Ferramenta | Modelo | Família | Perfis |\n"
            "|---|---|---|---|---|\n"
            "| Cinza | Antigravity | Gemini 4 Hydrogen | Gemini | Batedor |\n",
            encoding="utf-8",
        )
        saida = io.StringIO()
        def git_ok(args, **_):
            saida = str(self.raiz) if "--show-toplevel" in args else "true"
            return inventario.subprocess.CompletedProcess(args, 0, saida.encode("utf-8"), b"")
        with (
            patch.object(sys, "argv", ["inventario.py", "--rapido"]),
            patch.object(inventario, "ler_cotas", return_value=([], [])),
            patch.object(inventario.shutil, "which", side_effect=lambda c: "maestri" if c == "maestri" else None),
            patch.object(inventario, "versao", return_value="1.0.0"),
            patch.object(inventario, "graphify_status", return_value=("Graphify: ok", [])),
            patch.object(inventario, "diagnosticar_equipe", return_value=("Maestro", ["Cinza"], ["Cinza"], [], "")),
            patch.object(inventario, "presets_com_caminho_fixo", return_value=["Presets: nenhum com caminho fixo"]),
            patch.object(inventario.subprocess, "run", side_effect=git_ok),
            patch.object(inventario.Path, "home", return_value=self.home),
            patch.dict(inventario.os.environ, {"MAESTRI_WORKSPACE_ID": "ws-geral"}),
            redirect_stdout(saida),
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            codigo = inventario.main()
        self.assertEqual(codigo, 0)
        texto = saida.getvalue()
        self.assertIn("FALTA: produtores sem papel/raiz (Cinza (sem roleId, --add-dir ../../.. != raiz); ver references/setup.md §2–4):", texto)
        self.assertIn('recrutar.py "Cinza" --replace --papel "Cinza" --ferramenta agy', texto)
        self.assertIn("Formação: ALERTA — nenhum terminal com perfil Volume", texto)


class TestRaizERosterInventario(unittest.TestCase):
    def test_pasta_de_papel_segue_raiz_definida_em_todos_os_subprocessos(self):
        with tempfile.TemporaryDirectory() as pasta:
            home = Path(pasta)
            raiz = (home / "Criação em equipe").resolve()
            equipe = raiz / ".maestri" / "equipe.md"
            equipe.parent.mkdir(parents=True)
            equipe.write_text("| Terminal | Perfis |\n|---|---|\n| Ágata | Volume |\n", encoding="utf-8")
            papel = home / ".maestri" / "maestro-gpt"
            papel.mkdir(parents=True)
            stdout, stderr = io.StringIO(), io.StringIO()

            def subprocesso(args, **opcoes):
                self.assertEqual(opcoes["cwd"], raiz)
                if args == ["maestri", "list"]:
                    self.assertEqual(opcoes["timeout"], 3)
                    saida = 'You:\n  - name: "Maestro GPT", maestro: true\nConnected agents:\n  - name: "Maestro"\n'
                else:
                    saida = "1.0.0" if "--version" in args else ""
                return inventario.subprocess.CompletedProcess(args, 0, saida.encode("utf-8"), b"")

            with (
                patch.object(Path, "home", return_value=home),
                patch.object(Path, "cwd", return_value=papel),
                patch.dict(os.environ, {}, clear=True),
                patch.object(inventario, "ler_cotas", return_value=([], [])),
                patch.object(inventario.shutil, "which", side_effect=lambda nome: nome if nome == "maestri" else None),
                patch.object(inventario.subprocess, "run", side_effect=subprocesso) as run,
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                self.assertEqual(inventario.main(["--rapido"]), 2)
                self.assertIn(magi_estado.ERRO_RAIZ, stderr.getvalue())
                run.assert_not_called()
                with patch.dict(os.environ, {"MAESTRO_PROJETO": str(raiz)}):
                    self.assertEqual(inventario.main(["--rapido"]), 0)
            texto = stdout.getvalue()
            for trecho in ("== CLIs", "== Modelos", "== Graphify", "== Maestri", "== Cotas",
                           "Você (nome para o ask back): Maestro GPT", "Conectados: Maestro",
                           f"Grafo ({raiz}):", f"Formação anotada ({equipe}):",
                           "FALTA conexão direta: Ágata", "montar_magi.py"):
                self.assertIn(trecho, texto)
            self.assertEqual(texto.count("PROXIMA ACAO:"), 1)

    def test_diagnostico_cli_indisponivel_falha_e_zero_cordas(self):
        mestre = 'You:\n  - name: "Maestro GPT", maestro: true\n'
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            casos = (
                (FileNotFoundError(), (None, ""), "maestri indisponível", "MAESTRI_CLI"),
                ("maestri", (None, "timeout"), "maestri list falhou", "Execute maestri list"),
                ("maestri", (mestre, ""), "zero cordas", "botão Connect"),
            )
            for exe, retorno, esperado, proxima in casos:
                with self.subTest(esperado=esperado):
                    with (
                        patch.object(inventario, "maestri_exe",
                                     return_value=exe, side_effect=exe if isinstance(exe, Exception) else None),
                        patch.object(inventario, "rodar", return_value=retorno),
                    ):
                        _, _, _, diagnosticos, acao = inventario.diagnosticar_equipe(raiz)
                    self.assertIn(esperado, "\n".join(diagnosticos))
                    self.assertIn(proxima, acao)

    def test_so_maestro_marcado_recebe_alerta_de_conexao_direta(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            conexoes = '\nConnected agents:\n  - name: "Outro Maestro", maestro: true\n'
            casos = (("Ferro", ""), ("Maestro GPT", ""), ("Maestro GPT", ", maestro: true"))
            for nome, flag in casos:
                with self.subTest(nome=nome, flag=flag):
                    listagem = f'You:\n  - name: "{nome}"{flag}' + conexoes
                    with (
                        patch.object(inventario, "maestri_exe", return_value="maestri"),
                        patch.object(inventario, "rodar", return_value=(listagem, "")),
                        patch.object(inventario, "nomes_da_equipe", return_value={"Ágata"}),
                    ):
                        _, diretos, esperados, avisos, acao = inventario.diagnosticar_equipe(raiz)
                    self.assertEqual(diretos, ["Outro Maestro"])
                    self.assertEqual(esperados, ["Ágata"])
                    if flag:
                        self.assertEqual(avisos, ["FALTA conexão direta: Ágata"])
                        self.assertIn("montar_magi.py", acao)
                    else:
                        self.assertEqual(len(avisos), 1)
                        self.assertIn("não está marcado como Maestro no Maestri", avisos[0])
                        self.assertIn("marque-o no canvas", avisos[0])
                        self.assertEqual(acao, "")


if __name__ == "__main__":
    unittest.main()
