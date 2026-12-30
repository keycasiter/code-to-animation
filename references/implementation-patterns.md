# 从现有项目或素材接到成片

缺少适合的时间接口或渲染入口时，选下面最接近输入的一条。以用户给定的工程和资产为起点。先在目标画幅做一段能暴露最大风险的代表片段，再重复接入其余镜头。

| 输入形态 | 接线方法 | 首次跑通要看到什么 |
| --- | --- | --- |
| 现有网页、组件或交互 | 保留真实组件与状态；把确定的一次操作记录成初态、事件时刻和结果。导出端重放同一状态变更。 | 转折画面能回溯到实际操作；网页复位和导出重播到达同一落点。 |
| 数据、图形或过程状态 | 将图形与稳定对象 ID 绑定，统一尺度；用帧号读取固定输入。状态值显式切换，视觉插值由表示语义决定。 | 跳到数据更新前后，标签和图形仍对应同一对象。 |
| 三维场景或连续模拟 | 固定相机和目标后端。可直接按时间求值的对象用关键帧，历史依赖的对象记录变换与事件。 | 轮廓和关键接合处在实际机位能看清，倒回同一时点能复现。 |
| 现成的镜头、图层或声画素材 | 为每个素材保留源起止、目标起点、可见区间与叠层。先做一个切换、一个层叠或一个音画同步点。 | 裁切点两侧取到正确素材，声画起点和末端符合分镜。 |

## 帧与事件换算

项目已有时钟时复用其帧接口。需要给代码帧函数或离散事件做精确换算时，可将 [frame-clock.mjs](../assets/frame-clock.mjs) 复制进工程使用。依赖仅为支持 ES modules 与 BigInt 的运行时。

- `segmentProgress(frame, start, end)` 在最后一个可见帧达到终态。镜头可见区间单独判为 `start <= frame && frame < end`。场景排版检查可在最密集的稳定帧进行。
- `firstFrameAtOrAfterTick(tick, tickRate, fpsNumerator, fpsDenominator)` 把已对齐到合成时间原点的非负整数时钟转换到首个不早于事件的帧。源为音频时，`tick` 可用采样点，音轨仍用原始采样位置。分数帧率传分子分母，避免从浮点近似反推。
- 记录事件时保留 `{ id, tick, kind, payload }` 及稳定的同帧先后顺序。画面、字幕或声效从同一事件读取所需信息。连续变换可以插值，离散触发按它的语义切换。

## 接到项目已有的渲染入口

