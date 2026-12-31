# -*- coding: utf-8 -*-
"""选题潜力初筛 —— 单条预测（命令行，可运行版分类器）

模型与 src/run_eval.py 的最终方案 M1 完全一致：
  - 特征：账号历史统计 7 项（发布前可得，零目标泄漏）
  - 模型：LogisticRegression(C=0.1, class_weight="balanced", random_state=42)
  - 训练集：开发集 27 位博主 999 条（锁死测试集 6 位博主不参与训练）
  - 阈值：开发集 OOF 上「Recall >= 0.70 约束下 Macro-F1 最大」→ 0.45
  - 输出：P(相对倍率 >= 2) 与「是否进入人工复核清单」

用法（在 classifier-project/ 目录下）：
  python src/predict.py --demo
  python src/predict.py --history 我的账号历史.csv
  python src/predict.py --history 我的账号历史.csv --gap 3 --top 5

--history CSV 需要两列：publish_date（YYYY-MM-DD）、digg（点赞数），
按该账号的历史作品逐条列出（越全越准，建议 >= 25 条；程序自动按日期排序，
只用最近 20 条计算历史统计）。--gap 为「拟发布视频距上一条的天数」，
不填则沿用该账号最近一次的发帖间隔。
"""
import argparse
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_eval as R  # noqa: E402

HIST_COLS = R.HIST_COLS  # 顺序固定：median/hit_rate/mean_ratio/iqr_ratio/max_ratio/days_since_prev/span_days


# ---------------------------------------------------------------- 训练（与 run_eval 同口径）
def train():
    """返回 (clf, stats, threshold, meta)。训练集=开发集，阈值=开发集 OOF 业务阈值。"""
    df = R.load_data()
    df, test_accts, _ = R.make_split(df)
    dev = df[df["split"] == "dev"].reset_index(drop=True)

    # 开发集 GroupKFold(5) OOF → 业务阈值（与 run_eval.py 第 226 行一致）
    oof = np.zeros(len(dev))
    gkf = GroupKFold(n_splits=5)
    for tr, te in gkf.split(dev, dev["label"].values, dev["account_code"].values):
        _, p = R.build_xy(dev.iloc[tr], dev.iloc[te], "M1")
        oof[te] = p
    thr, m_dev = R.pick_threshold_biz(dev["label"].values, oof)

    # 最终模型：全开发集拟合
    X_dev, stats = R.hist_features(dev)
    clf = LogisticRegression(C=R.C_REG, class_weight="balanced", max_iter=4000, random_state=R.SEED)
    clf.fit(X_dev, dev["label"].values)
    meta = {
        "n_train": len(dev), "n_accounts": int(dev["account_code"].nunique()),
        "test_accounts": test_accts, "threshold": thr,
        "dev_oof": {"precision": round(m_dev["precision"], 3), "recall": round(m_dev["recall"], 3),
                    "macro_f1": round(m_dev["macro_f1"], 3)},
    }
    return clf, stats, thr, meta


