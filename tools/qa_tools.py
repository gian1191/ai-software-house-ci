"""Tool (function calling) del QA_Agent della Ai-Software-House.

Tre tool per i modelli, ognuno con il suo JSON Schema in formato OpenAI (TOOL_SCHEMAS):

    test_code_quality_sonar   Quality Gate, bug e vulnerabilità della PR da SonarCloud
    interactive_mobile_test   avvia l'app sul simulatore iPhone, screenshot + griglia + analisi Vision
    mobile_action_execute     tap / swipe / type sul simulatore tramite Appium

github_automation_tool (branch, push, draft PR, attesa di Sonar) lo chiama solo il codice della casa:
non sta in TOOLS e execute_tool lo rifiuta sempre.

I valori del progetto (chiave Sonar, bundle id, repository...) arrivano da house-config.json
tramite ToolContext: il modello passa solo ciò che decide lui (coordinate, testo, titoli).

Requisiti per i tool mobile: un server Appium con il driver XCUITest in ascolto
(default http://127.0.0.1:4723):
    npm install -g appium && appium driver install xcuitest && appium
Dove l'iPhone finto non c'è (tools/telefono_di_prova.py) la pagina si guarda nel browser: solo foto ed elementi, niente tocchi.
"""

import inspect
import io
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Iterable
from typing import Any

import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont
try:
    from PIL.Image import Resampling
    LANCZOS = Resampling.LANCZOS
except ImportError:  # Pillow < 10
    LANCZOS = getattr(Image, "LANCZOS", Image.NEAREST)  # type: ignore[attr-defined,assignment]

HOUSE_DIR = Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(HOUSE_DIR))
load_dotenv(HOUSE_DIR / ".env")

from model_gateway import call_vision_model  # noqa: E402
from tools import ambiente_pulito, controlli_pubblici, ramo_base, sistema, telefono_di_prova, workspace  # noqa: E402
from tools.workspace import local_git_branch  # noqa: E402,F401 - riesportato per compatibilità


@dataclass
class ToolContext:
    """Configurazione ereditata del progetto, passata a ogni tool."""
    project_path: Path
    sonar: dict = field(default_factory=dict)
    mobile: dict = field(default_factory=dict)
    github: dict = field(default_factory=dict)
    apply_patches: bool = False
    branch: str | None = None      # branch di sviluppo, se già creato
    pr_number: int | None = None   # draft PR della sessione, se già aperta
    run_dir: Path | None = None    # ~/Ai-Software-House/runs/<sessione>

    @classmethod
    def from_config(cls, config: dict, state: dict | None = None) -> "ToolContext":
        state = state or {}
        return cls(
            project_path=Path(config["project"]["path"]),
            sonar=config.get("sonar", {}),
            mobile=config.get("mobile", {}),
            github=config.get("github", {}),
            apply_patches=config.get("workflow", {}).get("apply_patches", False),
            branch=state.get("branch") or None,
            pr_number=state.get("pr_number") or None,
            run_dir=Path(state["run_dir"]) if state.get("run_dir") else None,
        )

    @property
    def screens_dir(self) -> Path:
        # Gli screenshot stanno fuori dal repository del progetto, così non finiscono in un commit.
        path = (self.run_dir or HOUSE_DIR / "runs" / "manuale") / "screens"
        path.mkdir(parents=True, exist_ok=True)
        return path


# =======================================================================================
# 1. SonarCloud
# =======================================================================================

def _sonar_get(base: str, endpoint: str, params: dict, token: str):
    return requests.get(f"{base}/api/{endpoint}", params=params, auth=(token, ""), timeout=20)


def _sonar_snapshot(base: str, token: str, organization: str | None, project_key: str, scope: dict):
    """Quality Gate e issue di un ramo o di una PR. `scope` è {"pullRequest": n} o {"branch": b}.

    Per una PR SonarCloud restituisce solo il codice nuovo della PR; per un ramo si chiedono
    solo le issue del periodo di codice nuovo, così i bug storici non bloccano il ciclo.
    """
    params = {"projectKey": project_key, **scope}
    gate = _sonar_get(base, "qualitygates/project_status", params, token)
    if gate.status_code == 404:
        return None  # ramo o PR mai analizzati
    gate.raise_for_status()
    status = gate.json()["projectStatus"]

    issue_params = {"componentKeys": project_key, "types": "BUG,VULNERABILITY,CODE_SMELL", "resolved": "false",
                    "ps": 25, "facets": "types", **scope}
    if "pullRequest" not in scope:
        issue_params["inNewCodePeriod"] = "true"
    if organization:
        issue_params["organization"] = organization
    issues = _sonar_get(base, "issues/search", issue_params, token)
    issues.raise_for_status()
    data = issues.json()
    counts = {v["val"]: v["count"] for f in data.get("facets", []) if f["property"] == "types"
              for v in f["values"]}

    return {
        "quality_gate": status["status"],
        "failed_conditions": [
            {"metric": c["metricKey"], "actual": c.get("actualValue"), "threshold": c.get("errorThreshold"),
             "comparator": c.get("comparator")}
            for c in status.get("conditions", []) if c["status"] == "ERROR"
        ],
        "bugs": counts.get("BUG", 0),
        "vulnerabilities": counts.get("VULNERABILITY", 0),
        "issues_total": data.get("paging", {}).get("total", len(data.get("issues", []))),
        "issues": [
            {"type": i["type"], "severity": i.get("severity"), "rule": i.get("rule"),
             "message": i["message"], "file": i["component"].split(":", 1)[-1], "line": i.get("line")}
            for i in data.get("issues", [])
        ],
    }


