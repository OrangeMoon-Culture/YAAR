"""Exercise the file:// entry point with network disabled. No downloads kept."""

import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
import pymupdf


def verify(condition, note):
    if not condition:
        raise AssertionError(note)


def run():
    arg = argparse.ArgumentParser()
    arg.add_argument("--channel", default="msedge")
    arg.add_argument("--axe", type=Path)
    arg.add_argument("--preview", type=Path)
    args = arg.parse_args()
    errors = []
    calls = []
    with sync_playwright() as env, TemporaryDirectory() as directory:
        browser = env.chromium.launch(
            headless=True, channel=None if args.channel == "chromium" else args.channel
        )
        context = browser.new_context(offline=True, viewport={"width": 1420, "height": 1060})
        pg = context.new_page()
        pg.set_default_timeout(4500)
        pg.on("pageerror", lambda e: errors.append(e))
        pg.on(
            "request",
            lambda r: calls.append(r.url)
            if not r.url.startswith(("file:", "blob:", "data:"))
            else None,
        )
        pg.goto(Path(__file__).with_name("index.html").resolve().as_uri())
        verify(pg.inner_text("#ratio") == "0 / 356", "cold boot")
        assets = Path(directory)
        count = 0

        def axe():
            nonlocal count
            if not args.axe:
                return
            if not pg.evaluate("!!window.axe"):
                pg.evaluate(args.axe.read_text("utf-8"))
            issues = pg.evaluate(
                """async()=>{
             const scan=await axe.run({preload:false,runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','best-practice']}})
             return scan.violations.map(v=>[v.id,v.nodes.map(n=>n.target)])
            }"""
            )
            verify(not issues, issues)
            count += 1

        def save(action):
            with pg.expect_download() as down:
                pg.click(action)
            path = assets / down.value.suggested_filename
            down.value.save_as(path)
            return path

        def mobile(w):
            pg.set_viewport_size({"width": w, "height": 845})
            verify(pg.evaluate("document.body.scrollWidth") <= w, "overflow at " + str(w))

        def print_check(label):
            with pymupdf.open(
                stream=pg.pdf(format="A4", prefer_css_page_size=True), filetype="pdf"
            ) as doc:
                for n, page in enumerate(doc):
                    text = page.get_text()
                    verify(
                        label in text and "仅检针" in text and "禁止上电" in text,
                        ("wrong source", n, text[:100]),
                    )
                    for word in page.get_text("words"):
                        x0, y0, x1, y1 = word[:4]
                        verify(
                            min(x0, y0) >= 0 and x1 <= page.rect.width and y1 <= page.rect.height,
                            "print clip",
                        )
                return len(doc)

        axe()
        print_check("实测工单")
        pg.click("#how")
        axe()
        pg.keyboard.press("Escape")
        pg.fill('[name="LOG.ID"]', "T-0001")
        pg.press('[name="LOG.ID"]', "Enter")
        verify(pg.evaluate("document.activeElement.name") == "LOG.TECH", "Enter to advance")
        pg.once("dialog", lambda d: d.dismiss())
        pg.click('#models button:text-is("EF47D")')
        verify(pg.input_value('[name="LOG.ID"]') == "T-0001", "change cancelled")
        pg.select_option("#phase", "SAFE")
        pg.select_option('[name="SAFE.SET"]', "N")
        verify(pg.inner_text("#result").startswith("发现越限"), "manual fail")
        pg.select_option('[name="SAFE.SET"]', "Y")
        pg.fill('[name="SAFE.VOC"]', "19.99")
        pg.fill('[name="SAFE.VOC.U"]', "0.02")
        verify("跨出限值" in pg.inner_text("#detail"), "straddled limit")
        pg.select_option("#filter", "flagged")
        verify(pg.locator("#list tr").count() == 1, "bad units filter")
        saved = save("#save")
        pg.once("dialog", lambda d: d.accept())
        pg.click("#reset")
        pg.set_input_files("#upload", saved)
        pg.wait_for_selector('[name="SAFE.VOC"]')
        verify(pg.input_value('[name="SAFE.VOC"]') == "19.99", "resume")
        # Mismatched static columns must not replace the live worksheet.
        rejected = assets / "changed.csv"
        rejected.write_bytes(
            saved.read_bytes().replace(b"19.99", b"18.99").replace(b"PF1.1", b"PF1.2", 1)
        )
        pg.set_input_files("#upload", rejected)
        pg.wait_for_selector("#message")
        verify(pg.input_value('[name="SAFE.VOC"]') == "19.99", "atomic import")
        pg.once("dialog", lambda d: d.accept())
        pg.click("#reset")

        pages = 0
        for model in ("AK50", "EF47", "AK50D", "EF47D"):
            pg.click('#models button:text-is("' + model + '")')
            for mode in ("service", "full"):
                pg.click(f'[data-mode="{mode}"]')
                n = (17 if model.endswith("D") else 16) - (3 if mode == "service" else 0)
                verify(pg.locator("#chart .signal").count() == n, model)
                blank = save("#template")
                verify(
                    all(r.endswith(",,") for r in blank.read_text("utf-8-sig").splitlines()[1:]),
                    "blank",
                )
                pg.click("#example")
                verify("合成示例" in pg.inner_text("#result"), "origin")
                verify(pg.input_value("#phase") == "EMPTY", "first exception")
                verify(
                    "P2" in pg.inner_text("#selected") and "P4" in pg.inner_text("#selected"),
                    "active",
                )
                if model == "AK50" and mode == "service" and args.preview:
                    pg.screenshot(path=args.preview, full_page=True)
                pg.click("#jump")
                verify(pg.input_value("#phase") == "A2", "second exception")
                pg.select_option("#pin", "P4")
                verify(pg.input_value("#phase") == "EMPTY", "probe search")
                pg.locator("#chart .signal text", has_text=re.compile("^P1$")).click()
                verify(pg.input_value("#phase") == "A2", "probe hitbox")
                pages += print_check("合成示例")
                demo = save("#save")
                pg.click("#example")
                pg.set_input_files("#upload", demo)
                pg.wait_for_selector(".demo")
                axe()
                pg.click("#example")
                verify(pg.inner_text("#ratio").startswith("0 / "), "exit example")
        pg.click("#example")
        for w in (320, 365, 390, 450, 550, 600, 780, 781, 820, 1024):
            mobile(w)
        mobile(390)
        pg.click("#zoom")
        verify(pg.locator("#chart svg").bounding_box()["height"] > 300, "zoom")
        axe()
        pg.click("#zoom")
        pg.click("#jump")
        pg.fill('[name="A2.P3.P1"]', "0.33")
        verify("跨出限值" not in pg.inner_text("#detail"), "exact inclusive bound")
        pg.select_option("#phase", "EMPTY")
        pg.fill('[name="EMPTY.P2.P4"]', "102")
        pg.click("#pending")
        pg.select_option('[name="END.REVIEW"]', "Y")
        verify(pg.inner_text("#result") == "合成示例 · 冷态记录符合筛查条件", "demo all pass")
        pg.click("summary")
        axe()
        pg.evaluate("window.print=()=>{}")
        pg.click("#shortPrint")
        verify(print_check("合成示例") == 1, "summary page")
        verify(not pg.evaluate("localStorage.length||sessionStorage.length"), "unexpected storage")
        verify(not errors, errors)
        verify(not calls, calls)
        print(
            "PASS  Real file:// entry, offline Edge, 8 plans, 10 widths (320–1024) plus 1420, zoom, keyboard, dialogs"
        )
        print(
            "PASS  Blank + round trips, corrupt file rejected atomically, source labels, no network requests or web storage"
        )
        print(
            f"PASS  Re-read {pages} full sample pages + FIELD blank + 1-page sample digest, all with scope and origin"
        )
        print(
            f"PASS  {count} axe state checks (WCAG A/AA 2.0 + 2.1, best practice)"
        ) if count else None
        browser.close()


if __name__ == "__main__":
    run()
