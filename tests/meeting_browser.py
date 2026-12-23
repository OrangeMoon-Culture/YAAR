"""Fresh browser profiles, synthetic optical inputs and local station."""
from pathlib import Path
import base64


def step(v, key, i=None):
    extra = "" if i is None else f'[data-i="{i}"]'
    v.click(f'dialog.meeting [data-meet="{key}"]' + extra)
    if key not in ("close", "paper", "person"):
        v.l("dialog.meeting [data-meet-page]:not([aria-busy])").wait_for()


def code(v):
    v.l(".meet-badge canvas").wait_for()
    return "".join(v.l("dialog.meeting code").text_content().split())


def enroll(v, account, nick):
    v.act("show-register")
    v.fill("account", account)
    v.fill("nickname", nick)
    v.fill("password", "Local-only-fixture-7151")
    v.submit("register")
    v.done()
    v.act("meeting")
    step(v, "issue")
    return code(v)


def attachment(v, data, mime="image/png"):
    v.l("[data-meet-file]").set_input_files(
        {"name": "optical.png", "mimeType": mime, "buffer": data}
    )


def meeting(v, b, passed):
    left = enroll(v, "quiet.one", "云隙")
    right = enroll(b, "quiet.two", "苔原")
    assert left[3:7] == right[3:7] and left != right
    image = b.l("[data-code]").screenshot()
    for width in (320, 360, 392, 768, 1360):
        v.check_width(width)
        assert v.l(".meeting").evaluate("el=>el.scrollWidth<=el.clientWidth")
        if width == 392:
            v.snapshot("meet-card")
    v.check_width(392)
    step(v, "enable")
    step(v, "yes")
    assert "本机已留存" in v.texts("dialog.meeting")
    step(v, "close")
    # No previous run of the decoder. The first worker launch must also work offline.
    v.context.set_offline(True)
    v.page.reload()
    v.idle()
    first = len(v.requests)
    v.act("meeting")
    assert code(v) == left
    step(v, "scan")
    v.snapshot("meet-offline")
    attachment(v, image)
    v.l('[data-meet="hold"]').wait_for()
    assert "已核对，递给" not in v.texts(".meeting")
    assert right[-5:] in v.texts(".meet-review")
    step(v, "hold")
    assert "待递 · 1" in v.texts("dialog.meeting")
    step(v, "close")
    assert not [r for r in v.requests[first:] if "/api/" in r[0]]
    v.page.reload()
    v.idle()
    v.act("meeting")
    step(v, "sent")
    step(v, "pick", 0)
    assert v.l('[data-meet="hold"]').count() == 0
    step(v, "back")
    step(v, "scan")
    v.l("#meet-manual").fill(left)
    step(v, "verify")
    assert "自己的码" in v.texts(".meeting")
    step(v, "close")
    v.context.set_offline(False)
    v.page.reload()
    v.idle()
    v.act("meeting")
    step(v, "sent")
    step(v, "pick", 0)
    v.snapshot("meet-review")
    assert not [r for r in v.requests if r[0].endswith("/api/exchange.offer")]
    step(v, "offer")
    assert "本机待递 · 0" in v.texts(".meeting") and "未互递" in v.texts(".meeting")
    assert "苔原" not in v.texts(".meeting")
    step(b, "sent")
    step(b, "refresh")
    assert "已递出 · 0" in b.texts(".meeting") and left[-5:] not in b.texts(".meeting")
    passed(
        "Two private profiles, offline cold-start QR image worker, per-card tray, no automatic request on reconnect, one-sided privacy"
    )
    step(b, "scan")
    b.l("#meet-manual").fill(" ".join(left[i : i + 5].lower() for i in range(0, 35, 5)))
    b.l("#meet-manual").press("Enter")
    step(b, "offer")
    assert "云隙" in b.texts(".meeting")
    step(v, "refresh")
    assert "苔原" in v.texts(".meeting")
    v.snapshot("meet-both")
    step(v, "person", 0)
    v.l("#dialog[open]").wait_for()
    assert "苔原" in v.texts("#dialog")
    v.close()
    step(b, "withdraw", 0)
    step(b, "yes")
    v.act("meeting")
    step(v, "sent")
    step(v, "refresh")
    assert not v.l("[data-meet=person]").count()
    assert "苔原" not in v.texts(".meeting")
    for visitor in [b, v]:
        assert not any(
            r[1] and ("base64" in r[1] or "image/png" in r[1] or len(r[1]) > 400)
            for r in visitor.requests
        )
    passed(
        "Typed code, mutual label, public card, withdrawal and visual-code requests without pictures"
    )

    # A discarded permission prompt must never leave the camera running.
    step(v, "scan")
    v.page.evaluate(Path(__file__).with_name("canvas_camera.js").read_text(encoding="utf8"))
    v.page.evaluate("labCamera.mode='wait'")
    step(v, "camera")
    v.page.wait_for_function("!!labCamera.grant")
    step(v, "cancel-scan")
    v.page.evaluate("labCamera.grant()")
    v.page.wait_for_function("labCamera.released===1 && labCamera.ended()")
    v.page.evaluate("labCamera.mode='deny'")
    step(v, "camera")
    v.l("[data-message]").wait_for()
    assert "相机不可用" in v.texts(".meeting")
    v.page.evaluate("labCamera.mode='live'")
    step(v, "camera")
    v.page.wait_for_function("!labCamera.ended()")
    v.page.evaluate(
        """()=>{
      Object.defineProperty(document,'hidden',{value:true,configurable:true})
      document.dispatchEvent(new Event('visibilitychange'))
      delete document.hidden
    }"""
    )
    assert v.page.evaluate("labCamera.ended()")
    uri = "data:image/png;base64," + base64.b64encode(image).decode()
    v.page.evaluate(
        """async src=>{
       labCamera.image=new Image()
       labCamera.image.src=src
       await labCamera.image.decode()
    }""",
        uri,
    )
    step(v, "camera")
    v.l('[data-meet="offer"]').wait_for()
    assert v.page.evaluate("labCamera.ended() && labCamera.requests.every(r=>r.audio===false)")
    assert right[-5:] in v.texts(".meet-review")
    step(v, "back")
    # Embedded URLs never reach the visible UI or network. Two codes never preselect a target.
    foreign, pair = v.page.evaluate(
        """async (codes)=>{
      const {encodeQR}=await import('/qr-code.js')
      return [[codes[2]],codes.slice(0,2)].map(list=>{
        const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d')
        canvas.width=420*list.length;canvas.height=420
        ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,420)
        ctx.fillStyle='black'
        list.forEach((code,k)=>{
          const q=encodeQR(code,'raw',{border:4})
          q.forEach((r,y)=>r.forEach((on,x)=>{if(on)ctx.fillRect(k*420+x*10,10*y,10,10)}))
        })
        return canvas.toDataURL().split(',')[1]
      })
    }""",
        [left, right, "https://camera.invalid/foreign"],
    )
    for data, msg in [(foreign, "已忽略其他内容"), (pair, "多个码")]:
        attachment(v, base64.b64decode(data))
        v.page.wait_for_function(
            "needle=>document.querySelector('[data-message]').textContent.includes(needle)", arg=msg
        )
        assert not v.l('[data-meet="offer"]').count()
        assert "camera.invalid" not in v.texts(".meeting")
    assert all("camera.invalid" not in url for url, _ in v.requests)
    step(v, "mine")
    step(v, "revoke")
    step(v, "yes")
    assert v.l('[data-meet="issue"]').count()
    step(v, "close")
    v.context.set_offline(True)
    v.page.reload()
    v.act("meeting")
    v.l(".meet-intro").wait_for()
    assert not v.l(".meet-badge").count()
    passed(
        "Local camera decode and cleanup on hidden, deny and late permission, reject URL and two targets, revoke also clears offline tray"
    )


