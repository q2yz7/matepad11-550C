#!/usr/bin/env python3
"""把帧序列或视频打包成 Android bootanimation.zip。

用法:
    python build_bootanimation.py --frames frames --out bootanimation.zip \
        --width 2560 --height 1600 --fps 12 --colors 48 --duration 12.4

    python build_bootanimation.py --video preview.mp4 --out bootanimation.zip \
        --width 2560 --height 1600 --fps 12

要点（错一个就黑屏）:
    - 帧名 5 位数字，从 00000 连续
    - RGB 无 alpha
    - zip 用 STORE，不压缩
    - desc.txt 里的尺寸必须等于屏幕物理分辨率
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

from PIL import Image, ImageEnhance, ImageOps


def extract_from_video(video, tmp, fps, width, height, duration):
    cmd = [
        "ffmpeg", "-v", "error", "-i", video,
        "-vf", "fps=%d,scale=%d:%d:flags=bilinear" % (fps, width, height),
        "-start_number", "0", os.path.join(tmp, "%05d.png"),
    ]
    if duration:
        cmd[3:3] = ["-t", str(duration)]
    subprocess.run(cmd, check=True)


def extract_from_frames(src, tmp, fps, width, height, duration, times_file):
    """按原来的时间戳重采样到固定 fps，避免直接用文件名顺序造成变速。"""
    files = sorted(glob.glob(os.path.join(src, "*.png")))
    times = None
    if times_file and os.path.exists(times_file):
        import json
        times = json.load(open(times_file))
    if not times or len(times) != len(files):
        dst = [os.path.join(tmp, "%05d.png" % i) for i in range(len(files))]
        for s, d in zip(files, dst):
            shutil.copy(s, d)
        return

    # 单调化时间轴：消除负间隔与长空档，否则播放会出现顿挫
    cap = 1.0 / fps * 2
    t = [times[0]]
    for i in range(1, len(times)):
        dt = times[i] - times[i - 1]
        t.append(t[-1] + min(max(dt, 0.002), cap))

    total = t[-1] - t[0]
    if duration:
        total = min(total, duration)
    n = int(round(total * fps))
    idx = 0
    for k in range(n):
        want = t[0] + k / fps
        while idx + 1 < len(t) and t[idx + 1] <= want:
            idx += 1
        shutil.copy(files[idx], os.path.join(tmp, "%05d.png" % k))


def quantize(tmp, colors, posterize_bits, fade_frames):
    files = sorted(glob.glob(os.path.join(tmp, "*.png")))
    n = len(files)
    total = 0
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGB")
        if fade_frames and i >= n - fade_frames:
            im = ImageEnhance.Brightness(im).enhance((n - i) / fade_frames * 0.9)
        if posterize_bits:
            im = ImageOps.posterize(im, posterize_bits)
        im = im.quantize(colors=colors, method=Image.MEDIANCUT, dither=Image.NONE)
        im.save(f, optimize=True, compress_level=9)
        total += os.path.getsize(f)
    return n, total


def pack(tmp, out, width, height, fps):
    desc = os.path.join(tmp, "desc.txt")
    with open(desc, "w") as fp:
        fp.write("%d %d %d\np 0 0 part0\n" % (width, height, fps))
    if os.path.exists(out):
        os.remove(out)
    zf = zipfile.ZipFile(out, "w", zipfile.ZIP_STORED)
    zf.write(desc, "desc.txt")
    for f in sorted(glob.glob(os.path.join(tmp, "*.png"))):
        zf.write(f, "part0/" + os.path.basename(f))
    zf.close()


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--video")
    g.add_argument("--frames")
    ap.add_argument("--times", help="render.py 产出的 times.json")
    ap.add_argument("--out", default="bootanimation.zip")
    ap.add_argument("--width", type=int, default=2560)
    ap.add_argument("--height", type=int, default=1600)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--colors", type=int, default=48)
    ap.add_argument("--posterize", type=int, default=4, help="每通道降到的位深，0 关闭")
    ap.add_argument("--fade", type=int, default=6, help="结尾淡出的帧数，0 关闭")
    ap.add_argument("--duration", type=float, default=0, help="截断到多少秒，0 表示全部")
    a = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="boot_")
    try:
        if a.video:
            extract_from_video(a.video, tmp, a.fps, a.width, a.height, a.duration or None)
        else:
            extract_from_frames(a.frames, tmp, a.fps, a.width, a.height, a.duration or None, a.times)

        frames, size = quantize(tmp, a.colors, a.posterize, a.fade)
        if frames == 0:
            sys.exit("没有取到任何帧")
        pack(tmp, a.out, a.width, a.height, a.fps)
        print("frames=%d  %.1fs  %.1fMB  ->  %s"
              % (frames, frames / a.fps, size / 1048576, a.out))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
