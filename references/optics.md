# 精密产品、母版与修订

## 机械件与光学件
把毫米截面存为 JSON 数组，例如 [[9,0],[12,0],[12,2],[9,2]]。每点是半径和轴向高度，不重复首点。用 [optics.py](../assets/optics.py) 的 profile(points) 归一化绕序。返回 points、size 与解析体积 volume。拒绝跨轴、共线冗点和自交。
用安装 cadquery-ocp-novtk 7.9.3.1.1 的 Python 执行 python scripts/step_ring.py section.json bezel.step。仅支持绕轴闭合直线截面。OpenCascade 写出后重开，确认单实体、尺寸和体积。先在副本内由接收端核对配合、圆角、单位和基准面。尺寸合格不能推断量产可行。
可视化时把同一份 points 等比换算成场景单位。segments(外半径,允许弦高误差) 用同单位求圆周分段，交给 studio.turned 或 shot.revolve。ring_uv(points,sides) 按生成四边面的顺序给每角 UV，围绕第一条经线展开。用 meshcheck.audit 复核高低两档网格和 UV。weave(u,v) 返回平纹交织高度，以偶数根纱的间距周期烘焙。按真实纱宽调整重复次数和凹凸强度。远景看运动摩尔纹。
lens_mesh(口径半径,中心厚度,下表面曲率半径,上表面曲率半径) 返回闭合三角网格。沿局部 +Z 轴，曲率中心在顶点上方记正。双凸例子为 lens_mesh(22,12,59,-54)。光滑曲面，保留边缘硬折线。finishing.material 的 glass 可按实物设 IOR。检查实际厚度、层间间隙和透射反弹次数。用条灯扫过玻璃，固定机位做移除镜片对照。同轴双凸窗用 seat_clearance 按同一基准传入通孔半径 bore、沉台半径 seat、台阶高度 step、下顶点 pole、边缘高度 rim 及四个镜片参数，检查径向、轴向及顶部净空是否严格大于 margin。cap_bound(球冠三角形最长边,曲率半径) 仅适用于三顶点在同一球面的面片。偏心、倾斜、光学性能与真实焦散另测。

## 色彩与环绕
[mastering.py](../assets/mastering.py) 需要明确输入原色。先验证 EXR 为非负线性 Rec.709 D65 RGB。ACEScg 或带显示变换的输入先按来源转换。display(rgb,white=160,peak=1000) 转为 Rec.2020 显示亮度，参考白以上按最大分量做柔和压缩，保留分量比例。pq(nits) 只接受 0 至 10000 尼特。
yuv10(rgb) 返回一帧窄范围 yuv420p10le，要求宽高为偶数。用同尺寸和帧率输入 FFmpeg，编码时设置 -color_range tv -colorspace bt2020nc -color_primaries bt2020 -color_trc smpte2084。若 x265 未保留标签，补 -x265-params colorprim=9:transfer=16:colormatrix=9:range=limited。回读像素格式、标签和灰阶码值。在校准设备另验。普通预览从线性源另做显示变换。
pan(角度) 按 FL、FR、FC、LFE、SL、SR 输出等功率增益，正前 0 度，向右为正。声源运动时逐采样或插值，避免跨 ±180 度绕远。距离与遮挡独立处理。只把单独设计的低频效果写入 LFE。FFmpeg 输入声明 5.1(side)。fold(六声道样本) 输出不含 LFE 的双声道，下混前后分别测峰值和反相抵消，保留足够余量。实体监听另记。

## 资产与回退
[revisions.py](../assets/revisions.py) 用本地 SQLite 管理小型共享文件。publish(db,expected,author,sources,graph) 提交完整快照，首版 expected 为 0。sources 是名称到 bytes 的映射，graph 是镜头名到直接依赖名列表的映射。镜头也能依赖其他镜头。提交返回新版本号。大媒体用外部版本库，快照存已核验摘要和可恢复地址。
affected(graph,changed) 查递归受影响镜头。改图时核对新旧两图及删除项。read(db,rev) 校验并返回原始文件与依赖。陈旧写入会失败，先读新版本逐项合并。restore(db,expected,author,rev) 把指定历史快照作为新版本提交，保留旧版。数据库只在同一台机器的本地文件系统使用，跨机需服务端协调。