# ---------------------------------------------------------------- 特征：从账号历史算「下一条」的 7 项
def features_from_history(hist, gap=None):
    """hist: DataFrame[publish_date, digg]（该账号历史作品）。返回 (特征 dict, 说明 dict)。

    口径与 build_dataset.py 一致：
      - 第 k 条的历史中位数 = 它之前最近 20 条点赞中位数；rel_k = (digg_k+1)/(该中位数+1)
      - 下一条的 prior_* = 最近 20 条的 med / rel>=2 比例 / rel 均值 / IQR / max
    """
    h = hist.copy()
    h["publish_date"] = pd.to_datetime(h["publish_date"]).dt.date
    h["digg"] = pd.to_numeric(h["digg"], errors="coerce")
    h = h.dropna(subset=["publish_date", "digg"]).sort_values("publish_date").reset_index(drop=True)
    if len(h) < 5:
        raise SystemExit("历史作品不足 5 条，无法计算账号历史统计（标签规则要求此前至少 5 条）。")
    diggs = h["digg"].astype(float).tolist()
    dates = [d.toordinal() for d in h["publish_date"].tolist()]

    # 每条历史作品自己的相对倍率（用其之前最近 20 条）
    rels = []
    for k in range(len(diggs)):
        lo = max(0, k - 20)
        prior = diggs[lo:k]
        if not prior:
            rels.append(1.0)
            continue
        med_k = float(np.median(prior))
        rels.append((diggs[k] + 1) / (med_k + 1))

    K = len(diggs)
    lo = max(0, K - 20)
    hd = sorted(diggs[lo:K])
    hr = rels[lo:K]
    hdt = dates[lo:K]
    med_hd = float(np.median(hd))
    q1 = hd[int(0.25 * (len(hd) - 1))]
    q3 = hd[int(0.75 * (len(hd) - 1))]
    gap_used = int(gap) if gap is not None else max(1, int(dates[K - 1] - dates[K - 2]))
    feat = {
        "prior_median_digg": med_hd,
        "prior_hit_rate": sum(1 for x in hr if x >= 2) / len(hr),
        "prior_mean_ratio": sum(hr) / len(hr),
        "prior_iqr_ratio": (q3 - q1) / (med_hd + 1),
        "prior_max_ratio": max(hd) / (med_hd + 1),
        "days_since_prev": gap_used,
        "prior_span_days": max(0, int(dates[K - 1] - hdt[0])),
    }
    note = {"n_hist": K, "window": len(hd), "date_from": str(h["publish_date"].iloc[lo]),
            "date_to": str(h["publish_date"].iloc[K - 1]),
            "median_digg": med_hd, "gap_used": gap_used}
    return feat, note


def predict_one(clf, stats, thr, feat, top=3):
    """返回 (概率, 是否复核, 解释列表)。标准化统计量只用开发集拟合。"""
    row = pd.DataFrame([feat])[HIST_COLS].astype(float)
    X, _ = R.hist_features(row, stats)
    prob = float(clf.predict_proba(X)[:, 1][0])
    z = X[0]
    contrib = [(HIST_COLS[j], float(clf.coef_[0][j] * z[j]), feat[HIST_COLS[j]], float(z[j]))
               for j in range(len(HIST_COLS))]
    contrib.sort(key=lambda t: -abs(t[1]))
    flag = prob >= thr
    return prob, flag, contrib[:top]


def _judge(prob, thr):
    if prob >= thr:
        return "✅ 进入人工复核清单（有潜力）"
    if prob >= thr - 0.08:
        return "🟡 边界样本，建议顺手人工看一眼"
    return "⬜ 暂不进入复核清单"


def _show(prob, flag, contrib, thr):
    print(f"  模型概率 P(相对倍率 ≥ 2) = {prob:.3f}   阈值 = {thr:.2f}   →  {_judge(prob, thr)}")
    print("  主要依据（标准化特征值 × 系数）：")
    for name, c, raw, z in contrib:
        sign = "+" if c >= 0 else "-"
        print(f"    {name:18s} 原始值 {raw:>10.3f}  z={z:+.2f}  贡献 {sign}{abs(c):.3f}")


# ---------------------------------------------------------------- 两种入口
def run_history(path, gap, top):
    clf, stats, thr, meta = train()
    print(f"[模型] M1 逻辑回归 · 训练集开发集 {meta['n_train']} 条/{meta['n_accounts']} 位博主 · "
          f"阈值 {thr:.2f}（开发集 OOF P={meta['dev_oof']['precision']} R={meta['dev_oof']['recall']} "
          f"MacroF1={meta['dev_oof']['macro_f1']}）\n")
    hist = pd.read_csv(path)
    # 列名宽容：支持中文列名（日期/点赞数…）或只有两列且无表头
    ren = {"日期": "publish_date", "发布时间": "publish_date", "date": "publish_date",
           "点赞": "digg", "点赞数": "digg", "赞": "digg", "likes": "digg"}
    hist = hist.rename(columns=lambda c: ren.get(str(c).strip(), str(c).strip()))
    if not {"publish_date", "digg"} <= set(hist.columns) and hist.shape[1] == 2:
        hist.columns = ["publish_date", "digg"]
    missing = {"publish_date", "digg"} - set(hist.columns)
    if missing:
        raise SystemExit(f"CSV 缺少列：{sorted(missing)}（需要 publish_date, digg）")
    feat, note = features_from_history(hist, gap)
    print(f"[账号历史] {note['n_hist']} 条，窗口 {note['window']} 条（{note['date_from']} ~ {note['date_to']}），"
          f"历史中位数 {note['median_digg']:.0f} 赞；拟发布距上条 {note['gap_used']} 天")
    print("  历史统计：爆款率 {:.0%} · 均值倍率 {:.2f} · IQR/中位 {:.2f} · 最大/中位 {:.2f} · 窗口跨度 {} 天".format(
        feat["prior_hit_rate"], feat["prior_mean_ratio"], feat["prior_iqr_ratio"],
        feat["prior_max_ratio"], feat["prior_span_days"]))
    prob, flag, contrib = predict_one(clf, stats, thr, feat, top)
    _show(prob, flag, contrib, thr)
    print("\n提醒：模型只做「是否多看一眼」的初筛，不是因果规律，也不能替代对选题价值、事实与知识点准确性的人工判断。")


