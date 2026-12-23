"""Full browser tests for the local timer, light cue and export. Synthetic sources only."""

from pathlib import Path


def portrait(v, bluetooth, passed):
    page = v.page
    page.evaluate(Path(__file__).with_name("canvas_camera.js").read_text(encoding="utf8"))
    assert page.evaluate(
        "labCamera.ended() && navigator.mediaDevices.getUserMedia.toString().includes('tools.calls')"
    )
    start = len(v.requests)

    def click(name, index=None):
        extra = "" if index is None else f'[data-index="{index}"]'
        v.click(f'.portrait [data-ph="{name}"]' + extra)

    def phase(name, timeout=5000):
        v.l(f'dialog.portrait[data-phase="{name}"]').wait_for(timeout=timeout)
        v.idle()

    def ended():
        assert page.evaluate("labCamera.ended()")
        assert not v.l("dialog.portrait video:visible").count()

    def preview():
        assert v.l('[data-ph="open"]').is_disabled()
        v.click("[data-ph-consent]")
        click("open")
        phase("ready")

    def export(name):
        with page.expect_download() as result:
            click(name)
        file = result.value
        raw = file.path().read_bytes()
        assert file.suggested_filename.startswith("yaar-") and "7459" not in file.suggested_filename
        assert raw[:3] == b"\xff\xd8\xff" and b"Exif\0\0" not in raw
        return raw

    def simulate_hidden():
        page.evaluate(
            """()=>{
          Object.defineProperty(document,'hidden',{value:true,configurable:true})
          document.dispatchEvent(new Event('visibilitychange'))
          delete document.hidden
        }"""
        )

    v.context.set_offline(True)
    v.act("portrait")
    v.snapshot("portrait190")
    for width in (320, 360, 392, 768, 850, 1000, 1360):
        v.check_width(width)
        assert page.evaluate(
            "document.querySelector('.portrait').scrollWidth<=document.querySelector('.portrait').clientWidth"
        )
        if width == 392:
            v.snapshot("portrait190-phone")
    assert page.evaluate("labCamera.calls") == 0
    click("demo")
    phase("run")
    page.wait_for_timeout(1200)
    v.snapshot("portrait190-live")
    phase("review", 13000)
    assert page.evaluate("labCamera.calls") == 0
    v.snapshot("portrait190-review")
    assert len(export("strip")) > 50000
    click("pick", 0)
    a = export("save")
    click("pick", 2)
    b = export("save")
    assert a != b
    page.keyboard.press("Escape")
    click("keep")
    click("again")
    click("erase")
    phase("idle")
    passed(
        "Offline entry, four-WASM-node dress rehearsal, three distinct frames, uncropped JPEG strip, discard confirmation"
    )

    # Permission refused. A late stream must be closed, even after the dialog goes away.
    page.evaluate("labCamera.mode='deny'")
    v.click("[data-ph-consent]")
    click("open")
    phase("idle")
    assert "没有授权" in v.texts(".ph-error")
    page.evaluate("labCamera.mode='wait'")
    v.click("[data-ph-consent]")
    click("open")
    v.l('[data-ph="cancel"]').wait_for()
    click("exit")
    page.evaluate("labCamera.grant();true")
    page.wait_for_function("labCamera.released===1")
    ended()
    v.act("portrait")
    page.evaluate("labCamera.mode='live'")
    preview()
    assert page.evaluate("labCamera.requests.every(r=>r.video&&!r.audio)")
    assert not v.l('[data-ph="link"]').count()
    page.evaluate("labCamera.streams.at(-1).getVideoTracks()[0].dispatchEvent(new Event('ended'))")
    phase("idle")
    ended()
    preview()
    click("solo")
    phase("run")
    simulate_hidden()
    phase("idle")
    ended()
    assert not v.l('[data-ph="save"]').count()
    preview()
    page.evaluate(
        """()=>{
      const v=document.querySelector('.portrait video')
      v.requestVideoFrameCallback=undefined
      v.getVideoPlaybackQuality=()=>({totalVideoFrames:155,droppedVideoFrames:4})
    }"""
    )
    click("solo")
    phase("idle")
    assert "停滞" in v.texts(".ph-error")
    ended()
    click("exit")
    passed(
        "Denied and late permission, stream interruption, hidden page, frozen fallback frame, all tracks closed"
    )

    # Portrait orientation and a browser without a video frame callback.
    page.evaluate("labCamera.size=[360,640]")
    v.check_width(392)
    v.act("portrait")
    preview()
    v.snapshot("portrait-photo-preview")
    page.evaluate("document.querySelector('.portrait video').requestVideoFrameCallback=undefined")
    click("solo")
    phase("run")
    phase("review", 13000)
    ended()
    assert len(export("strip")) > 20000
    assert v.l('.ph-picks [aria-pressed="true"]').count() == 1
    v.audit("portrait-camera-review")
    click("exit")
    click("discard")
    assert not v.l("dialog.portrait").count()
    passed(
        "Portrait video, fresh-frame fallback, camera stops before review, quality suggestion, local JPEG only"
    )

    # End-to-end authenticated local link over the actual adapter. No touched hardware.
    bluetooth(v, False)
    page.evaluate("labCamera.size=[640,360]")
    v.act("standalone")

    def connected():
        v.act("connect")
        v.fill("owner", "0102030405060708090a0b0c0d0e0f10")
        v.submit("connect")
        v.done()
        v.act("portrait")
        preview()
        assert v.l('[data-ph="link"]').is_visible()
        assert "7459" in v.texts(".ph-body")

    connected()
    click("cancel")
    ended()
    assert page.evaluate("!window.lightWrites && testingBadge.state().connected")
    preview()
    v.snapshot("portrait-linked")
    click("link")
    phase("run")
    assert page.evaluate(
        "lightWrites===1 && !testingBadge.state().connected && testingBadge.state().signal===3"
    )
    page.evaluate("testingBadge.advance(9000)")
    assert page.evaluate("testingBadge.state().pixels.every(Boolean)")
    phase("review", 13000)
    ended()
    assert len(export("strip")) > 10000
    assert "7459" not in v.texts(".ph-body")
    click("exit")
    click("discard")
    for count, prop in enumerate(("loseLight", "delayLight"), 2):
        page.evaluate("testingBadge.advance(12000)")
        connected()
        page.evaluate("window." + prop + "=true")
        click("link")
        phase("idle")
        ended()
        assert "可能仍会" in v.texts(".ph-error")
        assert page.evaluate("window.lightWrites") == count
        assert not page.evaluate("testingBadge.state().connected")
        assert not v.l('[data-ph="save"]').count()
        page.evaluate("window." + prop + "=false")
        click("exit")
    # Let the delayed response arrive, with no opportunity to reopen the camera.
    page.wait_for_timeout(1100)
    assert page.evaluate(
        "window.lightWrites===3 && labCamera.ended() && labCamera.calls===labCamera.released+1"
    )
    assert all(
        (url.endswith(("/bench.wasm", "/mark.svg")) or url.startswith("blob:")) and body is None
        for url, body in v.requests[start:]
    ), v.requests[start:]
    passed(
        "Offline phone/BLE camera, one authenticated group light per start, lost or slow ACK drops capture, no photo HTTP traffic"
    )
