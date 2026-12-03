#!/usr/bin/env python3
"""用无头 Chromium 渲染 550C-index.html，逐帧录成 PNG 序列。

用法:
    python render.py --html 550C-index.html --out frames --size 1920x1200 --seconds 24

产出:
    frames/00000.png ...   frames/times.json
"""
import argparse
import asyncio
import base64
import json
import os
import queue
import threading

from playwright.async_api import async_playwright

# 去掉 CRT 扫描线（body::before）和暗角（body::after）。
# 不去掉的话每帧多出大量 1px 重复纹理，PNG 体积翻三倍以上。
NOISE_CSS = "body::before,body::after,#boot::before,#boot::after{display:none!important}"


def parse_size(s):
    w, h = s.lower().split("x")
    return int(w), int(h)


async def render(html_path, out_dir, width, height, seconds, trigger="Space"):
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))

    wq = queue.Queue()

    def writer():
        while True:
            item = wq.get()
            if item is None:
                break
            name, data = item
            with open(os.path.join(out_dir, name), "wb") as fp:
                fp.write(data)

    threading.Thread(target=writer, daemon=True).start()

    stamps = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--force-color-profile=srgb",
                "--font-render-hinting=none",
                "--disable-frame-rate-limit",
                "--disable-gpu-vsync",
            ],
        )
        page = await browser.new_page(
            viewport={"width": width, "height": height}, device_scale_factor=1
        )
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Page.enable")
        await page.goto("file://" + os.path.abspath(html_path))
        await page.wait_for_timeout(1500)
        await page.add_style_tag(content=NOISE_CSS)

        counter = {"i": 0}

        async def on_frame(ev):
            i = counter["i"]
            counter["i"] += 1
            stamps.append(ev["metadata"]["timestamp"])
            wq.put(("%05d.png" % i, base64.b64decode(ev["data"])))
            try:
                await cdp.send(
                    "Page.screencastFrameAck", {"sessionId": ev["sessionId"]}
                )
            except Exception:
                pass

        cdp.on("Page.screencastFrame", lambda ev: asyncio.create_task(on_frame(ev)))
        await cdp.send(
            "Page.startScreencast",
            {
                "format": "png",
                "quality": 100,
                "maxWidth": width,
                "maxHeight": height,
                "everyNthFrame": 1,
            },
        )
        await page.wait_for_timeout(400)
        await page.keyboard.press(trigger)
        await page.wait_for_timeout(int(seconds * 1000))
        try:
            await cdp.send("Page.stopScreencast")
        except Exception:
            pass
        await browser.close()

    wq.put(None)
    json.dump(stamps, open(os.path.join(out_dir, "times.json"), "w"))
    fps = len(stamps) / (stamps[-1] - stamps[0]) if len(stamps) > 1 else 0
    print("frames=%d  span=%.2fs  %.1f fps" % (len(stamps), stamps[-1] - stamps[0], fps))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", required=True)
    ap.add_argument("--out", default="frames")
    ap.add_argument("--size", default="1920x1200")
    ap.add_argument("--seconds", type=float, default=24)
    ap.add_argument("--trigger", default="Space", help="触发动画的按键")
    a = ap.parse_args()
    w, h = parse_size(a.size)
    asyncio.run(render(a.html, a.out, w, h, a.seconds, a.trigger))


if __name__ == "__main__":
    main()
