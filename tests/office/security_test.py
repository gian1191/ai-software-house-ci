"""Test di sicurezza per office.js - validazione protezione SSRF/XSS in showScreenshot."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Aggiungi la root del progetto al path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Template JavaScript per i test con jsdom
JS_TEST_TEMPLATE = r'''
const { JSDOM } = require("jsdom");

// Configura DOM minimo richiesto da showScreenshot
const dom = new JSDOM(`<!DOCTYPE html>
<html>
  <body>
    <img id="shot" />
    <div id="noshot" style="display: none;"></div>
    <span id="shot-info"></span>
    <div id="qa-screen"></div>
  </body>
</html>`, {
  url: "http://localhost:8080/",
  pretendToBeVisual: true,
  runScripts: "outside-only"
});

global.window = dom.window;
global.document = dom.window.document;
global.location = dom.window.location;
global.Node = dom.window.Node;
global.Element = dom.window.Element;
global.HTMLElement = dom.window.HTMLElement;
global.HTMLImageElement = dom.window.HTMLImageElement;

// Helper $ come in office.js
const $ = (id) => document.getElementById(id);

// Copia della funzione showScreenshot da office.js (estratta per test)
function showScreenshot(info) {
  const img = $("shot");
  if (!info) {
    img.hidden = true; img.removeAttribute("src");
    $("noshot").hidden = false; $("shot-info").textContent = "";
    return;
  }
  const session = info.session;
  const mtime = info.mtime;
  if (!session) {
    img.hidden = true;
    $("noshot").style.display = "";
    return;
  }
  const url = `/shot/${encodeURIComponent(session)}?v=${encodeURIComponent(String(mtime))}`;
  if (img.getAttribute("src") === url) return;
  img.src = url;
  img.hidden = false;
  $("noshot").hidden = true;
  $("shot-info").textContent = `${session} · ${clock(mtime)}`;
  const box = $("qa-screen");
  box.classList.remove("flash"); void box.offsetWidth; box.classList.add("flash");
}

// Mock clock function
function clock(ts) {
  return new Date(ts).toLocaleTimeString();
}
    return;
  }
  img.src = url;
  img.hidden = false;
  $("noshot").hidden = true;
  $("shot-info").textContent = `${info.session} · ${info.mtime || 0}`;
  const box = $("qa-screen");
  box.classList.remove("flash"); void box.offsetWidth; box.classList.add("flash");
}

// Esegue i test e restituisce risultati
const results = [];

function assertEqual(actual, expected, msg) {
  if (actual !== expected) {
    throw new Error(`${msg}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
}

function runTest(name, fn) {
  try {
    fn();
    results.push({ name, pass: true });
  } catch (e) {
    results.push({ name, pass: false, error: e.message });
  }
}

// Reset DOM prima di ogni test
function resetDOM() {
  $("shot").hidden = false;
  $("shot").removeAttribute("src");
  $("noshot").hidden = true;
  $("noshot").style.display = "none";
  $("shot-info").textContent = "";
  $("qa-screen").className = "";
}

// Test 1: URL relativo valido
runTest("relative_url_valid", () => {
  resetDOM();
  showScreenshot({ url: "/shots/abc.png", session: "test", mtime: 123 });
  assertEqual($("shot").hidden, false, "img should be visible");
  assertEqual($("shot").getAttribute("src"), "/shots/abc.png", "src should be set");
  assertEqual($("noshot").hidden, true, "noshot should be hidden");
});

// Test 2: URL same-origin
runTest("same_origin_url", () => {
  resetDOM();
  showScreenshot({ url: "http://localhost:8080/shots/abc.png", session: "test", mtime: 123 });
  assertEqual($("shot").hidden, false, "img should be visible");
  assertEqual($("shot").getAttribute("src"), "http://localhost:8080/shots/abc.png", "src should be set");
  assertEqual($("noshot").hidden, true, "noshot should be hidden");
});

// Test 3: URL cross-origin
runTest("cross_origin_url", () => {
  resetDOM();
  showScreenshot({ url: "https://evil.com/shot.png", session: "test", mtime: 123 });
  assertEqual($("shot").hidden, true, "img should be hidden");
  assertEqual($("shot").getAttribute("src"), null, "src should not be set");
  assertEqual($("noshot").style.display, "", "noshot should be visible (display='')");
});

// Test 4: URL protocol-relative (//evil.com)
runTest("protocol_relative_url", () => {
  resetDOM();
  showScreenshot({ url: "//evil.com/shot.png", session: "test", mtime: 123 });
  assertEqual($("shot").hidden, true, "img should be hidden");
  assertEqual($("shot").getAttribute("src"), null, "src should not be set");
  assertEqual($("noshot").style.display, "", "noshot should be visible (display='')");
});

// Test 5: info null/undefined
runTest("info_null", () => {
  resetDOM();
  $("shot").hidden = false; // assicura stato iniziale visibile
  $("noshot").hidden = true;
  showScreenshot(null);
  assertEqual($("shot").hidden, true, "img should be hidden");
  assertEqual($("shot").getAttribute("src"), null, "src should be removed");
  assertEqual($("noshot").hidden, false, "noshot should be visible");
});

runTest("info_undefined", () => {
  resetDOM();
  $("shot").hidden = false;
  $("noshot").hidden = true;
  showScreenshot(undefined);
  assertEqual($("shot").hidden, true, "img should be hidden");
  assertEqual($("noshot").hidden, false, "noshot should be visible");
});

// Output risultati come JSON
console.log("RESULTS_JSON:" + JSON.stringify(results));
'''

class OfficeSecurityTest(unittest.TestCase):
    """Test per la validazione URL in showScreenshot (protezione SSRF/XSS)."""

    @classmethod
    def setUpClass(cls):
        """Verifica che Node.js e jsdom siano disponibili."""
        try:
            # Verifica Node.js
            result = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode != 0:
                raise unittest.SkipTest("Node.js non disponibile")
            
            # Verifica jsdom
            result = subprocess.run(
                ["node", "-e", "require('jsdom')"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                raise unittest.SkipTest("jsdom non installato (npm install jsdom)")
        except FileNotFoundError:
            raise unittest.SkipTest("Node.js non trovato nel PATH")
        except subprocess.TimeoutExpired:
            raise unittest.SkipTest("Timeout verifica Node.js/jsdom")

    def run_js_test(self, test_name):
        """Esegue il template JS e verifica che un test specifico passi."""
        # Crea file temporaneo con il codice JS
        with tempfile.NamedTemporaryFile(mode='w', suffix='.js', delete=False) as f:
            f.write(JS_TEST_TEMPLATE)
            js_file = f.name
        
        try:
            result = subprocess.run(
                ["node", js_file],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=PROJECT_ROOT
            )
        finally:
            Path(js_file).unlink(missing_ok=True)
        
        self.assertEqual(result.returncode, 0, f"Node.js fallito: {result.stderr}")
        
        # Estrae i risultati JSON dall'output
        output = result.stdout
        json_start = output.find("RESULTS_JSON:")
        self.assertNotEqual(json_start, -1, "Output JSON non trovato")
        
        json_str = output[json_start + len("RESULTS_JSON:"):]
        results = json.loads(json_str)
        
        # Trova il test specifico
        test_result = next((r for r in results if r["name"] == test_name), None)
        self.assertIsNotNone(test_result, f"Test {test_name} non trovato nei risultati")
        
        if not test_result["pass"]:
            self.fail(f"Test {test_name} fallito: {test_result.get('error', 'unknown error')}")
        
        return test_result

    def test_relative_url_valid(self):
        """URL relativo valido (/shots/abc.png) → immagine visibile, noshot nascosto."""
        self.run_js_test("relative_url_valid")

    def test_same_origin_url(self):
        """URL same-origin (http://localhost:8080/...) → immagine visibile."""
        self.run_js_test("same_origin_url")

    def test_cross_origin_url(self):
        """URL cross-origin (https://evil.com/...) → img.hidden=true, noshot visibile."""
        self.run_js_test("cross_origin_url")

    def test_protocol_relative_url(self):
        """URL protocol-relative (//evil.com/...) → bloccato come cross-origin."""
        self.run_js_test("protocol_relative_url")

    def test_info_null(self):
        """info=null → comportamento invariato (img hidden, noshot visibile)."""
        self.run_js_test("info_null")

    def test_info_undefined(self):
        """info=undefined → comportamento invariato."""
        self.run_js_test("info_undefined")


if __name__ == "__main__":
    unittest.main()
