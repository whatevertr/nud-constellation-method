# cosmos panel — changelog

## v0.8.0 — 2026-12-11 (branch `temas-e-menus`)

*Proposed by Jack (Bruno Cardon) with thinker_milena (Claude), on top of v0.7.0 (commit `081f08f`). Written for the reviewer of the pull request: what changed, why, how to use it, and how it was verified, without reading commit by commit.*

### TL;DR
- **Nothing changes for an existing install.** With no `app/painel.json` and no `painel.json` in any galaxy, the panel looks and behaves exactly as v0.7 (pixel-identical, see *Verification*).
- **Themes:** the CSS left `painel.html` and became the default theme (`app/temas/default/`). An optional `app/painel.json` lists which stylesheets to load, Angular-style (`"styles"`).
- **Design tokens:** ~300 hard-coded values (spacing, radius, font size, shadows, borders, layout) now come from CSS custom properties. A theme changes a value instead of overriding a rule (e.g. `--elevation-card: none` removes the clay relief from cards).
- **Galaxy menus:** each galaxy may add its own menu items through an optional `painel.json` at its root. The app only renders them; the content (an external URL or a local HTML page of the galaxy) belongs to the galaxy. A **local** page inherits the active cosmos theme (and follows day/night) and can call the galaxy's own Python through an **API bridge** (`cosmos.api(name, data)`); an **external** page gets nothing from the app. Nothing the page does reaches the app.
- **`--dev` mode:** live reload on save + DevTools on F12, for whoever edits the panel.
- `leitor.py`, the hooks and every galaxy tool are untouched.

---

### 1. `--dev` mode (`painel.py`)
```
"<python>" "<cosmos>\app\painel.py" --dev
```
- Opens the window with `debug=True`; DevTools open on **F12** only (`webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False`).
- A background thread polls (every 0.5 s) the modification time of every `.html/.css/.js/.json` under `app/`, each galaxy's `painel.json`, and the `.html/.css/.js` (not `.json`) in the folders of its local menu pages, and calls `location.reload()` on change. `.json` is ignored in page folders on purpose: it is usually data the page saves through the API, and reloading on every save made the window blink.
- The window title gets ` (dev)`. Without `--dev`, none of this runs.
- Note: changes to `painel.py` itself still require reopening the window.

### 2. Themes (`app/painel.json` → `"styles"`)
**Layout:**
```
app/temas/
  default/
    index.css    entry point: the version history comments (moved from the top of the old <style>) + @import of the two below
    tokens.css   variables: the original colors (day/night) + the v0.8 shape tokens
    painel.css   the rules, in the same order as in v0.7 (the clay block is still the last layer, untouched)
  exemplo/
    tema.css     a commented copy of the color variables + how-to, as a starting point for a fork
```
`painel.html` now has `<link rel="stylesheet" id="tema-default" href="temas/default/index.css">` instead of the inline `<style>`.

