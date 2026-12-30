# -*- coding: utf-8 -*-
"""
选题潜力初筛分类器 —— 一键复现评估脚本
用法：python src/run_eval.py        （在 output/hw 目录下执行，或任意目录均可）

流程：
  1. 读取脱敏数据集 data/dataset_anonymized.csv（1294 条 / 33 位博主，两位成员两批采集）
  2. 切分：按账号热度层级（账号此前历史中位数 低/中/高）分层，每层固定种子抽 1 位 A 批 + 1 位 B 批
     博主作为【锁死测试集】，其余博主为【开发集】；锁死测试集只在最终定稿后评一次
  3. 开发集内 GroupKFold(5)（按账号分组）做交叉验证：选特征、选阈值、检查稳定性
  4. 三档阶梯对照（同一锁死测试集）：
       M0  最笨基线：多数类（全猜负例）
       M0b 简单规则：账号历史爆款率(prior_hit_rate) ≥ 开发集中位数 → 猜正例
       M1  仅上下文基线：账号历史统计 7 项（历史中位数/爆款率/均值比/IQR比/最大比/距上条天数/此前跨度）
       M2  上下文 + 文本：M1 + jieba 词级 TF-IDF(1~2gram, min_df=5, max_features=300)
  5. 阈值规则：初筛岗位漏报代价 > 误报代价 → 在开发集 OOF 上选「Recall ≥ 0.70 约束下 Macro-F1 最大」的阈值
  6. 分组审计（账号热度层级、选题类型、标题风格、采集批次）、错例导出、测试集逐条预测
  7. 写出 results/evaluation_results.xlsx、predictions_*.csv、run_meta.json
"""
import os
import json
import re
import warnings

import numpy as np
import pandas as pd
import jieba
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (confusion_matrix, precision_score, recall_score, f1_score,
                             accuracy_score, roc_auc_score)

warnings.filterwarnings("ignore")
jieba.setLogLevel(60)

SEED = 42
HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.abspath(os.path.join(HERE, ".."))
DATA = os.path.join(HW, "data", "dataset_anonymized.csv")
RES = os.path.join(HW, "results")
os.makedirs(RES, exist_ok=True)

C_REG = 0.1
MIN_RECALL = 0.70
SHARED_TEXT_GROUP = {"A06", "A23"}   # 跨账号非空重复文案（「英语」）的账号组，切分同侧

