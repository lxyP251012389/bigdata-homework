# -*- coding: utf-8 -*-
"""
选题爆款预测器（命令行版）—— 输入一个你想做的选题，输出成为爆款的概率。

用法
    # 1) 交互模式（双击 启动_选题爆款预测器.bat 也是这个）
    python topic_predictor.py

    # 2) 直接给参数
    python topic_predictor.py --title "零基础学英语，30天搞定音标" --fans 500000
    python topic_predictor.py --title "每天一句英语口语，出国旅游不用怕"

    # 3) 作为模块调用
    from topic_predictor import predict
    prob, info = predict("零基础学英语，30天搞定音标", fans=500000)

模型说明
    · 训练数据：data/dataset_anonymized.csv 的 1,294 条抖音英语教学视频（33 个账号）
    · 爆款定义：点赞 >= 5,479（全样本点赞的前 25%，共 324 条）
    · 特征：标题的字符 2~4 gram TF-IDF（3000 维）+ log(粉丝数)
    · 模型：逻辑回归（sklearn LogisticRegression, C=1.0）
    · 5 折交叉验证（按账号分组）：仅标题 AUC 0.46；标题 + 粉丝数 AUC 0.69
      —— 光看标题几乎猜不出爆款，账号粉丝量才是主要信号
    · 模型参数在同目录的 topic_model.json（纯文本 JSON，无需安装任何第三方库）
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "topic_model.json")

_CACHE = {}


# ------------------------------------------------------------------ 模型加载
def load_model(path=MODEL_PATH):
    """读取 topic_model.json（缓存起来，重复预测不用再读盘）。"""
    if path in _CACHE:
        return _CACHE[path]
    with open(path, "r", encoding="utf-8") as f:
        m = json.load(f)
    _CACHE[path] = m
    return m


# ------------------------------------------------------------------ 核心预测
def predict(title, fans=None, model=None):
    """输入选题标题（和可选的账号粉丝数），返回 (爆款概率, 明细 dict)。

    title : str  —— 你想发的选题 / 视频标题
    fans  : int / float / None —— 账号粉丝数；None 表示按“中位账号”算
    """
    m = model or load_model()
    title = (title or "").strip()
    if not title:
        raise ValueError("选题标题不能为空")

    # 1) 字符 2~4 gram 的词频（与训练时 sklearn TfidfVectorizer(analyzer='char') 一致）
    low = title.lower()
    counts = {}
    for n in (2, 3, 4):
        for i in range(len(low) - n + 1):
            g = low[i:i + n]
            counts[g] = counts.get(g, 0) + 1

    # 2) TF-IDF：sublinear tf（1+log(count)）× idf，再做 L2 归一化
    vocab, idf, coef = m["vocab"], m["idf"], m["coef"]
    norm2 = 0.0
    items = []
    for g, c in counts.items():
        idx = vocab.get(g)
        if idx is None:
            continue
        w = (1.0 + math.log(c)) * idf[idx]
        items.append((idx, w))
        norm2 += w * w
    norm = math.sqrt(norm2) or 1.0

    # 3) 逻辑回归打分 = 截距 + 文本部分 + 粉丝数部分
    text_part = sum((w / norm) * coef[idx] for idx, w in items)
    if fans is None:
        f = m["fans_med"]
        fans_used_desc = "未填，按中位账号 %.1f 万粉算" % (m["fans_med"] / 10000.0)
    else:
        f = max(float(fans), 0.0)
        fans_used_desc = "%.1f 万" % (f / 10000.0) if f >= 10000 else "%.0f" % f
    fans_part = m["coef_fans"] * (math.log1p(f) - m["mu"]) / m["sd"]
    score = m["intercept"] + text_part + fans_part
    prob = 1.0 / (1.0 + math.exp(-score))

    info = {
        "prob": prob,
        "percent": round(prob * 100, 1),
        "base": round(m["intercept"], 2),
        "fans_part": round(fans_part, 2),
        "text_part": round(text_part, 2),
        "fans_used": fans_used_desc,
        "q75": m["q75"],
        "n_train": m["n_train"],
        "n_pos": m["n_pos"],
        "auc_text": m["auc_text"],
        "auc_full": m["auc_full"],
    }
    if prob >= 0.45:
        info["level"], info["advice"] = "高潜力", "这个选题配上当前账号体量，冲进爆款线的机会不小，可以优先做。"
    elif prob >= 0.28:
        info["level"], info["advice"] = "中等", "普通水平：比大多数选题略好一点，但还不算稳。可以再想想标题能不能更具体、更抓人。"
    else:
        info["level"], info["advice"] = "偏低", "按现在的账号体量和标题看，离爆款线还远。要么换更抓人的选题，要么先把账号体量做起来。"
    return prob, info


# ------------------------------------------------------------------ 展示
LINE = "-" * 62


def show(title, fans=None):
    prob, info = predict(title, fans)
    print()
    print(LINE)
    print("  选题：%s" % title.strip())
    print("  账号粉丝数：%s" % info["fans_used"])
    print(LINE)
    print("  爆款概率：%.1f%%" % info["percent"])
    print("  判定：%s —— %s" % (info["level"], info["advice"]))
    print()
    print("  分数拆解：基础 %.2f ｜ 账号体量 %+.2f ｜ 标题用词 %+.2f"
          % (info["base"], info["fans_part"], info["text_part"]))
    print("  口径：爆款 = 点赞 >= %.0f（训练数据里前 25%% 的视频，共 %d 条）"
          % (info["q75"], info["n_pos"]))
    print("  模型成绩（5 折交叉验证，按账号分组）：仅标题 AUC %.2f ｜ 标题+粉丝数 AUC %.2f"
          % (info["auc_text"], info["auc_full"]))
    print("  提醒：光看标题几乎猜不出爆款（AUC 0.46，接近抛硬币），粉丝量才是主因。")
    print(LINE)
    print()
    return info


def _set_utf8_stdout():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def interactive():
    m = load_model()
    print()
    print("=" * 62)
    print("  选题爆款预测器 · 抖音英语教学（命令行版）")
    print("  训练数据 %d 条 / 33 个账号 · 爆款 = 点赞 >= %.0f（前 25%%）"
          % (m["n_train"], m["q75"]))
    print("=" * 62)
    print("  输入你想做的选题（写标题），直接回车退出。")
    print("  例：零基础学英语，30天搞定音标")
    print()
    while True:
        try:
            title = input("选题 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not title:
            break
        try:
            fs = input("粉丝数（选填，直接回车 = 按中位账号 188.8 万算）> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        fans = None
        if fs:
            try:
                fans = float(fs.replace(",", "").replace("万", "0000"))
            except ValueError:
                print("  （粉丝数不是数字，就按“不填”处理）")
        show(title, fans)


def main(argv=None):
    _set_utf8_stdout()
    ap = argparse.ArgumentParser(description="选题爆款预测器：输入选题 → 输出爆款概率")
    ap.add_argument("--title", "-t", help="你想做的选题 / 标题")
    ap.add_argument("--fans", "-f", type=float, default=None,
                    help="账号粉丝数（选填；不填按中位账号 188.8 万算）")
    ap.add_argument("--model", default=MODEL_PATH, help="模型参数 json 路径")
    args = ap.parse_args(argv)

    if args.model != MODEL_PATH:
        load_model(args.model)

    if args.title:
        info = show(args.title, args.fans)
        return 0 if info else 1
    interactive()
    return 0


if __name__ == "__main__":
    sys.exit(main())