def test_code_quality_sonar(ctx: ToolContext, branch: str | None = None, pull_request: int | None = None) -> dict:
    """Legge Quality Gate, bug e vulnerabilità del codice nuovo da SonarCloud.

    Con una PR aperta si legge l'analisi della PR (cioè delle modifiche della sessione).
    Senza PR SonarCloud non ha visto le modifiche: il report del ramo base è solo
    informativo e non blocca. `passed` è False quando il Quality Gate fallisce o il codice
    nuovo ha bug/vulnerabilità; `infra_error` indica un problema di configurazione o di rete,
    che non è colpa del Developer.
    """
    token = os.getenv("SONAR_TOKEN")
    organization = ctx.sonar.get("organization") or os.getenv("SONAR_ORGANIZATION")
    host_url: str | None = ctx.sonar.get("host_url")
    base = (host_url or os.getenv("SONAR_HOST_URL", "https://sonarcloud.io") or "https://sonarcloud.io").rstrip("/")
    project_key = ctx.sonar.get("project_key")
    if not ctx.sonar.get("enabled", True) or not project_key:
        return {"passed": True, "skipped": "Sonar non configurato per questo progetto: "
                                                  + (ctx.sonar.get("note") or "manca sonar.project_key in house-config.json")}
    pull_request = pull_request or ctx.pr_number
    if not token:
        if not pull_request:
            return {"passed": True, "skipped": "SONAR_TOKEN mancante e nessuna PR da analizzare"}
        return {"passed": False, "infra_error": "SONAR_TOKEN mancante nel .env"}
    copia = None
    try:
        if pull_request:
            numero = pull_request
            if controlli_pubblici.da_usare(ctx.github.get("repo")):
                copia = _esito_copia(ctx, ctx.branch)
                if copia.stato == controlli_pubblici.CONFLITTO:  # lavoro del Developer, non un guasto
                    return _report_conflitto(ctx, copia, pull_request)
                if not copia.analizzato:
                    return {"passed": False, "infra_error": f"Controlli sulla copia pubblica non disponibili: {copia.motivo}"}
                numero, project_key = copia.pr, controlli_pubblici.PROGETTO
            scope = {"pullRequest": str(numero)}
            report = _sonar_snapshot(base, token, organization, project_key, scope)
            if report is None:
                return {"passed": False, "infra_error": f"SonarCloud non ha ancora un'analisi della PR "
                                                        f"#{pull_request}: controlla che l'analisi delle PR sia attiva."}
            dashboard = f"{base}/summary/new_code?id={project_key}&pullRequest={numero}"
        else:
            target = branch or ctx.sonar.get("branch") or local_git_branch(ctx.project_path)
            report = _sonar_snapshot(base, token, organization, project_key, {"branch": target} if target else {})
            note = ("Nessuna PR: SonarCloud non ha analizzato le modifiche di questa sessione. "
                    f"Report del ramo '{target or 'principale'}' solo informativo.")
            return {"passed": True, "informational": True, "project_key": project_key, "branch": target,
                    "note": note, **(report or {"quality_gate": "n/d"})}
    except requests.RequestException as err:
        return {"passed": False, "infra_error": f"SonarCloud non raggiungibile: {err}"}

    passed = (report["quality_gate"] == "OK" and report["bugs"] == 0 and report["vulnerabilities"] == 0
              and report["issues_total"] == 0)
    if passed and copia and copia.stato != controlli_pubblici.VERDE:  # Sonar pulito ma CI rossa: non si passa
        return {"passed": False, "infra_error": f"Controlli sulla copia pubblica non superati: {copia.motivo}"}
    return {"passed": passed, "project_key": project_key, "pull_request": pull_request,
            "dashboard": dashboard, **report}


# =======================================================================================
# 2-3. Simulatore iPhone con Appium
# =======================================================================================

_driver = None
_setup_result: dict = {}  # cosa ha restituito mobile.setup_js all'avvio
_scale = 1.0  # pixel dello screenshot per ogni punto di Appium (3.0 su un iPhone Pro)


FOGLIO_TELEFONO = "telefono-di-prova.txt"  # nella cartella della sessione: con che cosa si è guardata la pagina
MAI_VISTA = "NON PROVATO sul telefono: la pagina non si è potuta guardare"
SUL_SIMULATORE = "sul simulatore iPhone"  # le parole di orchestrator.publisher, da correggere se era il browser


def _segna_telefono(ctx: ToolContext, telefono: str) -> None:
    """La richiesta di unione si scrive molto dopo la prova, anche da un altro processo: qui resta scritto che telefono era."""
    if ctx.run_dir:
        ctx.run_dir.mkdir(parents=True, exist_ok=True)
        (ctx.run_dir / FOGLIO_TELEFONO).write_text(telefono + "\n", encoding="utf-8")


def _rapporto_visivo(ctx: ToolContext, rapporto: str | None) -> str | None:
    """Il rapporto per la richiesta di unione: se la prova è stata fatta nel browser, lo dice."""
    foglio = ctx.run_dir / FOGLIO_TELEFONO if ctx.run_dir else None
    if not rapporto or foglio is None or not foglio.is_file() \
            or (telefono := foglio.read_text(encoding="utf-8").strip()) == telefono_di_prova.SIMULATORE:
        return rapporto
    nota = telefono_di_prova.NOTA_BROWSER if telefono == telefono_di_prova.BROWSER else MAI_VISTA
    return rapporto.replace(SUL_SIMULATORE, f"({nota})", 1)