# 27 条典型错例的人工归因（开发集 OOF、M1；供 07b 表与报告引用）
ERROR_CATS = {
    # ---- 误报 FP ----
    "S0439": ("FP-A 高爆款率/高波动账号被整体高估", "账号历史爆款率0.20且历史波动大，模型给0.89；但本条为同系列模板文案，点赞646仅为历史中位数634的1.02倍，属账号常态。"),
    "S0488": ("FP-B 营销/活动/非教学被热词误导", "双十二直播预告，带#四六级 #刘晓艳 热词被模型加权；实为活动营销内容，rel仅0.15。"),
    "S0660": ("FP-C 低基线小号倍率噪声", "账号历史中位数仅5赞，此前20条中50%达2倍（10赞即达标），倍率噪声极大；模型给0.82，本条rel 0.50。"),
    "S0295": ("FP-A 高爆款率/高波动账号被整体高估", "大号历史中位数9818、历史爆款率0.36，模型给0.82；本条rel 0.04，属账号常态。"),
    "S0486": ("FP-B 营销/活动/非教学被热词误导", "“接祝福”互动类内容，带#四六级 热词被加权；非教学选题，rel 0.21。"),
    "S0876": ("FP-B 营销/活动/非教学被热词误导", "健身/日常自拍内容，被账号历史爆款率0.60推高；与英语教学无关，rel 0.25。"),
    "S0874": ("FP-A 高爆款率/高波动账号被整体高估", "账号历史爆款率0.60，模型给0.79；本条雅思吐槽rel 1.11，接近但未达2倍。"),
    "S0870": ("FP-B 营销/活动/非教学被热词误导", "穿搭/街拍日常内容，被账号历史爆款率推高；rel 0.71。"),
    "S0877": ("FP-A 高爆款率/高波动账号被整体高估", "课堂唱歌怀旧内容，账号历史爆款率0.55推高概率；rel 0.98。"),
    "S0301": ("FP-B 营销/活动/非教学被热词误导", "万圣节/猫和老鼠热点生活内容，非教学；rel 0.76。"),
    "S0305": ("FP-A 高爆款率/高波动账号被整体高估", "账号历史中位数7060、历史爆款率0.35，模型给0.77；本条rel 0.75。"),
    "S0302": ("FP-A 高爆款率/高波动账号被整体高估", "同上账号；本条“跟吸血鬼讲英语”rel 1.38，未达2倍。"),
    "S0306": ("FP-A 高爆款率/高波动账号被整体高估", "同上账号；本条rel 1.92，非常接近2倍门槛，属边界样本。"),
    # ---- 漏报 FN ----
    "S0236": ("FN-A 冷门账号逆袭（历史爆款率低）", "账号历史爆款率0.00，模型给0.26；本条情感化听力文案rel 2.17，冷门逆袭。"),
    "S0205": ("FN-A 冷门账号逆袭（历史爆款率低）", "账号历史爆款率0.00，模型给0.26；本条“坚持这样练听力”rel 20.05，现象级。"),
    "S1079": ("FN-A 冷门账号逆袭（历史爆款率低）", "小号历史爆款率0.05，模型给0.28；单词速记系列rel 2.01，稳定小幅超2倍。"),
    "S0742": ("FN-A 冷门账号逆袭（历史爆款率低）", "小号历史中位数1赞、历史爆款率0.30，模型给0.30；本条rel 7.00。"),
    "S0117": ("FN-B 大号现象级爆款无法预测", "大号历史中位数5.5万，模型给0.30；本条rel 6.52，现象级爆款，历史统计无信号。"),
    "S0325": ("FN-C 平实教学干货标题", "“爸爸可以叫Daddy吗?”口语干货，标题平实无强词；账号历史爆款率0.20，模型给0.31；rel 6.14。"),
    "S1091": ("FN-A 冷门账号逆袭（历史爆款率低）", "小号历史爆款率0.05，模型给0.31；单词速记rel 2.21。"),
    "S0101": ("FN-B 大号现象级爆款无法预测", "大号历史中位数3.0万，模型给0.31；本条rel 24.39（“坚持30天”系列）。"),
    "S0248": ("FN-D 情感/打卡陪伴类文案", "打卡陪伴式文案（“说好打卡30天”），账号历史爆款率0.13，模型给0.32；rel 2.43。"),
    "S1095": ("FN-B 大号现象级爆款无法预测", "大号历史中位数1.4万，模型给0.33；本条“四级翻译考前10天救命”rel 3.16。"),
    "S0491": ("FN-C 平实教学干货标题", "词汇讲解“Ten-four 收到”，标题平实；账号历史爆款率0.00，模型给0.33；rel 2.22。"),
    "S0002": ("FN-B 大号现象级爆款无法预测", "大号（中位数5639）历史爆款率0.00，模型给0.34；本条“元音一会单词全对”rel 7.73。"),
    "S0063": ("FN-B 大号现象级爆款无法预测", "大号历史中位数3451，模型给0.34；本条“一首歌学会48个音标”rel 37.76。"),
    "S0051": ("FN-C 平实教学干货标题", "“30秒学会区分4个看”平实干货，账号历史爆款率0.33，模型给0.34；rel 15.73。"),
}
HIST_COLS = ["prior_median_digg", "prior_hit_rate", "prior_mean_ratio",
             "prior_iqr_ratio", "prior_max_ratio", "days_since_prev", "prior_span_days"]
LOG_COLS = ["prior_median_digg", "prior_iqr_ratio", "prior_max_ratio", "days_since_prev", "prior_span_days"]


