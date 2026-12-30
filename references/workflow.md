# 多镜头制作与返修

## 先选交付物和证据

沿用已确认分镜、现有后端和用户改过的工程。网页按钮、单镜小改或只要文字时跳过整套流程。以下命令从技能根目录运行，Python 3.10+。完整制作按需用 Pillow、FFmpeg、Blender 和 OpenFilm。渲染回调由可信项目提供，配置只含数据。
建立 project.json。revision 写渲染器版本、采样和种子。inputs 是项目根内的文件，列入实际读取的代码、模型、纹理、字体与上游模拟缓存。全片共享项放顶层，只影响一个镜头的放该镜头。资产来源与许可另用 [清单](production-guide.md) 保存。
```json
{"revision":"v1","size":[960,540],"fps":24,"rate":48000,"events":{"take":34},"shots":[{"id":"wide","frames":24,"beat":"看见礼物"},{"id":"detail","frames":24,"beat":"接住礼物"}]}
```
把每个 beat 写成观众能指认的动作。先拍体块与关键姿态。poses.json 例如 [[0,"wide.png"],[24,"close.png"],[34,"take.png"]]。图像相对项目根，与输出同尺寸。用 [sequence.py](../scripts/sequence.py) 加 --poses poses.json --out board.mp4 剪静帧预演，必要时加 --wav 对齐整片 PCM。先看静音方向和遮挡，再听节奏。预演不能代替最终动作。

## 中断、变更与重建

[reel.py](../assets/reel.py) 只缓存 PNG，独立于渲染器。每个任务使用专用可写缓存和单写入者。脚本嵌入 Blender 时把技能根放到 sys.path。实现 draw(i, row, dest)，按整片零基帧 i 和当前镜头字典 row 设完整场景，将 PNG 写到临时路径 dest。例如 draw 内调用 render_still(i, row["id"], dest)，不从上一次调用推断状态。
```python
from assets.reel import Reel
plan = Reel(project_root, config, cache_dir)
pending = plan.pending()  # 有关键主体时先执行下方的构图检查
made = plan.render(draw, limit=8)  # 先验证局部，去掉 limit 完成所有缺帧
```
正式渲染前运行 plan.preflight(project, {"hand": (0.04, 0.07)}, margin=0.02)。project(i, row) 设置绝对帧并返回 studio.framing 的投影字典。按最大投影半宽、半高占画幅比例留边，尺寸由镜头实测。只检查全程应可见的标记，不能判断遮挡。镜段左闭右开。plan.events 给出镜号、镜内帧和整片采样点。调用 python3 -B scripts/sequence.py project.json cache 查看失效范围。加 --out cut.mp4 编码完整不透明帧序列，默认无声，缺帧拒绝导出。重复导出用新文件名。缓存仅核验 PNG 结构与内容摘要，最终文件另作解码检查。
变更后新建 Reel。共享输入或公共事件失效全片，局部输入只失效引用镜头。上游动作延续到下游时必须声明共同依赖。缓存不自动发现未登记的依赖。渲染中保持输入只读，交付前重建计划并核验。恢复后比对未改段摘要、变更处、前后切点和音轨，已改动的人工作业单独保留。

## 接触、支撑和动作

[blocking.py](../assets/blocking.py) 的 pose([(帧,三维位置),...],i) 用于有停顿的动作，连续匀速段用原路径工具。stride(起点,落点,摆动相位,抬脚高度) 在支撑期保持端点。骨盆先移重心，再摆脚和屈膝，使用 performance.ik 取实际可达位置。follow(目标序列,fps,频率,阻尼比) 预烘焙阻尼跟随，按帧索引，避免倒拨丢失余势。
handoff(i,catch,release) 返回交出方握持、接收方握持、首次触碰。共握区间为 [catch,release)，物件只有一个世界变换。用抓点偏移求手部目标，换父级保留物件世界变换。audit(道具原点序列,交出方反推原点,接收方反推原点,catch,release,容差,单帧位移上限) 以求值后的手部变换乘抓点逆变换，分别报脱手或跳变帧。旋转需另核方向。不要拿目标值代替实测。用 [dynamics.py](../assets/dynamics.py) 的 rigid 给已应用缩放且无父级的网格代理建刚体。bake_world(scene, objects, start, stop) 从缓存起点顺序取世界矩阵，终点不含。高速接触先高频采样再按秒换算，crossings(间距序列, 进入阈值, 离开阈值) 用双阈值排除抖动。rest_map 仅平移和缩放同坐标系标记位移，全身动捕还需骨架映射和接触修正。

## 美术与渲染

[finishing.py](../assets/finishing.py) 在 Blender 中用 material(名称,"#BB6633","enamel") 建材质。可选 enamel、felt、brass、ceramic、glass。色值输入为 sRGB。先统一模型单位，在标准光、侧逆光与实际镜头各看一次。玻璃要有壁厚和正确法线。保留参考色、表面尺度、批准版本及最差角度，换场景后复核。预设为起点。
先测最重镜段的帧耗时和文件大小。budget(秒数列表,待渲帧数,单帧字节,可用字节,安全系数) 返回串行秒数、字节与能否容纳。缓存和临时文件另计。在独立场景副本调用 layers(scene,view_layer) 切为多层 EXR，核实深度、法线、发光、光照、速度及对象遮罩。运动模糊设置可能影响速度通道。另保留 PNG。核对调色、透明边缘、遮罩与最终显示端。

## 诊断与返修

先运行 [verify_video.py](../scripts/verify_video.py) 检查交付规格和解码，再运行 python3 -B scripts/inspect_cut.py cut.mp4 --hold 12。它在 96×54 灰度代理上提示近黑、近白和持续静止。--difference 为相对区间首帧的平均绝对差容差。退出码 0 表示未提示，1 要复看，2 为输入或解码错误。先保存未豁免报告。仅对确定的有意设计用 --allow 24 36 排除该范围内所有提示。
画面诊断不能认出等亮度颜色变化、复杂叙事错误或所有局部故障。用同分辨率全彩关键帧、真实源数据和 [起音检查](toolkit.md#循环和连续反馈) 交叉核对。每个关键判断至少留一条真实错误样本和一条正常对照。

## 观众与创意

审片时分开记录第一眼理解和比较偏好。运行 python3 -B scripts/audience.py cut.mp4 watch.json --init "你看到谁先做了什么？" 生成绑定媒体摘要和总帧数的空记录。每位观众在 responses 中独立填写 viewer 匿名代号、device 设备、frame 零基定位帧与 answer 原话。去掉 --init 重跑。没有真实观察时保持 NOT_RUN，空白不能推断为无问题。该工具不判断答案真假或审美优劣。
需要比较两版时，先隔离制作与观看。用 eval/blind.py pack pairs.json new-folder 为两位评审生成相反顺序的离线包，清单为含 run、brief、base、candidate 的数组，媒体路径相对清单。先审查片内署名和文件元数据，只给各自的 review 目录。保留版本映射文件在组织者处。先锁票再核查镜号与原因。缺真实样本时只报告已准备的材料。