def _start_session(ctx: ToolContext, run_setup: bool = True):
    """Apre la sessione sull'iPhone finto. Dove non c'è restituisce «browser»: la pagina si guarda lì."""
    global _driver
    m = ctx.mobile
    if telefono_di_prova.quale(sistema.nome()) == telefono_di_prova.BROWSER:
        _segna_telefono(ctx, MAI_VISTA)  # finché la pagina non si è vista davvero
        if not m.get("web_url") or m.get("app_path"):
            raise RuntimeError("NON PROVATO: qui non c'è l'iPhone finto e nel browser si guardano solo le pagine web "
                               "(mobile.serve_path o mobile.web_url). Sul Mac: scripts/check_ios_simulator.py")
        return telefono_di_prova.BROWSER
    from appium import webdriver
    from appium.options.ios import XCUITestOptions

    udid = os.environ["IOS_SIMULATOR_UDID"]
    options = XCUITestOptions()
    options.udid = udid
    options.new_command_timeout = 300
    # La prima volta su un simulatore nuovo xcodebuild compila WebDriverAgent: servono minuti, non 60 s.
    options.set_capability("appium:wdaLaunchTimeout", int(m.get("wda_launch_timeout_ms", 300000)))
    # Ordine: la pagina web servita dal worktree, poi la build fatta dal worktree (installata
    # da zero), poi l'app già presente sul simulatore. Le prime due provano il codice modificato.
    web = m.get("web_url") and not m.get("app_path")
    if web:
        options.browser_name = "Safari"
        # Subito dopo l'avvio Safari può metterci più dei 5 s predefiniti a farsi ispezionare.
        options.set_capability("appium:webviewConnectTimeout", int(m.get("webview_connect_timeout_ms", 20000)))
    elif m.get("app_path"):
        options.app = str(Path(m["app_path"]).expanduser())
        if m.get("bundle_id"):
            options.bundle_id = m["bundle_id"]
    elif m.get("bundle_id"):
        options.bundle_id = m["bundle_id"]
    else:
        raise RuntimeError("Configura mobile.serve_path, mobile.build_command, mobile.app_path, "
                           "mobile.bundle_id o mobile.web_url in house-config.json")

    _driver = webdriver.Remote(m.get("appium_url", "http://127.0.0.1:4723"), options=options)
    if web:
        _driver.get(m["web_url"])
        if m.get("setup_js") and run_setup:
            # Porta la pagina nello stato da verificare (es. compila il nome e apre una
            # schermata interna), così il QA non deve indovinare il percorso con i tap.
            time.sleep(float(m.get("launch_wait_seconds", 2)))
            # Il testo della schermata saltata: se il task riguarda proprio lei, il QA lo vede.
            _setup_result["skipped_screen"] = _driver.execute_script(
                "return (document.body.innerText || '').trim().slice(0, 600)")
            _setup_result["value"] = _driver.execute_script(m["setup_js"])
    _segna_telefono(ctx, telefono_di_prova.SIMULATORE)
    if m.get("deep_link"):
        # Server-Driven UI: l'app apre la schermata descritta dal server tramite deep link.
        _driver.execute_script("mobile: deepLink", {"url": m["deep_link"], "bundleId": m.get("bundle_id")})
    return _driver


def close_mobile_session():
    global _driver
    if _driver is not None:
        try:
            _driver.quit()
        finally:
            _driver = None


def _font(size: int):
    options = {}
    if "size" in inspect.signature(ImageFont.load_default).parameters:
        options["size"] = size
    return ImageFont.load_default(**options)


def draw_grid(png: bytes, scale: float, step: int, out_path: Path, max_side: int = 1280) -> Path:
    """Disegna sullo screenshot una griglia semitrasparente numerata in punti (le unità del tap)."""
    image = Image.open(io.BytesIO(png)).convert("RGBA")
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _font(max(12, int(11 * scale)))
    width_pt, height_pt = int(image.width / scale), int(image.height / scale)
    line = (255, 0, 80, 90)
    label_bg = (0, 0, 0, 150)

    for x in range(0, width_pt + 1, step):
        px = int(x * scale)
        draw.line([(px, 0), (px, image.height)], fill=line, width=max(1, int(scale)))
    for y in range(0, height_pt + 1, step):
        py = int(y * scale)
        draw.line([(0, py), (image.width, py)], fill=line, width=max(1, int(scale)))
    # Etichette "x,y" su ogni incrocio, così il modello legge direttamente dove toccare.
    for x in range(0, width_pt + 1, step):
        for y in range(0, height_pt + 1, step):
            label = f"{x},{y}"
            px, py = int(x * scale) + 2, int(y * scale) + 2
            box = draw.textbbox((px, py), label, font=font)
            draw.rectangle(box, fill=label_bg)
            draw.text((px, py), label, fill=(255, 255, 255, 230), font=font)

    result = Image.alpha_composite(image, overlay).convert("RGB")
    # Immagine più piccola = meno token e risposte più rapide; le etichette restano in punti.
    result.thumbnail((max_side, max_side), LANCZOS)
    result.save(out_path)
    return out_path


def save_clean(png: bytes, grid_path: Path, max_side: int = 1280) -> None:
    """Copia senza griglia accanto a quella per il modello (screens/pulito/<stesso nome>): è quella
    che mostra l'ufficio virtuale. Non solleva mai: è solo per guardare."""
    try:
        clean = grid_path.parent / "pulito" / grid_path.name
        clean.parent.mkdir(exist_ok=True)
        with Image.open(io.BytesIO(png)) as image:
            image = image.convert("RGB")  # type: ignore[assignment]
            image.thumbnail((max_side, max_side), LANCZOS)
            image.save(clean)
    except Exception:  # noqa: BLE001
        pass


INTERACTIVE_TYPES = {"Button", "TextField", "SecureTextField", "TextView", "Switch", "Slider", "Cell",
                     "Link", "SegmentedControl", "Tab", "MenuItem", "SearchField", "Picker"}


def ui_elements(page_source: str, limit: int = 40) -> list[str]:
    """Elementi visibili dall'albero di accessibilità di XCUITest, con il centro in punti.

    Costa zero token di visione e dà coordinate esatte: il modello Vision serve solo per i
    controlli estetici.
    """
    try:
        root = ET.fromstring(page_source)
    except ET.ParseError:
        return []
    found = []
    for el in root.iter():
        kind = el.tag.removeprefix("XCUIElementType")
        label = el.get("label") or el.get("name") or el.get("value") or ""
        if el.get("visible") != "true" or (kind not in INTERACTIVE_TYPES and not (kind == "StaticText" and label)):
            continue
        try:
            x, y = float(el.get("x", 0)), float(el.get("y", 0))
            w, h = float(el.get("width", 0)), float(el.get("height", 0))
        except ValueError:
            continue
        state = "" if el.get("enabled", "true") == "true" else " (disabilitato)"
        found.append(f"{kind} '{label[:60]}' @ {round(x + w / 2)},{round(y + h / 2)}{state}")
        if len(found) >= limit:
            break
    return found


def _native_page_source() -> str:
    """Albero XCUITest anche quando si prova una pagina in Safari.

    Nel contesto WEBVIEW page_source restituisce l'HTML, con coordinate della pagina; il
    contesto NATIVE_APP espone gli stessi elementi con le coordinate dello schermo, cioè
    quelle che servono al tap."""
    if _driver is None:
        raise RuntimeError("_driver non inizializzato in _native_page_source")
    driver = _driver  # type narrowing per mypy
    current = driver.current_context
    if current == "NATIVE_APP":
        return driver.page_source
    driver.switch_to.context("NATIVE_APP")
    try:
        return driver.page_source
    finally:
        driver.switch_to.context(current)