# ---------------------------------------------------------------- 数据
def load_data():
    df = pd.read_csv(DATA, encoding="utf-8-sig", dtype={"sample_id": str, "account_code": str})
    df["title"] = df["title"].fillna("")
    df["hashtags"] = df["hashtags"].fillna("")
    df["text"] = (df["title"] + " " + df["hashtags"]).str.strip()
    df["acct_med"] = df.groupby("account_code")["prior_median_digg"].transform("median")
    return df


def heat_level(v):
    return "低" if v < 300 else ("中" if v < 4000 else "高")


def make_split(df):
    """按账号热度层级分层：每层抽 1 位 A 批 + 1 位 B 批账号作为锁死测试集（seed=42）。"""
    rng = np.random.RandomState(SEED)
    acct = df.groupby("account_code").agg(
        collector=("collector", "first"), acct_med=("acct_med", "first")).reset_index()
    acct["level"] = acct["acct_med"].map(heat_level)
    test_accts = set()
    pick_log = []
    for lv in ["低", "中", "高"]:
        for col in ["A批", "B批"]:
            cand = sorted(acct[(acct["level"] == lv) & (acct["collector"] == col)]["account_code"].tolist())
            if not cand:
                continue
            p = sorted(rng.choice(cand, size=1, replace=False).tolist())[0]
            test_accts.add(p)
            pick_log.append({"level": lv, "collector": col, "picked": p, "candidates": ",".join(cand)})
    if test_accts & SHARED_TEXT_GROUP:
        test_accts |= SHARED_TEXT_GROUP
    df = df.copy()
    df["split"] = np.where(df["account_code"].isin(test_accts), "test", "dev")
    return df, sorted(test_accts), pick_log


# ---------------------------------------------------------------- 特征
def hist_features(df, fit_stats=None):
    """仅上下文特征：账号历史统计 7 项（发布前可得，只用历史）。标准化只在训练集拟合。"""
    X = df[HIST_COLS].astype(float).copy()
    for c in LOG_COLS:
        X[c] = np.log10(X[c] + 1)
    X = X.values
    if fit_stats is None:
        fit_stats = {"mean": X.mean(axis=0), "std": X.std(axis=0) + 1e-9}
    X = (X - fit_stats["mean"]) / fit_stats["std"]
    return X, fit_stats


def jieba_tok(s):
    return [w for w in jieba.lcut(s) if w.strip() and not re.fullmatch(r"[\W_]+", w)]


def text_matrix(df_tr, df_te):
    v = TfidfVectorizer(tokenizer=jieba_tok, token_pattern=None, ngram_range=(1, 2),
                        min_df=5, sublinear_tf=True, max_features=300)
    return v.fit_transform(df_tr["text"].values), v.transform(df_te["text"].values), v


def build_xy(df_tr, df_te, tier, C=C_REG):
    """tier: 'M1' 仅上下文；'M2' 上下文+文本。返回模型与测试集概率。"""
    Xc_tr, stats = hist_features(df_tr)
    Xc_te, _ = hist_features(df_te, stats)
    if tier == "M1":
        X_tr, X_te = Xc_tr, Xc_te
    else:
        T_tr, T_te, _ = text_matrix(df_tr, df_te)
        X_tr = sparse.hstack([sparse.csr_matrix(Xc_tr), T_tr]).tocsr()
        X_te = sparse.hstack([sparse.csr_matrix(Xc_te), T_te]).tocsr()
    clf = LogisticRegression(C=C, class_weight="balanced", max_iter=4000, random_state=SEED)
    clf.fit(X_tr, df_tr["label"].values)
    p = clf.predict_proba(X_te)[:, 1]
    return clf, p


# ---------------------------------------------------------------- 指标
def metrics(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(x) for x in cm.ravel()]
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1p = f1_score(y_true, y_pred, zero_division=0)
    f1n = f1_score(y_true, y_pred, pos_label=0, zero_division=0)
    return {"tn": tn, "fp": fp, "fn": fn, "tp": tp, "precision": prec, "recall": rec,
            "f1_pos": f1p, "f1_neg": f1n, "macro_f1": (f1p + f1n) / 2,
            "acc": accuracy_score(y_true, y_pred)}