**Config (optional, not versioned — it is the user's):**
```json
{ "styles": ["temas/default/index.css", "temas/my-theme/tema.css"] }
```
| `styles` | Result |
|---|---|
| absent / file absent / invalid JSON | the default theme loads (v0.7 look) |
| a list (or a single string) | **only** the listed files load, in order, replacing the default |
| `["temas/default/index.css", "temas/x/tema.css"]` | inherit the default and override on top |
| `["temas/default/tokens.css", "temas/x/tema.css"]` | keep only the default variables; the rules are the theme's |

Each path is validated in `painel.py` (`estilos()`): must be a `.css` that exists **inside `app/`**; anything else is skipped. The page asks for the list through the bridge (`pywebview.api.estilos()`) on `pywebviewready`, appends the `<link>`s and removes the default one.

### 3. Design tokens (`temas/default/tokens.css`, block "v0.8")
Literal scales (not multipliers), so a theme reads like a design system:

| Group | Tokens |
|---|---|
| spacing | `--spacing-half` 4px, `--spacing-1` 8px, then +8px up to `--spacing-16` 128px |
| radius | `--radius-1..6` (4px steps), `--radius-pill` 999px, `--radius-circle` 50%; by role: `--radius-card`, `-profile`, `-column`, `-task`, `-box`, `-button`, `-tile`, `-portrait`, `-coin` |
| font size | typography variants: `--font-h1` 26, `-h2` 22, `-h3` 18, `-h4` 16, `-subtitle1` 15, `-subtitle2` 14.5, `-body1` 14, `-body2` 13, `-button` 12, `-caption` 11, `-overline` 11.5, `-overline-sm` 10.5; icons `--icon-button` 19, `--icon-portrait` 30 |
| shadows (clay recipes) | `--elevation-card`, `-card-outer`, `-task`, `-button`, `-sidebar`; `--inset`, `-pressed`, `-soft`, `-track`, `-tray`, `-min`; `--shadow-coin`; `--outline-mine` |
| border | `--border-width` 1px, `--border-stripe` 5px, `--border-stripe-task` 4px, `--border-quote` 3px |
| layout | `--sidebar-width`, `--card-min-width`, `--profile-min-width`, `--portrait-size`, `--button-round-size`, `--button-ball-size`, `--card-body-max-height`, `--kanban-offset` |
| colors (achievements) | `--level-bronze/silver/gold/diamond`, `--coin-bronze/silver/gold/diamond` |

Values that do not fall on the scale keep their exact size through `calc(token ± adjustment)`, e.g. `12px` → `calc(var(--spacing-1) + 4px)`. That is what keeps v0.8 pixel-identical; rounding them to the scale is left to custom themes.
Left as literals on purpose: line-height, letter-spacing, z-index, opacity, tiny component sizes (status dot 9px, coin 10×22px), the `-1px` border fits and the 1050px breakpoint.

### 4. Galaxy menus (`<galaxy>/painel.json` → `"menus"`)
```json
{
  "menus": [
    { "id": "producao", "label": "produção", "icon": "▶", "src": "http://127.0.0.1:8765/_painel/", "tooltip": "the swaps panel" },
    { "id": "teste-local", "label": "teste local", "icon": "◌", "src": "missions/x/lab/page/index.html" }
  ]
}
```
| Field | Rule |
|---|---|
| `id` | required, unique in the galaxy, `^[a-z0-9][a-z0-9_-]*$` |
| `label` | required |
| `src` | required: `http(s)://…` (external page) **or** an `.html` path relative to the galaxy root (local page) |
| `icon` | optional, one character (default `•`) |
| `tooltip` | optional |

- **Read by `painel.py`, not by `leitor.py`** (`menus_da_galaxy()`), and attached to each galaxy as `menus` + `menus_avisos` in `dados()`.
- **Invalid items are skipped, never fatal**; the sidebar shows `⚠ painel.json: N item(s) ignored` with the reasons in the tooltip.
- **Rendering:** items appear under missions / pendências / fichas of their galaxy. A click sets `view = "extra:<id>"` and shows the page in an `<iframe>` inside a new `<section id="view-extra">` (styled in `temas/default/painel.css`). If the item disappears from the config, the view falls back to missions.
- **Styling: local pages inherit, external pages are on their own.**
  - **External page** (`src` is `http(s)://…`): nothing from the app reaches it; it is responsible for its own look.
  - **Local page** (`src` is an `.html` of the galaxy): when the page server delivers an `.html` from the menu folder, it inserts right after `<head>` the **active theme's stylesheets** (the same list the window uses: `styles` or the default), served read-only from `/_app/…`, plus a tiny script that applies `?modo=day|night` and listens for `{cosmos: "modo", modo}` messages. The app sends that message when ☾/☀ is clicked. The page's own CSS comes after the injected links, so it can override; it can also reuse the cosmos classes (`.filtro`, `.chip`, `.selo`, `.caixa`…) and tokens (`var(--spacing-2)`, `var(--font-body2)`…).
  - **No leak to the app, without class prefixes:** the frame is a separate document (its stylesheets cannot style the parent, not even with `:root` or `!important`), and it runs on a different origin (page server port ≠ pywebview port), so the page script cannot read or change the app DOM (`SecurityError`). Inheritance is a one-way copy; the only channel back is `postMessage`, and the app listens to nothing from the frame.
- **Local pages and the page server.** A `file://` iframe is blocked by WebView2, and handing the HTML over the bridge (`srcdoc`) breaks relative assets (both tested). So `painel.py` starts a small **read-only** `http.server` on `127.0.0.1`, random port:
  - only when at least one galaxy has a local page, and only in window mode (never with `--json`);
  - `GET /<galaxy>/<menu id>/<file>` serves files **only from the folder of that menu's page** (no access to logs, diaries, other folders or `app/`);
  - `GET /_app/<file>` serves **only style files** of the app (`.css`, fonts, images) so local pages can load the theme; `.py`, `.json`, `.html` and anything outside `app/` → 404;
  - everything else is 404;
  - `Cache-Control: no-store`, so edits show up on reload.

### 4b. Galaxy API bridge (`<galaxy>/painel.json` → `"api"`)
Lets a **local** menu page read and write the galaxy's own data, with the galaxy's own Python, without a server of its own. Change limited to `painel.py`; nothing in `painel.html`.

**Galaxy side:**
```json
{ "menus": [ ... ], "api": "tools/painel_api.py" }
```
```python
# tools/painel_api.py (a file OF THE GALAXY)
def salvar_nota(dados): ...           # receives the JSON the page sent, returns anything JSON-serializable
PANEL_API = {"salvar_nota": salvar_nota, "ler_notas": ler_notas}   # only these names can be called
```
**Page side** (`cosmos.api` is injected by the page server together with the theme):
```js
const result = await cosmos.api("salvar_nota", {texto: "hello"});   // rejects with Error(message) on failure
```
**How it works:**
- `POST /<galaxy>/<local menu id>/api/<name>` on the page server, JSON in, `{"ok": true, "result": …}` or `{"ok": false, "error": "…"}` out.
- `"api"` must be a `.py` that exists **inside the galaxy**; it is loaded with `importlib` and **reloaded when the file changes** (mtime), so editing it needs no restart. A missing or broken API shows up in the sidebar warning, like a bad menu item.
- Only names in `PANEL_API` that are callables can be called. An exception inside the function becomes a `500` with `Type: message`; the panel never crashes.
- The function runs inside the panel process, on a `ThreadingHTTPServer` thread: concurrent calls are possible (the example uses a lock when writing). Galaxy code is trusted the same way `leitor.py` already is.

**Security (the server is on `127.0.0.1`, so a website open in the user's browser could try to POST to it):**
- a **per-session random token** (`secrets.token_urlsafe(24)`, created when the server starts) is injected only into local pages and must come in the `X-Cosmos-Token` header (constant-time compare). A foreign site cannot read it (no CORS headers are ever sent), and the custom header forces a CORS preflight that the server does not answer;
- `Origin`, when present, must be the page server's own origin;
- `Content-Type` must be `application/json`; request body capped at 10 MB;
- the menu id must be a **local** menu of that galaxy (external menus cannot reach the API); `GET` on the API path is 404.

**Example in the reference galaxy** (`galaxy_milena/tools/painel_api.py`): `contar_tarefas` (read-only: open tasks per mission from the logs), `salvar_nota` / `ler_notas` (write/read a `notas.json` next to the test page, readable outside the panel). Writing to `log.jsonl` stays exclusive to the galaxy's `registrar.py`.

### 5. Verification
- **Pixel proof** for every CSS change: 12 screenshots (3 views × day/night × all `<details>` closed/open) rendered by headless Edge from `painel.html` with the real data injected through `window.DADOS_PREVIA`, compared pixel by pixel with PIL.
  - Two runs with no change: 0 different pixels (the method is stable).
  - Tokens applied: **0 different pixels**. CSS moved out of the HTML: **0 different pixels**.
  - Control: one token off by 1px (`--spacing-1: 9px`) → 8.3 million different pixels (the method detects changes).
- **`styles` reader:** list, single string, path escaping `app/` (`../painel.py`), missing file, empty list, missing key, broken JSON.
- **Menus:** bad id, missing label/src, `src` outside the galaxy, `src` not HTML, duplicated id, non-object item → each skipped with its warning; the valid ones still render.
- **Page server:** page, CSS and JS of the menu folder → 200; `../` traversal (plain and `%2F`-encoded), another menu's id, an unknown id, the galaxy `painel.json`, `app/painel.py` → 404.
- **Theme server route:** `/_app/temas/...css` → 200; `/_app/painel.py`, `/_app/painel.json`, `/_app/painel.html`, `../` traversal → 404.
- **Live:** both menus tested in the window (an external URL and a local page with separate CSS and JS). The local page showed the cosmos theme with no CSS of its own for background/font/colors, followed ☾/☀ in both directions, and the active custom theme (`styles`) reached it too.
- **API bridge** (automated, real HTTP): read → 200 with the counts; write → 200 and `notas.json` created; read back → 200 with the note; function error (empty note) → 500 with the message; **no token / wrong token → 403**; **foreign `Origin` → 403**; non-JSON → 415; broken JSON → 400; name not in `PANEL_API` → 404; through the external menu or an unknown menu → 404; `GET` → 404. Live: counts and notes from the page; a saved note shows up in the list and in the file.
- **Leak test (live):** the local page redefined `--violet` and `.filtro.ativo` in red and its script tried `window.parent.document.querySelector("nav").style.background = "red"`. Result: red inside the page only; the app sidebar unchanged; the script got `SecurityError`.

### 6. Findings in v0.7 (not changed in this PR)
1. **Shadows that never apply.** Three `box-shadow` rules are always overridden by later blocks with `!important`: the floating card body of v0.3–v0.5 (`0 14px 28px rgba(0,0,0,.35)`) and the two v0.6.2 "monolith" shadows (`.pj[open]`, `.pj[open] .corpo`), superseded by v0.7. They were kept as they are.
2. **Accessibility:** the ↗ button (`.abrir`) inside each mission card's `<summary>` triggers Edge's issue *"Interactive element inside of a `<summary>` element"* (4 issues with 4 missions): it may not be reachable by keyboard or assistive technology.
3. **`registrar.py` on Windows:** the line is written correctly, but the final `print("REGISTRADO: …")` raises `UnicodeEncodeError` (cp1252 console) when the text has characters such as `↗`, so any warning printed after it is lost. Same fix as the guard: `sys.stdout.reconfigure(encoding="utf-8")`.
4. **pywebview runs in private mode by default**, so `localStorage` (last tab, day/night) is wiped when the window closes.

### 7. Next
- Decide with the reviewer whether the API bridge, the menus and the themes should be documented in `INSTALAR.md` / `INSTALL.md` too.

### Commits
| Commit | |
|---|---|
| `8aa4e2e` | `--dev`: DevTools and live reload |
| `a1d822b` | `--dev`: DevTools on F12 only |
| `330196c` | themes via `app/painel.json` (`styles`), example theme |
| `c6d51c6` | design tokens in the CSS (pixel-identical) |
| `5dfd6ce` | CSS out of `painel.html` into `temas/default`; `styles` as a list |
| `1dbc773` | galaxy menus and the local page server |
| `aa514fa` | this changelog |
| `03e7607` | local pages inherit the cosmos theme (`/_app/` route, day/night), leak test |
| `ae7cb07` | galaxy API bridge (`cosmos.api`), session token; `--dev` ignores `.json` in page folders |
