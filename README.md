# 第53组：DTCWT–FrCT 音频水印复现（A053）

## 1. 小组与项目

| 信息 | 本组填写 |
| --- | --- |
| 组号 | 第 53 组 |
| 选题名称 | DTCWT–FrCT 音频水印复现（A053） |
| 成员 | 夏千雯、王妤文 |
| 方法 ID | 原复现版 `group_53_a053_audio_watermark`；实验鲁棒版 `group_53_a053_robust_watermark` |
| 本组仓库与提交分支 | [Amao-O/algorithm_research_frontend · group_53_submission](https://github.com/Amao-O/algorithm_research_frontend/tree/group_53_submission) |

### 成员分工

| 成员 | 分工比例 | 主要工作 |
| --- | ---: | --- |
| 夏千雯 | 约 60% | 主导 DTCWT–FrCT 音频水印算法的论文复现，负责水印嵌入、盲提取及 MPI 并行实验。参与鲁棒性改进，重点负责采样移位分析、帧同步实现及验证。 |
| 王妤文 | 约 40% | 参与鲁棒性方案的设计与实现，重点负责 MP3 重编码实验、量化参数对比，以及恢复率与音质评估。同时负责 HTTP 接口、前端接入和样例验证。 |

两人共同完成压缩与移位的组合实验，复核数据，并整理 README 中的实验结果和局限。

本组复现了一种数字音频水印方法，可在 44.1 kHz 单声道 PCM16 WAV 中嵌入短文字，并在只提供带水印 WAV 和水印位数的情况下提取水印。项目提供本地网页演示、批量鲁棒性实验及 MPI 并行处理，用于验证水印恢复效果并比较不同进程数下的处理耗时。

## 2. 论文与代码来源

- 复现论文为 Yamni 等人于 2023 年在 *Scientific Reports* 发表的 [An efficient watermarking algorithm for digital audio data in security applications](https://doi.org/10.1038/s41598-023-45619-w)。
- 本组根据论文独立实现算法。FrCT 基矩阵构造参照 [2020 年 FrCT 论文](https://doi.org/10.1016/j.sigpro.2020.107509)，量化推导对照 [2022 年音频水印论文](https://doi.org/10.1016/j.eswa.2022.117325)。
- 代码使用 [`dtcwt` 0.14.0](https://pypi.org/project/dtcwt/0.14.0/) 提供的一维滤波器，第三方许可见 [`dtcwt` 项目仓库](https://github.com/rjw57/dtcwt)。前端基于[课程平台仓库](https://github.com/lym-lab/algorithm_research_frontend)接入。
- 本组源码位于[本提交分支的 `algorithms/` 目录](algorithms/)。平台样例素材来源与许可见第 7 节。

## 3. 本组实现内容

本组实现了 modified Henon 掩码、五层 DTCWT、FrCT、平方能量量化，以及 WAV 水印嵌入和盲提取。平台演示启用了重建后校准，余量为 0.20 个量化步长。这是本组为改善 PCM16 写盘后水印恢复引入的工程修正。滤波器组、FrCT 对称化及参数外推的选择见[算法实现说明](algorithms/README.md)。

| 功能 | 完成状态 | 实现位置与验证方式 |
| --- | --- | --- |
| WAV 水印嵌入与盲提取 | 已完成 | [水印实现](algorithms/src/watermark.py)；使用对应的输入和输出 WAV 验证无攻击恢复 |
| 平台接口与网页接入 | 已完成 | [接口实现](algorithms/api.py)与[方法配置](public/methods/group_53_a053_audio_watermark.json)；验证嵌入、WAV 下载、盲提取及报告下载 |
| MPI 分帧处理 | 已完成 | [MPI 入口](algorithms/src/mpi_watermark.py)；在华为云 ECS 上完成 1、2、4 进程重复计时 |
| 论文鲁棒性结果复现 | 部分完成 | [批量实验入口](algorithms/run_experiments.py)与[多曲目结果](algorithms/results/five_music_results.csv)；已测试加噪、MP3 重编码和采样移位，部分结果仍与论文有差距 |
| 实验性鲁棒水印 | 已完成命令行与网页接入 | [DCT 能量比实现](algorithms/src/robust_watermark.py)与[鲁棒版方法配置](public/methods/group_53_a053_robust_watermark.json)；已验证 MP3 重编码、样本移位和白噪声 |

## 4. 输入、输出与参数

以下三张表对应原复现版。

| 输入字段 | 素材类型与格式 | 必填 | 限制与说明 |
| --- | --- | --- | --- |
| `audio` | 44.1 kHz 单声道 PCM16 WAV | 是 | 单文件最多 6 MiB。每 486 个采样点承载一位，容量随素材长度变化。嵌入时上传原始 WAV，提取时上传带水印 WAV。 |

| 参数字段 | 类型 | 默认值与范围 | 作用 |
| --- | --- | --- | --- |
| `mode` | 下拉选项 | 默认 `embed`，可选 `embed`、`extract` | 选择嵌入或盲提取。 |
| `watermark` | 字符串 | 默认 `A053`，1–16 个字符 | 仅嵌入时使用。按 UTF-8 转成比特，实际位数见嵌入报告，并受素材容量限制。 |
| `bit_count` | 整数 | 默认 `32`，范围 1–5,444 | 仅提取时使用。填写嵌入报告中的实际位数，并受素材容量限制。 |

| 输出 | 文件类型 | 含义 |
| --- | --- | --- |
| `watermarked.wav` | WAV | 嵌入操作生成的带水印音频，采样率、声道和时长与输入一致。 |
| `report.json` | JSON | 嵌入报告记录实际位数；提取报告记录位数、恢复比特和可解码的 UTF-8 文字。 |

实验鲁棒版也接受最多 6 MiB 的 44.1 kHz 单声道 PCM16 WAV。可嵌入 1–16 个 UTF-8 字节，4 字节至少需要约 7.80 秒。提取按嵌入报告填写字节数和量化步长，默认分别为 4 字节和 1.0 dB。可选步长为 1.5、2.0 dB，同步搜索范围为 0–512 个采样点，默认 ±64。嵌入返回 WAV 和报告，提取报告包含文字、十六进制载荷、估计偏移和同步得分。 [鲁棒版 HTTP 协议](algorithms/README.md#平台接入)

## 5. 环境与安装

- 网页演示使用 Python 3.12、Node.js 24、pnpm 11.25.0，在 CPU 上运行。华为云 MPI 实测环境为 Ubuntu 24.04.4 LTS、4 vCPU、Python 3.12.3 和 mpi4py 4.1.1。
- 核心依赖为 NumPy 1.26.4、SciPy 1.15.3、dtcwt 0.14.0。依赖文件见[算法依赖](algorithms/requirements.txt)、[HTTP 服务依赖](algorithms/requirements-api.txt)和 [MPI 依赖](algorithms/requirements-mpi.txt)。
- 无需下载模型权重。MPI 实验需要 Open MPI，MP3 鲁棒性实验需要带 `libmp3lame` 的 FFmpeg。

以下命令从仓库根目录执行。

**Windows（命令提示符 CMD）**

```cmd
cd algorithms
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-api.txt
cd ..
npm.cmd install -g pnpm@11.25.0
pnpm.cmd install --frozen-lockfile --ignore-scripts
```

若系统只提供 `python` 命令，且 `python --version` 显示 3.12，可用 `python` 创建虚拟环境。已安装指定版本的 pnpm 时，可跳过全局安装命令。

**Linux（包括华为云 ECS）**

```bash
cd algorithms
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-api.txt
cd ..
npm install -g pnpm@11.25.0
pnpm install --frozen-lockfile --ignore-scripts
```

## 6. 启动与运行

1. **启动算法服务。** 从仓库根目录执行对应命令。

   Windows CMD

   ```cmd
   cd algorithms
   set "OPENBLAS_NUM_THREADS=1"
   .venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
   ```

   Linux

   ```bash
   cd algorithms
   OPENBLAS_NUM_THREADS=1 .venv/bin/python -m uvicorn api:app --host 127.0.0.1 --port 8000
   ```

   Windows PowerShell

   ```powershell
   cd algorithms
   $env:OPENBLAS_NUM_THREADS = '1'
   .\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
   ```

   [原复现版](public/methods/group_53_a053_audio_watermark.json)与[实验鲁棒版](public/methods/group_53_a053_robust_watermark.json)的 `adapter.endpoint` 默认为 `http://127.0.0.1:8000/process`。公开部署时需填写可访问的 HTTPS 接口，并通过 `A053_ALLOWED_ORIGINS` 设置实际前端来源。多个来源用逗号分隔，默认允许本机的 5173 和 4173 端口。

2. **启动前端。** 保留后端窗口，另开终端，从仓库根目录运行 `npm run dev -- --port 5173 --strictPort`。Windows 可运行 `npm.cmd run dev -- --port 5173 --strictPort`。也可直接运行 `npm.cmd run dev`，端口 5173 空闲时 Vite 会使用该端口。打开 `http://127.0.0.1:5173/#/methods/group_53_a053_audio_watermark` 进入本组方法页面。

3. **完成第一次处理。** 选择「用样例试一试」，保持「嵌入水印」和默认文字 `A053`，点击「开始处理」。下载生成的 WAV 后，切换到「盲提取水印」，上传该 WAV，并将位数设为 `32`。下载 JSON 报告可看到恢复文字和 32 位水印。实验鲁棒版使用同一个服务，打开 `http://127.0.0.1:5173/#/methods/group_53_a053_robust_watermark`。使用样例嵌入 `A053` 后，上传输出 WAV，选择「盲提取水印」，使用 `4` 字节和 `1.0 dB`。如果 WAV 曾转成 MP3，先将其解码为 44.1 kHz 单声道 PCM16 WAV。

4. **保存与清理结果。** WAV 和 JSON 均可在结果区域下载。服务端把结果保存到临时目录，下载有效期为一小时。到期目录会在后续处理请求中清理，服务退出时会清理临时结果。

离线 WAV 验证、批量实验及 MPI 启动命令见[算法运行与实验说明](algorithms/README.md)。

## 7. 样例与实际结果

| 样例 | 输入链接 | 输出链接 | 参数 | 观察重点 |
| --- | --- | --- | --- | --- |
| 爵士片段嵌入 `A053` | [原始 WAV](public/samples/group_53_a053_audio_watermark/input.wav) | [带水印 WAV](public/samples/group_53_a053_audio_watermark/output.wav) | 嵌入 `A053`，盲提取 `32` 位，校准余量 `0.20` | 实测 32 位全部恢复。前 32 个承载帧的 SNR 为 18.88 dB，其余样本逐点一致。 |
| 鲁棒版嵌入 `A053` | [原始 WAV](public/samples/group_53_a053_robust_watermark/input.wav) | [带水印 WAV](public/samples/group_53_a053_robust_watermark/output.wav) | 4 字节、1.0 dB | 下载带水印 WAV 后执行盲提取，报告显示 `A053`。 |

平台样例取自 Ignacio Tapia Carmagnani 的 [*Anticipating Gold*](https://freemusicarchive.org/music/ignacio-tapia-carmagnani/summer-is-on-its-way/anticipating-gold/) 录音 0–8 秒，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用。原始 MP3 经裁剪并转换为 44.1 kHz 单声道 PCM16，输出 WAV 在此基础上嵌入了水印。

- **五首音乐替代样本。** 每首嵌入 5,444 位，使用 0.20 校准余量时，无攻击 BER 均为 0%，SNR 为 33.41–50.41 dB。128 kbps MP3 重编码和右移 5 个采样点的平均 BER 分别为 47.42% 和 40.10%。[逐曲目 CSV](algorithms/results/five_music_results.csv) · [实验设置](algorithms/README.md#多曲目对照)
- **帧对齐对照。** 五首曲目在校准余量 0.20 时，已知偏移回移后平均 BER 从 40.10% 降到 0%；MP3 的估计偏移为 0，BER 仍为 47.42%。回移用于诊断帧边界对盲提取的影响。[复现实验与结果](algorithms/README.md#帧对齐与量化步长对照)
- **原格式提取补偿。** 保留 DTCWT–FrCT 和现有水印格式，增加可选的盲增益与帧偏移估计。五首 60 秒样本的 128 kbps MP3 平均 BER 从 47.42% 降到 11.20%，右移 5 点从 40.10% 降到 0%。该补偿用于命令行实验。 [实验方法与数据](algorithms/README.md#原格式的盲增益与帧偏移补偿)
- **剩余误码复查。** 补偿后约 65% 的错位来自低频能量最高的四分之一帧。半区中心校准在 LAME 128 kbps 对照中只将 BER 从 2.13% 降到 2.05%，默认余量保持 0.20。测试还发现 libshine 的延迟和截断会让盲提取拒绝输出。 [逐帧与编码器对照](algorithms/README.md#剩余误码与半区中心对照)
- **提取器补充实验。** 可选的细化增益将五首长音频在 LAME 128 kbps 下的 BER 从 11.20% 降至 10.53%。为本次 libshine 配置提供已知延迟后，12 段中 11 段给出结果，完整帧的 BER 为 1.34%，已截断的尾位单独标出。 [方法、数据和使用限制](algorithms/README.md#增益细化与编码器延迟先验)
- **FrCT 与量化步长对照。** 在平台样例上，FrCT 阶数取 0 和 0.2 时，三种校准模式的输出 WAV 分别一致。五首曲目的短片段中，增大量化步长降低了白噪声和移位后的误码，也降低了 SNR，MP3 平均 BER 未改善。平台保留默认步长 0.20。[逐组原始结果](algorithms/results/a053-reproduction-diagnostics.json)
- **论文复现核查。** 检查了论文表 7–16 的 36 项条件及不同滤波器、能量定义。平方能量复现版在多项处理中仍与论文有差距。二范数候选配合盲补偿，在六首 60 秒样本的 128 kbps MP3 测试中取得 0.43% BER。 [完整对照、复跑命令和复现边界](algorithms/PAPER_REPRODUCTION.md)
- **实验性鲁棒水印。** 五首曲目的 20 个 8 秒片段在 128 kbps MP3 往返转换后，实验版均恢复全部 32 位，原复现版完整恢复 1 段。1.5 dB 量化时，64 kbps 后再右移 50 点也成功恢复 20 段。实验版以更低容量和更低 SNR 换取抗压缩能力，32 kbps 下仍可能拒绝输出。[实验方法与限制](algorithms/README.md#实验性鲁棒水印)
- **华为云 MPI 实测。** 同一段 60 秒爵士样本使用 1、2、4 进程各测三次，9 次均恢复全部 5,444 位，输出 WAV 的 SHA-256 一致。4 进程的嵌入中位耗时由 54.38 秒降至 14.15 秒（3.84×），提取由 14.27 秒降至 3.79 秒（3.77×）。[原始计时 JSON](algorithms/results/a053-huawei-mpi-summary.json) · [复现条件与计时口径](algorithms/README.md#华为云-ecs-重复计时)

## 8. 验证与已知限制

- **批量提取。** 在一段 60 秒爵士样本上，逐帧和批处理恢复的 5,444 位完全一致。单线程提取核心的 CPU 时间中位数由 16.03 秒降到 0.287 秒。既有华为云 MPI 计时使用早期实现。
- **Python 与 MPI 验证。** 33 项 Python 测试通过。平台样例使用 1、2 个 MPI 进程各运行一次，均恢复了 725/725 位，两个输出 WAV 的 SHA-256 一致。
- **前端检查。** `npm test` 的 6 项测试全部通过，`npm run build` 通过，本组方法 JSON 通过平台配置校验。
- **实际处理。** 已在本地 Vite 与 Python 服务验证样例加载、嵌入、WAV 下载、盲提取和报告下载。华为云 ECS 上的本机 HTTP 闭环也恢复了全部 32 位及文字 `A053`。
- **鲁棒版 HTTP 验证。** 已通过 `POST /process` 完成嵌入、文件下载和盲提取。样例经过 64 kbps MP3 往返和右移 150 点后，使用 1.5 dB 步长及 ±256 点搜索，接口仍恢复了 `A053`。
- **接口可用性。** 当前配置指向运行机器的 `127.0.0.1:8000`。评审可按第 5、6 节在本机启动，也可通过 SSH 端口转发访问已启动的服务。
- **已知限制。** 当前仅支持指定格式的 WAV。MP3 重编码和采样移位后的误码较高，论文相关鲁棒性结果仍待复现。华为云 8、16 进程计时仍待验证。
- **资源与取消。** 服务同一时间处理一个任务。浏览器取消等待后，已经开始的后端计算仍可能完成。结果保留与清理方式见第 6 节。

自查前端和 Python 测试时，可从仓库根目录执行：

```bash
npm test
npm run build
cd algorithms
.venv/bin/python -m unittest discover -s tests -v
```

Windows CMD 下的 Python 测试命令为 `.venv\Scripts\python.exe -m unittest discover -s tests -v`。

## 9. 附加文档

- [算法实现、运行命令与实验记录](algorithms/README.md)
- [本组算法代码与依赖文件](algorithms/)
- [批量实验入口](algorithms/run_experiments.py)
- [MPI 实验入口](algorithms/src/mpi_watermark.py)
- [五首音乐实验明细](algorithms/results/five_music_results.csv)
- [华为云 MPI 重复计时记录](algorithms/results/a053-huawei-mpi-summary.json)
- [新增复现实验原始记录](algorithms/results/a053-reproduction-diagnostics.json)
- [实验性鲁棒水印及复跑命令](algorithms/README.md#实验性鲁棒水印)
- [鲁棒方案逐片段对照](algorithms/results/a053-robustness-comparison.json)
- [原复现版方法配置](public/methods/group_53_a053_audio_watermark.json)
- [实验鲁棒版方法配置](public/methods/group_53_a053_robust_watermark.json)
- [鲁棒性对照脚本](algorithms/run_robustness_comparison.py)