def pick_threshold_biz(y_true, prob, min_recall=MIN_RECALL):
    """业务阈值：Recall ≥ min_recall 约束下 Macro-F1 最大；并列取 Recall 高；再并列取阈值高。"""
    best = None
    for t in np.round(np.arange(0.05, 0.951, 0.01), 2):
        m = metrics(y_true, (prob >= t).astype(int))
        if m["recall"] + 1e-12 < min_recall:
            continue
        key = (round(m["macro_f1"], 6), round(m["recall"], 6), t)
        if best is None or key > best[0]:
            best = (key, float(t), m)
    if best is None:
        return 0.5, metrics(y_true, (prob >= 0.5).astype(int))
    return best[1], best[2]


def threshold_curve(y_true, prob):
    rows = []
    for t in np.round(np.arange(0.10, 0.901, 0.02), 2):
        m = metrics(y_true, (prob >= t).astype(int))
        rows.append([float(t), m["precision"], m["recall"], m["macro_f1"], m["tp"], m["fp"], m["fn"], m["tn"]])
    return rows


# ---------------------------------------------------------------- 主流程
def main():
    df = load_data()
    df, test_accts, pick_log = make_split(df)
    dev = df[df["split"] == "dev"].reset_index(drop=True)
    test = df[df["split"] == "test"].reset_index(drop=True)
    print(f"总样本 {len(df)} 条 / {df['account_code'].nunique()} 位博主；正例 {df['label'].sum()} ({df['label'].mean():.1%})")
    print(f"锁死测试集：{len(test)} 条 / {test['account_code'].nunique()} 位博主 "
          f"({', '.join(sorted(test['account_code'].unique()))})，正例 {test['label'].sum()} ({test['label'].mean():.1%})")
    print(f"开发集：{len(dev)} 条 / {dev['account_code'].nunique()} 位博主，正例 {dev['label'].sum()} ({dev['label'].mean():.1%})")

    # ---------- 开发集 GroupKFold(5) OOF ----------
    gkf = GroupKFold(n_splits=5)
    groups = dev["account_code"].values
    oof = {k: np.zeros(len(dev)) for k in ("M1", "M2", "M0b")}
    folds = []
    for fi, (tr, te) in enumerate(gkf.split(dev, dev["label"].values, groups)):
        dtr, dte = dev.iloc[tr], dev.iloc[te]
        _, p1 = build_xy(dtr, dte, "M1")
        _, p2 = build_xy(dtr, dte, "M2")
        oof["M1"][te] = p1
        oof["M2"][te] = p2
        thr_med = float(np.median(dtr["prior_hit_rate"].values))
        oof["M0b"][te] = (dte["prior_hit_rate"].values >= thr_med).astype(float)
        folds.append({"fold": fi + 1, "test_accounts": sorted(dte["account_code"].unique().tolist()),
                      "n": len(te), "pos": int(dte["label"].sum())})

    thr_m1, m_m1_dev = pick_threshold_biz(dev["label"].values, oof["M1"])
    thr_m2, m_m2_dev = pick_threshold_biz(dev["label"].values, oof["M2"])
    auc_dev = {k: float(roc_auc_score(dev["label"].values, oof[k])) for k in ("M0b", "M1", "M2")}
    print(f"开发集 OOF AUC：M0b={auc_dev['M0b']:.3f} M1={auc_dev['M1']:.3f} M2={auc_dev['M2']:.3f}")
    print(f"开发集业务阈值(Recall>={MIN_RECALL:.2f} 下 MacroF1 最大)：M1={thr_m1:.2f} "
          f"(P={m_m1_dev['precision']:.3f}, R={m_m1_dev['recall']:.3f}, MacroF1={m_m1_dev['macro_f1']:.3f})；"
          f"M2={thr_m2:.2f} (P={m_m2_dev['precision']:.3f}, R={m_m2_dev['recall']:.3f}, MacroF1={m_m2_dev['macro_f1']:.3f})")

    # 开发集 5 折 CV 稳定性（固定各自阈值）
    cv_rows = []
    for name, prob, thr in [("M0b 简单规则(账号历史爆款率≥训练折中位数)", oof["M0b"], 0.5),
                            ("M1 仅上下文基线", oof["M1"], thr_m1),
                            ("M2 上下文+文本", oof["M2"], thr_m2)]:
        per = []
        for fi, (tr, te) in enumerate(gkf.split(dev, dev["label"].values, groups)):
            m = metrics(dev["label"].values[te], (prob[te] >= thr).astype(int))
            per.append(m)
        agg = {k: (float(np.mean([p[k] for p in per])), float(np.std([p[k] for p in per], ddof=1)))
               for k in ("precision", "recall", "macro_f1", "f1_pos", "acc")}
        cv_rows.append({"name": name, "thr": thr, "per_fold": per, "agg": agg})
        print(f"CV {name}: MacroF1={agg['macro_f1'][0]:.3f}±{agg['macro_f1'][1]:.3f} "
              f"P={agg['precision'][0]:.3f}±{agg['precision'][1]:.3f} R={agg['recall'][0]:.3f}±{agg['recall'][1]:.3f}")

    # ---------- 最终模型（开发集全量训练），锁死测试集只评一次 ----------
    clf1, p_test1 = build_xy(dev, test, "M1")
    clf2, p_test2 = build_xy(dev, test, "M2")
    thr_rule = float(np.median(dev["prior_hit_rate"].values))
    p_test0b = (test["prior_hit_rate"].values >= thr_rule).astype(float)
    p_test0 = np.zeros(len(test))

    schemes = [
        ("M0 最笨基线（多数类，全猜负例）", "无特征（仅类别先验）", 0.5, p_test0),
        (f"M0b 简单规则（账号历史爆款率≥{thr_rule:.2f}）", "仅账号此前历史爆款率（单特征阈值规则）", 0.5, p_test0b),
        ("M1 仅上下文基线（最终方案）", "账号历史统计7项：历史中位数/历史爆款率/历史均值比/历史IQR比/历史最大比/距上条天数/此前跨度", thr_m1, p_test1),
        ("M2 上下文+文本", "M1 + jieba词级TF-IDF(1~2gram, min_df=5, max_features=300)", thr_m2, p_test2),
    ]
    y_test = test["label"].values
    test_rows, cm_rows, test_pred = [], [], []
    for name, feat, thr, p in schemes:
        pred = (p >= thr).astype(int)
        m = metrics(y_test, pred)
        auc = float(roc_auc_score(y_test, p)) if p.max() > p.min() else float("nan")
        test_rows.append([name, feat, thr, m["tn"], m["fp"], m["fn"], m["tp"], m["precision"], m["recall"],
                          m["macro_f1"], m["f1_pos"], m["acc"], auc])
        cm_rows.append([name, m["tn"], m["fp"], m["fn"], m["tp"],
                        f"{m['tp']}/{m['tp'] + m['fp']}（命中 {m['tp']} / 预测正例 {m['tp'] + m['fp']}）",
                        f"{m['tp']}/{m['tp'] + m['fn']}（命中 {m['tp']} / 实际正例 {m['tp'] + m['fn']}）"])
        print(f"TEST {name}: P={m['precision']:.3f} R={m['recall']:.3f} MacroF1={m['macro_f1']:.3f} "
              f"TP={m['tp']} FP={m['fp']} FN={m['fn']} TN={m['tn']} AUC={auc:.3f}")
        for i in range(len(test)):
            test_pred.append({"sample_id": test.loc[i, "sample_id"], "account_code": test.loc[i, "account_code"],
                              "scheme": name, "label": int(y_test[i]), "prob": round(float(p[i]), 4),
                              "pred": int(pred[i]),
                              "err": "" if pred[i] == y_test[i] else ("误报FP" if pred[i] == 1 else "漏报FN")})

    # ---------- 特征系数（最终方案 M1，全开发集拟合） ----------
    Xd, stats = hist_features(dev)
    clf_full = LogisticRegression(C=C_REG, class_weight="balanced", max_iter=4000, random_state=SEED).fit(Xd, dev["label"].values)
    coef_rows = [[c, round(float(w), 4), "log10 后标准化" if c in LOG_COLS else "标准化"] for c, w in zip(HIST_COLS, clf_full.coef_[0])]

    # ---------- 分组审计（开发集 OOF M1，样本更稳） ----------
    dev2 = dev.copy()
    dev2["prob"] = oof["M1"]
    dev2["pred"] = (dev2["prob"].values >= thr_m1).astype(int)

    def subgroup_table(d, dim_name, key_fn):
        d = d.copy()
        d["_grp"] = key_fn(d)
        rows = []
        for g, sub in d.groupby("_grp", sort=True):
            m = metrics(sub["label"].values, sub["pred"].values)
            n = len(sub); n_pos = int(sub["label"].sum()); n_neg = n - n_pos
            fpr = m["fp"] / n_neg if n_neg else float("nan")
            fnr = m["fn"] / n_pos if n_pos else float("nan")
            rows.append([dim_name, str(g), n, n_pos, m["fp"], m["fn"], fpr, fnr,
                         m["precision"], m["recall"], m["macro_f1"]])
        return rows

    def grp_heat(d):
        return d["acct_med"].map(lambda v: f"{heat_level(v)}热度账号")

    def grp_topic(d):
        t = d["topic_type"].values
        return np.where(t == "口语发音", "口语发音",
                        np.where(t == "四六级考研", "四六级考研",
                                 np.where(t == "少儿英语启蒙", "少儿英语启蒙",
                                          np.where(t == "词汇记忆", "词汇记忆", "其他选题"))))

    def grp_style(d):
        L = d["title_len"].values
        return np.where(L == 0, "空标题", np.where(L < 15, "短标题(<15字)", "长标题(≥15字)"))

    def grp_batch(d):
        return d["collector"].values

    audit_rows = []
    audit_rows += subgroup_table(dev2, "账号热度层级(历史中位数)", grp_heat)
    audit_rows += subgroup_table(dev2, "选题类型", grp_topic)
    audit_rows += subgroup_table(dev2, "标题风格", grp_style)
    audit_rows += subgroup_table(dev2, "采集批次", grp_batch)
    for r in audit_rows:
        print("AUDIT", r[0], "|", r[1], "n=", r[2], "FP=", r[4], "FN=", r[5],
              "FPR=", round(r[6], 3) if r[6] == r[6] else "na", "FNR=", round(r[7], 3) if r[7] == r[7] else "na",
              "MF1=", round(r[10], 3))

    # ---------- 错例导出（开发集 OOF M1 误报+漏报） ----------
    dev2["err"] = np.where(dev2["pred"] == dev2["label"], "",
                           np.where(dev2["pred"] == 1, "误报FP", "漏报FN"))
    errs = dev2[dev2["err"] != ""].copy()
    errs["confidence"] = np.where(errs["err"] == "误报FP", errs["prob"], 1 - errs["prob"])
    errs = errs.sort_values("confidence", ascending=False)
    errs.to_csv(os.path.join(RES, "error_cases_dev_oof.csv"), index=False, encoding="utf-8-sig")

    # ---------- 写 Excel ----------
    with pd.ExcelWriter(os.path.join(RES, "evaluation_results.xlsx"), engine="openpyxl") as xw:
        info = pd.DataFrame({
            "项目": ["项目名称", "成员与分工", "分析单元", "数据集", "总样本", "锁死测试集", "开发集", "切分方式",
                     "标签定义", "正例阈值", "最终方案", "阈值规则", "随机种子", "生成脚本"],
            "内容": ["抖音英语博主「选题潜力初筛」分类器（个人版）",
                     "独立完成：数据采集、清洗、标签与切分、建模评估、分组审计、盲测与报告",
                     "1 条历史视频（博主主页公开视频）",
                     "data/dataset_anonymized.csv（脱敏，账号代号 A01…A25 / B01…B08）",
                     f"{len(df)} 条 / {df['account_code'].nunique()} 位博主（正例 {int(df['label'].sum())} 条，{df['label'].mean():.1%}）",
                     f"{len(test)} 条 / {test['account_code'].nunique()} 位博主（{', '.join(sorted(test['account_code'].unique()))}），正例 {int(test['label'].sum())} 条（{test['label'].mean():.1%}）",
                     f"{len(dev)} 条 / {dev['account_code'].nunique()} 位博主，正例 {int(dev['label'].sum())} 条（{dev['label'].mean():.1%}）",
                     "按账号热度层级（账号历史中位数 低/中/高）分层，每层抽 1 位 A 批 + 1 位 B 批博主作为锁死测试集（seed=42）；开发集内 GroupKFold(5) 按账号分组交叉验证",
                     "相对倍率 = (该条点赞+1) / (同账号此前最近20条点赞中位数+1)；≥2.0 → 1（高于账号常态），否则 0",
                     "2.0 倍（稳定观察窗：发布满14天；此前历史≥5条）",
                     "M1 仅上下文（LogisticRegression, C=0.1, class_weight=balanced；M2 文本档未超过 M1，未采用）",
                     f"开发集 OOF 上 Recall≥{MIN_RECALL:.2f} 约束下 Macro-F1 最大（M1={thr_m1:.2f}，M2={thr_m2:.2f}）",
                     str(SEED), "python src/run_eval.py"]})
        info.to_excel(xw, sheet_name="00_说明", index=False)

        split_rows = []
        for a, sub in df.groupby("account_code"):
            split_rows.append([a, sub["collector"].iloc[0], sub["split"].iloc[0], len(sub),
                               int(sub["label"].sum()), round(sub["label"].mean(), 3),
                               round(float(sub["acct_med"].iloc[0]), 1), heat_level(float(sub["acct_med"].iloc[0]))])
        pd.DataFrame(split_rows, columns=["account_code", "collector", "split", "n", "n_pos", "pos_rate",
                                          "acct_median_prior_digg", "heat_level"]).to_excel(
            xw, sheet_name="01_切分与账号样本", index=False)
        pd.DataFrame(pick_log).to_excel(xw, sheet_name="01b_分层抽样记录", index=False)

        pd.DataFrame(test_rows, columns=["方案", "特征说明", "阈值", "TN", "FP", "FN", "TP",
                                         "Precision", "Recall", "Macro-F1", "正类F1", "Accuracy", "AUC"]).to_excel(
            xw, sheet_name="02_三档阶梯对照_测试集", index=False)

        pd.DataFrame(cm_rows, columns=["方案", "TN(真负)", "FP(误报)", "FN(漏报)", "TP(真正)",
                                       "Precision 分子/分母", "Recall 分子/分母"]).to_excel(
            xw, sheet_name="03_混淆矩阵_测试集", index=False)

        cv_out = []
        for c in cv_rows:
            a = c["agg"]
            cv_out.append([c["name"], c["thr"],
                           f"{a['precision'][0]:.3f} ± {a['precision'][1]:.3f}",
                           f"{a['recall'][0]:.3f} ± {a['recall'][1]:.3f}",
                           f"{a['macro_f1'][0]:.3f} ± {a['macro_f1'][1]:.3f}",
                           f"{a['acc'][0]:.3f} ± {a['acc'][1]:.3f}"])
        pd.DataFrame(cv_out, columns=["方案", "阈值", "Precision 均值±标准差", "Recall 均值±标准差",
                                      "Macro-F1 均值±标准差", "Accuracy 均值±标准差"]).to_excel(
            xw, sheet_name="04_开发集5折CV稳定性", index=False)
        pd.DataFrame([{"fold": f["fold"], "test_accounts": ",".join(f["test_accounts"]),
                       "n": f["n"], "pos": f["pos"]} for f in folds]).to_excel(
            xw, sheet_name="04b_5折分组明细", index=False)

        pd.DataFrame(audit_rows, columns=["审计维度", "子群体", "样本数", "正例数", "FP(误报数)", "FN(漏报数)",
                                          "误报率FPR", "漏报率FNR", "Precision", "Recall", "Macro-F1"]).to_excel(
            xw, sheet_name="05_分组审计_开发集OOF", index=False)

        tc = threshold_curve(dev["label"].values, oof["M1"])
        pd.DataFrame(tc, columns=["阈值", "Precision", "Recall", "Macro-F1", "TP", "FP", "FN", "TN"]).to_excel(
            xw, sheet_name="06_阈值曲线_M1开发集OOF", index=False)

        ecols = ["sample_id", "collector", "account_code", "publish_date", "title", "hashtags", "topic_type",
                 "prior_median_digg", "prior_hit_rate", "prior_iqr_ratio", "days_since_prev",
                 "digg", "rel_multiple", "label", "prob", "pred", "err", "confidence"]
        errs[ecols].to_excel(xw, sheet_name="07_错例清单_开发集OOF", index=False)

        tp_df = pd.DataFrame([p for p in test_pred if "M1" in p["scheme"]])
        tp_df["m2_prob"] = np.round(p_test2, 4)
        for c in ["collector", "title", "hashtags", "topic_type", "digg", "rel_multiple", "prior_median_digg", "prior_hit_rate"]:
            tp_df[c] = test[c].values
        tp_df.to_excel(xw, sheet_name="08_测试集逐条预测_M1", index=False)

        pd.DataFrame(coef_rows, columns=["特征", "标准化系数", "处理"]).to_excel(
            xw, sheet_name="09_最终模型特征系数", index=False)

        # 07b：27 条典型错例的人工归因（误报 13 + 漏报 14，7 个细类）
        labeled = errs[errs["sample_id"].isin(ERROR_CATS)].copy()
        labeled["错因类别"] = labeled["sample_id"].map(lambda x: ERROR_CATS[x][0])
        labeled["错因说明"] = labeled["sample_id"].map(lambda x: ERROR_CATS[x][1])
        lcols = ["sample_id", "collector", "account_code", "publish_date", "title", "topic_type",
                 "prior_median_digg", "prior_hit_rate", "digg", "rel_multiple", "label", "prob", "err", "confidence",
                 "错因类别", "错因说明"]
        labeled = labeled[lcols].sort_values(["err", "confidence"], ascending=[True, False])
        labeled.to_excel(xw, sheet_name="07b_错例归类_27条", index=False)

    # 另存 CSV 与 meta
    labeled.to_csv(os.path.join(RES, "error_cases_labeled.csv"), index=False, encoding="utf-8-sig")
    print("错例归类：", len(labeled), "条；", labeled["错因类别"].value_counts().to_dict())
    pd.DataFrame(test_pred).to_csv(os.path.join(RES, "predictions_test_all_schemes.csv"), index=False, encoding="utf-8-sig")
    dev2[["sample_id", "account_code", "title", "topic_type", "label", "prob", "pred", "err"]].to_csv(
        os.path.join(RES, "predictions_dev_oof_M1.csv"), index=False, encoding="utf-8-sig")
    meta = {
        "seed": SEED, "n_total": len(df), "n_test": len(test), "n_dev": len(dev),
        "n_pos": int(df["label"].sum()), "pos_rate": float(df["label"].mean()),
        "test_accounts": sorted(test["account_code"].unique().tolist()),
        "pos_test": int(test["label"].sum()),
        "thr_m1": thr_m1, "thr_m2": thr_m2, "thr_rule": thr_rule,
        "auc_dev": auc_dev,
        "test_rows": test_rows, "cv_rows": [{"name": c["name"], "thr": c["thr"], "agg": c["agg"]} for c in cv_rows],
        "audit_rows": audit_rows, "coef_rows": coef_rows,
        "test_pred_m1": [p for p in test_pred if "M1" in p["scheme"]],
        "dev_oof_m1": dev2[["sample_id", "account_code", "title", "topic_type", "label", "prob", "pred", "err"]].to_dict("records"),
        "err_count": int(len(errs)),
    }
    json.dump(meta, open(os.path.join(RES, "run_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n已写出：", os.path.join(RES, "evaluation_results.xlsx"))
    return meta


if __name__ == "__main__":
    main()