VISION_PROMPT = (
    "Sei l'ispettore QA di un'app iOS. Lo screenshot ha una griglia con coordinate X,Y in punti: "
    "sono le coordinate da usare per toccare lo schermo. {goal}\n"
    "Rispondi in italiano con: 1) cosa mostra la schermata; 2) gli elementi interattivi con le loro "
    "coordinate X,Y approssimate; 3) errori visivi o di UX (testi tagliati, sovrapposizioni, contrasto, "
    "elementi fuori schermo, stati vuoti o di errore), ciascuno con le coordinate. Se non ci sono "
    "errori scrivi 'Nessun errore visivo'."
)


def _capture_and_analyze(ctx: ToolContext, goal: str) -> dict:
    global _scale
    if _driver is None:
        raise RuntimeError("_driver non inizializzato in _capture_and_analyze")
    driver = _driver  # type narrowing per mypy
    png = driver.get_screenshot_as_png()
    size = driver.get_window_size()
    with Image.open(io.BytesIO(png)) as img:
        _scale = img.width / size["width"]
    step = int(ctx.mobile.get("grid_step", 50))
    path = draw_grid(png, _scale, step, ctx.screens_dir / f"screen-{time.strftime('%Y%m%d-%H%M%S')}.png",
                     int(ctx.mobile.get("max_image_side", 1280)))
    save_clean(png, path)
    try:
        elements = ui_elements(_native_page_source())
    except Exception:  # noqa: BLE001 - l'albero è un aiuto, non un requisito
        elements = []
    result = {"screenshot": str(path), "screen_size_points": size, "grid_step": step, "elements": elements}
    if ctx.mobile.get("vision", True):
        result["analysis"] = call_vision_model(VISION_PROMPT.format(goal=goal or ""), path)
    return result


def _guarda_nel_browser(ctx: ToolContext, goal: str, run_setup: bool) -> dict:
    """La stessa risposta dell'iPhone finto (griglia, elementi, analisi), fatta con il browser. Dice sempre che lo è."""
    risposta = {"telefono_di_prova": telefono_di_prova.BROWSER, "nota": telefono_di_prova.NOTA_BROWSER}
    m = ctx.mobile
    try:
        visto = telefono_di_prova.guarda(m["web_url"], prepara=(m.get("setup_js") or "") if run_setup else "",
                                         attesa=float(m.get("launch_wait_seconds", 2)))
    except telefono_di_prova.NonProvato as err:
        return {"ok": False, "error": f"NON PROVATO: {err}", **risposta}
    larghezza, altezza = telefono_di_prova.LARGHEZZA, telefono_di_prova.ALTEZZA
    with Image.open(io.BytesIO(visto["foto"])) as img:
        scala = img.width / larghezza
    step = int(m.get("grid_step", 50))
    path = draw_grid(visto["foto"], scala, step, ctx.screens_dir / f"browser-{time.strftime('%Y%m%d-%H%M%S')}.png",
                     int(m.get("max_image_side", 1280)))
    save_clean(visto["foto"], path)
    _segna_telefono(ctx, telefono_di_prova.BROWSER)
    result = {"ok": True, **risposta, "motore": visto["motore"], "screenshot": str(path),
              "screen_size_points": {"width": larghezza, "height": altezza}, "grid_step": step, "elements": visto["elementi"]}
    if visto["fermate"]:
        result["avviso"] = (f"La pagina ha chiesto {visto['fermate']} cose a internet, che qui è chiuso: foto o caratteri "
                            "mancanti non sono un difetto della pagina.")
    if "setup_result" in visto:
        result["setup_result"], result["skipped_screen"] = visto["setup_result"], visto["skipped_screen"]
    if m.get("vision", True):
        result["analysis"] = call_vision_model(VISION_PROMPT.format(goal=goal or ""), path)
    return result


def interactive_mobile_test(ctx: ToolContext, goal: str = "", restart: bool = False,
                            skip_setup: bool = False) -> dict:
    """Avvia l'app (o la Server-Driven UI) sul simulatore, scatta lo screenshot con la griglia
    e lo fa analizzare al modello Vision. Con skip_setup (e restart) apre la pagina senza
    mobile.setup_js, per provare anche la schermata che lo script salta."""
    try:
        if restart or skip_setup:
            close_mobile_session()
        if _driver is None:
            _setup_result.clear()
            if _start_session(ctx, run_setup=not skip_setup) == telefono_di_prova.BROWSER:
                return _guarda_nel_browser(ctx, goal, run_setup=not skip_setup)
            time.sleep(float(ctx.mobile.get("launch_wait_seconds", 2)))
        result = {"ok": True, **_capture_and_analyze(ctx, goal)}
        if _setup_result:
            result["setup_result"] = _setup_result.get("value")
            result["skipped_screen"] = _setup_result.get("skipped_screen")
        return result
    except Exception as err:  # noqa: BLE001 - l'errore torna all'agente come risultato del tool
        return {"ok": False, "error": f"{type(err).__name__}: {err}"}


