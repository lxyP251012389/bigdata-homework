# bigdata-homework

《大数据与人工智能》课程作业仓库。

## 目录结构

```
bigdata-homework/
├── scripts/
│   ├── 01.py              # Python 作业（第一个程序）
│   ├── 01.ipynb           # 同内容的 notebook，含已执行输出
│   ├── 06_类别变量清洗.py       # 类别变量作业：清洗 → 归一 → 归大类 → 编码
│   ├── 07_父母职业关联分析.py   # 列联表 → 卡方 → 置换检验 → 残差分解
│   ├── _check.py              # 结果一致性校验（7 项）
│   └── _verify_chi2.py        # 用 scipy 独立复核手写的卡方计算
├── data/
│   └── 类别变量练习数据.csv    # 原始数据（53 行 × 2 列，GB18030 编码）
├── output/                    # 分析产出（8 个 CSV，含编码后数据与检验结果）
├── 对话.md                    # 本次作业的 AI 对话记录（含被推翻的错误结论）
├── learning-materials/
│   ├── index.html            # 目录页：概念网络图 + 三条主线，串起全部 12 份资料
│   ├── hdfs.html             # 概念学习资料：HDFS（四件套之一；2026-12-27 深化：蓝绿灰 + 内联 SVG + 官方表述辨析 + 量化模型 + 概念关联）
│   ├── mapreduce.html        # 概念学习资料：MapReduce（四件套之二；2026-12-27 深化：官方表述辨析 + Shuffle 两端图 + 量化模型 + 概念关联，含 Streaming 实跑）
│   ├── spark.html            # 概念学习资料：Spark（大数据四件套之三，含机制模拟实跑）
│   ├── nosql.html            # 概念学习资料：NoSQL（大数据四件套之四，含机制模拟实跑）
│   ├── python-运算符.html     # Python 语法地基：七类运算符
│   ├── python-变量类型.html   # Python 语法地基：八种常用类型 + 可变/不可变
│   ├── python-流程控制.html   # Python 语法地基：分支 / 循环 / 跳转
│   ├── python-序列.html       # Python 语法地基：索引 / 切片 / 可变不可变 / 拷贝 / 解包
│   ├── statistical-analysis.html # 《统计与数据分析》19–22 节：概率论 / 推论统计 / 单变量 / 双变量
│   ├── data-cleaning.html        # 《统计与数据分析》17–18 节：编码 / 清洗 / 缺失 / 归一 / 归类 / 编码转换
│   ├── data-visualization.html   # 数据可视化：图表选型 → 视觉编码 → matplotlib 实测出图
│   └── data-analysis-reporting.html # 结果汇报：结论先行 / 数字三件套 / 口径与局限 / 措辞分寸
├── python-4次学习地图.html  # 四次课学完 Python 的路线图
├── .workbuddy/skills/     # 【仓库级 Skill】随仓库走，克隆即可用
│   ├── git-push-flow/
│   └── concept-learner/
└── .gitignore
```

## 作业：类别变量的清理、转化与关联分析

针对「父母工作单位」这份自由文本数据（53 行 × 2 列）做的一次完整处理，两轮需求：先清理转化，再分析父母职业之间是否存在关联。

### 数据本身的问题

原文件是 GB18030 编码（不是 UTF-8），第 7 行两个单元格内嵌换行符，第 36 行有尾随空格，第 16 行母亲工作为空。更麻烦的是**类别爆炸**：53 行数据里父亲有 48 种不同写法、母亲 43 种，等于每行一个新类别，直接 one-hot 会得到 96 列稀疏矩阵。

### 处理流程

1. **清洗**：编码识别 → 去内嵌换行 → 去首尾空格 → 空串转缺失 → 别名归一（`公安局`→`市公安局`、`个体`→`个体经营`）
2. **归类**：把单位名称按性质归到 8 类——党政机关 / 事业单位 / 国有企业 / 金融保险 / 私营企业 / 个体经营 / 家庭·未就业 / 其他。「家庭主妇」「无」「家庭父母」作为有效信息归「家庭/未就业」，真空白单独标「未填写」，不混在一起。
3. **编码**：序号编码（0–7，缺失留空）+ 独热编码（18 列）
4. **关联分析**：列联表 + 卡方独立性检验 + Cramér's V + 置换检验（20000 次），再做调整标准化残差分解