def run_demo(top):
    clf, stats, thr, meta = train()
    df = R.load_data()
    df, _, _ = R.make_split(df)
    test = df[df["split"] == "test"]
    accts = sorted(test["account_code"].unique())
    print(f"[演示] 模型 M1 · 训练集开发集 {meta['n_train']} 条 · 阈值 {thr:.2f}")

    # 对测试集 6 位博主，各取最近 8 条作品分别「隐藏它、用之前历史预测」，再与真实标签对照
    cases = []
    for code in accts:
        a = test[test["account_code"] == code].sort_values("publish_date").reset_index(drop=True)
        if len(a) < 8:
            continue
        start = max(1, len(a) - 8)
        for idx in range(start, len(a)):
            hist = a.iloc[:idx][["publish_date", "digg"]]
            last = a.iloc[idx]
            feat, note = features_from_history(hist, None)
            prob, flag, contrib = predict_one(clf, stats, thr, feat, top)
            truth = int(last["label"])
            kind = ("正确命中正例" if flag and truth == 1 else
                    "误报（模型说看，实际不是）" if flag and truth == 0 else
                    "漏报（模型放行，实际是）" if (not flag) and truth == 1 else "正确放行负例")
            cases.append(dict(code=code, last=last, note=note, prob=prob, flag=flag,
                              contrib=contrib, truth=truth, kind=kind))

    # 特意挑 4 种结果各 1 条展示（如实说明是挑选过的，不代表整体比例）
    order = ["正确命中正例", "正确放行负例", "误报（模型说看，实际不是）", "漏报（模型放行，实际是）"]
    picked = []
    for k in order:
        for c in cases:
            if c["kind"] == k:
                picked.append(c)
                break
    print("[演示] 说明：为展示不同结果，以下 4 条是从测试集 6 位博主最近 8 条里按结果类型各挑 1 条，"
          "不代表整体比例（整体指标见 results/ 与报告）\n")
    for c in picked:
        last, note = c["last"], c["note"]
        print(f"—— 账号 {c['code']}（历史 {note['n_hist']} 条，窗口 {note['date_from']} ~ {note['date_to']}）——")
        print(f"  真实最后一条：{last['publish_date']}  {str(last['title'])[:34]}  点赞 {int(last['digg'])}"
              f"  rel={float(last['rel_multiple']):.2f}  真实标签={'正例(≥2倍)' if c['truth'] else '负例(<2倍)'}")
        _show(c["prob"], c["flag"], c["contrib"], thr)
        print(f"  → 对照真实标签：{c['kind']}\n")
    print("说明：模型只做初筛，概率不是立项依据；正式指标以 results/evaluation_results.xlsx 与评测报告为准。")


def main():
    ap = argparse.ArgumentParser(description="选题潜力初筛分类器（M1）单条预测")
    ap.add_argument("--history", help="账号历史作品 CSV（列：publish_date, digg）")
    ap.add_argument("--gap", type=int, default=None, help="拟发布视频距上一条的天数（默认沿用最近一次间隔）")
    ap.add_argument("--demo", action="store_true", help="用测试集真实账号演示 3 条（含真实结果对照）")
    ap.add_argument("--top", type=int, default=3, help="解释输出几条主要特征（默认 3）")
    args = ap.parse_args()
    if args.demo:
        run_demo(args.top)
    elif args.history:
        run_history(args.history, args.gap, args.top)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
