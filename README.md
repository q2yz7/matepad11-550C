# 550C 开机动画

把 [Voidpocket/html_550c](https://github.com/Voidpocket/html_550c) 那个纯 HTML/CSS/JS 的 550C 终端界面，渲染成 Android 开机动画。

原项目只有一份 `550C-index.html`，没有视频、没有音频、没有导出文件。这里用无头 Chromium 逐帧录制，再重采样、量化、打包。

![preview](preview.png)

## 成品

| 文件 | 用途 | 参数 |
|---|---|---|
| `files/bootanimation.zip` | 开机动画 | 2560×1600 / 12fps / 154 帧 / 12.8s / 18MB |
| `files/550C-120fps-cut.mp4` | 预览 | 1920×1200 / 120fps / 1608 帧 / 13.4s / 15MB |

`bootanimation.zip` 是给人用的，mp4 只是方便在电脑或手机上预览效果。

## 安装

```bash
adb root
adb remount
adb push files/bootanimation.zip /system/media/bootanimation.zip
adb shell chmod 644 /system/media/bootanimation.zip
adb reboot
```

要求：

- 设备已 root，`/system` 可写
- **屏幕分辨率必须是 2560×1600**。`desc.txt` 第一行的尺寸和实际分辨率差 1px 就会黑屏，这不是 bug，是 bootanimation 的行为
- 其他尺寸需要重新生成，见下文

## 包结构

```
bootanimation.zip          # STORE 压缩，不能 DEFLATE
├── desc.txt
└── part0/
    ├── 00000.png          # 5 位编号，从 0 连续
    └── ...
```

`desc.txt`：

```
2560 1600 12
p 0 0 part0
```

三个硬要求，错一个就黑屏：

1. 帧名必须是 5 位数字且连续，`%05d.png`
2. 图片 RGB 无 alpha 通道
3. zip 必须用 `-0`（STORE）打包，压缩过的包部分 ROM 读不出来

## 为什么是 12fps 而不是 120fps

两个限制叠在一起：

**解码**。2560×1600 的 PNG 每帧解码约 30–50ms，12fps 的预算是 83ms/帧，已经到边缘。真要 120fps，每帧只有 8ms，物理上做不到，硬塞只会比 12fps 更卡。

**体积**。149 帧 16MB，120fps 需要约 1490 帧、160MB+，开机时从 `/system` 读都读不完。

判断开机动画是否流畅，看的是解码能不能跟上，不是 desc.txt 里那个数字。

## 已知问题

视频里 `11.7s`（`SYSTEM IS REWRITTEN` 展开）那 0.48 秒偏硬。原动画用 `clip-path` 做从中间向两边揭开的过渡，2560×1600 全屏重绘，0.48 秒内浏览器只画得出 6 帧。试过 `will-change:clip-path`，实测更差（最大空档 314ms）。这是渲染层的瓶颈，编码阶段补不出来。

另外原动画有两段多余内容，都裁掉了：

- **开头 0.78 秒**：按空格触发后先闪一帧原界面，然后约 0.36 秒纯黑，logo 才淡入。这段在 CDP 录屏里只有 2 帧，播起来是「卡一下才出来」，整段丢弃，直接从 logo 淡入的第一帧开始。
- **尾部约 10.5 秒**：逐秒帧间差异稳定在 0.01，完全静止。裁掉后停留 0.9 秒，再淡出 0.85 秒收尾。

## 重新生成

```bash
pip install playwright pillow
playwright install chromium

# 1. 渲染录帧（需要 550C-index.html）
python render.py --html 550C-index.html --out frames --size 1920x1200

# 2. 打包
python build_bootanimation.py --frames frames --out bootanimation.zip \
    --width 2560 --height 1600 --fps 12 --colors 48
```

`build_bootanimation.py` 只做后处理：抽帧、缩放、量化、写 `desc.txt`、STORE 打包。渲染那步依赖原 HTML，脚本不包含原项目源码。

## 来源

- 动画原作出处：[Voidpocket/html_550c](https://github.com/Voidpocket/html_550c)
- 本仓库只做格式转换，不含原始 HTML 源码，版权归原作者

## License

仓库内的脚本与文档：MIT。
动画本身版权归原作者，按原项目许可使用。