归类靠**有序关键词规则 + 白名单**，不是逐条猜。规则顺序有两个必须注意的点，写在脚本注释里：国企规则要排在党政机关之前（否则「水利水电第三工程局」被「局$」吃掉），个体店铺规则要排在学校之前（否则「第十一中学北侧校园书店」被判成学校）。

### 主要结论

父母单位性质存在统计显著的关联：

| 分析 | n | χ² | df | 渐近 p | 置换 p | Cramér's V |
|---|---|---|---|---|---|---|
| 8 类完整表 | 52 | 56.403 | 35 | 0.0124 | 0.0182 | 0.466 |
| 合并 3 类表 | 51 | 18.048 | 4 | 0.0012 | 0.0004 | 0.421 |

父母同类比例 60.8%，独立时期望仅 39.4%。关联集中在两个极端：「双体制内」偏多（21 户 vs 期望 14.3），「体制外男方 + 家务女方」也偏多（8 户 vs 期望 4.7）。父亲在体制内时母亲不就业率 7.1%，父亲在体制外时 40.0%（OR=8.67，Fisher p=0.010）。

**局限**：n=52 小样本、非随机抽样（父亲党政机关占 40%，高度偏向体制内），8 类表有 98% 的格子期望频数小于 5。所以结论只是样本内的描述性关联，不作因果解释。

### 运行方式

```bash
python scripts/06_类别变量清洗.py      # 清洗 + 归类 + 编码 → output/
python scripts/07_父母职业关联分析.py  # 列联表 + 卡方 + 置换检验 → output/
python scripts/_check.py               # 7 项一致性校验
python scripts/_verify_chi2.py         # 用 scipy 复核卡方计算
```

四个脚本都能独立运行，`_check.py` 与 `_verify_chi2.py` 是自检工具，改归类规则后建议重跑。

### 过程记录

`对话.md` 记录了完整对话过程，包括**五次被推翻的错误判断**——空行让 p 值从 0.0124 变成 0.218、校验脚本口径错把「清洗生效」报成「数据丢失」、把「都不就业」说成「夫妻共同经营」等。这些比最终结论更有参考价值。

## 仓库级 Skill

两个 Skill 放在 `.workbuddy/skills/` 下，属于**项目级（随仓库提交）**，任何打开本仓库的 WorkBuddy 会话都会自动识别。

### 1. git-push-flow —— 本地仓库推送全流程

覆盖「检查状态 → 暂存 → 提交 → 推送 → 验证同步」的完整 Git 流程，内置弱网判定与重试策略。

调用方式（直接说人话即可触发）：

> 提交推送 / push 到 GitHub / 同步到远程仓库 / 走一遍 git 流程

核心规则（血泪经验）：**推送是否成功只看远程 SHA 是否等于本地 SHA，绝不看命令退出码**——本机网络下 push 常常超时（exit 124）但 refs 其实已写入远程。配套脚本 `scripts/verify_push.sh` 用于自动比对。

### 2. concept-learner —— 概念学习资料生成器

给一个概念名，按固定流程检索官方来源，生成结构化、可核查、自包含的 HTML 学习资料（八个板块：学习目标 / 核心问题 / 通俗解释 / 核心机制 / 应用场景 / 概念辨析 / 自测问题 / 参考来源）。

调用方式：

> 用 concept-learner 学习「MapReduce」 / 生成「Spark」的概念学习资料

已生成：`learning-materials/hdfs.html`（HDFS）、`learning-materials/mapreduce.html`（MapReduce）、`learning-materials/spark.html`（Spark）、`learning-materials/nosql.html`（NoSQL）。计划中的四件套 **HDFS → MapReduce → Spark → NoSQL** 至此齐全；另有 `learning-materials/index.html` **目录页**，用一张概念网络图 + 三条主线卡片把 12 份资料互相链接、并说明概念之间的关系。现已进入**深化已有资料**阶段（补应用场景图、最新官方来源、官方表述辨析与其余概念的关联段落），每轮一份：已深化 `hdfs.html`、`mapreduce.html`。

