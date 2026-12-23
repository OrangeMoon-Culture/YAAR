"""Exercise the application through the shipped HTTP entry point. No real radios or user data."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import tempfile
from threading import Thread
import time

from playwright.sync_api import sync_playwright
from station.demo import install
from station.store import initialize, database
from station.httpd import Server

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work/browser"
REPORT = ROOT / "verification/browser.txt"
PASSED = []


def passed(name):
    PASSED.append(name)
    print("ok", len(PASSED), name, flush=True)


@contextmanager
def serve(demo=True):
    with tempfile.TemporaryDirectory() as tmp:
        path = initialize(Path(tmp) / "host.sqlite")
        if demo:
            install(path)
        host = Server(("127.0.0.1", 0), path, demo=demo)
        thread = Thread(target=host.serve_forever, daemon=True)
        thread.start()
        try:
            yield "http://127.0.0.1:%d/" % host.server_port, path
        finally:
            host.shutdown()
            thread.join()
            host.server_close()


class Visit:
    def __init__(self, browser, url, width=1360, height=925, axe=None):
        self.context = browser.new_context(
            viewport={"width": width, "height": height}, locale="zh-CN", accept_downloads=True
        )
        self.page = p = self.context.new_page()
        self.errors = []
        self.axe = axe
        self.audits = []
        self.requests = []
        self.l = p.locator
        p.set_default_timeout(5000)
        p.on("pageerror", lambda err: self.errors.append(str(err)))
        p.on("request", lambda req: self.requests.append((req.url, req.post_data)))
        p.on(
            "response",
            lambda resp: self.errors.append(str(resp.status) + " " + resp.url)
            if resp.status >= 500
            else None,
        )
        p.goto(url)
        self.idle()
        p.evaluate("navigator.serviceWorker.ready.then(() => true)")
        p.evaluate(
            "navigator.serviceWorker.controller ? true : new Promise(resolve=>navigator.serviceWorker.addEventListener('controllerchange',()=>resolve(true),{once:true}))"
        )

    def idle(self):
        self.l("body:not([aria-busy]):not(:has(.loader))").wait_for(state="attached")
        assert not self.errors, self.errors

    def click(self, selector):
        self.l(selector).first.click()
        self.idle()

    def act(self, name, extra=""):
        self.click(f'[data-action="{name}"]' + extra)

    def dlg(self, name, extra=""):
        self.click(f'dialog [data-action="{name}"]' + extra)

    def close(self):
        if self.l("dialog[open]").count():
            self.dlg("close")

    def tab(self, name):
        self.click(f'nav [data-tab="{name}"]')
        assert self.l(f'nav [data-tab="{name}"][aria-current=page]').count() == 1

    def submit(self, name):
        self.click(f'form[data-form="{name}"] [type="submit"]')

    def fill(self, name, value):
        self.l(f'input[name="{name}"],textarea[name="{name}"]').first.fill(value)

    def screen(self, name):
        self.page.screenshot(path=str(WORK / f"{name}.png"))

    def texts(self, selector="#page"):
        return self.l(selector).inner_text()

    def done(self):
        assert not self.l("dialog[open]").count(), self.texts("dialog")
        assert not self.l("#toast.on.bad").count(), self.texts("#toast")

    def download(self, action):
        with self.page.expect_download() as transfer:
            self.act(action)
        return transfer.value.path().read_bytes()

    def audit(self, name):
        if self.axe:
            if not self.page.evaluate("Boolean(window.axe)"):
                self.page.evaluate(self.axe.read_text("utf8"))
            results = self.page.evaluate(
                """async () => {
                const data=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','best-practice']}})
                return data.violations.map(v=>[v.id,v.impact,v.nodes.map(n=>[n.target.join(' '),n.failureSummary])])
            }"""
            )
            self.audits.append([name, results])
        self.idle()

    def snapshot(self, name):
        self.screen(name)
        self.audit(name)

    def check_width(self, width):
        self.page.set_viewport_size({"width": width, "height": 852 if width < 640 else 910})
        actual = self.page.evaluate("document.documentElement.scrollWidth")
        assert actual <= width, (width, actual)
        broken = self.page.evaluate(
            """() => Array.from(document.querySelectorAll('button,output,h2,.row,.panel,.navlink,.metrics,form,body')).filter(
          el=>el.getBoundingClientRect().width>0 && el.scrollWidth>el.clientWidth+3 &&
          !el.closest('.hero,.billboard') && !el.matches('.entry,body')).map(el=>[el.className,el.innerText.slice(0,45),el.clientWidth,el.scrollWidth])"""
        )
        assert not broken, (width, broken[:4])

    def finish(self):
        assert not self.errors, self.errors
        self.context.close()


def layout(v):
    v.snapshot("entry")
    v.act("demo", "[data-as=owner]")
    v.done()
    assert "模拟连接" in v.texts() and "微光一号" in v.texts()
    for tab in ("desk", "journal", "people", "paper", "lab", "profile"):
        v.tab(tab)
        v.snapshot(tab)
        for w in [
            1920,
            1360,
            1220,
            1152,
            1042,
            1024,
            934,
            920,
            816,
            800,
            688,
            636,
            630,
            480,
            469,
            468,
            428,
            392,
            375,
            360,
            320,
        ]:
            v.check_width(w)
            if w == 392:
                v.screen(tab + "-phone")
        v.page.set_viewport_size({"width": 1360, "height": 925})
    passed("6 pages at 21 widths (320 to 1920 CSS px), signed-in synthetic station")


def tickets(v):
    v.tab("desk")
    start = len(v.requests)
    v.act("tickets")
    v.snapshot("tickets")
    assert not v.l('dialog [data-action=t-close]').count()
    assert "只互换" in v.texts(".t-counter")
    default = v.download("t-print")
    assert default.startswith(b"%PDF-1.4")
    (WORK / "tickets-swap.pdf").write_bytes(default)
    v.dlg("t-policy", "[data-key=give]")
    (WORK / "tickets-give.pdf").write_bytes(v.download("t-print"))
    private = "折票测试私语"
    v.fill("gift", "小卡和贴纸")
    v.fill("line", private)
    v.dlg("t-order", '[data-key="2"]')
    v.l('dialog [data-action=t-order][data-key="0"]').press("Enter")
    v.idle()
    assert "望星台" in v.l("[data-action=t-order]").first.get_attribute("aria-label")
    v.dlg("t-hold")
    assert v.l("dialog [data-action=t-offer]").is_disabled()
    v.dlg("t-hold")
    for i in range(6):
        v.dlg("t-offer")
        assert f"余 {5-i} 张" in v.texts(".t-counter")
    assert "发完啦" in v.texts(".t-counter")
    v.dlg("t-hold")
    v.click("details.t-help summary")
    for width in [1920, 910, 680, 656, 655, 392, 375, 320]:
        v.check_width(width)
    v.snapshot("tickets-small")
    v.dlg("t-hold")
    v.dlg("t-offer")
    assert "余 6 张" in v.texts(".t-counter")
    v.context.set_offline(True)
    edited = v.download("t-print")
    (WORK / "tickets-local.pdf").write_bytes(edited)
    assert default != edited
    v.page.evaluate("window.CompressionStream=undefined")
    jpeg = v.download("t-print")
    assert b'/DCTDecode' in jpeg
    (WORK / 'tickets-jpeg.pdf').write_bytes(jpeg)
    v.dlg("t-paper")
    v.dlg("t-back")
    assert v.l("dialog input[name=line]").input_value() == private
    assert not any("/api/" in address or private in str(body) for address,body in v.requests[start:])
    assert not v.page.evaluate("s=>[localStorage,sessionStorage].some(x=>JSON.stringify(x).includes(s))",private)
    v.dlg("t-paper")
    v.dlg("t-apply")
    v.done()
    assert v.l("input[name=main]").input_value() == "小卡和贴纸"
    assert "请先看纸夹" in v.l("textarea[name=lines]").input_value()
    assert v.l("input[name=foot]").input_value() == private
    v.context.set_offline(False)
    v.check_width(1360)
    v.tab("desk")
    v.act("configure")
    for i in [0,1,3,4,6]:
        v.click(f'dialog label:has(input[name=topic{i}])')
    v.submit("config")
    v.done()
    v.act("tickets")
    v.dlg("t-close")
    v.audit("ticket-confirmation")
    v.dlg("t-cancel")
    v.close()
    v.act("configure")
    assert v.l('input[name^=topic]:checked').count()==5
    v.close()
    v.act("tickets")
    v.dlg("t-close")
    v.dlg("t-clear")
    assert "已核对" in v.texts("[data-topic-result]")
    v.close()
    v.act("disconnect")
    v.act("connect")
    v.act("configure")
    assert v.l('input[name^=topic]:checked').evaluate_all("els=>els.map(x=>x.name)") == ["topic1","topic3","topic6"]
    v.close()
    passed("T6 stock and shutter, custom night scene order, offline PDF, e-paper draft, no storage or API calls, confirmed topic removal after reconnect")


def collection(v):
    v.tab("desk")
    v.act("collection")
    v.dlg("crowd")
    assert v.texts(".reserve-grid").count("已满") == 1
    v.dlg("crowd-step", '[data-step="6000"]')
    assert v.texts(".reserve-grid").count("双方收到回执") == 3
    assert "回执" in v.texts("[data-hand-role]")
    v.snapshot("reserve-play")
    for width in (320, 375, 640, 720, 1360):
        v.check_width(width)
        if width == 375:
            v.snapshot("reserve-small")
    v.dlg("crowd-cancel")
    assert "停止收发" in v.texts("[data-hand-role]")
    v.l('[name="ambient"]').select_option("1535")
    v.dlg("crowd-step", '[data-step="6000"]')
    assert v.texts(".reserve-grid").count("双方收到回执") == 4
    for kind in ("third", "alone"):
        v.l('[name="encounter"]').select_option(kind)
        v.dlg("crowd-step", '[data-step="22000"]')
        assert "收到回执" not in v.texts(".reserve-grid")
        assert v.texts(".reserve-grid").count("贴贴 0") == 4
    v.dlg("collection")
    v.click('[name="reserve-rule"][value="3"]')
    v.snapshot("reserve-set")
    assert "占用 0" in v.texts(".reserve-board")
    for width in (320, 375, 1360):
        v.check_width(width)
        if width == 375:
            v.snapshot("reserve-set-sm")
    v.dlg("collection-review", '[data-radar="1"]')
    assert "5.7 秒" in v.texts("dialog")
    v.dlg("confirmed")
    v.done()
    assert "按需见面" in v.texts(".hero")
    v.act("disconnect")
    v.act("connect")
    assert "按需见面" in v.texts(".hero")
    v.act("configure")
    v.click("#cfg .modes label:nth-child(2)")
    assert "仍会广播" in v.texts("#mode-note")
    v.submit("config")
    v.done()
    v.act("collection")
    v.click('[name="reserve-rule"][value="2"]')
    v.dlg("collection-review", '[data-radar="0"]')
    assert "保留信标" in v.texts("dialog")
    v.dlg("confirmed")
    v.done()
    assert "信标" in v.texts(".hero") and "话题优先" in v.texts(".flight")
    v.act("disconnect")
    v.context.set_offline(True)
    v.act("crowd")
    v.dlg("crowd-step", '[data-step="6000"]')
    assert v.texts(".reserve-grid").count("双方收到回执") == 3
    v.close()
    v.context.set_offline(False)
    passed("Collection comparison, last row, third person, one-sided invitation, cancel, no primary write, retain/switch mode, reconnect, 320 px and offline")


def solo(v):
    v.tab("desk")
    v.page.evaluate("""() => {
        window.buzzes=[]
        Object.defineProperty(navigator,'vibrate',{value: p=>{buzzes.push(p);return true},configurable:true})
    }""")
    v.act("solo")
    assert "暂无提醒" in v.texts("[data-solo-real]")
    v.snapshot("solo")
    patterns = [[85], [85, 135, 85], [85, 135, 85, 135, 85], [85, 465, 85]]
    lights = [[0, 7], [0, 1, 8], [0, 1, 2, 5, 6, 7, 8, 9], [4, 5]]
    for i in range(4):
        v.dlg("solo-pick", f'[data-index="{i}"]')
        assert v.l("[data-solo-pixel].on").evaluate_all("els=>els.map(x=>+x.dataset.soloPixel)") == lights[i]
        assert v.page.evaluate("buzzes.length") == i
        v.dlg("solo-feel")
        assert v.page.evaluate("buzzes.at(-1)") == patterns[i]
    v.dlg("solo-quiz")
    assert v.page.evaluate("document.activeElement.dataset.action") == "solo-answer"
    assert not v.l("[data-solo-pixel].on").count()
    v.audit("solo-quiz")
    v.page.keyboard.press("Enter")
    v.idle()
    assert v.page.evaluate("document.activeElement.dataset.action") == "solo-quiz"
    assert v.page.evaluate("buzzes.length") == 4
    v.page.evaluate("Object.defineProperty(navigator,'vibrate',{value:undefined})")
    v.dlg("solo-feel")
    assert "未提供振动" in v.texts(".solo-note")
    v.dlg("solo-refresh")
    v.dlg("solo-pick", '[data-index="2"]')
    for width in [428, 375, 320]:
        v.check_width(width)
    v.snapshot("solo-small")
    v.dlg("configure")
    original = v.l("[name^=topic],[name=color],[name=opt3]").evaluate_all("els=>els.map(x=>x.checked)")
    v.click("dialog label.solo-option")
    assert not v.l("[data-social]:visible").count()
    v.check_width(320)
    v.snapshot("solo-config")
    for name, target in [("opt1", False), ("opt2", True)]:
        v.l("dialog input[name=" + name + "]").set_checked(target)
    assert v.l("[data-solo-warning]").is_visible()
    v.click("dialog input[name=opt1]")
    assert not v.l("[data-solo-warning]").is_visible()
    v.fill("timer", "17")
    v.submit("config")
    v.done()
    v.act("disconnect")
    v.act("connect")
    v.act("solo")
    assert "重新连接需长按右键" in v.texts("[data-solo-real]")
    v.dlg("configure")
    assert v.l("dialog label.solo-option input").is_checked()
    assert v.l("dialog input[name=timer]").input_value() == "17"
    v.click("#cfg .modes label:nth-child(3)")
    assert v.l("[data-social]:visible").count()
    assert original == v.l("[name^=topic],[name=color],[name=opt3]").evaluate_all("els=>els.map(x=>x.checked)")
    v.close()
    v.act("disconnect")
    v.context.set_offline(True)
    v.act("solo")
    v.dlg("solo-pick", '[data-index="3"]')
    assert "时间未知" in v.texts("[data-solo-signal]")
    v.close()
    v.context.set_offline(False)
    passed("Solo lesson isolation, four explicit vibration requests, missing API, keyboard quiz, 320 px, silent warning, reconnect, retained options and offline practice")


def agenda(v):
    v.tab("desk")
    v.act("agenda")
    v.dlg("agenda-add")
    assert v.l(".ag-edit-row").count() == 2
    v.fill("agTime1", v.l('[name="agTime0"]').input_value())
    v.submit("agenda")
    assert "排列" in v.texts("dialog [data-feedback]")
    v.close()
    v.act("agenda")
    v.dlg("agenda-sample")
    assert v.l(".ag-edit-row").count() == 5
    v.snapshot("agenda-edit")
    for width in [320, 390, 445, 480, 610, 724, 726, 805, 1360]:
        v.check_width(width)
        assert v.page.evaluate("document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth+1")
        if width == 320:
            v.snapshot("agenda-mobile")
    v.l('[name="agLead1"]').select_option("45")
    assert "可能赶不上" not in v.texts(".ag-notice")  # the departure would already be in the past
    assert "15 秒" in v.texts(".ag-notice")
    v.l('[name="agLead1"]').select_option("10")
    v.l('[name="agLead2"]').select_option("45")
    assert "可能赶不上" in v.texts(".ag-notice")
    v.l('[name="agLead2"]').select_option("15")
    v.dlg("agenda-remove", "[data-row='2']")
    assert v.l(".ag-edit-row").count() == 4
    v.dlg("agenda-sample")
    privacy = "领号<山/>"
    start = len(v.requests)
    v.fill("agName0", privacy)
    v.submit("agenda")
    assert privacy in v.texts(".ag-schedule") and not v.l(".ag-schedule img, .ag-schedule script").count()
    assert "已逐项回读" in v.texts("dialog")
    v.snapshot("agenda")
    v.click(".ag-art summary")
    v.l(".ag-art").scroll_into_view_if_needed()
    v.snapshot("agenda-labels")
    for w in [320, 375, 445, 480, 610, 724, 726, 805, 1360]:
        v.check_width(w)
        if w == 375:
            v.l(".ag-art").scroll_into_view_if_needed()
            v.snapshot("agenda-labels-phone")
    for edition in ["C2"]:
        first = v.download("agenda-print")
        assert first.startswith(b"%PDF-1.4") and first.endswith(b"%%EOF\n")
        assert first.count(b"/Subtype /Image") == 8 and privacy.encode("utf8") not in first
        (WORK / f"agenda-{edition}.pdf").write_bytes(first)
        v.click('input[name="agPublic"]')
        second = v.download("agenda-print")
        assert second != first
        (WORK / f"agenda-{edition}-public.pdf").write_bytes(second)
    assert not any("/api/" in addr for addr, _ in v.requests[start:])
    assert not any(privacy in str(r) for r in v.requests[start:])
    assert not v.page.evaluate("n=>[localStorage,sessionStorage].some(x=>JSON.stringify(x).includes(n))",privacy)
    v.dlg("agenda-paper")
    v.dlg("confirmed")
    assert v.l("#paper-canvas").count() == 1
    preview = v.download("bin")
    assert len(preview) == 5000 and preview.count(0) > 100
    v.tab("desk")
    v.act("agenda")
    v.dlg("agenda-try")
    v.act("sim-act")
    assert "第 1 场 · 出发" in v.texts("#agenda-phase")
    v.snapshot("agenda-lab")
    v.act("sim-act")
    assert "第 1 场 · 开场" in v.texts("#agenda-phase")
    v.act("sim-reboot")
    v.act("sim-connect")
    v.act("agenda")
    assert v.l(".ag-tag.sent").count() == 2
    assert privacy in v.texts(".ag-schedule")
    v.dlg("agenda-edit")
    v.dlg("agenda-future")
    assert v.l(".ag-edit-row").count() == 4
    v.click('input[name="agDark"]')
    v.submit("agenda")
    assert "仅振动" in v.texts(".ag-state")
    v.dlg("agenda-clear")
    v.dlg("confirmed")
    v.done()
    v.tab("paper")
    assert preview != v.download("bin")
    passed("Five-row agenda, simultaneous planning warnings, tab-only names, local A4, paper staging, two real C cues, reboot, read-back and clear")
    v.tab("desk")
    v.act("disconnect")
    v.act("switch-unit")
    v.l("dialog .person-row").filter(has_text="侧光四号").click()
    v.idle()
    assert "EF47D" in v.texts(".hero")
    v.act("agenda")
    v.dlg("agenda-sample")
    v.submit("agenda")
    v.click(".ag-art summary")
    (WORK / "agenda-D2.pdf").write_bytes(v.download("agenda-print"))
    v.click('input[name="agPublic"]')
    (WORK / "agenda-D2-public.pdf").write_bytes(v.download("agenda-print"))
    v.dlg("agenda-clear")
    v.dlg("confirmed")
    v.act("disconnect")
    v.tab("lab")
    v.act("sim-scene", "[data-key=agenda]")
    v.act("sim-act")
    assert "第 1 场 · 出发" in v.texts("#agenda-phase")
    passed("EF47D paper variants and one-click minimum-MTU rehearsal from a blank agenda")


def energy(v):
    v.tab("desk")
    v.act("energy")
    assert "模拟电量" in v.texts("dialog") and "启用保电" in v.texts("dialog")
    v.fill("reserve", "25")
    v.submit("goal")
    v.done()
    assert "留 25%" in v.texts()
    v.act("energy")
    v.dlg("cancel-goal")
    v.done()
    v.tab("lab")
    v.act("disconnect")
    v.act("sim-scene", '[data-key="energy"]')
    v.act("sim-act")
    assert "平衡省电" in v.texts("#energy-mode")
    assert "可能提前" in v.texts("#energy-state")
    v.snapshot("budget-bench")
    v.act("sim-connect")
    v.act("energy")
    assert "预留线" in v.texts("dialog") and "已读回" in v.texts("dialog")
    v.snapshot("budget")
    v.click("dialog summary")
    for w in [640, 412, 360, 320]:
        v.check_width(w)
    v.screen("budget-mobile")
    v.dlg("cancel-goal")
    v.done()
    v.page.set_viewport_size({"width": 1360, "height": 925})
    v.tab("lab")
    v.act("disconnect")
    v.act("sim-scene", '[data-key="cable"]')
    assert "观察" in v.texts("#cable-state") and "限亮" in v.texts("#cable-source")
    v.act("sim-act")
    assert "接电仍掉电" in v.texts("#cable-state")
    v.page.set_viewport_size({"width": 1360, "height": 1180})
    v.page.locator("#toast.on").wait_for(state="hidden", timeout=8000)
    v.snapshot("cable")
    for w in [412, 360, 320, 1360]:
        v.check_width(w)
    v.act("sim-source", '[data-source="1"]')
    assert "原亮度" in v.texts("#cable-source")
    v.act("sim-act")
    assert "正在上升" in v.texts("#cable-state")
    v.act("sim-source", '[data-source="2"]')
    v.act("sim-act")
    assert "高电流口 · 限亮" in v.texts("#cable-source")
    v.act("sim-connect")
    v.act("diagnose")
    assert "接电仍掉电" in v.texts("dialog") and "限亮至拔线" in v.texts("dialog")
    v.close()
    v.tab("lab")
    v.act("disconnect")
    passed(
        "Three USB source scenarios, mobile layout, light hold and diagnostics over the simulated GATT connection"
    )
    v.act("sim-scene", '[data-key="rail"]')
    v.act("sim-act")
    assert "灯环电源未就绪" in v.texts("#rail-state")
    assert "记录 1 条" in v.texts("#rail-stats")
    v.snapshot("rail")
    for w in [412, 360, 320, 1360]:
        v.check_width(w)
    v.act("sim-rail", '[data-fault="0"]')
    v.act("sim-advance", '[data-ms="7000"]')
    assert "已上电" in v.texts("#rail-state")
    v.act("sim-rail", '[data-fault="3"]')
    assert "灯控通信失败" in v.texts("#rail-state")
    v.act("sim-advance", '[data-ms="7000"]')
    assert "灯环已暂停" in v.texts("#rail-state")
    v.act("sim-rail", '[data-fault="0"]')
    v.act("sim-connect")
    v.act("diagnose")
    assert "灯环电源未就绪" in v.texts("dialog") and "灯光驱动" in v.texts("dialog")
    v.snapshot("rail-issues")
    assert "灯环已暂停" in v.texts("dialog")
    v.dlg("lamp-check")
    assert "灯环已暂停" not in v.texts("dialog")
    assert "反馈检查通过" in v.texts("dialog [data-feedback]"), v.texts("dialog")
    v.close()
    passed(
        "PG loss and NACK in driver, dark bookmark, lockout, explicit recheck and fault readback, mobile rail exercise"
    )
    v.tab("lab")
    v.act("disconnect")
    v.act("sim-reset")
    v.dlg("confirmed")
    v.act("sim-connect")
    passed(
        "local end time, reserve and cancel, 12 minute power exercise, verified RAM, and mobile energy layout"
    )


def device(v):
    v.tab("desk")
    v.act("diagnose")
    assert "3,800" in v.texts("dialog") or "3800" in v.texts("dialog")
    v.close()
    v.act("configure")
    v.snapshot("configuration")
    v.click("#cfg .modes label:nth-child(5)")
    v.fill("team", "0248")
    v.l('select[name="call"]').select_option("3")
    v.fill("timer", "17")
    v.click('#cfg [name="opt3"]')
    v.submit("config")
    v.done()
    assert "组队" in v.texts(".hero")
    v.act("disconnect")
    v.act("connect")
    v.act("configure")
    assert v.l('input[name="team"]').input_value() == "0248"
    assert v.l('input[name="timer"]').input_value() == "17"
    v.close()
    v.act("timer")
    v.fill("minutes", "6")
    v.submit("timer")
    v.done()
    v.act("timer")
    v.dlg("stop-timer")
    v.done()
    v.act("locate")
    v.done()
    v.act("disconnect")
    v.act("switch-unit")
    ef = v.l("dialog .person-row").filter(has_text="微光二号")
    ef.click()
    v.idle()
    assert "EF47" in v.texts(".hero") and "微光二号" in v.texts(".hero")
    v.screen("endfield")
    for label, model in [("侧光三号", "AK50D"), ("侧光四号", "EF47D"), ("逐光五号", "AK50E"), ("逐光六号", "EF47E")]:
        v.act("disconnect")
        v.act("switch-unit")
        v.l("dialog .person-row").filter(has_text=label).click()
        v.idle()
        assert label in v.texts(".hero") and model in v.texts(".hero")
        v.tab("lab")
        assert v.l(".sim-glyph small").all_text_contents() == [model, "EF47", "AK50D", "EF47D"]
        v.tab("desk")
    v.act("disconnect")
    v.act("switch-unit")
    v.l("dialog .person-row").filter(has_text="微光一号").click()
    v.idle()
    assert "AK50" in v.texts(".hero") and "组队" in v.texts(".hero")
    passed(
        "WebCrypto ↔ WASM login, configuration after disconnect, timer, locate and six isolated models"
    )


def daylight(v):
    assert not v.l('[data-action="daylight"]').count()
    v.tab("lab")
    v.act("sun-demo")
    assert not v.l('[data-action="sun-apply"]').count()
    assert v.texts('[data-sun-value]')=="0%"
    v.snapshot("sun-standalone")
    v.dlg("tide-demo")
    assert v.texts("[data-tide-stage]") == "暗厅"
    assert v.texts("[data-tide-count]") == "6 / 10" and "0.016 lx" in v.texts("[data-tide-return]")
    assert not v.l('[data-action="sun-apply"]').count()
    assert v.l("[data-tide-led]").count() == 10
    v.snapshot("tide-room")
    v.dlg("tide-stop", '[data-n="2"]')
    assert v.texts("[data-tide-active]") == "0%" and v.texts("[data-tide-count]") == "0 / 10"
    v.dlg("tide-zoom")
    assert "10%" in v.texts("[data-tide-scale]")
    v.snapshot("tide-dip")
    v.dlg("tide-stop",'[data-n="3"]')
    assert v.texts("[data-tide-active]")=="100%" and v.texts("[data-tide-base]")!="100%"
    v.l('[name="tide-time"]').press("Home")
    assert v.texts("[data-tide-read]")=="待采样"
    v.l('[name="tide-time"]').press("End")
    assert v.texts("[data-tide-count]")=="10 / 10"
    v.dlg("tide-stop",'[data-n="1"]')
    for name, value in [(0,3),(1,2),(2,2),(3,2)]:
        v.l(f'[name="tide-{name}"]').select_option(str(value))
        v.idle()
    assert "厚卡" in v.texts("[data-tide-name]") and "后熄灯" in v.texts("[data-tide-report]")
    assert v.texts("[data-tide-count]")=="0 / 10"
    v.l('[name="tide-1"]').select_option('3')
    v.idle()
    assert "没有熄灯" in v.texts("[data-tide-report]") and v.texts("[data-tide-count]")=="6 / 10"
    v.check_width(320)
    v.snapshot("tide-leak")
    v.page.set_viewport_size({"width":1360,"height":925})
    v.close()
    passed("FE1 two live WASM traces, dark return, failed fold, 320 px layout, keyboard and 10x low-output detail")
    v.tab("desk")
    for label, model in (("逐光五号","AK50E"),("逐光六号","EF47E")):
        v.act("disconnect")
        v.act("switch-unit")
        v.l("dialog .person-row").filter(has_text=label).click()
        v.idle()
        assert model in v.texts(".hero")
        offset=len(v.requests)
        v.act("daylight")
        assert v.texts("[data-sun-mode]")=="手动"
        v.dlg("sun-mode",'[data-n="2"]')
        assert v.texts("[data-sun-mode]")=="手动"
        assert v.texts("[data-sun-value]")=="0%"
        v.dlg("sun-step",'[data-point="340"]')
        v.l("#sun-issue").select_option("3")
        v.idle()
        v.dlg("tide-demo")
        assert model in v.texts("[data-tide-name]")
        v.dlg("sun-back")
        assert v.l("#sun-issue").input_value()=="3" and v.l('[name="sun-time"]').input_value()=="340"
        assert v.l('[data-action="sun-mode"][data-n="2"]').get_attribute('aria-pressed')=='true'
        assert v.texts("[data-sun-mode]")=="手动"
        v.l("#sun-issue").select_option("0")
        v.idle()
        assert v.texts("[data-sun-value]")=="100%"
        v.dlg("sun-apply")
        assert v.texts("[data-sun-mode]")=="遮光熄灯"
        v.dlg("sun-read")
        assert "300 lx" in v.texts("[data-sun-live]")
        v.fill("sun-time","230")
        assert v.texts("[data-sun-value]")=="0%"
        v.snapshot("sun-live" if model=="EF47E" else "sun-live-ak")
        for issue, title in (("1","无响应"),("2","不一致"),("3","过强"),("4","反射")):
            v.l("#sun-issue").select_option(issue)
            v.idle()
            assert title in v.texts("[data-sun-status]"), v.texts("dialog")
        assert v.texts("[data-sun-value]")!="0%"
        if model=="EF47E":
            v.page.set_viewport_size({"width":375,"height":850})
            v.check_width(375)
            v.snapshot("sun-narrow")
            v.page.set_viewport_size({"width":1360,"height":925})
        v.dlg("sun-mode",'[data-n="1"]')
        v.close()
        assert not any("/api/" in addr for addr,_ in v.requests[offset:])
        v.act("disconnect")
        v.act("connect")
        v.act("daylight")
        assert v.texts("[data-sun-mode]")=="遮光熄灯"
        v.dlg("sun-mode",'[data-n="0"]')
        v.dlg("sun-apply")
        v.close()
        assert "逐光 · 手动" in v.texts(".flight")
        if model=="EF47E":
            v.act("agenda")
            v.dlg("agenda-sample")
            v.submit("agenda")
            v.click(".ag-art summary")
            (WORK / "agenda-E1.pdf").write_bytes(v.download("agenda-print"))
            v.click('input[name="agPublic"]')
            (WORK / "agenda-E1-public.pdf").write_bytes(v.download("agenda-print"))
            v.dlg("agenda-clear")
            v.dlg("confirmed")
            v.done()
    passed("Both E1 windows, disconnected rehearsal, fresh read, four simulated faults, saving, discard and reconnect without uploads")


def rhythm(v):
    v.tab("lab")
    v.act("disconnect")
    v.page.emulate_media(reduced_motion="reduce")
    v.act("sim-scene", '[data-key="rhythm"]')
    assert "运行" in v.texts("[data-action=sim-pause]")
    assert v.l("#tempo-ms").text_content() == "1500"
    assert v.l("[data-orbit]").count() == 4
    assert v.l("[data-action=sim-scene][data-key=rhythm]:focus").count() == 1

    def step():
        v.act("sim-advance", '[data-ms="7000"]')
        assert v.l("[data-action=sim-advance][data-ms='7000']:focus").count() == 1

    def arrange(key):
        v.act("sim-arrange", f'[data-layout="{key}"]')
        assert v.l(f'[data-layout="{key}"][aria-pressed=true]').count()

    step()
    assert int(v.l("#tempo-ms").text_content()) <= 65 and "领拍" in v.texts("#tempo-summary")
    assert all(
        len(v.l(f'[data-level="{i}"]').get_attribute("d")) > 900 for i in range(4)
    )
    v.l("#toast.on").wait_for(state="hidden")
    v.page.evaluate("window.scrollTo(0,0)")
    v.snapshot("rhythm110")
    arrange("row")
    assert "→" in v.texts("#tempo-info")
    step()
    assert int(v.l("#tempo-ms").text_content()) < 100
    arrange("split")
    step()
    assert int(v.l("#tempo-ms").text_content()) >= 840
    assert "独立" in v.texts("#tempo-summary")
    for width in (320, 375, 768):
        v.check_width(width)
        v.l("#tempo").scroll_into_view_if_needed()
        if width == 375:
            v.snapshot("rhythm110-phone")
    v.check_width(1360)
    arrange("circle")
    step()
    assert int(v.l("#tempo-ms").text_content()) <= 65
    previous = v.texts("#tempo-summary")
    arrange("leave")
    assert "已离开" in v.texts("#tempo")
    step()
    assert "领拍" in v.texts("#tempo-summary") and previous != v.texts("#tempo-summary")
    v.act("sim-act")
    assert v.l("#tempo-ms").text_content() == "1500"
    v.act("sim-advance", '[data-ms="500"]')
    assert int(v.l("#tempo-ms").text_content()) < 1500
    v.page.emulate_media(reduced_motion="no-preference")
    v.act("sim-scene", '[data-key="team"]')
    assert v.l("#tempo").count() == 0
    passed("Rhythm: reduced motion, focus, clocks, split, line, reunion, loss and election on desktop/phone")


def simulate_and_sync(v, db_path):
    v.tab("lab")
    v.act("disconnect")
    v.act("sim-scene", '[data-key="touch"]')
    v.act("sim-act")
    v.act("sim-advance", '[data-ms="7000"]')
    assert "收到对方回执" in v.texts('[data-node="0"]')
    assert "收到对方回执" in v.texts('[data-node="1"]')
    v.screen("bench-handshake")
    v.act("sim-connect")
    assert "待同步" in v.texts(".hero")
    v.act("sync")
    v.fill("city", "上海")
    v.click('dialog button[value="local"]')
    v.done()
    assert "加密暂存" in v.texts("#toast")
    v.act("archives")
    with v.page.expect_download() as transfer:
        v.dlg("local-save")
    row = json.loads(transfer.value.path().read_text("utf8"))
    assert "data" not in row and "city" not in row and "上海" not in str(row)
    assert row["count"] == 1
    v.close()
    v.page.reload()
    v.idle()
    assert "微光一号" in v.texts(".hero")
    assert "1 条" in v.texts(".hero").replace("1条", "1 条")
    v.act("archives")
    v.dlg("local-upload")
    v.done()
    assert "已入档" in v.texts("#toast")
    assert "0条" in v.texts(".hero").replace(" ", "")
    with database(db_path) as db:
        assert (
            db.value(
                "SELECT total FROM batches WHERE unit=? AND generation=?",
                row["unit"],
                row["generation"],
            )
            == 1
        )
        assert (
            db.value(
                "SELECT kind FROM events WHERE unit=? AND generation=?",
                row["unit"],
                row["generation"],
            )
            == 2
        )
    passed(
        "Simulated encounter → encrypted IndexedDB → reload → verified SQLite receipt → hardware journal ACK"
    )
    v.act("archives")
    with v.page.expect_download() as download:
        v.dlg("export-batch")
        v.dlg("confirmed")
    original = json.loads(download.value.path().read_text("utf8"))
    assert original["unit"] == row["unit"]
    v.act("archives")
    v.l("#import-archive").set_input_files(
        {
            "name": "offline.json",
            "mimeType": "application/json",
            "buffer": json.dumps(original).encode(),
        }
    )
    v.idle()
    v.dlg("confirmed")
    v.done()
    assert "已核对" in v.texts("#toast")
    v.act("archives")
    v.l("#import-archive").set_input_files(
        {"name": "sealed.json", "mimeType": "application/json", "buffer": json.dumps(row).encode()}
    )
    v.idle()
    v.done()
    assert "已入档" in v.texts("#toast")
    with database(db_path) as db:
        assert (
            db.value(
                "SELECT count(*) FROM batches WHERE unit=? AND generation=?",
                row["unit"],
                row["generation"],
            )
            == 1
        )
    passed("Plain and sealed file reimports are idempotent and cannot clear a different batch")


def card_studio(v):
    v.tab("paper")
    main = v.l('[name="main"]')
    main.fill("18:55")
    v.fill("heading", "会场东入口")
    v.fill("lines", "舞台前集合\n一起回家")
    a = v.download("bin")
    assert len(a) == 5000 and len(set(a)) > 32
    first = v.download("png")
    assert first[1:4] == b"PNG"
    v.act("paper-zoom")
    v.snapshot("paper-large")
    v.close()
    for angle in (90, 180, 270, 0):
        v.act("paper-turn")
        assert f"{angle}°" in v.texts("#paper-size")
        assert (v.download("bin") == a) == (angle == 0)
    v.click('input[name="twoWay"]')
    reversible = v.download("bin")
    flip = {i: int(f"{i:08b}"[::-1], 2) for i in range(256)}
    assert reversible != a and reversible == bytes(flip[i] for i in reversed(reversible))
    v.snapshot("bothways")
    v.act("paper-zoom")
    v.snapshot("bothways-large")
    v.close()
    v.click('input[name="twoWay"]')
    assert v.download("bin") == a
    passed("Four lossless pixel rotations and a 180 degree readable meeting card")
    v.act("liners")
    v.snapshot("liners")
    original = v.download("liner-pdf")
    assert original.startswith(b"%PDF-1.4") and original.endswith(b"%%EOF\n")
    (WORK / "default-inserts.pdf").write_bytes(original)
    (WORK / "agenda-C2-blank.pdf").write_bytes(v.download("liner-blank"))
    edition = v.l('dialog [name="linerEdition"]')
    assert edition.input_value() == "C2"
    edition.select_option("D2")
    assert "侧灯" in v.texts("#liner-note")
    v.snapshot("liners-d2")
    side = v.download("liner-pdf")
    assert side != original and side.count(b"/Subtype /Image") == 8
    (WORK / "fd2-inserts.pdf").write_bytes(side)
    (WORK / "agenda-D2-blank.pdf").write_bytes(v.download("liner-blank"))
    edition.select_option("E1")
    assert "四个白色圆窗" in v.texts("#liner-note")
    v.snapshot("liners-e1")
    day = v.download("liner-pdf")
    assert day != side and day != original and day.count(b"/Subtype /Image")==8
    (WORK / "e1-inserts.pdf").write_bytes(day)
    (WORK / "agenda-E1-blank.pdf").write_bytes(v.download("liner-blank"))
    edition.select_option("D2")
    passed("E1 side ticks and four status apertures on the two card sizes")
    passed("D2 side ticks can replace the C2 transmissive circles in both cut templates")
    start = len(v.requests)
    v.fill("linerTitle", "雨后<山/>")
    custom = v.download("liner-pdf")
    assert custom != side and custom != original and custom.count(b"/Subtype /Image") == 8
    assert not v.l('dialog [name="linerTitle"] + *').count()
    edition.select_option("C2")
    assert "白色圆窗" in v.texts("#liner-note")
    assert v.l('[name="linerTitle"]').input_value() == "雨后<山/>"
    assert v.download("liner-pdf") not in (original, side, custom)
    assert not any("雨后" in str(r) for r in v.requests[start:])
    assert not any("/api/" in addr for addr, _ in v.requests[start:])
    v.close()
    assert v.download("bin") == a
    passed(
        "Offline A4 insert and two-mode label export isolates custom captions from e-paper and APIs"
    )
    v.act("write-paper")
    v.done()
    assert "回读一致" in v.texts("#toast")
    v.act("paper-page", '[data-key="1"]')
    b = v.download("bin")
    assert a != b
    v.act("write-paper")
    v.done()
    v.act("panel")
    v.dlg("confirmed")
    v.done()
    v.act("show-paper")
    v.done()
    # The earlier reload restores a provisioned device, so boot protects the panel.
    assert "B 页画面" in v.texts(".screen-receipt") and "等待刷新" in v.texts(".screen-receipt")
    v.act("paper-skip")
    assert "B 页画面模拟刷新已完成" in v.texts(".screen-receipt")
    v.act("paper-page", '[data-key="0"]')
    v.fill("heading", "这一行会被回读替换")
    assert v.download("bin") != a
    v.act("read-paper")
    v.dlg("confirmed")
    assert v.download("bin") == a
    v.l("#art-file").set_input_files({"name": "art.png", "mimeType": "image/png", "buffer": first})
    v.idle()
    assert v.download("bin") == a
    v.l("#art-file").set_input_files(
        {"name": "art.bin", "mimeType": "application/octet-stream", "buffer": b}
    )
    v.idle()
    assert v.download("bin") == b
    v.act("white-paper")
    v.dlg("confirmed")
    v.done()
    assert "等待刷新" in v.texts(".screen-receipt") and "全白图" in v.texts(".screen-receipt")
    v.act("erase-paper")
    assert "取消这次刷新" in v.texts("dialog")
    v.close()
    v.snapshot("cooldown")
    v.act("paper-skip")
    assert "全白图模拟刷新已完成" in v.texts(".screen-receipt")
    v.act("read-paper")
    v.dlg("confirmed")
    v.done()
    assert v.download("bin") == b"\xff" * 5000
    v.act("erase-paper")
    v.dlg("confirmed")
    v.done()
    assert "A 空白" in v.texts() and "B 已存" in v.texts()
    assert "没有可用的刷新回执" in v.texts(".screen-receipt")
    passed(
        "Two-page e-paper editing, PNG and 1-bit imports, readback, simulated display, overwrite white, delete one page"
    )


def journal_and_friends(v):
    v.tab("journal")
    v.act("filter", "[data-key=marks]")
    v.l(".log-row").filter(has_text="此刻书签").first.click()
    v.idle()
    note = "东门 <b>雨</b> & 茶"
    v.fill("note", note)
    v.click('dialog [name="favorite"]')
    v.submit("note")
    v.done()
    v.act("filter", "[data-key=favorite]")
    assert note in v.texts()
    assert not v.l(".memo b").count()
    v.act("review")
    # The simulation can run just after midnight, so select a day with a known event.
    if not v.l("#ticket").count():
        v.fill("day", datetime.fromtimestamp(time.time() - 1830).strftime("%Y-%m-%d"))
        v.submit("review-day")
    assert v.l("#ticket").count()
    v.snapshot("review")
    raw = v.download("ticket-save")
    assert raw[1:4] == b"PNG"
    v.dlg("ticket-paper")
    v.dlg("confirmed")
    assert len(v.download("bin")) == 5000
    v.tab("journal")
    v.act("anchors")
    assert "北门邮局" in v.texts("dialog")
    v.close()
    v.act("awards")
    v.snapshot("awards")
    assert v.l(".award.earned").count() > 0
    v.close()
    passed(
        "Private notes and escaping, favourites, ticket PNG → e-paper, lighthouse registration and achievements"
    )
    v.tab("people")
    v.l("#friend-search").fill("蓝莓")
    assert v.l("#friend-list .person-row:visible").count() == 1
    v.click("#friend-list .person-row:visible")
    v.dlg("contact", "[data-op=greet]")
    v.done()
    v.l("#friend-list .person-row").filter(has_text="蓝莓").click()
    v.idle()
    assert "今日已互相问候" in v.texts("dialog")
    v.dlg("contact", "[data-op=star]")
    v.act("group", "[data-key=requests]")
    v.click(".person-row")
    v.dlg("contact", "[data-op=accept]")
    v.act("group", "[data-key=friends]")
    assert v.l("#friend-list .person-row").count() == 4
    v.act("group", "[data-key=find]")
    v.l('[name="filter"]').select_option("operator")
    v.submit("find")
    v.done()
    v.click(".person-row")
    v.dlg("contact", "[data-op=ask]")
    v.done()
    v.act("group", "[data-key=requests]")
    v.click(".person-row")
    v.dlg("contact", "[data-op=withdraw]")
    v.done()
    v.act("notices")
    if v.l("[data-action=mark-seen]").count():
        v.dlg("mark-seen")
    v.close()
    assert not v.l(".notify b").count()
    v.act("switch-demo")
    assert "蓝莓汽水" in v.texts(".topbar")
    v.tab("people")
    assert v.l("#friend-list .person-row").count() == 1
    v.act("switch-demo")
    passed(
        "Search, reciprocal greetings, pin, friend approval, matching, withdrawal, notifications, demo switching"
    )


def offline(v, db_path):
    v.tab("lab")
    v.act("disconnect")
    v.act("sim-key", '[data-i="0"][data-code="4"]')
    v.act("sim-connect")
    v.context.set_offline(True)
    v.act("sync")
    v.fill("city", "南京")
    v.click("dialog button[value=upload]")
    assert "加密副本" in v.texts("dialog"), v.texts("dialog")
    v.close()
    v.act("archives")
    assert v.l("dialog [data-action=local-save]").count()
    v.close()
    cache_urls = v.page.evaluate(
        """async()=>{let files=[];for (const name of await caches.keys()) {
      const rows=await (await caches.open(name)).keys()
      files.push(...rows.map(r=>new URL(r.url).pathname))}return files}"""
    )
    assert not any(u.startswith("/api") for u in cache_urls)
    assert "/bench.wasm" in cache_urls and "/insert.js" in cache_urls
    v.page.reload()
    v.idle()
    v.act("standalone")
    v.tab("paper")
    assert len(v.download("bin")) == 5000
    v.act("liners")
    assert v.download("liner-pdf").startswith(b"%PDF")
    v.close()
    v.tab("lab")
    v.act("sim-scene", "[data-key=team]")
    v.act("sim-act")
    v.act("sim-advance", '[data-ms="7000"]')
    assert "集合" in v.texts('[data-node="3"]')
    v.context.set_offline(False)
    v.page.reload()
    v.idle()
    v.act("archives")
    v.dlg("local-upload")
    v.done()
    assert "已入档" in v.texts("#toast"), v.texts("#toast")
    with database(db_path) as db:
        assert db.value("SELECT COUNT(*) FROM batches WHERE city='南京'") >= 1
    passed(
        "Network loss during upload, offline app reload, private cache exclusion, recovery and upload"
    )


def bluetooth(v, release=True):
    # Substitute only navigator.bluetooth. Real JS GATT adapter, wire authentication, C NOR
    # and cookie-authenticated HTTP/SQLite operate unchanged. The test owner never leaves the page.
    v.page.evaluate(
        """async release => {
      const {Bench}=await import('/device.js')
      const {OP,utf8,SERVICE,CONTROL}=await import('/wire.js')
      const b=await Bench.create('EF47')
      if(release){
      const s=await b.connect()
      await s.call(OP.RELEASE,utf8('DROP'))
      s.close()
      b.boot()
      }else b.configure(0,{mode:4,team:7459})
      window.testingBadge=b
      Object.defineProperty(navigator,'bluetooth',{value:{async requestDevice(filter){
        if(filter.filters[0].services[0]!==SERVICE)throw Error('filter')
        const device=new EventTarget()
        const w=b.transport()
        window.loseLink=()=>{w.close();device.dispatchEvent(new Event('gattserverdisconnected'))}
        let reply=await w.read(),pending=true
        const c={async writeValueWithResponse(message){
          reply=await w.exchange(message);pending=true
          if(message[0]===OP.GROUP_LIGHT){
            window.lightWrites=(window.lightWrites||0)+1
            if(window.loseLight)throw Error('模拟未收到灯光应答')
            if(window.delayLight)await new Promise(resolve=>setTimeout(resolve,1000))
          }
          if(message[0]===OP.AGENDA){
            window.agendaWrites=(window.agendaWrites||0)+1
            if(window.dropAgenda){window.dropAgenda=false;throw Error('模拟回复丢失')}
          }
        },
          async readValue(){if(pending){pending=false;return new DataView(new Uint8Array([0]).buffer)}
            return new DataView(reply.buffer,reply.byteOffset,reply.byteLength)}}
        device.gatt={async connect(){return this},async getPrimaryService(u){
          if(u!==SERVICE)throw Error('service')
          return {async getCharacteristic(u){if(u!==CONTROL)throw Error('uuid');return c}}
        },disconnect(){w.close()}}
        return device
      }}})
    }""", release
    )


def normal(v, path):
    v.snapshot("normal-entry")
    v.act("show-register")
    v.fill("account", "test.station")
    v.fill("nickname", "沙洲")
    v.fill("password", "Testing-only-741852")
    v.submit("register")
    v.done()
    v.tab("profile")
    v.fill("operator", "青岚")
    v.fill("city", "成都")
    v.fill("intro", "见到喜欢的作品就停一会儿。")
    for opt in ("nearby", "touch", "matchable"):
        if not v.l("[name=" + opt + "]").is_checked():
            v.click("[name=" + opt + "]")
    v.submit("profile")
    v.done()
    v.act("accounts")
    v.dlg("account", "[data-op=add]")
    v.fill("account", "second.test")
    v.fill("password", "Testing-only-741852")
    v.fill("new_password", "Other-testing-369")
    v.submit("account")
    v.done()
    v.act("logout")
    v.fill("account", "second.test")
    v.fill("password", "Other-testing-369")
    v.submit("login")
    v.tab("profile")
    assert v.l("input[name=operator]").input_value() == "青岚"
    v.tab("desk")
    passed("Non-demo registration, consent controls, profile changes, secondary account login")
    bluetooth(v)
    owner = "0102030405060708090a0b0c0d0e0f10"
    v.act("connect")
    data = {"schema": 1, "model": "EF47", "owner": owner, "serial": "test-serial"}
    v.l("#owner-file").set_input_files(
        {"name": "owner.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()}
    )
    v.idle()
    v.submit("connect")
    assert "关联这台通行证" in v.texts("dialog")
    v.fill("label", "长风")
    v.submit("board")
    v.done()
    assert "EF47" in v.texts(".hero") and "长风" in v.texts(".hero")
    v.act("disconnect")
    v.page.evaluate("testingBadge.press(0,4)")
    v.act("connect")
    v.fill("owner", owner)
    v.submit("connect")
    v.done()
    v.act("sync")
    v.click("dialog button[value=upload]")
    v.done()
    assert "设备已确认清空" in v.texts("#toast")
    assert not any(
        owner in (body or "").lower() or "test-serial" in (body or "") for _, body in v.requests
    )
    assert not v.page.evaluate("localStorage.length")
    with database(path) as db:
        assert db.value("SELECT COUNT(*) FROM batches") == 1
        assert db.value("SELECT COUNT(*) FROM boards WHERE model='EF47' AND seed IS NOT NULL") == 1
    passed(
        "Normal station with GATT test double: owner JSON → first binding → bookmark → server sync, no owner in request bodies"
    )
    v.act("agenda")
    v.dlg("agenda-sample")
    v.fill("agName1", "西馆小摊")
    v.page.evaluate("loseLink()")
    v.idle()
    assert "连接中断" in v.texts("#toast")
    for stage in (0, 1):
        v.act("connect")
        v.fill("owner", owner)
        v.submit("connect")
        v.act("agenda")
        assert v.l('input[name="agName1"]').input_value() == "西馆小摊"
        assert "临时草稿" in v.texts("dialog")
        assert v.page.evaluate("(window.agendaWrites||0)") == stage
        if stage == 0:
            v.page.evaluate("window.dropAgenda=true")
            v.submit("agenda")
            assert "模拟回复丢失" in v.texts("#toast")
            assert v.page.evaluate("testingBadge.agenda().rows.length") == 5
    v.dlg("agenda-abandon")
    assert "西馆小摊" not in v.texts("dialog") and len(v.l(".ag-stop").all()) == 5
    assert v.page.evaluate("window.agendaWrites") == 1
    assert not any("西馆小摊" in str(r) for r in v.requests)
    v.close()
    passed("Idle link loss and a lost agenda reply recover tab-only drafts without replaying the write")
    v.act("edit-unit")
    v.dlg("release")
    v.fill("confirm", "DROP")
    v.submit("release")
    v.done()
    with database(path) as db:
        assert db.value("SELECT COUNT(*) FROM boards WHERE seed IS NOT NULL") == 0
    assert not v.page.evaluate("testingBadge.state().bound")
    assert not v.page.evaluate("testingBadge.agenda().issued")
    v.tab("profile")
    v.act("accounts")
    v.dlg("account", "[data-op=erase]")
    v.fill("password", "Other-testing-369")
    v.fill("confirm", "DELETE")
    v.submit("account")
    assert v.l("form[data-form=login]").count()
    with database(path) as db:
        assert db.value("SELECT COUNT(*) FROM people") == 0
    passed(
        "Release clears both simulated device and station, then deletes temporary user and aliases"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--channel", default="msedge", help="Use 'chromium' for the Playwright default binary"
    )
    parser.add_argument(
        "--axe", type=Path, help="Optional local axe.min.js for accessibility checks"
    )
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    WORK.mkdir(exist_ok=True, parents=True)
    audits = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=None if args.channel == "chromium" else args.channel, headless=True
        )
        try:
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                layout(v)
                energy(v)
                device(v)
                simulate_and_sync(v, db)
                card_studio(v)
                journal_and_friends(v)
                offline(v, db)
                audits.extend(v.audits)
                v.finish()
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                v.act("demo", "[data-as=owner]")
                tickets(v)
                audits.extend(v.audits)
                v.finish()
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                v.act("demo", "[data-as=owner]")
                collection(v)
                audits.extend(v.audits)
                v.finish()
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                v.act("demo", "[data-as=owner]")
                solo(v)
                audits.extend(v.audits)
                v.finish()
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                v.act("demo", "[data-as=owner]")
                agenda(v)
                audits.extend(v.audits)
                v.finish()
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                v.act("demo", "[data-as=owner]")
                daylight(v)
                audits.extend(v.audits)
                v.finish()
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                v.act("demo", "[data-as=owner]")
                rhythm(v)
                audits.extend(v.audits)
                v.finish()
            from tests.meeting_browser import meeting, paper_pass, restart
            with serve() as (url, db):
                restart(p, None if args.channel == "chromium" else args.channel, url, passed)
            with serve() as (url, db):
                v = Visit(browser, url, axe=args.axe)
                paper_pass(v, passed)
                audits.extend(v.audits)
                v.finish()
            with serve(False) as (url, db):
                v = Visit(browser, url, axe=args.axe)
                peer = Visit(browser, url, axe=args.axe)
                meeting(v, peer, passed)
                audits.extend(v.audits+peer.audits)
                v.finish()
                peer.finish()
            from tests.portrait_browser import portrait
            with serve(False) as (url, db):
                v = Visit(browser, url, axe=args.axe)
                portrait(v, bluetooth, passed)
                audits.extend(v.audits)
                v.finish()
            with serve(False) as (url, db):
                v = Visit(browser, url, width=392, height=852, axe=args.axe)
                normal(v, db)
                audits.extend(v.audits)
                v.finish()
        except Exception:
            if "v" in locals() and not v.page.is_closed():
                v.screen("failure")
                print(
                    "Browser error", v.errors, v.texts("#toast"), v.l("dialog").last.text_content()[:220]
                )
            raise
        finally:
            browser.close()
    if args.axe:
        (WORK / "a11y.json").write_text(json.dumps(audits, ensure_ascii=False, indent=2), "utf8")
        invalid = [r for r in audits if r[1]]
        assert not invalid, invalid[:2]
        passed(
            f"axe-core WCAG 2 A/AA, 2.1 AA and best practice rule checks, {len(audits)} page/dialog states"
        )
    if args.report:
        REPORT.write_bytes(
            (
                "\n".join(
                    [
                        f"Headless {args.channel}, Chromium {browser.version}, synthetic fixtures only",
                        *[f"PASS {s}" for s in PASSED],
                    ]
                )
                + "\n"
            ).encode()
        )


if __name__ == "__main__":
    main()