def paper_pass(v, passed):
    v.act("demo", "[data-as=owner]")
    v.act("meeting")
    step(v, "issue")
    original = code(v)
    step(v, "paper")
    v.dlg("confirmed")
    assert original[-5:] in v.texts()
    raw = v.download("bin")
    assert len(raw) == 5000 and raw.count(0xFF) > 400
    v.act("write-paper")
    assert "回读一致" in v.texts("#toast")
    v.act("read-paper")
    v.dlg("confirmed")
    assert v.download("bin") == raw
    v.tab("desk")
    v.act("meeting")
    assert original == code(v)
    step(v, "paper")
    v.dlg("confirmed")
    v.tab("desk")
    v.act("meeting")
    step(v, "revoke")
    step(v, "yes")
    step(v, "close")
    v.tab("paper")
    v.act("write-paper")
    v.dlg("confirmed")
    assert "已失效" in v.texts("#dialog") or "已失效" in v.texts("#toast")
    passed(
        "Optical e-paper draft, byte-identical C device readback, revoke rejects later stale write"
    )


def restart(playwright, channel, url, passed):
    """Separate browser processes sharing only a temporary test profile."""
    import tempfile

    with tempfile.TemporaryDirectory() as directory:

        def launch(disconnected):
            browser_context = playwright.chromium.launch_persistent_context(
                directory, channel=channel, headless=True, locale="zh-CN", offline=disconnected
            )
            page = browser_context.pages[0]
            page.set_default_timeout(8000)
            page.goto(url)
            return browser_context, page

        def click(page, key):
            page.locator(f'dialog.meeting [data-meet="{key}"]').first.click()
            page.locator("dialog.meeting [data-meet-page]:not([aria-busy])").wait_for()

        with_profile, p = launch(False)
        try:
            p.locator("[data-action=demo][data-as=owner]").click()
            p.evaluate("navigator.serviceWorker.ready.then(()=>true)")
            p.locator("body:not([aria-busy]) #page [data-action=meeting]").first.click()
            click(p, "issue")
            click(p, "enable")
            click(p, "yes")
            own = p.locator("dialog.meeting code").text_content()
            assert "本机已留存" in p.locator(".meeting").inner_text()
            old = with_profile.new_page()
            old.goto(url)
            old.locator("body:not([aria-busy]) #page [data-action=meeting]").first.click()
            old.locator("[data-meet=clear]").wait_for()
            click(old, "clear")
            click(p, "clear")
            click(p, "yes")
            click(old, "yes")
            assert "本地暂存已改变" in old.locator("[data-message]").text_content()
            click(p, "enable")
            click(p, "yes")
            old.close()
        finally:
            with_profile.close()
        offline, q = launch(True)
        try:
            q.locator("body:not([aria-busy]) [data-action=meeting]").first.click()
            assert own == q.locator("dialog.meeting code").text_content()
            assert "云间" not in q.locator("body").inner_text()
            click(q, "clear")
            click(q, "yes")
            q.reload()
            q.locator("body:not([aria-busy]) [data-action=meeting]").first.click()
            q.locator(".meet-intro").wait_for()
            assert not q.locator("dialog.meeting code").count()
        finally:
            offline.close()
    passed(
        "Cross-tab stale local clear and a full browser process restart in offline mode, no cached profile"
    )