def mobile_action_execute(ctx: ToolContext, action: str, x: float | None = None, y: float | None = None,
                          to_x: float | None = None, to_y: float | None = None, direction: str | None = None,
                          text: str | None = None, duration_ms: int = 400, goal: str = "") -> dict:
    """Esegue tap, swipe o type sul simulatore e restituisce l'analisi della nuova schermata."""
    if _driver is None and telefono_di_prova.quale(sistema.nome()) == telefono_di_prova.BROWSER:
        return {"ok": False, "telefono_di_prova": telefono_di_prova.BROWSER,
                "error": "NON PROVATO: qui non c'è l'iPhone finto e nel browser si guarda soltanto, senza toccare. "
                         "Giudica da interactive_mobile_test, che elenca anche i testi più in basso, e scrivi nel "
                         "feedback che cosa non si è potuto provare."}
    if _driver is None:
        return {"ok": False, "error": "Nessuna sessione aperta: chiama prima interactive_mobile_test"}
    try:
        if action == "tap":
            if x is None or y is None:
                return {"ok": False, "error": "tap richiede x e y"}
            _driver.execute_script("mobile: tap", {"x": x, "y": y})
        elif action == "swipe":
            if to_x is None or to_y is None:
                size = _driver.get_window_size()
                cx, cy = size["width"] / 2, size["height"] / 2
                dx, dy = {"up": (0, -0.35), "down": (0, 0.35), "left": (-0.35, 0),
                          "right": (0.35, 0)}[direction or "up"]
                x, y = (x if x is not None else cx), (y if y is not None else cy)
                to_x, to_y = x + dx * size["width"], y + dy * size["height"]
            _driver.execute_script("mobile: dragFromToForDuration", {
                "fromX": x, "fromY": y, "toX": to_x, "toY": to_y, "duration": duration_ms / 1000})
        elif action == "type":
            if x is not None and y is not None:
                _driver.execute_script("mobile: tap", {"x": x, "y": y})
                time.sleep(0.4)
            _driver.switch_to.active_element.send_keys(text or "")
        else:
            return {"ok": False, "error": f"Azione sconosciuta: {action}"}
        time.sleep(float(ctx.mobile.get("action_wait_seconds", 1)))
        return {"ok": True, "action": action, **_capture_and_analyze(ctx, goal)}
    except Exception as err:  # noqa: BLE001
        return {"ok": False, "error": f"{type(err).__name__}: {err}"}


# =======================================================================================
# 4. GitHub
# =======================================================================================

def github_token() -> str | None:
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        token = res.stdout.strip() if res.returncode == 0 else None
    return token


def _github_repo(ctx: ToolContext):
    from github import Auth, Github

    token = github_token()
    if not token:
        raise RuntimeError("GITHUB_TOKEN mancante nel .env (o fai 'gh auth login')")

    name = ctx.github.get("repo")
    if not name:
        # Dice solo l'indirizzo, senza andare in rete. Come «remote get-url», ma vede anche gli indirizzi abbreviati
        # («insteadOf») scritti nella configurazione di git del computer.
        url = workspace.lancia_git(ctx.project_path, "ls-remote", "--get-url", "origin", text=True).stdout.strip()
        match = re.search(r"github\.com[:/](.+?)(?:\.git)?$", url)
        if not match:
            raise RuntimeError("Repository GitHub non trovato: imposta github.repo in house-config.json")
        name = match.group(1)
    repo = Github(auth=Auth.Token(token)).get_repo(name)
    # GitHub porta il vecchio nome di un deposito a quello nuovo: si lavora solo nel deposito chiesto, mai in un altro.
    if repo.full_name.lower() != name.lower():
        raise RuntimeError(f"Mi fermo e non scrivo niente: ho chiesto a GitHub il deposito {name}, ma si è aperto {repo.full_name}. "
                           "Forse ha cambiato nome. Se è ancora quello del progetto, "
                           f"scrivi {repo.full_name} in github.repo, nel foglio house-config.json")
    return repo


def _create_branch(repo, ctx: ToolContext, branch: str | None, base_sha: str | None) -> dict:
    from github import GithubException

    base = ramo_base.scelto(ctx.github.get("base_branch"), ctx.project_path) or repo.default_branch
    branch = branch or f"{ctx.github.get('branch_prefix', 'ai-house/')}{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        # Si parte dallo stesso commit del worktree locale, così i commit combaciano.
        repo.create_git_ref(f"refs/heads/{branch}", base_sha or repo.get_branch(base).commit.sha)
        created = True
    except GithubException as err:
        if err.status != 422:  # 422 = esiste già: lo si riusa
            raise
        created = False
    return {"ok": True, "branch": branch, "base": base, "created": created}


def _uguale_alla_base(repo, merged: str, f: dict) -> bool:
    """Vero se il file è identico (o cancellato come) nel commit base unito: è il ramo base, non l'aiutante."""
    from github import GithubException

    try:
        base = repo.get_contents(f["path"], ref=merged)
    except GithubException as err:
        if err.status == 404:
            return f["content"] is None
        raise
    return not isinstance(base, list) and f["content"] is not None and base.decoded_content == f["content"]


def _protetti_da_inviare(repo, files: list[dict], merged: str | None) -> list[str]:
    """I file protetti fra quelli da inviare, tolti quelli arrivati uguali dal ramo base unito."""
    from tools import uscita_protetta

    protetti = set(uscita_protetta.protetti_toccati([f["path"] for f in files], workspace.DEFAULT_PROTECTED))
    return [f["path"] for f in files
            if f["path"] in protetti and not (merged and _uguale_alla_base(repo, merged, f))]


def _push_files(repo, branch: str, files: list[dict], message: str, merged: str | None = None) -> dict:
    """Salva i file cambiati nel worktree in un unico commit sul branch, via Git Data API.

    Rispetta il modo git degli eseguibili e carica i file non testuali in base64. I link simbolici
    (modo 120000) sono rifiutati: sono porte verso cartelle fuori dal progetto (K09).
    `merged` è il commit del ramo base unito nel worktree: diventa il secondo genitore, così il conflitto sparisce.
    """
    from github import InputGitTreeElement

    if not files and not merged:
        return {"ok": True, "skipped": "nessun file cambiato"}
    if link := [f["path"] for f in files if f.get("mode") == "120000"]:
        return {"ok": False, "error": "ramo non pubblicato: percorso con link simbolico: " + ", ".join(link)}
    if bloccati := _protetti_da_inviare(repo, files, merged):
        # K17: il ramo non si pubblica, nemmeno se un salvataggio fatto di nascosto ha passato commit_all.
        return {"ok": False, "error": "ramo non pubblicato: file protetti nel lavoro: " + ", ".join(bloccati)}
    elements = []
    for f in files:
        if f["content"] is None:
            elements.append(InputGitTreeElement(f["path"], "100644", "blob", sha=None))  # cancellato
            continue
        try:
            blob = repo.create_git_blob(f["content"].decode("utf-8"), "utf-8")
        except UnicodeDecodeError:
            import base64
            blob = repo.create_git_blob(base64.b64encode(f["content"]).decode(), "base64")
        elements.append(InputGitTreeElement(f["path"], f["mode"], "blob", sha=blob.sha))

    ref = repo.get_git_ref(f"heads/{branch}")
    parent = repo.get_git_commit(ref.object.sha)
    tree = repo.create_git_tree(elements, base_tree=parent.tree) if elements else parent.tree
    genitori = [parent, *([repo.get_git_commit(merged)] if merged else [])]
    commit = repo.create_git_commit(message, tree, genitori)
    ref.edit(commit.sha)
    return {"ok": True, "branch": branch, "commit": commit.sha, "files": [f["path"] for f in files]}


