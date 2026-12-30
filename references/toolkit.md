# 可组合的制作组件

已有工程的时钟、布局和渲染器优先。缺哪个机制就取哪个文件，保留原接口。下列 Python 例子从技能根运行，交源码时把用到的模块随工程带走。从最容易失效的时点选一段短片，改变一个参数再与原版比较。

## 交互和回放

逐帧记录、倒拨与重玩用 [replay.mjs](../assets/replay.mjs)，见[实机与后期](realtime.md)。用 [response.mjs](../assets/response.mjs) 处理有惯性的单值变化。浏览器把写值函数接到已有属性。事件触发时调用 to，组件销毁时调用 dispose。业务确认、焦点和键盘可操作性仍由组件处理。Node 18+ 或现代浏览器可独立求值。

```js
import {animate, delays, response} from "./assets/response.mjs";
const bind = (write, initial) => animate(write, initial, {hz: 3, damping: 1});
const at = (from, velocity, target, seconds) =>
  response({x: from, v: velocity}, target, seconds, 3, 0.85);
const starts = (n, budgetMs, moveMs, readMs) => delays(n, budgetMs, moveMs, readMs);
```

- damping 小于 1 有振荡，等于 1 是临界阻尼，大于 1 时回落变慢。反向应继承位置和速度。惯性仍可能越界，硬限位用接触约束，数值真值单独提交。回放时从初态按秒顺序调用 channel.to，再 sample，倒拨需重建通道。
- delays 将组数映射到扣除运动与阅读后的时间窗。无可用预算时合并组或改成直接出现。弹簧无固定终点，硬截止要用定时曲线并实测末项可操作时点。减少动态偏好变化时 animate 立即落到目标并停止循环。

## 轨迹、形变与镜头

[kinetics.py](../assets/kinetics.py) 只需 Python 标准库。用相同坐标系定义对象，先固定相机看运动，再加镜头。时间用秒，距离用场景单位。

| 需求 | 接法 | 反例与检查 |
| --- | --- | --- |
| 已知二维或三维路径 | rail([p0,p1,p2,p3]) 返回按近似弧长定位的三次贝塞尔曲线。匀速用 path(u)，两端静止用 path(smooth(u))。 | 控制点间距悬殊时比较相邻距离，尖角需重设计路径。匀速世界运动不保证屏幕匀速。 |
| 连续、可循环的局部差异 | 每个对象用稳定 ID 初始化 field(seed)，以 noise(i/N, u) 取周期谐波场，u 为局部空间坐标。 | 对比末帧、首帧与次帧，避免重复端点。场值不得改写测量值或接触位置。 |
| 受牵引的链条 | chain(points, anchor, steps, dt) 输出初态和每一步的二维位置。先烘焙一次，再按时钟取样。重力单位为距离每秒平方。 | 测最大链节误差。超限先减小步长或加迭代，调整每步阻力并复查。碰撞、自交和刚体改走项目求解器。 |

Blender 内导入 [studio.py](../assets/studio.py)。对无父级的透视相机逐帧调用 lens(camera, path(u), focus, focal_mm, f_stop)，focus 是世界坐标。沿视轴用真实目标距离调焦。穿过极点时检查翻滚，需指定滚转或父级约束就沿用原相机架。绑定动画时给位置、四元数与对焦距离分别插关键帧。
用 surface(name, linear_rgb, roughness, metallic, grain, scale) 创建 Principled 材质，再挂到网格。grain 为物体坐标噪声驱动的凹凸强度，轮廓变化要改几何。softbox(collection, eye, subject, power, size) 添加面光。固定曝光，比较正面、斜角与运动中高光，检查纹理游移及焦外遮挡。

## 逐帧绘制与导出

[plates.py](../assets/plates.py) 使用 Python 3.10+、Pillow 与 FFmpeg。下面是可换掉绘制函数的最小无声出口，先在新目录或新文件名试跑。直接交付透明层、HDR 或线性光混合时用支持对应色彩管线的后端。

