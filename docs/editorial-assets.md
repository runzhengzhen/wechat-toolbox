# 公众号配图与补查工具

这些代码来自以前的公众号交付与微信素材整理工作。原图、姓名、稿件标题、个性化蒙版和本机路径没有打包。安装 `.[visual]` 后使用；字体由使用者提供，所有输出放在仓库外的新目录。

## 双图底板与手账拼贴

```sh
python tools/photo_panels.py /private/input/one.png /private/input/two.png --font /private/fonts/medium.otf --title 'SUMMER DEMO' --footer 'PHOTO COLLECTION' --output /private/output/panel-01
python tools/photo_scrapbook.py /private/input/one.png /private/input/two.png --output /private/output/scrapbook-01
```

`photo_panels.py` 保留旧版 1600×1900 双图框：前景完整包含照片，裁切并模糊的同图只用作背景填充。输出 PNG、预览、嵌图 SVG 和来源哈希。SVG 与 PNG 使用相同照片和位置，但 SVG 字体由打开软件解析，阴影和字形不承诺逐像素一致。

`photo_scrapbook.py` 保存原来的纯图案手账版式，输出 PNG、预览和纸飞机分隔图。不添加装饰文字，保留完整照片前景。`--alternate` 切换两张照片的倾斜方向。替换某张照片时用新输入重新生成，不覆盖旧原件。

## 双版式封面与分层源文件

```sh
python tools/editorial_cover.py /private/input/photo.png --line 'DEMO EDITION' --line 'Across the world' --line 'Photo stories' --line 'Summer collection' --font-medium /private/fonts/medium.otf --font-bold /private/fonts/bold.otf --output /private/output/cover-01
```

保存旧版紫色照片封面横方双版式，输出组合 PNG、横版 PNG、方版 PNG、分层 PSD、可编辑文字 SVG 和来源清单。照片模式会有意裁切背景填满画幅。添加 `--cutouts /private/input/person-a.png /private/input/person-b.png` 切换渐变人物拼贴，接受最多三张已有透明底人像。它不执行原来针对具体人物的手工轮廓修正，不包含真实人像和身份标签。

默认组合尺寸 2000×2905，包含 2000×900 横版、5 像素间隔和 2000×2000 方版。`--width 400` 可先生成小样。PSD 中的文字是栅格图层；要修改文字请打开 SVG，字体没有嵌入，打开时需自行设置匹配字体。

已存在的同尺寸图层也可以单独打包为 PSD，参数顺序从底到顶：

```sh
python tools/layered_psd.py /private/input/background.png /private/input/photos.png /private/input/titles.png --output /private/output/layers-01
```

## 快照压缩文本帧补查

```sh
python tools/recover_text_frames.py /private/snapshot/decoded.db --keyword '示例关键词' --output /private/output/frame-check-01
```

只接受显式提供的静态解密 SQLite 快照，拒绝待提交 WAL/journal，不解密原始库、不寻找密钥。按只读字节扫描 Zstandard 帧并保留源文件哈希与字节偏移，每候选最多读取 500 KB 压缩输入、解压 2 MB 文本。

结果可能来自旧页、空闲页或重复内容，没有建立有效 SQL 行、发送者与时间戳，只能算待核对线索。不能把它当作对方发送了某条消息的证明。过大、截断和无法解码的帧只计入未解码数量，不作为“没有相关内容”的结论。