CONTROLLO_CI = "Test e controlli"  # il job di CI che lancia i test e poi l'analisi Sonar
ATTESA_DOPO_CI_ROSSA = 120  # secondi lasciati a SonarCloud per pubblicare il suo esito dopo la fine della CI


def _ci_fallita(controlli) -> bool:
    return any(run.name == CONTROLLO_CI and run.status == "completed" and run.conclusion == "failure"
               for run in controlli)


def _wait_sonar_check(repo, sha: str, timeout: int, poll: int, name: str = "SonarCloud Code Analysis") -> dict:
    """Aspetta che SonarCloud pubblichi il suo check (o status) sul commit della PR.

    Si cerca il check dell'app SonarCloud, non un job di CI che si chiama "sonar": quello
    finisce prima che SonarCloud abbia elaborato l'analisi.
    """
    wanted = name.lower()
    deadline = time.monotonic() + timeout
    rossa_dal = None
    while True:
        commit = repo.get_commit(sha)
        controlli = list(commit.get_check_runs())
        for run in controlli:
            if wanted in run.name.lower() and run.status == "completed":
                return {"ok": True, "check": run.name, "conclusion": run.conclusion}
        for status in commit.get_combined_status().statuses:
            if wanted in status.context.lower() and status.state in ("success", "failure", "error"):
                return {"ok": True, "check": status.context, "conclusion": status.state}
        if _ci_fallita(controlli):
            rossa_dal = time.monotonic() if rossa_dal is None else rossa_dal
            if time.monotonic() - rossa_dal >= ATTESA_DOPO_CI_ROSSA:
                return {"ok": False, "error": f"Test su GitHub falliti sul commit {sha[:7]}: «{CONTROLLO_CI}» è rosso, "
                                              "quindi Sonar non parte. Controlla il log della CI."}
        if time.monotonic() >= deadline:
            return {"ok": False, "error": f"SonarCloud non ha analizzato il commit {sha[:7]} entro {timeout} s: "
                                          "controlla che l'analisi automatica delle PR sia attiva."}
        time.sleep(poll)


def _base_copia(ctx: ToolContext) -> str:
    return ramo_base.scelto(ctx.github.get("base_branch"), ctx.project_path) or "main"


def _esito_copia(ctx: ToolContext, branch: str | None) -> controlli_pubblici.Esito:
    """Test e Sonar del ramo (unito sulla base) letti dal repo copia pubblico."""
    return controlli_pubblici.per_ramo(branch or "", _base_copia(ctx))


def _report_conflitto(ctx: ToolContext, esito: controlli_pubblici.Esito, pull_request: int) -> dict:
    """Report non superato (senza infra_error): il conflitto torna al Developer come un ciclo fallito."""
    base = _base_copia(ctx)
    nota = f"{esito.motivo} La casa unisce origin/{base} nel ramo di lavoro."
    return {"passed": False, "quality_gate": "conflitto con la base", "bugs": 0, "vulnerabilities": 0,
            "pull_request": pull_request, "issues": [], "failed_conditions": [], "note": nota, "conflitto": base}


def _wait_copia(ctx: ToolContext, branch: str) -> dict:
    """Come _wait_sonar_check, ma sulla copia: bene se c'è un esito che il report di Sonar può spiegare."""
    esito = _esito_copia(ctx, branch)
    if esito.stato == controlli_pubblici.CONFLITTO:  # lo spiega il report di Sonar: la sessione continua
        return {"ok": True, "check": "copia pubblica", "conclusion": "conflict"}
    if esito.analizzato:
        return {"ok": True, "check": "copia pubblica",
                "conclusion": "success" if esito.stato == controlli_pubblici.VERDE else "failure"}
    return {"ok": False, "error": f"Controlli sulla copia pubblica senza analisi di Sonar ({esito.stato}): {esito.motivo}"}


def _pr_body(summary: str, sonar_report: dict | None, test_report: dict | None, visual_report: str | None) -> str:
    lines = [summary or "Modifiche generate dalla Ai-Software-House.", "", "## Test del progetto", ""]
    if test_report and not test_report.get("skipped"):
        esito = "superati" if test_report.get("passed") else "falliti"
        lines += [f"- `{test_report.get('command')}`: **{esito}**", "", "```",
                  (test_report.get("output") or "")[-1500:], "```"]
    else:
        lines.append("Nessun comando di test configurato.")
    lines += ["", "## Report SonarCloud", ""]
    if sonar_report and not sonar_report.get("skipped"):
        lines += [
            f"- Quality Gate: **{sonar_report.get('quality_gate', 'n/d')}**",
            f"- Bug nel codice nuovo: {sonar_report.get('bugs', 'n/d')}",
            f"- Vulnerabilità nel codice nuovo: {sonar_report.get('vulnerabilities', 'n/d')}",
        ]
        if sonar_report.get("note"):
            lines.append(f"- Nota: {sonar_report['note']}")
        if sonar_report.get("dashboard"):
            lines.append(f"- [Cruscotto]({sonar_report['dashboard']})")
    else:
        lines.append("Report non disponibile.")
    lines += ["", "## Test visivi su iPhone", "", visual_report or "Test visivi non eseguiti.", "",
              "🤖 Generata dalla Ai-Software-House (Product_Manager, Developer_Agent, QA_Agent)"]
    return "\n".join(lines)