Python 语法地基已凑齐四份：`python-变量类型.html`（八种类型 + 可变/不可变）→ `python-运算符.html`（七类运算符）→ `python-流程控制.html`（分支/循环/跳转）→ `python-序列.html`（索引/切片/可变不可变/拷贝/解包）。最后这份把前三份散落的「可变性」概念收束到序列上——`b = a` 为什么改 b 就是改 a、浅拷贝为什么挡不住嵌套列表、`range` 为什么不算真的列表，都用 id 与内存图讲透。

另有 `learning-materials/statistical-analysis.html`（《统计与数据分析》第 19–22 节：概率论基础 / 推论统计 / 单变量 / 双变量），与 `scripts/07_父母职业关联分析.py` 的列联表 / 卡方 / Cramér's V 流程互相对应。

再下一份是 `learning-materials/data-visualization.html`（数据可视化：图表选型 → 视觉编码 → matplotlib 三层对象模型 → 配色），图里的数据取自 `output/类别变量_类别汇总.csv`，是三份资料串成「算得出 → 画得出」的闭环：统计那份负责算，这份负责画。

`learning-materials/data-cleaning.html`（第 17–18 节：编码识别 → 清洗杂质 → 标记缺失 → 别名归一 → 归入大类 → 数值编码）则和 `scripts/06_类别变量清洗.py` 一一对应，把「48 种写法 → 8 个类别」的全过程和两个规则顺序陷阱都写清楚了。

最新一份是 `learning-materials/data-analysis-reporting.html`（结果汇报：结论先行 → 数字三件套 → 一图一结论 → 说清口径与局限 → 措辞分寸），闭环的最后一环——**算得出、画得出，还要讲得出**。它的核心案例直接取自 `output/父母职业_检验结果.csv`：同样的数据换成 3 类合并口径后 p 值从 0.0124 降到 0.0012（差 10.3 倍），效应量却只从 0.466 变到 0.421，用来说明「汇报不能只报 p 值」。至此统计线形成完整闭环：清理 → 计算 → 可视化 → 汇报。

## 开发环境

