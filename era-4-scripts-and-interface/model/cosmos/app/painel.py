"""
painel.py · o app da Era 4: o painel do cosmos.
v0.7.0 · 17/10/2026 (versão pública: acha a raiz sozinho; cada galaxy é lida pelo leitor dela) · tars (Claude), o thinker do NUD.

Abre o painel.html numa janela e entrega os dados lidos dos logs de todas as galaxies. Só lê.
Mora em <cosmos>\\app\\ : a raiz é a pasta de cima, e toda pasta galaxy_* dela entra no painel.

Precisa do pywebview (a única coisa fora da biblioteca padrão):
  "<o seu python>" -m pip install pywebview
Abrir:
  "<o seu python>" "<cosmos>\\app\\painel.py"          (no Windows, pythonw.exe abre sem a janela preta)
Testar sem janela (imprime os dados):
  "<o seu python>" "<cosmos>\\app\\painel.py" --json
Editar o painel vendo o resultado (inspetor no F12 e recarga sozinha ao salvar um .html/.css/.js/.json da app):
  "<o seu python>" "<cosmos>\\app\\painel.py" --dev
"""
import base64
import importlib.util
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)   # <cosmos>\app\ -> <cosmos>


def galaxies():
    return [os.path.join(RAIZ, n) for n in sorted(os.listdir(RAIZ))
            if n.startswith("galaxy_") and os.path.isdir(os.path.join(RAIZ, n))]


_leitores = {}
def leitor_de(galaxy):
    """Cada galaxy é lida pelo leitor dela (tools\\leitor.py)."""
    caminho = os.path.join(galaxy, "tools", "leitor.py")
    if caminho not in _leitores:
        spec = importlib.util.spec_from_file_location("leitor_" + os.path.basename(galaxy), caminho)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _leitores[caminho] = mod
    return _leitores[caminho]


def ler_tudo():
    out = []
    for g in galaxies():
        try:
            out.append(leitor_de(g).dados_json(g))
        except Exception as erro:   # uma galaxy com problema não derruba o painel
            out.append({"galaxy": os.path.basename(g), "erro": str(erro), "projetos": [], "fichas": [], "pendencias": []})
    return {"raiz": RAIZ, "galaxies": out}


def config_app():
    """O app\\painel.json (opcional). Sem ele, ou com erro de leitura, volta {} e o painel fica como sempre.
    Chaves conhecidas: "styles" (o caminho, relativo à app, do .css de entrada do tema; ele importa o resto)."""
    try:
        with open(os.path.join(AQUI, "painel.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def estilo():
    """O "styles" do painel.json, validado: um .css que existe dentro da app. Qualquer outra coisa → "" (tema padrão)."""
    s = config_app().get("styles")
    if not isinstance(s, str) or not s.lower().endswith(".css"):
        return ""
    alvo = os.path.abspath(os.path.join(AQUI, s))
    if not (os.path.normcase(alvo).startswith(os.path.normcase(AQUI) + os.sep) and os.path.isfile(alvo)):
        return ""
    return os.path.relpath(alvo, AQUI).replace("\\", "/")


def dentro_da_raiz(alvo):
    return os.path.normcase(alvo).startswith(os.path.normcase(RAIZ) + os.sep)


class Api:
    def abrir_pasta(self, pasta):
        """Abre a pasta no gerenciador de arquivos. Só o que está dentro da raiz cosmos."""
        alvo = os.path.abspath(pasta or "")
        if dentro_da_raiz(alvo) and os.path.isdir(alvo):
            if sys.platform.startswith("win"):
                os.startfile(alvo)
            else:
                import subprocess
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", alvo])
            return True
        return False

    def retrato(self, arquivo):
        """Devolve a imagem do retrato como data URL. Só imagem, só de dentro da raiz cosmos."""
        alvo = os.path.abspath(arquivo or "")
        tipos = {".png": "image/png", ".gif": "image/gif", ".webp": "image/webp", ".jpg": "image/jpeg", ".svg": "image/svg+xml"}
        ext = os.path.splitext(alvo)[1].lower()
        if ext in tipos and dentro_da_raiz(alvo) and os.path.isfile(alvo):
            with open(alvo, "rb") as f:
                return f"data:{tipos[ext]};base64," + base64.b64encode(f.read()).decode()
        return ""

    def estilo(self):
        """O CSS do tema escolhido no app\\painel.json ("" = o tema padrão, o de dentro do painel.html)."""
        return estilo()

    def dados(self):
        try:
            return ler_tudo()
        except Exception as erro:
            return {"erro": str(erro), "galaxies": []}


if __name__ == "__main__":
    if "--json" in sys.argv:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(ler_tudo(), ensure_ascii=False, indent=1))
        sys.exit(0)
    import webview
    ICONE = os.path.join(AQUI, "icone_cosmos.ico")
    # --dev: modo de quem edita o painel. Liga o inspetor (F12) e recarrega a janela sozinha
    # quando um .html, .css, .js ou .json da app muda. Sem --dev, nada disso roda.
    DEV = "--dev" in sys.argv
    TITULO = "cosmos · painel" + (" (dev)" if DEV else "")

    # Windows: um ID próprio faz a barra de tarefas tratar o painel como app separado (não como o Python)
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("nud.cosmos.painel")
    except Exception:
        pass

    def por_icone():
        """Põe o ícone do cosmos na janela (WM_SETICON). Sem ícone, o app abre igual."""
        try:
            import ctypes, time
            u = ctypes.windll.user32
            for _ in range(50):
                hwnd = u.FindWindowW(None, TITULO)
                if hwnd:
                    break
                time.sleep(0.1)
            if hwnd and os.path.isfile(ICONE):
                for tam, tipo in ((16, 0), (48, 1)):
                    h = u.LoadImageW(None, ICONE, 1, tam, tam, 0x10)
                    if h:
                        u.SendMessageW(hwnd, 0x0080, tipo, h)
        except Exception:
            pass

    if DEV:
        webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False   # o inspetor só abre no F12, não junto com a janela

    def vigiar(janela):
        """Modo dev: olha a data de modificação dos arquivos da app e recarrega a janela quando algum muda."""
        import time
        def fotografia():
            marcas = {}
            for raiz, _, nomes in os.walk(AQUI):
                for n in nomes:
                    if n.lower().endswith((".html", ".css", ".js", ".json")):
                        p = os.path.join(raiz, n)
                        try:
                            marcas[p] = os.path.getmtime(p)
                        except OSError:
                            pass
            return marcas
        antes = fotografia()
        while True:
            time.sleep(0.5)
            agora = fotografia()
            if agora != antes:
                antes = agora
                try:
                    janela.evaluate_js("location.reload()")
                except Exception:
                    pass

    def ao_abrir(janela):
        por_icone()
        if DEV:
            vigiar(janela)

    # zoomable: Ctrl + rodinha / Ctrl + e Ctrl - aumentam e diminuem a tela
    janela = webview.create_window(TITULO, os.path.join(AQUI, "painel.html"), js_api=Api(),
                                   width=1200, height=820, min_size=(720, 520), zoomable=True)
    webview.start(ao_abrir, (janela,), icon=ICONE, debug=DEV)
