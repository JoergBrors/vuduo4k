#!/usr/bin/env python3
"""Browser end-to-end test with SYNTHETIC data in WebKit and Chromium.

Needs: pip install playwright && playwright install webkit chromium
"""
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.dont_write_bytecode = True

from playwright.sync_api import sync_playwright  # noqa: E402

from sbm.service import App  # noqa: E402
from sbm.web import create_server  # noqa: E402
from tests import fixtures  # noqa: E402


class FakeReceiver:
    def recording(self):
        return None

    def reload_bouquets(self):
        return False


def until(check):
    for _ in range(100):
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("timeout")


def scenario(page, url: str, root: Path, app) -> None:
    def tab(name):
        page.click(f'#tabs [data-tab="{name}"]')

    def first():
        return page.inner_text("#entries li:nth-child(1)")

    page.add_init_script("""window.uiErrors = []; addEventListener('DOMContentLoaded', () => new MutationObserver(() => {
        const m = document.getElementById('message'); if (m.className === 'error') window.uiErrors.push(m.textContent);
    }).observe(document.getElementById('message'), {attributes: true, childList: true}));""")
    page.goto(url)
    page.wait_for_selector("#status dd")
    tab("catalog")
    assert page.is_disabled("#astraRefresh")
    page.check("#astraConsent")
    page.wait_for_selector("#astraRefresh:enabled")
    page.select_option("#astraInterval", "weekly")
    page.click("#astraRefresh")
    until(lambda: page.inner_text("#message").startswith("Aktualisiert"))
    assert "Abruf" in page.inner_text("#astraInfo")
    page.set_input_files("#xlsx", str(root / "s.xlsx"))
    page.click("#previewImport")
    page.wait_for_selector("#commitImport:enabled")
    page.click("#commitImport")
    page.wait_for_selector("#channelRows tr")
    tab("assistant")
    page.fill("#apiKey", "sk-synthetic-0123456789abcdef")
    page.click("#keyForm button >> nth=0")
    until(lambda: page.inner_text("#keyBadge") == "Schlüssel vorhanden")
    assert page.input_value("#apiKey") == ""
    tab("services")
    page.wait_for_selector("#serviceRows tr")
    page.select_option('#filters [name="access"]', "fta")
    until(lambda: page.locator("#serviceRows tr").count() == 2)
    page.click("#selectAll")
    page.click("#addSelected")
    until(lambda: page.inner_text("#message").startswith("Gespeichert"))
    tab("bouquets")
    page.click('[data-template="public"]')
    until(lambda: "Öffentlich-rechtlich" in page.inner_text("#proposal"))
    page.select_option('#planner [name="era"]', "2000")
    page.click("#planLocal")
    until(lambda: "Hauptprogramme" in page.inner_text("#proposal"))
    assert page.inner_text("#planState").startswith("Ohne KI geplant")
    app.store.save("settings", dict(app.store.load("settings"), openai_model="synthetic-model"))
    app.assist_send = lambda request, key, timeout: {"status": "incomplete"}
    page.check("#consent")
    page.click("#planAi")  # the failure must be visible next to the button
    until(lambda: "KI-Planung fehlgeschlagen: Antwort unvollständig" in page.inner_text("#planState"))
    page.evaluate("window.uiErrors = []")
    tab("apply")
    page.click("#snapshot")
    until(lambda: page.locator("#snapshots li").count() == 1)
    tab("bouquets")
    page.wait_for_selector("#entries li", state="attached")
    assert not page.is_visible("#entries"), "channel list must start collapsed"
    assert page.locator('#planner [name="state"] option').count() == 17
    page.click("#receiverTitle")
    until(lambda: page.locator("#receiverList li").count() >= 1)
    page.click("#receiverTitle")
    page.click("#entriesTitle")
    page.wait_for_selector("#entries li")
    assert "Eins" in first()
    page.click("#entries li:nth-child(2)")
    page.keyboard.press("Alt+ArrowUp")
    assert "Zwei" in first(), first()
    page.eval_on_selector("#entries", "list => list.scrollIntoView({block: 'center'})")  # both ends visible
    page.drag_and_drop("#entries li:nth-child(1)", "#entries li:nth-child(2)")
    assert "Eins" in first(), first()
    page.click("#sortHabit")
    until(lambda: page.inner_text("#message").startswith("Nach Region"))
    page.click("#save")
    until(lambda: page.inner_text("#dirty") == "")
    tab("apply")
    page.click("#makePlan")
    page.wait_for_selector("#doApply:enabled")
    page.check("#noRecording")
    page.click("#doApply")
    page.wait_for_selector("#backups button")
    assert list((root / "e2").glob("userbouquet.sbm_*"))
    page.click("#backups button")
    until(lambda: page.inner_text("#message").startswith("Wiederhergestellt"))
    assert (root / "e2" / "bouquets.tv").read_text() == fixtures.BOUQUETS_TV
    tab("scan")  # no plugin here: the command is only queued
    page.wait_for_selector("#scanTarget option", state="attached")
    page.click("#scanAll")
    until(lambda: "eingereiht" in page.inner_text("#message"))
    page.click("#scanAbort")
    until(lambda: "abort" in page.inner_text("#scanState"))
    assert "nicht installiert" in page.inner_text("#scanBadge")
    assert page.is_disabled("#scanTake")  # nothing found, nothing to take over
    tab("system")
    page.click("#diagnose")
    until(lambda: len(page.inner_text("#diagnostics")) > 5)
    assert page.evaluate("window.uiErrors") == [], page.evaluate("window.uiErrors")


def run(playwright, engine: str, root: Path) -> bool:
    (root / "e2").mkdir()
    fixtures.enigma_dir(root / "e2")
    (root / "s.xlsx").write_bytes(fixtures.xlsx(fixtures.CHANNEL_ROWS))
    app = App(root / "e2", root / "data", FakeReceiver())
    app.astra_fetch = lambda: (fixtures.listing(), {"url": "synthetic"})  # never contact astra.de here
    app.satellites = root / "satellites.xml"
    app.satellites.write_bytes(b'<satellites><sat position="192"><transponder frequency="10994000" '
                               b'symbol_rate="22000000" polarization="0"/></sat></satellites>')
    server = create_server(app, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = getattr(playwright, engine).launch()
    try:
        page = browser.new_page(viewport={"width": 390, "height": 844})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: message.type == "error" and "400" not in message.text and errors.append(message.text))
        page.on("dialog", lambda dialog: dialog.accept("Favoriten" if dialog.type == "prompt" else ""))
        scenario(page, f"http://127.0.0.1:{server.server_address[1]}/", root, app)
        overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        print(engine, "OK" if not errors else errors, "horizontal overflow px:", overflow)
        return not errors and overflow <= 0
    finally:
        browser.close()
        server.shutdown()
        server.server_close()


def main() -> int:
    results = []
    with sync_playwright() as playwright:
        for engine in ("webkit", "chromium"):
            with tempfile.TemporaryDirectory() as directory:
                results.append(run(playwright, engine, Path(directory)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