- Python 3.12.10（`C:\Users\lxy20\AppData\Local\Programs\Python\Python312\`）
- pip 已配置清华 TUNA 国内源（用户级 `pip.ini`）
- Jupyter：内核 `Python 3.12.10` 已注册，VS Code 选该内核即可运行 notebook

## AI 使用情况说明

本仓库以下内容由 WorkBuddy（AI 助手）协助起草；下表逐项列出**已完成的机器验证**与**仍待本人复核**的部分，凡标「待本人复核」的均未视为已核查：

| 内容 | AI 角色 | 人工核查 |
|---|---|---|
| `git-push-flow` Skill | 根据本机真实踩坑记录生成骨架与规则，并持续迭代 | 全部流程在真实仓库实测过；验证脚本输出 SYNCED |
| `concept-learner` Skill | 生成流程框架与八板块结构 | 逐条执行过一次（HDFS），结构可用 |
| `learning-materials/hdfs.html` | 起草初版正文与可视化图；2026-12-27 深化：统一蓝绿灰配色、去掉 Mermaid CDN 改为 2 张内联 SVG（读写架构图 / 写入与分析两阶段图），补「官方表述里容易被忽略的几点」「块/副本/小文件量化」「与其余概念的关联」三块 | **6 条官方来源 curl 验证返回 200**（hadoop.apache.org 的 HdfsDesign / 文档首页 / HdfsUserGuide / ClusterSetup / MapReduceTutorial + IBM think/topics/hdfs；原有 3 条于 2026-12-27 逐条复核仍 200，新补 3 条 2026-12-27 验证），访问日期标注在文内；**全部量化数字来自本地 Python 3.13.12 实跑的纯标准库教学计数模型**（500GB 按 128MB → 4000 块、3 副本 → 12000 块副本 / 物理 1500 GB；同数据量拆成 50KB 小文件元数据条目相差 2621 倍）；HTML 标签闭合、2 张内联 SVG 的 XML 合法性、配色仅蓝绿灰、零外链、站内链接存在性、Mermaid 清除已用解析器自检通过，并用 Edge 无头截图确认两张图排版无重叠（修过文字重叠与心跳虚线穿字）；**正文待本人复核**（HdfsCommands.html / HdfsErasureCoding.html 返回 404 未列入来源表，已在文内如实说明；上述计数为教学模型，非真实集群运行结果） |
| `python-4次学习地图.html` | 起草编排与练习设计 | 已按四次课的课时约束复核 |
| `learning-materials/python-运算符.html` | 起草正文、优先级表与易混辨析 | 待本人复核（第 1 次课配套） |
| `learning-materials/python-变量类型.html` | 起草正文、类型地图与练习 | **所有代码示例在本地 Python 3.13 实跑，输出逐条核对**；**4 条 python.org 来源 curl 验证 200**（访问日期 2026-10-10）；正文待本人复核 |
| `learning-materials/python-流程控制.html` | 起草正文、执行路线图与练习答案 | **13 组代码示例 + 5 道练习答案在本地 Python 3.13.14 实跑**，输出取自真实运行结果；**5 条 python.org 来源 curl 验证 200**（访问日期 2026-10-15）；正文待本人复核 |
| `learning-materials/python-序列.html` | 起草正文、内存/拷贝示意图、易混辨析与 4 道练习答案 | **11 条 python.org 官方来源（tutorial / stdtypes / slicings / copy / functions / reference）curl 验证 200**（访问日期 2026-12-10）；**8 组代码示例在本地 Python 3.13.14 实跑**，输出取自真实运行结果（切片 `w[1:5:2]='yh'`、`w[::-1]='nohtyP'`；别名 `a is b=True`；浅拷贝共享 `origin[1] is shallow[1]=True` vs 深拷贝 `False`；`range(1e9)` 惰性 `len=10亿` 但不占内存；默认参数列表 `add_bad` 两次都返回 `[1,2]` 的坑）；HTML 标签闭合、2 张内联 SVG 合法性、零外链、配色仅蓝绿灰已用解析器自检通过，并用 Edge 无头截图确认两张图排版无重叠；**正文待本人复核** |
| `learning-materials/mapreduce.html` | 起草正文、两张数据流图与练习答案；2026-12-27 深化：补「官方表述里容易被忽略的几点」5 条（附官方原文）、第 3 张内联 SVG「Shuffle 两端分工」图、「Shuffle 成本量化」教学模型、「与其余概念的关联」表格，并修正过时的「下一份资料会讲 Spark」表述 | **10 条官方来源 curl 验证返回 200**（原有 4 条 hadoop.apache.org 于 2026-10-18 验证、2026-12-27 复核仍 200；新补 6 条：USENIX OSDI'04 论文页与 PDF、Partitioner / HashPartitioner / Job API、YARN 官方文档），访问日期标注在文内；**全部代码与输出在本地 Python 3.13.12 实跑**（词频统计 13→5 个键值对、Combiner 前后一致 True、平均值反例 4.0 vs 4.5、Streaming mapper/reducer 管道；深化新增教学计数模型：缓冲区 100 MB / 阈值 0.8 → 触发线 80 MB、350 MB 数据 → 5 次 spill、5 段合并为 1 个文件、5 轮迭代 10 次磁盘 I/O vs 内存复用 1 次相差 10 倍）；HTML 标签闭合、3 张内联 SVG 的 XML 合法性、配色仅蓝绿灰、零外链、站内链接存在性已用解析器自检通过，并用 Edge 无头截图确认三张图排版无重叠；**正文待本人复核**（research.google 论文页本轮仍返回 000，未列入来源表，已在文内如实说明；新增量化为教学模型，非真实集群运行结果） |
| `learning-materials/spark.html` | 起草正文、血缘/Stage 图与迭代 I/O 对比图、5 组易混辨析与 4 道练习答案 | **8 条官方来源 curl 验证返回 200**（spark.apache.org 文档 6 页，访问时为 4.3.0；usenix.org 的 NSDI'12 论文页与 PDF；访问日期 2026-12-27，本轮 usenix.org 已恢复可达）；**全部数字与输出来自本地 Python 3.13.12 实跑的纯标准库「机制模拟脚本」**（惰性求值计数 0→1→2→3→3、分区丢失只重算 1/3 输入后结果一致 True、5 轮迭代 10 次 vs 1 次 + 5 次内存复用、9 个键值对经 shuffle 聚成 6 组与 Counter 一致 True）；HTML 标签闭合、2 张内联 SVG 合法性、零外链、配色仅蓝绿灰已用解析器自检通过，并用 Edge 无头截图确认两张图排版无重叠；**正文待本人复核**（本机未装 PySpark，示例 PySpark 代码未实跑、已在文内标注；上述计数为教学模型，非真实集群性能数据） |
| `learning-materials/nosql.html` | 起草正文、分片/复制机制图与高并发读场景图、5 组易混辨析与 4 道练习答案 | **8 条官方来源 curl 验证返回 200**（AWS 官方 NoSQL 百科 1 条 + MongoDB 官方手册 3 条 + Apache Cassandra 官方文档 2 条 + Apache HBase 参考指南 1 条 + Redis 官方文档 1 条；访问日期 2026-12-27）；**全部数字与输出来自本地 Python 3.13.12 实跑的纯标准库「机制模拟脚本」**（分片迁移 754/1000 vs 151/1000、quorum 五组对照 `W+R>RF` 全 True 而 ≤ 全 False、可能读到旧值的副本 `['r2','r3']`、文档内嵌 1 次读取 vs 关系型 4 次读取且作者一致 True、异步复制传播前后读 secondary 为 v1→v2）；HTML 标签闭合、2 张内联 SVG 合法性、零外链、配色仅蓝绿灰已用解析器自检通过，并用 Edge 无头截图确认两张图排版无重叠；**正文待本人复核**（本机未装 MongoDB / Cassandra / Redis，模拟脚本为教学计数模型、非真实数据库结果；CAP 原始论文页面因 dl.acm.org 返回 403、research.google 返回 000 未列入来源表，已在文内如实说明） |
| `learning-materials/index.html` | 起草概念网络图、三条主线目录卡片、概念关系说明与建议学习顺序 | **12 份资料全部被链接到，43 处 `<a>` 引用均为站内相对路径、对应文件逐个校验存在**；HTML 标签闭合、1 张内联 SVG 的 XML 合法性、零外部资源引用、配色仅蓝绿灰已用解析器自检通过，并用 Edge 无头截图确认概念网络图排版无重叠；**本页为目录页，无新增官方来源、无代码，故本轮未做来源 curl 验证与代码实跑**；**正文描述与关系梳理待本人复核** |
| `learning-materials/statistical-analysis.html` | 起草《统计与数据分析》第 19–22 节正文、两张流程图与 4 道练习答案 | **6 条官方来源（NIST 统计手册 5 条 + Python 官方文档）curl 验证返回 200**（访问日期 2026-12-08）；**全部代码在本地 Python 3.13.14 实跑**，输出取自真实运行结果（均值 80.4、中位数 81.5、标准差 11.03、IQR 16.75；t=1.549、df=9、双侧 p=0.1559、95% CI 72.51–88.29；r=0.7746；χ²=9.0909、df=1、p=0.002569、Cramér's V=0.3015）；HTML 标签闭合与 2 张内联 SVG 已用解析器自检通过；**正文待本人复核**（原课程站点 sda.yangzch.cn 已无法访问，内容依据截图目录与专业知识重建，非照抄原稿） |
| `learning-materials/data-visualization.html` | 起草图表选型决策树、matplotlib 对象模型图、易混辨析与 4 道练习答案 | **9 条官方来源（matplotlib 官方文档 5 条 + NIST 统计手册 4 条）curl 验证返回 200**（访问日期 2026-12-08）；**全部代码在项目 `.venv` 实跑**（matplotlib 3.11.2 / pandas 2.2.3 / numpy 2.5.4，Python 3.12.14），分组条形图由脚本直接输出 SVG 内嵌（非手绘示意），图内数字取自 `output/类别变量_类别汇总.csv` 真实结果（党政机关 21/13、家庭未就业 3/12、最大差值 9 人）；「中文字形缺失」警告文案取自真实运行输出；HTML 标签闭合、3 张内联 SVG 合法性、零外部资源引用均已用解析器自检通过，并用 Edge 无头渲染截图确认排版无重叠；**正文待本人复核** |
| `learning-materials/data-cleaning.html` | 起草六步清理流水线、规则顺序陷阱图、易混辨析与 4 道练习答案 | **7 条官方来源（pandas 2 条 + scikit-learn 2 条 + Python 官方 3 条）curl 验证返回 200**（访问日期 2026-12-08）；**直接运行仓库内 `scripts/06_类别变量清洗.py` 取得全部数字**（编码 gb18030、清洗 3 处、真空值 1 个、别名 2 条、48 种写法→8 类、编码后 53×24、独热 18 列），**重跑后 `output/*.csv` 无变化（幂等已确认）**；规则顺序反转的误判结果、`UnicodeDecodeError` 报错原文、独热每行和为 1 均为实跑输出；清洗前后对比图由 matplotlib 3.11.2 实跑生成 SVG 内嵌；HTML 标签闭合、3 张 SVG 合法性、零外链、配色仅蓝绿灰已自检通过，并用 Edge 无头截图确认排版；**正文待本人复核** |
| `learning-materials/data-analysis-reporting.html` | 起草结论先行结构、数字三件套、汇报流水线图、易混辨析与 4 道练习答案 | **8 条官方来源（ASA p 值声明 1 条 + NIST 统计手册 4 条 + matplotlib 1 条 + 国家统计局 2 条 + pandas 1 条）curl 验证返回 200**（访问日期 2026-12-08，ASA 用大写目录路径才可达）；**全部数字用 pandas 2.2.3 读取 `output/父母职业_检验结果.csv` 实跑取得**（8 类 n=52 / χ²=56.403 / df=35 / 渐近 p=0.0124 / 置换 p=0.0182 / V=0.466；3 类 n=51 / χ²=18.048 / df=4 / 渐近 p=0.0012 / 置换 p=0.0004 / V=0.421；p 相差 10.3 倍、效应量只差 0.045），行百分比取自 `output/父母职业_母亲分布_行百分比.csv`；对比图由 matplotlib 3.11.2 实跑直接输出 SVG 内嵌；HTML 标签闭合、3 张 SVG 合法性、零外链、配色仅蓝绿灰已自检通过，并用 Edge 无头截图确认三张图排版无重叠；**正文待本人复核**（尤其"显著≠重要"与措辞分寸两段是专业判断，需要按自己的理解改写） |
| `scripts/06_类别变量清洗.py` | 起草清洗流程、8 类归类体系与关键词规则、编码实现 | **7 项一致性校验全部通过**（`_check.py`：无残留脏字符、编码与类别一一对应、独热每行唯一 1、原值无丢失、逐行对齐）；**53 行归类结果待本人逐条复核** |
| `scripts/07_父母职业关联分析.py` | 起草列联表、卡方检验、Cramér's V、置换检验、残差分解 | **卡方值与 p 值经 scipy 独立复算一致**（差 1.8e-16）；置换检验 20000 次；**「体制内联姻」等解释性结论待本人复核** |
| `scripts/_check.py`、`_verify_chi2.py` | 编写两个自检工具 | 曾因比对口径错误把「清洗生效」误报成「数据丢失」，已修正（见 `对话.md` 第五节） |
| `data/类别变量练习数据.csv` | **非 AI 生成**，课程练习数据 | 原始数据，仅做格式转换后入库 |
| `output/*.csv` | 由上述脚本运行生成 | 重跑脚本可完全复现，未手工修改 |
| `对话.md` | 依据本次会话整理，含对 AI 自身五处错误的记录 | **待本人复核** |
| `scripts/01.py` | **本人手写** | 第一行代码，非 AI 代写 |

Skill 的定位是「把可复用的方法固化下来」，不是替人完成作业——概念资料仍需本人在理解后修订。

## 提交记录

- `62f0d8b` feat: 类别变量清理、编码与父母职业关联分析
- `ffa0ad2` feat: submit homework 01 py and ipynb
- `d87caed` chore: add project-level skills (git-push-flow, concept-learner)
- `72dbfa5` docs: add README, python learning roadmap and hdfs concept material
- `541a67e` docs(git-push-flow): add file-tree verification and second-round push experience
- `264b251` feat: add Python operator material and homework 02 scripts
- `c55869c` docs: add python variable types material and sync README
- `7b2c51a` docs(concept-learner): record lightweight form for syntax topics
