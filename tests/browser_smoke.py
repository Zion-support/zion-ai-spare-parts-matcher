"""Exercise the static guide in Chrome with no calls to production."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import threading
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://ziontechgroup.com"
APP = "/zion-ai-spare-parts-matcher/"
LOCALES = {
    "en": ("en", "index.html"),
    "pt": ("pt-BR", "index-pt-br.html"),
    "es": ("es", "index-es.html"),
    "fr": ("fr", "index-fr.html"),
    "de": ("de", "index-de.html"),
}
LOCAL_ASSETS = {"/", "/styles.css", *("/" + filename for _, filename in LOCALES.values())}
QUOTE_SUFFIX = {"en": "", "pt": "-pt-br", "es": "-es", "fr": "-fr", "de": "-de"}
PRODUCT_CONTRACTS = {
    "en": [
        "https://ziontechgroup.com/quote-builder-ai/#calculator",
        "Quote Builder: manual cost scenario",
        "Fictional case: 2 spares are required, but the supplier confirms only 1 at USD 200. Record USD 200 as the confirmed partial cost, not the total; the second unit’s price and availability remain pending. The local calculator does not import the bill of materials, check stock, generate or approve a quote, or authorize a purchase. Do not enter an unknown cost as zero."
    ],
    "pt": [
        "https://ziontechgroup.com/quote-builder-ai/pt/#calculator",
        "Gerador de propostas: cenário manual de custos",
        "Caso fictício: são necessárias 2 peças, mas o fornecedor confirma apenas 1 a US$ 200. Registre US$ 200 como custo parcial confirmado, não como total; o preço e a disponibilidade da segunda peça seguem pendentes. A calculadora local não importa a lista de materiais, consulta estoque, gera ou aprova propostas nem autoriza compras. Não informe custo desconhecido como zero."
    ],
    "es": [
        "https://ziontechgroup.com/quote-builder-ai/es/#calculator",
        "Generador de propuestas: escenario manual de costes",
        "Caso ficticio: se necesitan 2 repuestos, pero el proveedor confirma solo 1 a 200 USD. Registre 200 USD como coste parcial confirmado, no como total; el precio y la disponibilidad de la segunda unidad siguen pendientes. La calculadora local no importa la lista de materiales, consulta existencias, genera ni aprueba ofertas ni autoriza compras. No indique un coste desconocido como cero."
    ],
    "fr": [
        "https://ziontechgroup.com/quote-builder-ai/fr/#calculator",
        "Calculateur de devis : scénario manuel de coûts",
        "Cas fictif : 2 pièces sont nécessaires, mais le fournisseur n’en confirme qu’une à 200 USD. Consignez 200 USD comme coût partiel confirmé, et non comme total ; le prix et la disponibilité de la seconde pièce restent à confirmer. Le calculateur local n’importe pas la nomenclature, ne vérifie pas les stocks, ne génère ni n’approuve de devis et n’autorise pas d’achat. Ne saisissez pas un coût inconnu comme zéro."
    ],
    "de": [
        "https://ziontechgroup.com/quote-builder-ai/de/#calculator",
        "Angebotsrechner: manuelles Kostenszenario",
        "Fiktiver Fall: 2 Ersatzteile werden benötigt, doch der Lieferant bestätigt nur 1 Stück für 200 USD. Erfassen Sie 200 USD als bestätigte Teilkosten, nicht als Gesamtbetrag; Preis und Verfügbarkeit des zweiten Teils sind offen. Der lokale Rechner importiert keine Stückliste, prüft keinen Bestand, erstellt oder genehmigt kein Angebot und erteilt keine Kauffreigabe. Geben Sie unbekannte Kosten nicht als null ein."
    ]
}
PRODUCT = "{product}"
CURRENCY = {"en": "USD", "pt": "BRL", "es": "USD", "fr": "EUR", "de": "EUR"}
ORIGINAL_NON_DISCOVERY = [
    "/en/plans/", "{warranty}", "{quote}", "{scope}", "/", "{dispatch}",
    PRODUCT, "{rfp}", "/zion-network/", "/privacy/",
]


PLAN_LABELS = {
    "en": "See plans", "pt": "Ver planos", "es": "Ver planes (en inglés)",
    "fr": "Voir les offres (en anglais)", "de": "Tarife ansehen (auf Englisch)",
}


def plan_path(code):
    return "/plans/" if code == "pt" else "/en/plans/"


def plan_language(code):
    return "pt-BR" if code == "pt" else "en"


PROCUREMENT_CONTRACTS = {
    "en": [
        "https://ziontechgroup.com/ai-procurement-copilot/#scope-example",
        "Compare supplier offers with the same scope"
    ],
    "pt": [
        "https://ziontechgroup.com/ai-procurement-copilot/index-pt-br.html#scope-example",
        "Compare propostas de fornecedores com o mesmo escopo"
    ],
    "es": [
        "https://ziontechgroup.com/ai-procurement-copilot/index-es.html#scope-example",
        "Compare las ofertas de proveedores con el mismo alcance"
    ],
    "fr": [
        "https://ziontechgroup.com/ai-procurement-copilot/index-fr.html#scope-example",
        "Comparez les offres de fournisseurs à périmètre identique"
    ],
    "de": [
        "https://ziontechgroup.com/ai-procurement-copilot/index-de.html#scope-example",
        "Lieferantenangebote mit demselben Leistungsumfang vergleichen"
    ]
}


WARRANTY_CONTRACTS = {
    "en": [
        "https://ziontechgroup.com/warranty-lens/#warranty-example",
        "Review the fictional warranty evidence checklist",
        "Written warranty terms do not establish component compatibility or authorize return or purchase."
    ],
    "pt": [
        "https://ziontechgroup.com/warranty-lens/index-pt-br.html#warranty-example",
        "Consulte o checklist fictício de evidências de garantia",
        "Os termos de garantia por escrito não comprovam a compatibilidade da peça nem autorizam devolução ou compra."
    ],
    "es": [
        "https://ziontechgroup.com/warranty-lens/index-es.html#warranty-example",
        "Revise la lista ficticia de evidencias de garantía",
        "Los términos de garantía por escrito no demuestran la compatibilidad de la pieza ni autorizan su devolución o compra."
    ],
    "fr": [
        "https://ziontechgroup.com/warranty-lens/index-fr.html#warranty-example",
        "Consultez la liste fictive des preuves de garantie",
        "Les conditions de garantie écrites ne prouvent pas la compatibilité de la pièce et n’autorisent ni son retour ni son achat."
    ],
    "de": [
        "https://ziontechgroup.com/warranty-lens/index-de.html#warranty-example",
        "Fiktive Checkliste für Garantienachweise ansehen",
        "Schriftliche Garantiebedingungen belegen weder die Kompatibilität des Teils noch die Freigabe zur Rückgabe oder zum Kauf."
    ]
}


RFP_CONTRACTS = {
    "en": [
        "https://ziontechgroup.com/zion-ai-rfp-responder/#demo",
        "RFP Responder: fictional outline demo",
        "Organize fictional or anonymized requirements for human review. The demo does not confirm eligibility or compliance, quote a price or submit bids."
    ],
    "pt": [
        "https://ziontechgroup.com/zion-ai-rfp-responder/index-pt-br.html#demo",
        "Assistente de RFQs e editais: rascunho fictício",
        "Organize requisitos fictícios ou anonimizados para revisão humana. A demonstração não confirma habilitação ou conformidade, não cota preço nem envia propostas."
    ],
    "es": [
        "https://ziontechgroup.com/zion-ai-rfp-responder/index-es.html#demo",
        "Asistente de licitaciones: borrador ficticio",
        "Organice requisitos ficticios o anonimizados para revisión humana. La demostración no confirma elegibilidad ni cumplimiento, no cotiza precios ni presenta ofertas."
    ],
    "fr": [
        "https://ziontechgroup.com/zion-ai-rfp-responder/index-fr.html#demo",
        "Assistant d’appels d’offres : ébauche fictive",
        "Organisez des exigences fictives ou anonymisées pour une revue humaine. La démonstration ne confirme ni l’éligibilité ni la conformité, ne chiffre aucune offre et ne soumet aucune candidature."
    ],
    "de": [
        "https://ziontechgroup.com/zion-ai-rfp-responder/index-de.html#demo",
        "Ausschreibungsassistent: fiktiver Entwurf",
        "Strukturieren Sie fiktive oder anonymisierte Anforderungen zur menschlichen Prüfung. Die Demo bestätigt weder Teilnahmeberechtigung noch Konformität, erstellt kein Preisangebot und reicht kein Angebot ein."
    ]
}


DISPATCH_CONTRACTS = {
    "en": [
        "https://ziontechgroup.com/smart-dispatch-optimizer/#dispatch-example",
        "Field dispatch: fictional qualification example",
        "Compare documented qualifications and written availability before proposing a visit. This example does not match technicians automatically, track parts, route, book or dispatch."
    ],
    "pt": [
        "https://ziontechgroup.com/smart-dispatch-optimizer/index-pt-br.html#dispatch-example",
        "Despacho de campo: exemplo fictício de qualificação",
        "Compare qualificações documentadas e disponibilidade por escrito antes de propor uma visita. O exemplo não seleciona técnicos automaticamente, não rastreia peças, não roteiriza, não reserva nem envia técnicos."
    ],
    "es": [
        "https://ziontechgroup.com/smart-dispatch-optimizer/index-es.html#dispatch-example",
        "Despacho de técnicos: ejemplo ficticio de cualificación",
        "Compare las cualificaciones documentadas y la disponibilidad por escrito antes de proponer una visita. El ejemplo no selecciona técnicos automáticamente, no rastrea piezas, no planifica rutas, no reserva ni envía técnicos."
    ],
    "fr": [
        "https://ziontechgroup.com/smart-dispatch-optimizer/index-fr.html#dispatch-example",
        "Planification d’interventions : exemple fictif de qualification",
        "Comparez les qualifications documentées et la disponibilité confirmée par écrit avant de proposer une intervention. Cet exemple ne sélectionne pas automatiquement les techniciens, ne suit pas les pièces, ne calcule pas d’itinéraires, ne réserve ni n’envoie de technicien."
    ],
    "de": [
        "https://ziontechgroup.com/smart-dispatch-optimizer/index-de.html#dispatch-example",
        "Einsatzplanung: fiktives Qualifikationsbeispiel",
        "Vergleichen Sie dokumentierte Qualifikationen und schriftlich bestätigte Verfügbarkeit, bevor Sie einen Einsatz vorschlagen. Das Beispiel wählt Techniker nicht automatisch aus, verfolgt keine Teile, plant keine Routen und bucht oder entsendet niemanden."
    ]
}


def dispatch_example(code):
    return DISPATCH_CONTRACTS[code][0]


def rfp_demo(code):
    return RFP_CONTRACTS[code][0]


def warranty_example(code):
    return WARRANTY_CONTRACTS[code][0]


def procurement_example(code):
    return PROCUREMENT_CONTRACTS[code][0]


def quote_example(code):
    return f"{ORIGIN}/zion-app-network/field-quote-readiness-2026{QUOTE_SUFFIX[code]}.html#quote-cost-evidence-example"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class LocaleBrowserTest(unittest.TestCase):
    def test_plans_language_contract(self):
        for code, (_, filename) in LOCALES.items():
            with self.subTest(locale=code):
                html = (ROOT / filename).read_text()
                links = re.findall(r'<a class="cta alt" href="([^"]+)"([^>]*)>([^<]+)</a>', html)
                attrs = '' if code == 'en' else ' hreflang="' + plan_language(code) + '"'
                self.assertEqual(links, [(ORIGIN + plan_path(code), attrs, PLAN_LABELS[code])])

    def test_native_warranty_evidence_contract(self):
        readme = (ROOT / "README.md").read_text()
        self.assertIn("not automated compatibility matching", readme)
        self.assertNotIn("Discovery call:", readme)
        for code, (language, filename) in LOCALES.items():
            with self.subTest(locale=code):
                html = (ROOT / filename).read_text()
                destination, label, note = WARRANTY_CONTRACTS[code]
                self.assertIn(destination, readme)
                link = f'<a id="warranty-evidence-link" href="{destination}" hreflang="{language}">{label}</a>. {note}'
                self.assertEqual(html.count(link), 1)
                card = re.search(r'<article class="card">[^\n]*id="warranty-evidence-link"[^\n]*</article>', html)
                self.assertIsNotNone(card)
                self.assertTrue(card.group(0).startswith('<article class="card"><h3>'))
                self.assertLess(html.index('id="warranty-evidence-link"'), html.index('id="quote-cost-guide"'))

    def test_native_dispatch_example_contract(self):
        pattern = r'<article class="card"><h3><a id="dispatch-example-link" href="([^"]+)" hreflang="([^"]+)">([^<]+)</a></h3><p>([^<]+)</p></article>'
        readme = (ROOT / "README.md").read_text()
        for code, (language, filename) in LOCALES.items():
            with self.subTest(locale=code):
                html = (ROOT / filename).read_text()
                destination, label, note = DISPATCH_CONTRACTS[code]
                expected = [(destination, language, label, note)]
                self.assertEqual(re.findall(pattern, html), expected)
                self.assertEqual(html.count('id="dispatch-example-link"'), 1)
                cards = re.findall(r'<article class="card">[^\n]*</article>', html.split('<section class="net"', 1)[1])
                self.assertEqual(len(cards), 6)
                self.assertIn('id="dispatch-example-link"', cards[1])
                self.assertIn(destination, readme)
                self.assertNotEqual(re.findall(pattern, html.replace(destination, ORIGIN + "/zion-ai-field-dispatch/")), expected)
                self.assertNotEqual(re.findall(pattern, html.replace(note, "Automatic dispatch and live parts tracking.")), expected)

    def test_native_rfp_demo_contract(self):
        pattern = r'<article class="card"><h3><a id="rfp-demo-link" href="([^"]+)" hreflang="([^"]+)">([^<]+)</a></h3><p>([^<]+)</p></article>'
        readme = (ROOT / "README.md").read_text()
        for code, (language, filename) in LOCALES.items():
            with self.subTest(locale=code):
                html = (ROOT / filename).read_text()
                destination, label, note = RFP_CONTRACTS[code]
                expected = [(destination, language, label, note)]
                self.assertEqual(re.findall(pattern, html), expected)
                self.assertEqual(html.count('id="rfp-demo-link"'), 1)
                net = html.split('<section class="net"', 1)[1]
                cards = re.findall(r'<article class="card">[^\n]*</article>', net)
                self.assertEqual(len(cards), 6)
                self.assertIn('id="rfp-demo-link"', cards[3])
                self.assertIn(destination, readme)
                stale_url = html.replace(destination, ORIGIN + "/zion-ai-rfp-responder/")
                stale_copy = html.replace(note, "Guaranteed compliant bid submission.")
                self.assertNotEqual(re.findall(pattern, stale_url), expected)
                self.assertNotEqual(re.findall(pattern, stale_copy), expected)
                print(f'Native RFP demo contract and stale claim/URL rejection: {language}')

    def test_native_quote_product_contract(self):
        pattern = r'<article class="card"><h3><a id="quote-builder-product" href="([^"]+)" hreflang="([^"]+)">([^<]+)</a></h3><p>([^<]+)</p></article>'
        readme = (ROOT / "README.md").read_text()
        for code, (language, filename) in LOCALES.items():
            with self.subTest(locale=code):
                html = (ROOT / filename).read_text()
                destination, label, note = PRODUCT_CONTRACTS[code]
                expected = [(destination, language, label, note)]
                self.assertEqual(re.findall(pattern, html), expected)
                self.assertEqual(html.count('id="quote-builder-product"'), 1)
                cards = re.findall(r'<article class="card">[^\n]*</article>', html.split('<section class="net"', 1)[1])
                self.assertEqual(len(cards), 6)
                self.assertIn('id="quote-builder-product"', cards[2])
                self.assertIn(destination, readme)
                self.assertNotEqual(re.findall(pattern, html.replace(destination, ORIGIN + "/zion-ai-quote-builder/")), expected)
                self.assertNotEqual(re.findall(pattern, html.replace(note, "Automatic client-ready quote.")), expected)
                self.assertNotEqual(re.findall(pattern, html.replace('id="quote-builder-product"', 'data-id="quote-builder-product"')), expected)
                print(f'Native quote calculator and stale claim/URL/attribute rejection: {language}')
    
    def test_procurement_scope_contract(self):
        for code, (language, filename) in LOCALES.items():
            with self.subTest(locale=code):
                html = (ROOT / filename).read_text()
                links = re.findall(r'<a id="procurement-scope-link" href="([^"]+)" hreflang="([^"]+)">([^<]+)</a>', html)
                destination, label = PROCUREMENT_CONTRACTS[code]
                self.assertEqual(links, [(destination, language, label)])
                card = re.search(r'<article class="card">[^\n]*id="quote-cost-guide"[^\n]*</article>', html)
                self.assertIsNotNone(card)
                self.assertLess(card.group(0).index('id="quote-cost-guide"'), card.group(0).index('id="procurement-scope-link"'))
                self.assertEqual(html.count('id="procurement-scope-link"'), 1)
                print(f'Native procurement scope contract: {language}')

    def test_keyboard_locale_paths_and_reflow(self):
        handler = partial(QuietHandler, directory=str(ROOT))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            server_thread = threading.Thread(target=server.serve_forever, daemon=True)
            server_thread.start()
            local = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel="chrome")
                    try:
                        for width in (390, 1280):
                            with self.subTest(width=width):
                                self.check_viewport(browser, local, width)
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server_thread.join(timeout=5)

    def check_viewport(self, browser, local, width):
        external_requests = []

        def intercept(route):
            url = route.request.url
            path = urlsplit(url).path
            if url.startswith(local + "/") and path in LOCAL_ASSETS:
                route.continue_()
            elif route.request.is_navigation_request() and url.startswith(ORIGIN + "/"):
                external_requests.append(url.split("#", 1)[0])
                if route.request.method == "GET" and url.split("#", 1)[0] in {v[0].split("#", 1)[0] for v in WARRANTY_CONTRACTS.values()}:
                    key = next(key for key, v in WARRANTY_CONTRACTS.items() if v[0].split("#", 1)[0] == url.split("#", 1)[0])
                    lang = LOCALES[key][0]
                    canonical = url.split("#", 1)[0]
                    route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="{lang}"><head><link rel="canonical" href="{canonical}"></head><main><h2 id="warranty-example" tabindex="-1">Warranty evidence fixture</h2></main></html>')
                elif url.split("#", 1)[0] in {v[0].split("#", 1)[0] for v in PROCUREMENT_CONTRACTS.values()}:
                    key = next(key for key, v in PROCUREMENT_CONTRACTS.items() if v[0].split("#", 1)[0] == url.split("#", 1)[0])
                    lang = LOCALES[key][0]
                    canonical = url.split("#", 1)[0]
                    route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="{lang}"><head><link rel="canonical" href="{canonical}"></head><main><h2 id="scope-example" tabindex="-1">Procurement scope fixture</h2></main></html>')
                elif route.request.method == "GET" and url.split("#", 1)[0] in {v[0].split("#", 1)[0] for v in RFP_CONTRACTS.values()}:
                    key = next(key for key, v in RFP_CONTRACTS.items() if v[0].split("#", 1)[0] == url.split("#", 1)[0])
                    lang = LOCALES[key][0]
                    canonical = url.split("#", 1)[0]
                    route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="{lang}"><head><link rel="canonical" href="{canonical}"></head><main><section id="demo" tabindex="-1"><h2>Fictional requirements demo fixture</h2><label for="p">Sample requirements</label><textarea id="p"></textarea><button type="button">Generate outline</button><div id="o" style="display:none"></div></section></main></html>')
                elif route.request.method == "GET" and url.split("#", 1)[0] in {v[0].split("#", 1)[0] for v in DISPATCH_CONTRACTS.values()}:
                    key = next(key for key, v in DISPATCH_CONTRACTS.items() if v[0].split("#", 1)[0] == url.split("#", 1)[0])
                    lang = LOCALES[key][0]
                    canonical = url.split("#", 1)[0]
                    route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="{lang}"><head><link rel="canonical" href="{canonical}"></head><main><h2 id="dispatch-example" tabindex="-1">Manual qualification fixture</h2><p>20 / 45; written acceptance, matching PO, separate Zion release.</p></main></html>')
                elif route.request.method == "GET" and url.split("#", 1)[0] in {v[0].split("#", 1)[0] for v in PRODUCT_CONTRACTS.values()}:
                    key = next(key for key, v in PRODUCT_CONTRACTS.items() if v[0].split("#", 1)[0] == url.split("#", 1)[0])
                    lang = LOCALES[key][0]
                    canonical = url.split("#", 1)[0]
                    fields = "".join(f'<input id="{name}" type="text" value="">' for name in ("supplier", "labor", "equipment", "tax", "travel", "freight", "import", "other"))
                    route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="{lang}"><head><link rel="canonical" href="{canonical}"></head><main><section id="calculator" tabindex="-1"><form><select id="currency"><option>{CURRENCY[key]}</option></select>{fields}<input id="markup" value="40"><input id="reviewed" type="checkbox"></form></section></main></html>')
                elif path in ("/plans/", "/en/plans/"):
                    lang = "pt-BR" if path == "/plans/" else "en"
                    route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="{lang}"><head><link rel="canonical" href="{ORIGIN + path}"></head><main><h1>Plans fixture</h1></main></html>')
                else:
                    route.fulfill(content_type="text/html", body="<title>Local destination fixture</title>")
            else:
                route.abort()

        context = browser.new_context(
            viewport={"width": width, "height": 844}, service_workers="block",
        )
        context.route("**/*", intercept)
        page = context.new_page()
        page.set_default_timeout(8000)
        try:
            for code, (language, filename) in LOCALES.items():
                with self.subTest(width=width, locale=code):
                    start = local + ("/" if code == "en" else f"/{filename}")
                    response = page.goto(start)
                    self.assertIsNotNone(response)
                    self.assertEqual(response.status, 200)
                    self.check_page(page, code, language, filename, width)
                    page.keyboard.press("Tab")
                    expect(page.locator(":focus")).to_have_attribute("href", "#guide")
                    page.keyboard.press("Enter")
                    expect(page.locator("#guide")).to_be_focused()
                    self.assertEqual(page.url, start + "#guide")

                    page.keyboard.press("Tab")
                    warranty_link = page.locator("#warranty-evidence-link")
                    expect(warranty_link).to_be_focused()
                    expect(warranty_link).to_have_attribute("href", warranty_example(code))
                    expect(warranty_link).to_have_attribute("hreflang", language)
                    self.assertEqual(warranty_link.inner_text(), WARRANTY_CONTRACTS[code][1])
                    self.assertEqual(warranty_link.evaluate("(a) => getComputedStyle(a).outlineStyle"), "solid")
                    page.keyboard.press("Enter")
                    page.wait_for_url(warranty_example(code), wait_until="domcontentloaded")
                    expect(page.locator("#warranty-example")).to_be_focused()
                    expect(page.locator("html")).to_have_attribute("lang", language)
                    expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", warranty_example(code).split("#", 1)[0])
                    self.assertEqual(external_requests[-1], warranty_example(code).split("#", 1)[0])
                    page.go_back()
                    expect(warranty_link).to_have_attribute("href", warranty_example(code))
                    print(f"Native warranty evidence Tab/Enter/Back destination: {language} at {width}px")

                    page.goto(start)
                    page.keyboard.press("Tab")
                    expect(page.locator(":focus")).to_have_attribute("href", "#guide")
                    page.keyboard.press("Enter")
                    expect(page.locator("#guide")).to_be_focused()
                    quote_url = quote_example(code)
                    page.keyboard.press("Tab")
                    expect(warranty_link).to_be_focused()
                    page.keyboard.press("Tab")
                    quote_link = page.locator("#quote-cost-guide")
                    expect(quote_link).to_be_focused()
                    expect(quote_link).to_have_attribute("hreflang", language)
                    page.keyboard.press("Enter")
                    page.wait_for_url(quote_url, wait_until="domcontentloaded")
                    self.assertEqual(external_requests[-1], quote_url.split("#", 1)[0])

                    page.goto(start + "#guide")
                    expect(page.locator("#guide")).to_be_focused()
                    page.keyboard.press("Tab")
                    expect(page.locator("#warranty-evidence-link")).to_be_focused()
                    page.keyboard.press("Tab")
                    expect(page.locator("#quote-cost-guide")).to_be_focused()
                    page.keyboard.press("Tab")
                    scope_link = page.locator("#procurement-scope-link")
                    expect(scope_link).to_be_focused()
                    expect(scope_link).to_have_attribute("href", procurement_example(code))
                    expect(scope_link).to_have_attribute("hreflang", language)
                    self.assertEqual(scope_link.inner_text(), PROCUREMENT_CONTRACTS[code][1])
                    page.keyboard.press("Enter")
                    page.wait_for_url(procurement_example(code), wait_until="domcontentloaded")
                    expect(page.locator("#scope-example")).to_be_focused()
                    expect(page.locator("html")).to_have_attribute("lang", language)
                    expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", procurement_example(code).split("#", 1)[0])
                    print(f"Native procurement scope Tab/Enter destination: {language} at {width}px")

                    page.goto(start + "#guide")
                    expect(page.locator("#guide")).to_be_focused()
                    for _ in range(5):  # Warranty, cost example, procurement scope, Zion, native dispatch
                        page.keyboard.press("Tab")
                    dispatch_link = page.locator("#dispatch-example-link")
                    expect(dispatch_link).to_be_focused()
                    expect(dispatch_link).to_have_attribute("href", dispatch_example(code))
                    expect(dispatch_link).to_have_attribute("hreflang", language)
                    self.assertEqual(dispatch_link.inner_text(), DISPATCH_CONTRACTS[code][1])
                    self.assertEqual(dispatch_link.locator("xpath=ancestor::article").locator("p").inner_text(), DISPATCH_CONTRACTS[code][2])
                    self.assertEqual(dispatch_link.evaluate("(a) => getComputedStyle(a).outlineStyle"), "solid")
                    page.keyboard.press("Enter")
                    page.wait_for_url(dispatch_example(code), wait_until="domcontentloaded")
                    expect(page.locator("#dispatch-example")).to_be_focused()
                    expect(page.locator("html")).to_have_attribute("lang", language)
                    expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", dispatch_example(code).split("#", 1)[0])
                    expect(page.locator("form, input, select, textarea, button")).to_have_count(0)
                    self.assertEqual(external_requests[-1], dispatch_example(code).split("#", 1)[0])
                    page.go_back()
                    self.assertEqual(page.url, start + "#guide")
                    self.check_page(page, code, language, filename, width)
                    print(f"Native dispatch qualification Tab/Enter/Back: {language} at {width}px")

                    page.goto(start + "#guide")
                    expect(page.locator("#guide")).to_be_focused()
                    for _ in range(6):  # Warranty, cost example, procurement scope, Zion, native dispatch, native quote calculator
                        page.keyboard.press("Tab")
                    product_link = page.locator("#quote-builder-product")
                    expect(product_link).to_be_focused()
                    product_url, label, note = PRODUCT_CONTRACTS[code]
                    expect(product_link).to_have_attribute("href", product_url)
                    expect(product_link).to_have_attribute("hreflang", language)
                    self.assertEqual(product_link.inner_text(), label)
                    self.assertEqual(product_link.locator("xpath=ancestor::article").locator("p").inner_text(), note)
                    self.assertEqual(product_link.evaluate("(a) => getComputedStyle(a).outlineStyle"), "solid")
                    page.keyboard.press("Enter")
                    page.wait_for_url(product_url, wait_until="domcontentloaded")
                    expect(page.locator("#calculator")).to_be_focused()
                    expect(page.locator("html")).to_have_attribute("lang", language)
                    expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", product_url.split("#", 1)[0])
                    expect(page.locator("#currency")).to_have_value(CURRENCY[code])
                    for name in ("supplier", "labor", "equipment", "tax", "travel", "freight", "import", "other"):
                        expect(page.locator("#" + name)).to_have_value("")
                    expect(page.locator("#markup")).to_have_value("40")
                    expect(page.locator("#reviewed")).not_to_be_checked()
                    self.assertEqual(external_requests[-1], product_url.split("#", 1)[0])
                    page.go_back()
                    self.assertEqual(page.url, start + "#guide")
                    self.check_page(page, code, language, filename, width)
                    print(f"Native quote calculator Tab/Enter/Back with untouched input: {language} at {width}px")
                    product_link.focus()
                    page.keyboard.press("Tab")
                    rfp_link = page.locator("#rfp-demo-link")
                    expect(rfp_link).to_be_focused()
                    expect(rfp_link).to_have_attribute("href", rfp_demo(code))
                    expect(rfp_link).to_have_attribute("hreflang", language)
                    self.assertEqual(rfp_link.inner_text(), RFP_CONTRACTS[code][1])
                    self.assertEqual(rfp_link.locator("xpath=ancestor::article").locator("p").inner_text(), RFP_CONTRACTS[code][2])
                    self.assertEqual(rfp_link.evaluate("(a) => getComputedStyle(a).outlineStyle"), "solid")
                    page.keyboard.press("Enter")
                    page.wait_for_url(rfp_demo(code), wait_until="domcontentloaded")
                    expect(page.locator("#demo")).to_be_focused()
                    expect(page.locator("html")).to_have_attribute("lang", language)
                    expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", rfp_demo(code).split("#", 1)[0])
                    expect(page.locator("#p")).to_have_value("")
                    expect(page.locator("#o")).to_have_text("")
                    expect(page.locator("#o")).to_be_hidden()
                    expect(page.locator("form")).to_have_count(0)
                    self.assertEqual(external_requests[-1], rfp_demo(code).split("#", 1)[0])
                    page.go_back()
                    self.assertEqual(page.url, start + "#guide")
                    expect(rfp_link).to_have_attribute("href", rfp_demo(code))
                    self.check_page(page, code, language, filename, width)
                    print(f"Native RFP demo Tab/Enter/Back, no input or submission: {language} at {width}px")

                    for index, (target_language, target_file) in enumerate(LOCALES.values()):
                        page.goto(start)
                        page.keyboard.press("Tab")  # Skip link
                        for _ in range(index + 1):
                            page.keyboard.press("Tab")
                        chosen = page.locator(".languages a").nth(index)
                        expect(chosen).to_be_focused()
                        expect(chosen).to_have_attribute("lang", target_language)
                        self.assertEqual(chosen.evaluate("(a) => getComputedStyle(a).outlineStyle"), "solid")
                        page.keyboard.press("Enter")
                        page.wait_for_url(f"{local}/{target_file}", wait_until="domcontentloaded")
                        expect(page.locator("html")).to_have_attribute("lang", target_language)

                    page.goto(start)
                    for _ in range(7):  # Skip link, five language links, then the guide
                        page.keyboard.press("Tab")
                    guide = page.locator(".cta.guide")
                    expect(guide).to_be_focused()
                    guide_url = f"{ORIGIN}/{code}{APP}#task-example"
                    expect(guide).to_have_attribute("href", guide_url)
                    page.keyboard.press("Enter")
                    page.wait_for_url(guide_url, wait_until="domcontentloaded")
                    self.assertEqual(external_requests[-1], guide_url.split("#", 1)[0])

                    page.goto(start)
                    for _ in range(9):  # Skip, five locale links, guide, Discovery, then Plans.
                        page.keyboard.press("Tab")
                    plans = page.locator(".cta.alt")
                    expect(plans).to_be_focused()
                    self.assertEqual(plans.evaluate("(a) => getComputedStyle(a).outlineStyle"), "solid")
                    target = ORIGIN + plan_path(code)
                    expect(plans).to_have_attribute("href", target)
                    self.assertEqual(plans.get_attribute("hreflang"), None if code == "en" else plan_language(code))
                    self.assertEqual(plans.inner_text(), PLAN_LABELS[code])
                    page.keyboard.press("Enter")
                    page.wait_for_url(target, wait_until="domcontentloaded")
                    expect(page.locator("html")).to_have_attribute("lang", plan_language(code))
                    expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", target)
                    self.assertEqual(external_requests[-1], target)
                    print(f"Native Plans keyboard destination: {language} at {width}px")
        finally:
            context.close()

    def check_page(self, page, code, language, filename, width):
        expect(page.locator("html")).to_have_attribute("lang", language)
        expect(page.locator("main h2")).to_have_count(2)
        expect(page.locator("h1")).to_be_visible()
        expect(page.locator(".scope")).to_be_visible()
        expect(page.locator(".card")).to_have_count(12)
        expect(page.locator("form, input, select, textarea, script, [contenteditable]")).to_have_count(0)
        self.assertTrue(page.title().startswith(page.locator("h1").inner_text() + " |"))
        expect(page.locator('meta[name="description"]')).to_have_attribute(
            "content", page.locator(".sub").inner_text(),
        )
        canonical = ORIGIN + APP + ("" if code == "en" else filename)
        expect(page.locator('link[rel="canonical"]')).to_have_attribute("href", canonical)
        expected_alternates = {
            lang: ORIGIN + APP + ("" if key == "en" else target)
            for key, (lang, target) in LOCALES.items()
        }
        expected_alternates["x-default"] = ORIGIN + APP
        self.assertEqual(
            page.locator('link[rel="alternate"]').evaluate_all(
                '(items) => Object.fromEntries(items.map((link) => [link.hreflang, link.href]))'
            ),
            expected_alternates,
        )
        expect(page.locator(".languages a")).to_have_count(5)
        active = page.locator('.languages a[aria-current="page"]')
        expect(active).to_have_count(1)
        expect(active).to_have_attribute("hreflang", language)
        discovery = f"{ORIGIN}/{code}/discovery/#dq"
        expect(page.locator(f'a[href="{discovery}"][hreflang="{language}"]')).to_have_count(2)
        actual = page.locator('a[href^="https://"]').evaluate_all("(items) => items.map((a) => a.href)")
        guide = f"{ORIGIN}/{code}{APP}#task-example"
        self.assertEqual(
            [link for link in actual if link not in {guide, discovery}],
            [warranty_example(code) if path == "{warranty}" else quote_example(code) if path == "{quote}" else procurement_example(code) if path == "{scope}" else dispatch_example(code) if path == "{dispatch}" else rfp_demo(code) if path == "{rfp}" else PRODUCT_CONTRACTS[code][0] if path == PRODUCT else ORIGIN + (plan_path(code) if path == "/en/plans/" else path) for path in ORIGINAL_NON_DISCOVERY],
        )
        # Ensure the shared stylesheet applied and every visible grid/nav stays within the viewport.
        self.assertEqual(page.locator(".grid").first.evaluate("(el) => getComputedStyle(el).display"), "grid")
        viewport, scroll = page.evaluate("[window.innerWidth, document.documentElement.scrollWidth]")
        self.assertEqual(viewport, width)
        self.assertLessEqual(scroll, width)


if __name__ == "__main__":
    unittest.main(verbosity=2)
