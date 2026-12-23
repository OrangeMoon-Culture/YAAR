"""Render original placeholder inserts and actual 1-bit web firmware images, locally."""
from pathlib import Path
import base64
import sys
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tests.browser import serve

OUT = ROOT / ".work" / "mcad"


def render_art():
    OUT.mkdir(exist_ok=True, parents=True)
    js = 'const { drawInsert,drawLegend } = await import("./insert.js");'
    with serve(False) as (url, _), sync_playwright() as p:
        browser = p.chromium.launch(
            channel="msedge" if sys.platform == "win32" else None, headless=True
        )
        page = browser.new_page()
        page.goto(url)
        for m in ("AK50", "EF47", "AK50D", "EF47D", "AK50E", "EF47E"):
            data = page.evaluate(
                "async (model)=>{\n"
                + js
                + """
              const canvas=document.createElement('canvas')
              drawInsert(canvas,model,24)
              const print=canvas.toDataURL()
              const {pack,unpack,drawCard,blankPaper}=await import('./paper.js')
              const {ticket}=await import('./review.js')
              drawLegend(canvas,model,model.startsWith('AK50')?'daily':'team',24)
              const label=canvas.toDataURL()
              canvas.width=canvas.height=200
              const ctx=canvas.getContext('2d',{willReadFrequently:true})
              if(model.startsWith('AK50')){
                 ticket(canvas,{meets:38,touches:9,places:3,marks:7},true)
                 const data=unpack(pack(ctx.getImageData(0,0,200,200).data))
                 ctx.putImageData(new ImageData(data,200,200),0,0)
              }else drawCard(canvas,blankPaper().cards[0],0)
              return {print,label,screen:canvas.toDataURL()}
            }""",
                m,
            )
            for name, value in data.items():
                assert value.startswith("data:image/png;base64,")
                (OUT / f"{m}-{name}.png").write_bytes(base64.b64decode(value.split(",")[1]))
        browser.close()


if __name__ == "__main__":
    render_art()
