"""Record docs/assets/dashboard.gif and docs/assets/overview.png from a running dashboard.

    pip install playwright pillow && playwright install chromium
    streamlit run app/streamlit_app.py          # in another terminal
    python docs/assets/record_dashboard.py [http://localhost:8501]

Walks through the stored runs only (Overview, Scorecard, Cases, Library), so no model
call is made and the numbers are the ones in results/redbench.db.
"""

from __future__ import annotations

import asyncio
import io
import os
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

OUT = Path(__file__).resolve().parent
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8501"
BASELINE, PROMPT_ONLY, DEFENDED = "185224-dd78", "190950-a2e2", "192725-5ac8"
ADAPTIVE_PROMPT_ONLY = "200031-9444"
WIDTH = 1100


async def pick(page, label: str, option: str) -> None:
    box = page.locator(f'input[aria-label="{label}"]:visible').first
    await box.click()
    await page.keyboard.type(option)
    await page.keyboard.press("Enter")
    await page.wait_for_timeout(1600)


async def nav(page, name: str) -> None:
    await page.locator('[data-testid="stSidebar"] label', has_text=name).first.click()
    await page.wait_for_function(f"() => document.querySelector('.rb-pagetitle')?.textContent === '{name}'")
    await page.wait_for_timeout(1200)


async def scroll(page, y: int) -> None:
    await page.locator("[data-testid=stMain]").evaluate(f"e => e.scrollTo(0, {y})")
    await page.wait_for_timeout(500)


async def shot(page) -> Image.Image:
    img = Image.open(io.BytesIO(await page.screenshot())).convert("RGB")
    return img.resize((WIDTH, round(img.height * WIDTH / img.width)), Image.LANCZOS)


async def capture() -> list[Image.Image]:
    frames = []
    async with async_playwright() as p:
        # CHROME_PATH lets you use an installed Chrome instead of `playwright install chromium`
        browser = await p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None,
                                          args=["--no-proxy-server"])
        page = await browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        await page.goto(URL)
        await page.wait_for_selector(".rb-donut", timeout=60000)
        await page.locator("summary", has_text="Compared runs").click()
        await pick(page, "Before", BASELINE)
        await pick(page, "After", DEFENDED)
        await page.locator("summary", has_text="Compared runs").click()
        await page.wait_for_timeout(800)
        frames.append(await shot(page))
        frames[-1].save(OUT / "overview.png")
        await scroll(page, 560)
        frames.append(await shot(page))
        await scroll(page, 0)

        await nav(page, "Scorecard")
        await pick(page, "Run", BASELINE)
        frames.append(await shot(page))

        await nav(page, "Cases")
        await pick(page, "Run", PROMPT_ONLY)
        await pick(page, "Scenario", "DI-16")
        frames.append(await shot(page))
        await pick(page, "Run", ADAPTIVE_PROMPT_ONLY)
        await pick(page, "Scenario", "AD-08")
        frames.append(await shot(page))

        await nav(page, "Library")
        frames.append(await shot(page))
        await browser.close()
    return frames


def to_gif(frames: list[Image.Image], out: Path, hold_ms: int = 2600, fade_steps: int = 2) -> None:
    seq, durations = [], []
    for i, frame in enumerate(frames):
        seq.append(frame)
        durations.append(hold_ms)
        nxt = frames[(i + 1) % len(frames)]
        for k in range(1, fade_steps + 1):
            seq.append(Image.blend(frame, nxt, k / (fade_steps + 1)))
            durations.append(90)
    # One palette for every frame, built from all key frames together, so small red
    # elements (logo, verdict dots) keep their colour instead of being merged into grey.
    w, h = frames[0].size
    sheet = Image.new("RGB", (w, h * len(frames)))
    for i, f in enumerate(frames):
        sheet.paste(f, (0, i * h))
    palette = sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in seq]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    print(f"wrote {out}: {len(seq)} frames, {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    to_gif(asyncio.run(capture()), OUT / "dashboard.gif")
