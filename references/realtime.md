# 实机与后期

## 引擎输入与录像
从 assets/replay.mjs 引入 take、replay 和 camera。rules 包含 build、整数 fps、可复制 initial 和 step(state, axis, frame)。step 原地推进一个固定步长，所有随机种子和冷却时间放进 state。构建号覆盖规则与资产，另存成品和构建的文件摘要。
实时循环累积时间，每到一帧调用 recorder = take(rules) 创建的 recorder.push(axis)，axis 在 −1 至 1 之间，返回该帧更新后的状态。失焦清空输入，暂停不追赶。结束后把 recorder.save() 写成 JSON。新一局重新创建 recorder。
const seek = replay(rules, tape, 48) 每 48 帧缓存一次。seek(0) 是第一次输入后的状态。按乱序回读命中前后和末帧，比较顺播像素与事件。用一组全零输入复验玩法有差异。版本、帧率或帧号不符应拒绝。
camera([[0,1.3],[36,1]], frame) 给出镜头标量。硬切拆轨。引擎复用纹理与对象，出画停绘。分别报告模拟、渲染和导出用时，注明浏览器及设备。交付时说明手动、自动输入和后期添加的内容，纯交互交付保存输入和状态对照。另有恒定帧率录像、事件日志和剪辑计划时才用 scripts/conform.py 复核构建与事件。

## 语音和剪辑
assets/dialogue.py 的 envelope(mono, rate, fps) 接收归一化单声道样本。以语音源入点加时间偏移驱动下颌。安静段核查闭口，音素、情绪和眨眼另编。spatial(pan, distance) 按左右位置和米数返回等功率双声道增益，另做延迟、避让与最终峰值检查。
subtitles([(12,48,"出发")],24,60) 返回 SRT，区间左闭右开。核查实际阅读时间及画面遮挡。语音、环境和动作轨分开保存。
需要开放剪辑交换时，安装可选 opentimelineio 0.18.1。用 python3 scripts/exchange.py edit.json cut.otio。最小计划为 {"fps":24,"frames":60,"tracks":[{"name":"旁白","kind":"Audio","clips":[{"file":"voice.wav","frames":50,"source":2,"length":36,"at":12}]}]}。
file 相对输出目录，frames 分别为项目帧数和源素材可用帧数，导出时用 ffprobe 解码验证声明长度与视频帧率。Video 和 Audio 各轨按 at 递增，source 为源入点，空段自动补 Gap。回读验证平剪时序。调色、混音插件和目标软件导入需另验。

## 平面跟踪
可选 OpenCV 与 NumPy。assets/planar.py 的 track(anchor, current, quad) 读取两张同尺寸灰度 uint8 图和顺时针四角坐标（左上开始）。用分布在整个平面上的纹理点，逐次对原参考帧求往返光流与单应矩阵。长位移分段重设锚点。
结果为 None 时停止合成并人工核对遮挡。composite(frame, rgba, estimate) 输入同色序的三通道底图和直通透明度贴片，均为 uint8。用已知角点核查漂移。不能推断焦距、三维相机姿态或非刚性遮挡。

## 首看收件
把短版恒定帧率 MP4 放入独立目录 study/clip.mp4，执行 python3 scripts/fieldstudy.py study --init '刚才发生了什么？'。仅向获准对象提供内嵌视频的 index.html，组织者保留原件和 study.json。播放结束填写估计秒数，使用预先分配的无身份代号，导出本地 JSON。
python3 scripts/fieldstudy.py study replies/*.json 收件，无答卷时省略通配参数。核对原件、问题、代号、播放完成标记和帧范围。页面刷新可重看，回执可编辑。组织者另核实真人、设备、首看条件和自由回答。空表为 NOT_RUN，测试回执单独存放，不转为评审票。