def _pr_body_with_order(summary: str, sonar_report: dict | None, test_report: dict | None,
                         visual_report: str | None, ordine: str | None, branch: str) -> str:
    """Corpo PR che inizia con la riga dell'ordine e del ramo, poi il corpo standard."""
    ordine_display = ordine or "non indicato"
    header = f"Ordine: {ordine_display} · ramo: {branch}"
    body = _pr_body(summary, sonar_report, test_report, visual_report)
    return header + "\n\n" + body


def _pr_body_sezioni(summary: str, sonar_report: dict | None, test_report: dict | None,
                     visual_report: str | None, ordine: str | None, branch: str) -> str:
    """Corpo PR con le sezioni fisse di testo_pr: Cosa cambia, Perché, Test (log corto ripiegabile)."""
    from tools import testo_pr
    esito = []
    if test_report and not test_report.get("skipped"):
        esito.append(f"- `{test_report.get('command')}`: **{'superati' if test_report.get('passed') else 'falliti'}**")
    else:
        esito.append("- Nessun comando di test configurato.")
    if sonar_report and not sonar_report.get("skipped"):
        esito.append(f"- SonarCloud: Quality Gate **{sonar_report.get('quality_gate', 'n/d')}**, "
                     f"bug {sonar_report.get('bugs', 'n/d')}, vulnerabilità {sonar_report.get('vulnerabilities', 'n/d')}"
                     + (f" ([cruscotto]({sonar_report['dashboard']}))" if sonar_report.get("dashboard") else ""))
    else:
        esito.append("- Report SonarCloud non disponibile.")
    esito.append(f"- Test visivi su iPhone: {visual_report or 'non eseguiti.'}")
    perche = f"Ordine della casa: {ordine or 'non indicato'} (ramo {branch})."
    log = (test_report or {}).get("output") or ""
    return ambiente_pulito.copri(  # S33: mai una password vera nel corpo di una richiesta
        testo_pr.corpo_pr(summary or "Modifiche generate dalla Ai-Software-House.", perche, "\n".join(esito), log))


def github_automation_tool(ctx: ToolContext, action: str, branch: str | None = None, files: list | None = None,
                           commit_message: str | None = None, title: str | None = None, summary: str = "",
                           sonar_report: dict | None = None, test_report: dict | None = None,
                           visual_report: str | None = None, base_sha: str | None = None,
                           sha: str | None = None, ready: bool = False, merged: str | None = None) -> dict:
    """create_branch | push_files | open_pull_request | wait_sonar_check sul repository del progetto."""
    try:
        repo = _github_repo(ctx)
        branch = branch or ctx.branch
        if action == "create_branch":
            return _create_branch(repo, ctx, branch, base_sha)
        if not branch:
            return {"ok": False, "error": "Nessun branch di sviluppo: esegui prima create_branch"}
        if action == "push_files":
            if not ctx.apply_patches:
                return {"ok": False, "skipped": "apply_patches è false in house-config.json"}
            return _push_files(repo, branch, files or [], commit_message or "Modifiche del Developer_Agent", merged=merged)
        if action == "open_pull_request":
            import os
            from tools import testo_pr
            ordine = os.environ.get("HOUSE_ORDINE")
            title = testo_pr.titolo_con_ordine(ordine, title or branch, branch, **({} if ordine else {"massimo": testo_pr.TITOLO_MAX}))  # senza nome ordine il titolo resta a 70
            if test_report and test_report.get("output"):
                test_report = {**test_report, "output": testo_pr.log_breve(test_report["output"])}
            visual_report = _rapporto_visivo(ctx, visual_report)
            body = _pr_body_sezioni(summary, sonar_report, test_report, visual_report, ordine, branch)
            from tools import pr_rifiuto
            rifiuto = pr_rifiuto.motivo_rifiuto(title, body)
            if rifiuto:
                return {"ok": False, "error": f"PR non pubblicata: {rifiuto}"}
            difetti = testo_pr.controlla_pr(title, body, pr_rifiuto.TITOLO_ASSOLUTO_MAX if ordine else testo_pr.TITOLO_MAX)
            if difetti and any("«Cosa cambia»" in d for d in difetti):
                # una sola riprova: «Cosa cambia» riscritta con la frase fissa in italiano, invece di chiudere la sessione
                fissa = testo_pr.cosa_breve("", ordine or branch)
                body = _pr_body_sezioni(fissa, sonar_report, test_report, visual_report, ordine, branch)
                difetti = testo_pr.controlla_pr(title, body, pr_rifiuto.TITOLO_ASSOLUTO_MAX if ordine else testo_pr.TITOLO_MAX)
            if difetti:
                return {"ok": False, "error": "PR non pubblicata, difetti: " + "; ".join(difetti)}
            existing = repo.get_pulls(state="open", head=f"{repo.owner.login}:{branch}")
            if existing.totalCount:
                pr = existing[0]
                pr.edit(body=body, **({"title": title} if title else {}))
            else:
                from tools import percorsi_ordini, tetto_pr
                tetto = tetto_pr.leggi_tetto(percorsi_ordini.cartella_ordini(HOUSE_DIR / "runs"))
                if pieno := tetto_pr.motivo_repo(repo, tetto):
                    return {"ok": False, "error": f"PR non aperta: {pieno}"}
                # Draft finché il QA non approva: SonarCloud la analizza, nessuno la unisce per sbaglio.
                pr = repo.create_pull(base=ramo_base.scelto(ctx.github.get("base_branch"), ctx.project_path) or repo.default_branch, head=branch,
                                      title=title or f"Ai-Software-House: {branch}", body=body, draft=True)
            if ready and pr.draft:
                pr.mark_ready_for_review()
            return {"ok": True, "url": pr.html_url, "number": pr.number}
        if action == "wait_sonar_check":
            if not sha:
                return {"ok": False, "error": "wait_sonar_check richiede lo sha del commit"}
            if controlli_pubblici.da_usare(ctx.github.get("repo")):
                return _wait_copia(ctx, branch)
            return _wait_sonar_check(repo, sha, int(ctx.sonar.get("wait_seconds", 600)),
                                     int(ctx.sonar.get("poll_seconds", 20)),
                                     ctx.sonar.get("check_name") or "SonarCloud Code Analysis")
        return {"ok": False, "error": f"Azione sconosciuta: {action}"}
    except Exception as err:  # noqa: BLE001
        return {"ok": False, "error": f"{type(err).__name__}: {err}"}


