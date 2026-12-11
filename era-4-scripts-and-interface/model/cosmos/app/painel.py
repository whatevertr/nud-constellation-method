"""
painel.py · o app da Era 4: o painel do cosmos.
v0.7.0 · 17/10/2026 (versão pública: acha a raiz sozinho; cada galaxy é lida pelo leitor dela) · tars (Claude), o thinker do NUD.
v0.8.0 · 11/12/2026 (--dev: inspetor e recarga sozinha ao salvar; app\\painel.json com "styles" (um .css ou uma lista, na ordem);
         o CSS saiu do painel.html para temas\\default, com tokens de forma) · thinker_milena (Claude), com o Jack.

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
import http.server
import importlib.util
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import urllib.parse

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
        menus, avisos = menus_da_galaxy(g)   # v0.8: os menus que a galaxy acrescenta (o painel.json dela)
        if any("local" in m for m in menus):
            subir_paginas()
        out[-1]["menus"] = [menu_para_tela(g, m) for m in menus]
        out[-1]["menus_avisos"] = avisos + ([a] if (a := api_da_galaxy(g)[1]) else [])
    return {"raiz": RAIZ, "galaxies": out}


# ===== v0.8 · menus da galaxy =====
# Cada galaxy pode ter um painel.json na raiz dela com "menus": a app não sabe o que eles são, só mostra.
# Contrato de cada item (inglês, como o JSON):
#   id       obrigatório, único na galaxy: letras minúsculas, números, - e _
#   label    obrigatório, o texto do menu
#   src      obrigatório: http(s)://… (uma página de um servidor) OU um .html relativo à raiz da galaxy (uma página dela)
#   icon     opcional, um caractere (padrão "•")
#   tooltip  opcional, o texto ao passar o mouse
# Página local: servida por um mini-servidor só de leitura, preso a 127.0.0.1, que entrega só a pasta onde a página mora.
# Sem nenhuma página local em nenhuma galaxy, o mini-servidor nem sobe.
ID_MENU = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def config_galaxy(galaxy):
    """O painel.json da galaxy (opcional). Sem ele, ou com erro de leitura, volta {}."""
    try:
        with open(os.path.join(galaxy, "painel.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def dentro_de(base, alvo):
    return os.path.normcase(alvo).startswith(os.path.normcase(base) + os.sep)


def menus_da_galaxy(galaxy):
    """Os menus do painel.json da galaxy, validados. Item com problema fica de fora e vira um aviso (o painel não quebra)."""
    itens = config_galaxy(galaxy).get("menus")
    if itens is None:
        return [], []
    if not isinstance(itens, list):
        return [], ['painel.json: "menus" tem que ser uma lista']
    menus, avisos, vistos = [], [], set()
    for i, m in enumerate(itens):
        nome = f"menus[{i}]"
        if not isinstance(m, dict):
            avisos.append(f"{nome}: não é um objeto"); continue
        mid, label, src = m.get("id"), m.get("label"), m.get("src")
        if not (isinstance(mid, str) and ID_MENU.match(mid)):
            avisos.append(f"{nome}: id faltando ou fora do padrão (minúsculas, números, - e _)"); continue
        if mid in vistos:
            avisos.append(f"{nome}: id repetido ({mid})"); continue
        if not (isinstance(label, str) and label.strip()):
            avisos.append(f"{mid}: label faltando"); continue
        if not (isinstance(src, str) and src.strip()):
            avisos.append(f"{mid}: src faltando"); continue
        icon, tooltip = m.get("icon"), m.get("tooltip")
        item = {"id": mid, "label": label.strip(),
                "icon": icon.strip() if isinstance(icon, str) and icon.strip() else "•",
                "tooltip": tooltip if isinstance(tooltip, str) else ""}
        if re.match(r"^https?://", src.strip(), re.I):
            item["url"] = src.strip()
        else:
            alvo = os.path.abspath(os.path.join(galaxy, src.strip()))
            if not (dentro_de(galaxy, alvo) and os.path.isfile(alvo) and alvo.lower().endswith((".html", ".htm"))):
                avisos.append(f"{mid}: src não é um .html que existe dentro da galaxy ({src})"); continue
            item["local"] = alvo
        vistos.add(mid)
        menus.append(item)
    return menus, avisos


PAGINAS = {"servidor": None, "porta": None, "token": None}
_trava_paginas = threading.Lock()


def menu_para_tela(galaxy, m):
    """O que a tela recebe de um menu: sem o caminho do disco; a página local vira o endereço do mini-servidor."""
    url = m.get("url")
    if "local" in m:
        url = (f"http://127.0.0.1:{PAGINAS['porta']}/{os.path.basename(galaxy)}/{m['id']}/{os.path.basename(m['local'])}"
               if PAGINAS["porta"] else None)
    return {"id": m["id"], "label": m["label"], "icon": m["icon"], "tooltip": m["tooltip"], "url": url, "local": "local" in m}


# A página LOCAL da galaxy herda o estilo do cosmos: ao entregar um .html dela, o servidor põe no topo do <head>
# os CSS do tema ativo (os mesmos da janela, servidos por /_app/...) e um script que acompanha o dia/noite da janela.
# O CSS da própria página vem depois, então ela pode ajustar por cima. Link externo (http) não recebe nada disso.
ESTILO_EXT = (".css", ".woff", ".woff2", ".ttf", ".otf", ".png", ".svg", ".jpg", ".jpeg", ".webp", ".gif")
SCRIPT_MODO = (
    "<script>(function(){var d=document.documentElement,"
    "m=new URLSearchParams(location.search).get('modo');if(m)d.dataset.theme=m;"
    "addEventListener('message',function(e){if(e.data&&e.data.cosmos==='modo')d.dataset.theme=e.data.modo;});})();</script>")


def com_estilo_do_cosmos(corpo, galaxy_nome="", menu_id=""):
    """O .html local com os <link> do tema ativo, o script de dia/noite e (v0.8) o cosmos.api, logo depois do <head>."""
    lista = estilos() or ["temas/default/index.css"]
    links = "".join(f'<link rel="stylesheet" href="/_app/{urllib.parse.quote(s)}">' for s in lista)
    base = f"/{urllib.parse.quote(galaxy_nome)}/{urllib.parse.quote(menu_id)}/api/"
    api = ("<script>window.cosmos={api:function(nome,dados){return fetch(" + json.dumps(base) + "+encodeURIComponent(nome),"
           "{method:'POST',headers:{'Content-Type':'application/json','X-Cosmos-Token':" + json.dumps(PAGINAS["token"] or "") + "},"
           "body:JSON.stringify(dados===undefined?null:dados)}).then(function(r){return r.json().then(function(j){"
           "if(!j.ok)throw new Error(j.error||('erro '+r.status));return j.result;});});}};</script>")
    texto = corpo.decode("utf-8", errors="replace")
    m = re.search(r"<head[^>]*>", texto, re.I)
    pos = m.end() if m else 0
    return (texto[:pos] + SCRIPT_MODO + api + links + texto[pos:]).encode("utf-8")


# ===== v0.8 · a ponte api da galaxy =====
# No painel.json da galaxy, "api": um .py DA GALAXY que declara PANEL_API = {"nome": função}. Cada função recebe
# os dados (JSON) que a página mandou e devolve algo que vire JSON. A página chama: await cosmos.api("nome", dados).
# Só a página local de um menu daquela galaxy chega aqui, e só com a senha da sessão (X-Cosmos-Token), do mesmo
# servidor (Origin) e em JSON: um site aberto no navegador não consegue mandar gravar nada. O módulo é recarregado
# quando o arquivo muda. Escrever no log continua sendo só pelo registrar.py da galaxy.
_apis = {}
API_MAX = 10 * 1024 * 1024   # tamanho máximo do pedido


def api_da_galaxy(galaxy):
    """(o dicionário PANEL_API da galaxy, aviso). Sem "api" no painel.json → (None, "")."""
    rel = config_galaxy(galaxy).get("api")
    if rel is None:
        return None, ""
    if not isinstance(rel, str):
        return None, '"api" tem que ser o caminho de um .py da galaxy'
    alvo = os.path.abspath(os.path.join(galaxy, rel))
    if not (dentro_de(galaxy, alvo) and alvo.lower().endswith(".py") and os.path.isfile(alvo)):
        return None, f'api: não é um .py que existe dentro da galaxy ({rel})'
    marca = os.path.getmtime(alvo)
    if _apis.get(alvo, (None, None))[0] != marca:
        try:
            spec = importlib.util.spec_from_file_location("painel_api_" + os.path.basename(galaxy), alvo)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as erro:
            return None, f"api: o {rel} não carregou ({type(erro).__name__}: {erro})"
        tabela = getattr(mod, "PANEL_API", None)
        if not isinstance(tabela, dict):
            return None, f"api: o {rel} não tem PANEL_API (um dicionário nome → função)"
        _apis[alvo] = (marca, {k: f for k, f in tabela.items() if isinstance(k, str) and callable(f)})
    return _apis[alvo][1], ""


class Paginas(http.server.BaseHTTPRequestHandler):
    """GET /<galaxy>/<id do menu>/<arquivo>: só arquivos da pasta onde mora a página daquele menu.
    GET /_app/<arquivo>: só arquivos de estilo da app (css, fontes, imagens), pro tema chegar na página local. Mais nada."""
    def enviar(self, alvo, corpo):
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(alvo)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        caminho = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        if caminho.startswith("_app/"):
            alvo = os.path.abspath(os.path.join(AQUI, caminho[len("_app/"):]))
            if not (dentro_de(AQUI, alvo) and alvo.lower().endswith(ESTILO_EXT) and os.path.isfile(alvo)):
                return self.send_error(404)
            with open(alvo, "rb") as f:
                return self.enviar(alvo, f.read())
        partes = caminho.split("/", 2)
        if len(partes) < 3 or not partes[0].startswith("galaxy_"):
            return self.send_error(404)
        galaxy = os.path.join(RAIZ, partes[0])
        if not os.path.isdir(galaxy):
            return self.send_error(404)
        menu = next((m for m in menus_da_galaxy(galaxy)[0] if m["id"] == partes[1] and "local" in m), None)
        if not menu:
            return self.send_error(404)
        base = os.path.dirname(menu["local"])
        alvo = os.path.abspath(os.path.join(base, partes[2] or os.path.basename(menu["local"])))
        if not (dentro_de(base, alvo) and os.path.isfile(alvo)):
            return self.send_error(404)
        with open(alvo, "rb") as f:
            corpo = f.read()
        if alvo.lower().endswith((".html", ".htm")):
            corpo = com_estilo_do_cosmos(corpo, partes[0], partes[1])
        self.enviar(alvo, corpo)

    def responder(self, codigo, carga):
        corpo = json.dumps(carga, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        """POST /<galaxy>/<id do menu local>/api/<nome>: chama PANEL_API[nome](dados) da galaxy. Resposta {ok, result|error}."""
        partes = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/").split("/")
        if len(partes) != 4 or partes[2] != "api" or not partes[0].startswith("galaxy_"):
            return self.responder(404, {"ok": False, "error": "não existe"})
        if not (PAGINAS["token"] and secrets.compare_digest(self.headers.get("X-Cosmos-Token", ""), PAGINAS["token"])):
            return self.responder(403, {"ok": False, "error": "sem a senha da sessão"})
        origem = self.headers.get("Origin")
        if origem and origem != f"http://127.0.0.1:{PAGINAS['porta']}":
            return self.responder(403, {"ok": False, "error": "origem não permitida"})
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self.responder(415, {"ok": False, "error": "mande JSON"})
        galaxy = os.path.join(RAIZ, partes[0])
        if not (os.path.isdir(galaxy) and any(m["id"] == partes[1] and "local" in m for m in menus_da_galaxy(galaxy)[0])):
            return self.responder(404, {"ok": False, "error": "menu local não existe"})
        tabela, aviso = api_da_galaxy(galaxy)
        if tabela is None:
            return self.responder(404, {"ok": False, "error": aviso or "esta galaxy não tem api"})
        funcao = tabela.get(partes[3])
        if not funcao:
            return self.responder(404, {"ok": False, "error": f"a api não tem '{partes[3]}'"})
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > API_MAX:
            return self.responder(413, {"ok": False, "error": "pedido grande demais"})
        try:
            dados = json.loads(self.rfile.read(tamanho) or b"null")
        except ValueError:
            return self.responder(400, {"ok": False, "error": "JSON inválido"})
        try:
            return self.responder(200, {"ok": True, "result": funcao(dados)})
        except Exception as erro:   # o erro da função vira resposta; o painel não cai
            return self.responder(500, {"ok": False, "error": f"{type(erro).__name__}: {erro}"})

    def log_message(self, *args):
        pass


def subir_paginas():
    """Sobe o mini-servidor das páginas das galaxies (uma vez só). No --json não sobe: lá ninguém abre página."""
    if not JANELA["aberta"]:
        return
    with _trava_paginas:
        if PAGINAS["servidor"]:
            return
        PAGINAS["token"] = secrets.token_urlsafe(24)   # a senha desta sessão (só a página local recebe)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Paginas)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        PAGINAS["servidor"], PAGINAS["porta"] = srv, srv.server_port


JANELA = {"aberta": False}


def config_app():
    """O app\\painel.json (opcional). Sem ele, ou com erro de leitura, volta {} e o painel fica como sempre.
    Chaves conhecidas: "styles" (um caminho ou uma lista de caminhos .css, relativos à app, carregados nessa ordem)."""
    try:
        with open(os.path.join(AQUI, "painel.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def estilos():
    """O "styles" do painel.json: um caminho ou uma lista, validados (cada um, um .css que existe dentro da app).
    Com "styles", carrega SÓ o que está nele, na ordem (pra herdar o padrão, liste "temas/default/index.css" primeiro).
    Sem "styles", ou sem nenhum caminho válido → [] e o painel usa o tema padrão, temas/default/index.css."""
    s = config_app().get("styles")
    lista = [s] if isinstance(s, str) else s if isinstance(s, list) else []
    ok = []
    for item in lista:
        if not isinstance(item, str) or not item.lower().endswith(".css"):
            continue
        alvo = os.path.abspath(os.path.join(AQUI, item))
        if os.path.normcase(alvo).startswith(os.path.normcase(AQUI) + os.sep) and os.path.isfile(alvo):
            ok.append(os.path.relpath(alvo, AQUI).replace("\\", "/"))
    return ok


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

    def estilos(self):
        """Os CSS do tema escolhido no app\\painel.json ([] = o tema padrão, temas/default/index.css)."""
        return estilos()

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
    JANELA["aberta"] = True   # v0.8: só com a janela as páginas das galaxies ganham o mini-servidor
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
        """Modo dev: olha a data de modificação dos arquivos da app (e, v0.8, do painel.json e das páginas
        locais de cada galaxy) e recarrega a janela quando algum muda."""
        import time
        def pastas():
            ps = [AQUI]
            for g in galaxies():
                ps += sorted({os.path.dirname(m["local"]) for m in menus_da_galaxy(g)[0] if "local" in m})
            return ps
        def fotografia():
            marcas = {}
            for g in galaxies():
                p = os.path.join(g, "painel.json")
                if os.path.isfile(p):
                    marcas[p] = os.path.getmtime(p)
            for pasta in pastas():
                # na app, .json conta (o painel.json); na pasta de uma página da galaxy, NÃO: lá o .json costuma ser
                # dado que a própria página grava pela api, e recarregar a cada gravação faria a janela piscar
                tipos = (".html", ".css", ".js", ".json") if pasta == AQUI else (".html", ".css", ".js")
                for raiz, _, nomes in os.walk(pasta):
                    for n in nomes:
                        if n.lower().endswith(tipos):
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