```python
from PIL import Image, ImageDraw
from assets.kinetics import rail, smooth
from assets.plates import movie

path = rail([(40, 180), (200, 40), (440, 320), (600, 180)])
def draw(i, seconds):
    image = Image.new("RGB", (640, 360), "#132d36")
    x, y = path(smooth(i / 47))
    ImageDraw.Draw(image).ellipse((x-12,y-12,x+12,y+12), fill="#ffe1a3")
    return image

movie("probe.mp4", (640, 360), 24, 48, draw)
```

- draw 收到零基帧和精确分数秒，返回尺寸一致的 RGB 图。分数帧率传字符串。movie 使用独立临时文件，成功后在支持硬链接的目标卷发布，已有文件拒绝覆盖。用 [规格校验](frame-rendering.md#验收实际文件) 复核解码结果。
- label(draw, text, font, candidates, safe, occupied, fill) 用实际字体包围盒尝试候选位置，变化的数字可用 TrueType 字体配合 anchor="mm" 保持中心，成功返回并登记带留白的矩形。先放主体和优先级最高的标签。无位置返回 None，应重新排版。跨帧优先保留上一位置，避免左右跳动。用 composite(base, layer, mask) 在同尺寸 RGBA 层上合成，灰度遮罩乘原透明度，按输入字节色彩空间混合。
- 有独立接触声需求时，impacts(path, samples, events, rate=48000) 按 (采样点, 增益, 衰减秒, 种子) 生成短噪声。按工程采样率传 rate，默认 48 kHz。事件从实际接触读取。重叠削顶会报错，尾部按 samples 截止。movie 的 wav 参数可接等长 PCM WAV，误差至多一个采样点。无声省略此参数。

## 诊断与返修

- [motion_review.py](../scripts/motion_review.py) 的 --color 逐像素取 RGB 三通道最大差再做原有统计。遇到近等亮换色用它与默认灰度对比。压缩噪声也会触发，仍需回看原尺寸。重复标签的来源与边界见[去模板化审查](anti-slop.md#可选定位工具)。
- 从最终布局记录对象矩形，运行 python3 scripts/trace_review.py --trace boxes.json。输入如 {"safe":[0,0,640,360],"rows":[{"frame":0,"id":"a","box":[20,10,50,32]}]}。safe 与 box 都是同一视口的左、上、右、下。只记录需要相互避让的对象，逐帧保持 ID，切镜换 ID。
- [trace_review.py](../scripts/trace_review.py) 输出越界、两两交集面积及中心轨迹的一至三阶差分峰，单位为像素每帧、像素每帧平方和像素每帧立方。缺帧断开轨迹。同帧率同画幅比较峰前后，区分冲击和意外折返。矩形交集不代表实际遮挡，须从成片验证。
- 对单个孤立瞬态运行 python3 scripts/trace_review.py --video probe-with-sound.mp4 --frame 12 --level 0.12。帧号取自解码画面。以首音轨首帧时间戳加连续单声道采样偏移，减去目标视频帧显示时间。正值表示迟到，未过阈值返回空。仅用于连续时间戳短段，混音、反相立体声或多次事件先分轨裁段再核对。

## 循环和连续反馈

- `python3 scripts/motion_review.py loop.mp4 --loop --color` 对比末帧回到首帧的变化量与片头、片尾各最多三个邻帧差的中位数。ratio 接近零时查重复端点，偏大时查缺步或切点。中位数为零返回空，结合 delta 判断。先确认帧率和帧间隔，再按原速连播。缩略图像素差不能判断运动方向或创作意图。
- `python3 scripts/trace_review.py --video clip.mp4 --events 24 48 60 --window-ms 125` 从实际解码帧给出多个接触点。窗口以各帧显示时间为中心，半宽要覆盖允许的误差且相邻窗口不能相交。按素材底噪设 --level，以 --gap-ms 指定区分两次起音的最短安静间隔，默认 30 毫秒。仅用于时间戳连续的独立效果轨。
- 窗口内恰有一个起音才报偏差。零个或多个时检查 candidates_s 和窗口外的 unmatched_s，先听分轨，查漏响、重复和漂移。无结果不能记为对齐。总混音或重叠声效须回工程分轨判断。单个 --frame 仍按全片第一次有效起音测量。
- 验收独立效果轨时，列全需要同步的接触帧，在上面的 `--events` 命令追加 `--max-offset-ms` 和允许的毫秒数。窗口半宽须至少覆盖容差。起音超差、缺失、重复或落在所有窗口外时退出 1，查看事件的 error、offset_ms 和未匹配起音。未指定容差时只诊断。

## 代表段对照与复现

有表现风险或要验证可定位回放时，沿用项目的渲染器。Python 项目可从 [visual_checks.py](../assets/visual_checks.py) 取用以下函数，依赖 Pillow 9.2+，视频取帧还需 FFmpeg。由工程提供真实状态和图层，不根据合成片猜测遮挡或作者意图。

| 触发条件 | 最小调用 | 如何判断 |
| --- | --- | --- |
| 需要隔离一个竞争因素 | `pair = variant_compare(draw, options, **change)`。draw 接收帧号、分数秒与关键字参数，纯函数返回同尺寸 RGB。change 只改 options 中一个已有值。 | 将 pair 交给上方 movie，宽度加倍，左原右改。锁定相同初态与素材。单个开关也可能带动多项变化，复查主动作。拼接只供对照，另看原尺寸独立片。 |
| 两个图层可能同时抢眼 | `motion_competition(samples)`，逐帧给出 (帧号, 主层RGB, 辅层RGB)，同一镜头、同尺寸、相同静底。 | changes 列出相邻帧 RGB 平均绝对差，common 是两层各自最大非零变化重合的帧。匀速、同步节奏也可能重合，局部细节可能漏报。用原速对照选版。 |
| 担心缩小或遮挡后丢失主体 | `visibility_review(rgb, full, seen, width=w)`。取成片帧，传入同坐标的完整和遮挡后主体 L 遮罩，128 起算前景。 | visible 是原尺寸可见比例，省略 seen 则未知。footprint 是目标宽度下的可见像素数。gray_gap 比较内外一像素环的平均灰度，缺环返回空。等亮换色和纹理需目视判断。 |
| 对象变化或落点待核实 | `shot_proof(path, frames)` 返回帧号到 RGB 图的映射。用不超过 32 个严格递增的零基解码帧号覆盖前、转折、后与邻帧。 | 比较实片与预期关系，缺帧报错。变帧率按显示时间选点。片段证据不能替代完整播放。 |
| 倒拨与重试 | `seek_probe(render, k, later)`，render 按帧返回 RGB、RGBA、L 图或稳定序列化的状态字节。 | trace 留存帧号与摘要。drift 查共享状态，unchanged 另选动态段，repeatable 仅证明抽测点精确复现。实时交互另测中断与恢复。 |
| 要独立改变提示的起落 | [kinetics.py](../assets/kinetics.py) 的 `envelope(t, start, peak, end)` 用同一时间单位，起落分别平滑插值。固定 start、peak 和幅度，仅变 end。 | 峰为 1，区间外为 0。时刻相等对应瞬间起落。窄峰可能落在采样点之间，检查实际输出。不能用包络替换真实事件或物体动力学。 |
| 怀疑多处提示未接上 | `cue_windows(samples, thresholds)` 接收连续的 `(帧号, 各通道实测值字典)`。从目标尺寸解码帧取局部位移、可见面积等非负值。用已知有、无提示的帧给每个通道定正阈值，缺测不可填零。 | active 给出各通道达到阈值的闭区间，gaps 是都未达标的区间，overlaps 是多项同时达标的区间。只测目标时窗，回看区间边缘。刻意留白、同步和遮挡均需结合画面判断，数值不能证明观众理解。 |