# =======================================================================================
# JSON Schema (formato OpenAI function calling)
# =======================================================================================

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "test_code_quality_sonar",
            "description": "Legge da SonarCloud lo stato del Quality Gate, i bug e le vulnerabilità del codice "
                           "nuovo della Pull Request della sessione. passed=false blocca il ciclo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "branch": {"type": "string", "description": "Ramo da leggere quando non c'è una PR."},
                    "pull_request": {"type": "integer", "description": "Numero della PR; se omesso quella della sessione."},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "interactive_mobile_test",
            "description": "Avvia l'app del progetto sul simulatore iPhone, scatta uno screenshot con una griglia "
                           "di coordinate X,Y in punti e restituisce gli elementi visibili con le loro coordinate "
                           "e l'analisi visiva della schermata.",
            "parameters": {
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "Cosa verificare in questa schermata."},
                    "restart": {"type": "boolean", "description": "Riavvia l'app da zero.", "default": False},
                    "skip_setup": {"type": "boolean", "default": False,
                                   "description": "Riapre la pagina senza lo script di preparazione, per "
                                                  "provare la schermata che salta (skipped_screen)."},
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mobile_action_execute",
            "description": "Esegue un'azione reale sul simulatore usando le coordinate della griglia o degli "
                           "elementi, poi restituisce l'analisi della nuova schermata.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["tap", "swipe", "type"]},
                    "x": {"type": "number", "description": "X in punti (tap, inizio swipe, campo da compilare)."},
                    "y": {"type": "number", "description": "Y in punti."},
                    "to_x": {"type": "number", "description": "X di arrivo dello swipe."},
                    "to_y": {"type": "number", "description": "Y di arrivo dello swipe."},
                    "direction": {"type": "string", "enum": ["up", "down", "left", "right"],
                                  "description": "Swipe senza coordinate di arrivo. 'up' scorre la pagina in giù."},
                    "text": {"type": "string", "description": "Testo da scrivere (action=type)."},
                    "duration_ms": {"type": "integer", "minimum": 50, "maximum": 5000, "default": 400},
                    "goal": {"type": "string", "description": "Cosa controllare dopo l'azione."},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        },
    },
]

TOOLS = {
    "test_code_quality_sonar": test_code_quality_sonar,
    "interactive_mobile_test": interactive_mobile_test,
    "mobile_action_execute": mobile_action_execute,
}


def schemas(*names: str) -> list[dict]:
    """Sottoinsieme degli schema da dare al modello (tutti se non si indicano nomi)."""
    name_set: set[str] | None = set(names) if names else None
    return [s for s in TOOL_SCHEMAS if not name_set or s["function"]["name"] in name_set]  # type: ignore[index]


# Gli attrezzi che il collaudatore del telefono riceve (orchestrator.mobile_inspection): gli unici eseguibili
# se chi chiama non dice altro. github_automation_tool non sta in TOOLS: lo chiama solo il codice della casa.
ATTREZZI_TELEFONO = ("interactive_mobile_test", "mobile_action_execute")
SOLO_CASA = frozenset({"github_automation_tool"})
_TIPI: dict[str, Any] = {"string": str, "boolean": bool, "integer": int, "number": (int, float)}


def _parametri(name: str) -> dict | None:
    """Lo schema degli argomenti dell'attrezzo, None se non ne ha uno."""
    return next((s["function"]["parameters"] for s in TOOL_SCHEMAS if s["function"]["name"] == name), None)  # type: ignore[index]


def _difetto_valore(chiave: str, valore: Any, regola: dict) -> str | None:
    """Cosa non va in un argomento rispetto alla sua regola nello schema, None se va bene."""
    tipo = regola.get("type")
    if valore is None:  # i modelli mandano null per i campi facoltativi: vale come «non dato», come prima
        return None
    if tipo in _TIPI and (not isinstance(valore, _TIPI[tipo]) or (isinstance(valore, bool) and tipo != "boolean")):
        return f"{chiave} deve essere di tipo {tipo}"
    if "enum" in regola and valore not in regola["enum"]:
        return f"{chiave} deve essere uno tra {regola['enum']}"
    if not regola.get("minimum", valore) <= valore <= regola.get("maximum", valore):
        return f"{chiave} fuori misura"
    return None


def _difetto_argomenti(args: dict, schema: dict) -> str | None:
    """Controlla gli argomenti con lo schema: campi in più, obbligatori mancanti, tipo, elenco e misura."""
    regole = schema.get("properties", {})
    if schema.get("additionalProperties") is False and (in_piu := sorted(set(args) - set(regole))):
        return "campi non previsti: " + ", ".join(in_piu)
    if mancanti := [k for k in schema.get("required", []) if args.get(k) is None]:
        return "campi obbligatori mancanti: " + ", ".join(mancanti)
    return next((d for k, v in args.items() if (d := _difetto_valore(k, v, regole.get(k, {})))), None)


def execute_tool(name: str, arguments: str | dict, ctx: ToolContext,
                 permessi: Iterable[str] = ATTREZZI_TELEFONO) -> dict:
    """Esegue la chiamata di un tool chiesta dal modello, solo se è tra i permessi e con argomenti giusti."""
    schema = _parametri(name)
    if name in SOLO_CASA or name not in set(permessi) or name not in TOOLS or schema is None:
        return {"ok": False, "error": f"attrezzo non permesso: {name}"}
    try:
        args = json.loads(arguments or "{}") if isinstance(arguments, str) else dict(arguments)
    except json.JSONDecodeError as err:
        return {"ok": False, "error": f"Argomenti non validi per {name}: JSON rotto ({err})"}
    if not isinstance(args, dict):
        return {"ok": False, "error": "Gli argomenti devono essere un oggetto JSON"}
    if difetto := _difetto_argomenti(args, schema):
        return {"ok": False, "error": f"Argomenti non validi per {name}: {difetto}"}
    try:
        func: Any = TOOLS[name]
        return func(ctx, **args)  # type: ignore[operator]
    except TypeError as err:  # argomenti che lo schema ammette ma la funzione no
        return {"ok": False, "error": f"Argomenti non validi per {name}: {err}"}