- **已有网页动画。** 若动画由 Web Animations 驱动，把受控动画暂停并从帧时钟设置 `Animation.currentTime`，单位为毫秒。首帧还需确认布局和资源就绪。动画由其他库控制时使用其定位接口，交互计时器和导出计时器各承担自己的入口职责。[MDN Animation.currentTime](https://developer.mozilla.org/en-US/docs/Web/API/Animation/currentTime)
- **已有 HTML 合成器。** 先排信息最密集的稳定帧。由合成器控制播放时，接入它的时间线注册和素材就绪机制。每个对象的一项属性由一条有效时间线控制，重点核对从浏览器预览进入实际导出后端时的第一帧。
- **已有 React 视频合成。** 使用 Remotion 的 `useCurrentFrame()` 从帧状态求值，明确 `Sequence` 中的局部帧与全局时点的换算。异步资源影响实际渲染时用框架的就绪机制，完成或失败都要结束等待。[Remotion 帧接口](https://www.remotion.dev/docs/use-current-frame) · [渲染就绪](https://www.remotion.dev/docs/delay-render)
- **已有离线绘制或三维渲染。** 输出帧时固定镜头、尺寸、编号和帧率。快门、光照色彩或透明图层涉及不同后端时，用目标管线的实际输出比对。新加纹理至少验证颜色或数值通道、使用的材质和接收侧的像素。
- **已有编码工具。** 利用现有工程的导出设置和[分轨与逐帧验收](frame-rendering.md#验收实际文件)。定位文件问题时，`showinfo` 可以读取解码后的帧信息；有明确平台响度指标时再做响度测量和归一化。[FFmpeg 滤镜文档](https://ffmpeg.org/ffmpeg-filters.html)

## 把脚手架接成作品

用实际需求写下一个可见条件和一个文件条件，例如关键动作发生时能看清哪个对象，以及交付文件的轨道与时长。预览和编码后采用同一时点与画幅验收，发现问题从图形表示、时钟、资产就绪或编码出口寻找最早的原因。审片按[成品审查与返修](finished-review.md)走。

## 可编辑成片的制作与交付

Codex 编写场景、事件和时间线，OpenFilm 负责预览、合成、检查与导出。先按主流程确定交付范围。只要方案或仍在等分镜确认时，止于查阅与选型。仅做网页交互时保留实时入口。已有其他合成器时沿用原工程，除非用户要求迁移或另交 OpenFilm 工程。

### 选择入口

优先使用会话中已连接的 OpenFilm MCP。核对实际工具与参数，读 `skill` 返回的说明和 `openfilm/film`，接素材或剪辑时再读 `openfilm/media`、`openfilm/cut`。有本地 `openfilm` 技能时按其说明发现工具。区分服务已注册、会话有工具、工具已成功调用。

- MCP 已注册为可信的本地 stdio 服务，当前会话没有直接入口时，可用 [openfilm_mcp.py](../scripts/openfilm_mcp.py)。脚本读取 Codex 的 `openfilm` 配置，在指定工程目录启动服务，输出文本和预览路径。仅在授权的本地操作中使用。带空格的路径要引用，复杂 JSON 用参数 `-` 从标准输入读取。需要 Codex CLI 和装有 MCP SDK 1.x 的 Python 环境。脚本只调用允许的本地工具，不会自动弹出浏览器。
- 未指定 MCP 且只有命令行可用时，选现有的 OpenFilm 可执行文件，按 `openfilm doctor` 与子命令帮助检查实际环境。明确要求 MCP 时，连接失败先定位注册、依赖或权限问题，保留可用工程，说明未执行的环节。按实说明调用方式。

### 编排工程

用 `open` 指向独立工程绝对路径。使用脚本新建工程时先建空目录，把目录作为首个参数，再传 `open`。已有项目先 `list_files`，改前重读 `read_file` 的最新时间线，确认目标页签。新文件用 `write_file`，已有内容优先 `edit_file` 局部修改。保留手改的 `overrides`、轨道锁定状态和无关片段。大改前保存版本。素材用 `bring_in` 的实际返回路径，顺序追加可用 `cut_add`，精确裁切、叠层直接编排 `film.html`，避免重复插入。

| 画面来源 | 接入方式 | 返修位置 |
| --- | --- | --- |
| 可按时间重绘的 HTML、Canvas、WebGL | 一镜一页，用 `iframe` 接入。共享绘制函数，文字等需要手改的部分保留 DOM。异步资源用 `window.film.ready` 等待并传播失败。 | 改动作或造型回到场景代码，改镜长、摆位或音量在时间线处理。 |
| 实拍、离线三维或既有渲染 | 保留原渲染器和源素材，分镜用 `video` 放入轨道。角标、片名、仪表单独叠在上层。 | 改机位或光照只重渲受影响的源镜头。交给其他人时区分已渲染画面与可编辑参数。 |
| 声音与字幕 | 单独铺 `audio`，注意视频自带声轨，避免双声。口播字幕用定时 VTT 和字幕轨。 | 调整切点时同步复查声效、字幕和尾音。新增音乐遵循主流程，若已指定响度，用 `film_look` 的 `loudness` 先测整片。加 `apply: true` 会改写各轨音量，应用后重读时间线、复测成片。 |

`film.html` 的 viewport 声明输出尺寸，每个 `section` 是一轨，前面的画面盖在后面的上方，同轨片段不重叠。`at` 是全片起秒，`#t=in,out` 选源区间，含入点、不含出点。正向恒速时，源事件在全片的时刻为 `at + (源秒 - in) / speed`。宿主传给 `window.film.frame(t)` 的 t 已是页面源秒，直接据此求完整状态。禁用自走时钟。变速曲线或倒放按实际映射重验。

以角标页为例，从源 1 秒起，在成片 4 秒出现。源 1.5 秒变亮，常速在成片 4.5 秒看到。底片另轨铺在下面。

```html
<section><iframe id="cue" src="cue.html#t=1,3" at="4"></iframe></section>
<section><video id="base" src="assets/base.mp4"></video></section>
```

`cue.html` 的最小可定位页面如下。实际制作把阈值换成对应的事件时刻。

```html
<!doctype html><meta charset="utf-8">
<span id="label" style="color:white">接通</span>
<script>
const label = document.querySelector("#label");
window.film = {duration: 3, frame(t) { label.style.opacity = t >= 1.5 ? "1" : ".25" }};
</script>
```

### 试片与交付

以下命令在技能根目录运行，`PROJECT` 指向已有工程。用实际帧率和时段替换示例值。直接连接时调用同名 MCP 工具和 JSON 参数。长任务若返回仍在进行，在原会话调用 `wait`，避免重复提交。

```bash
python3.12 scripts/openfilm_mcp.py "$PROJECT" film_look '{"check":true}'
python3.12 scripts/openfilm_mcp.py "$PROJECT" film_look '{"target":["4.46","4.5","4.55"]}'
python3.12 scripts/openfilm_mcp.py "$PROJECT" film_render '{"target":["4-5"],"fps":24}'
```

按顺序检查结果。格式检查只验证结构。看实际预览与乱序重绘，解码并原速复查代表段。确认源裁切、透明边缘、动作和有效起音一致后再扩展。失败先修原时点。只交工程或预览时按约定止步。

- 要 MP4 时，`film_render` 传目标 `fps`，去掉试片范围。以工具实际返回的文件为准，对成片调用 `film_look` 的 `full: true`，自定义输出另用 `target` 数组指向该文件。再按主流程用 [verify_video.py](../scripts/verify_video.py) 校验规格和解码，实播复查。技术扫描不能证明节奏或观众理解。
- 有明确同步点时，先从解码画面确定实际接触帧。在 24 fps、允许一帧偏差、画面第 27 帧接触的独立音效短片上，运行 `python3 scripts/trace_review.py --video clip.mp4 --events 27 --window-ms 200 --max-offset-ms 41.667`。按实际帧号、帧率和约定容差换算参数。失败时暂停交付，修正后重导复验。总混音先用同一时基的独立音效轨核对，再回成片复听。
- 要可编辑工程时，保留时间线、镜头页、共享代码、字体和所需媒体，在独立目录检查资源和重建入口。要求剪映草稿时先核对当前 `film_export` 支持 `{"kind":"nle","format":"jianying"}`。代码页通常转成视频，在接收端核对可编辑性、切点和音轨，保留原工程。
