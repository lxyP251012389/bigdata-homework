# -*- coding: utf-8 -*-
"""选题潜力初筛分类器 · 图形界面版（双击「启动分类器_图形版.bat」打开）

界面里填一个账号最近的历史视频（日期, 点赞数）→ 点「开始预测」→
得到下一条视频「点赞达到账号常态 2 倍以上」的概率与是否进入人工复核清单。

内部调用 src/predict.py 的同一套模型（M1 逻辑回归，开发集 999 条拟合，阈值 0.45），
与命令行版、离线演示页、评测报告完全同一口径。
"""
import os
import sys
import threading
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))

import pandas as pd  # noqa: E402
import predict as P  # noqa: E402

NAVY = "#1F3A5F"
ORANGE = "#D9733A"
BG = "#F5F7FA"
CARD = "#FFFFFF"
LINE = "#E1E8F0"
MUTED = "#5A6678"
GREEN = "#1E7A46"
GREY = "#8794A6"

FONT_CN = ("Microsoft YaHei UI", 10)
FONT_CN_B = ("Microsoft YaHei UI", 10, "bold")
FONT_MONO = ("Consolas", 10)

SAMPLE_TEXT = """2026-11-30,245
2026-12-01,6515
2026-12-01,1207
2026-12-02,185
2026-12-02,284
2026-12-03,151
2026-12-03,128
2026-12-04,143
2026-12-04,412
2026-12-05,2647
2026-12-05,697
2026-12-06,972
2026-12-06,198
2026-12-07,291
2026-12-07,195
2026-12-08,458
2026-12-08,1421
2026-12-09,7150
2026-12-09,756
2026-12-10,116"""

FEAT_CN = {
    "prior_median_digg": "历史点赞中位数",
    "prior_hit_rate": "历史爆款率",
    "prior_mean_ratio": "历史平均倍率",
    "prior_iqr_ratio": "历史波动（IQR/中位）",
    "prior_max_ratio": "历史最高/中位",
    "days_since_prev": "距上一条天数",
    "prior_span_days": "窗口跨度天数",
}


class ClassifierApp:
    def __init__(self, root):
        self.root = root
        self.clf = None
        root.title("选题潜力初筛分类器 · 图形版（模型 M1）")
        root.geometry("1040x700")
        root.minsize(980, 640)
        root.configure(bg=BG)

        # ---------- 顶部条 ----------
        banner = tk.Frame(root, bg=NAVY, height=62)
        banner.pack(fill="x")
        banner.pack_propagate(False)
        tk.Label(banner, text="选题潜力初筛分类器", bg=NAVY, fg="white",
                 font=("Microsoft YaHei UI", 16, "bold")).pack(side="left", padx=22)
        tk.Label(banner, text="模型 M1 逻辑回归 · 训练 999 条 / 27 位博主 · 阈值 0.45",
                 bg=NAVY, fg="#C9D6E6", font=("Microsoft YaHei UI", 9)).pack(side="right", padx=22)

        # ---------- 主体 ----------
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=18, pady=12)

        # 左：输入
        left = tk.Frame(body, bg=BG, width=420)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        tk.Label(left, text="① 账号历史（每行一条：日期,点赞数）", bg=BG, fg=NAVY,
                 font=FONT_CN_B, anchor="w").pack(fill="x")
        tk.Label(left, text="把这个账号最近 20 条左右的视频点赞数粘进来（至少 5 条，越全越准）",
                 bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9), anchor="w",
                 wraplength=400, justify="left").pack(fill="x", pady=(2, 6))

        self.txt = tk.Text(left, width=46, height=17, font=FONT_MONO, relief="solid", bd=1,
                           highlightthickness=0, wrap="none", padx=8, pady=6)
        self.txt.pack(fill="x")
        self.txt.insert("1.0", SAMPLE_TEXT)

        btns = tk.Frame(left, bg=BG)
        btns.pack(fill="x", pady=(6, 0))
        for text, cmd in [("打开 CSV 文件…", self.open_csv), ("填入示例", self.fill_sample), ("清空", self.clear_text)]:
            tk.Button(btns, text=text, command=cmd, font=("Microsoft YaHei UI", 9), bg="#EDF2F7",
                      fg=NAVY, relief="flat", padx=10, pady=4, cursor="hand2").pack(side="left", padx=(0, 6))

        gaprow = tk.Frame(left, bg=BG)
        gaprow.pack(fill="x", pady=(12, 0))
        tk.Label(gaprow, text="② 拟发布距上一条几天（可不填，不填=沿用最近间隔）", bg=BG, fg=NAVY,
                 font=FONT_CN_B, anchor="w").pack(fill="x")
        self.gap = tk.Entry(gaprow, width=8, font=FONT_MONO, relief="solid", bd=1)
        self.gap.pack(side="left", pady=(4, 0))
        tk.Label(gaprow, text="天", bg=BG, fg=MUTED, font=FONT_CN).pack(side="left", padx=(4, 0), pady=(4, 0))

        # 右：预测与结果
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))

        self.btn = tk.Button(right, text="开始预测 ▶", command=self.do_predict, state="disabled",
                             font=("Microsoft YaHei UI", 12, "bold"), bg=NAVY, fg="white",
                             activebackground="#2C4F7C", activeforeground="white", disabledforeground="#9AA8B8",
                             relief="flat", padx=24, pady=9, cursor="hand2")
        self.btn.pack(anchor="w")

        self.result = tk.Frame(right, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        self.result.pack(fill="both", expand=True, pady=(10, 0))
        self._placeholder()

        # ---------- 底部状态 ----------
        self.status = tk.Label(root, text="模型加载中…（第一次启动约 2–5 秒）", bg=BG, fg=MUTED,
                               font=("Microsoft YaHei UI", 9), anchor="w")
        self.status.pack(fill="x", padx=20, pady=(0, 10))

        # 后台加载模型（线程只写 self._loaded / self._load_err，主线程用 after 轮询，避免跨线程调 Tk）
        self._loaded = None
        self._load_err = None
        threading.Thread(target=self._load_model, daemon=True).start()
        self.root.after(120, self._poll_load)

    # ------------------------------------------------------------ 模型加载
    def _load_model(self):
        try:
            self._loaded = P.train()
        except Exception as e:  # noqa: BLE001
            self._load_err = "".join(traceback.format_exception_only(type(e), e)).strip()

    def _poll_load(self):
        if self._loaded is not None:
            self._on_loaded(*self._loaded)
        elif self._load_err is not None:
            self._on_load_error(self._load_err)
        else:
            self.root.after(120, self._poll_load)

    def _on_loaded(self, clf, stats, thr, meta):
        self.clf, self.stats, self.thr, self.meta = clf, stats, thr, meta
        self.btn.config(state="normal")
        self.status.config(
            text="模型就绪 · 训练集 {} 条 / {} 位博主 · 阈值 {:.2f} · 开发集 OOF 查准 {} 查全 {} Macro-F1 {}".format(
                meta["n_train"], meta["n_accounts"], thr,
                meta["dev_oof"]["precision"], meta["dev_oof"]["recall"], meta["dev_oof"]["macro_f1"]))

    def _on_load_error(self, msg):
        self.status.config(text="模型加载失败：" + msg)
        messagebox.showerror("模型加载失败", msg)

    # ------------------------------------------------------------ 输入辅助
    def open_csv(self):
        path = filedialog.askopenfilename(title="选择账号历史 CSV（两列：publish_date, digg）",
                                          filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            df = pd.read_csv(path)
            cols = {c.lower().strip(): c for c in df.columns}
            if "publish_date" not in cols or "digg" not in cols:
                messagebox.showerror("CSV 格式不对", "需要两列：publish_date（日期）和 digg（点赞数）")
                return
            lines = []
            for _, r in df.iterrows():
                d = str(r[cols["publish_date"]])[:10]
                g = r[cols["digg"]]
                try:
                    g = int(float(g))
                except Exception:  # noqa: BLE001
                    continue
                lines.append("%s,%d" % (d, g))
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", "\n".join(lines))
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("读取失败", str(e))

    def fill_sample(self):
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", SAMPLE_TEXT)
        self.gap.delete(0, "end")

    def clear_text(self):
        self.txt.delete("1.0", "end")

    # ------------------------------------------------------------ 预测
    def do_predict(self):
        if self.clf is None:
            messagebox.showinfo("请稍等", "模型还在加载，稍等 1–2 秒再点。")
            return
        text = self.txt.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("还没填数据", "请先在左边粘贴账号历史（每行：日期,点赞数），或点「填入示例」。")
            return
        rows = []
        for i, line in enumerate(text.splitlines(), 1):
            line = line.strip().replace("，", ",").replace("\t", ",").replace(" ", ",")
            if not line:
                continue
            parts = [p for p in line.split(",") if p]
            if len(parts) < 2:
                messagebox.showerror("第 %d 行格式不对" % i, "这一行是：%s\n应该是：日期,点赞数（如 2026-12-01,1207）" % line)
                return
            try:
                d = pd.to_datetime(parts[0]).strftime("%Y-%m-%d")
                g = float(parts[1])
            except Exception:  # noqa: BLE001
                messagebox.showerror("第 %d 行格式不对" % i, "这一行是：%s\n日期要像 2026-12-01，点赞数要是数字" % line)
                return
            rows.append({"publish_date": d, "digg": g})

        if len(rows) < 5:
            messagebox.showerror("条数太少", "至少需要 5 条历史视频才能算账号历史统计（现在 %d 条）。" % len(rows))
            return

        gap = None
        gtxt = self.gap.get().strip()
        if gtxt:
            try:
                gap = int(float(gtxt))
                if gap < 1:
                    raise ValueError
            except Exception:  # noqa: BLE001
                messagebox.showerror("天数填错", "「距上一条几天」要填正整数，或者留空。")
                return

        hist = pd.DataFrame(rows)
        try:
            feat, note = P.features_from_history(hist, gap)
            prob, flag, contrib = P.predict_one(self.clf, self.stats, self.thr, feat, 4)
        except SystemExit as e:  # features_from_history 用 SystemExit 报错
            messagebox.showerror("算不出来", str(e))
            return
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("预测失败", str(e))
            return
        self.show_result(prob, flag, contrib, note)

    # ------------------------------------------------------------ 结果展示
    def _clear_result(self):
        for w in self.result.winfo_children():
            w.destroy()

    def _placeholder(self):
        self._clear_result()
        tk.Label(self.result, text="填好左边，点「开始预测 ▶」\n这里会显示概率、是否送人工复核、以及为什么",
                 bg=CARD, fg=MUTED, font=("Microsoft YaHei UI", 11), justify="center").pack(expand=True)

    def show_result(self, prob, flag, contrib, note):
        self._clear_result()
        thr = self.thr

        tk.Label(self.result, text="下一条视频「点赞达到账号常态 2 倍以上」的概率", bg=CARD, fg=MUTED,
                 font=("Microsoft YaHei UI", 9), anchor="w").pack(fill="x", padx=16, pady=(14, 0))

        top = tk.Frame(self.result, bg=CARD)
        top.pack(fill="x", padx=16)
        tk.Label(top, text="%.3f" % prob, bg=CARD, fg=NAVY, font=("Consolas", 42, "bold")).pack(side="left")
        tk.Label(top, text="阈值 %.2f" % thr, bg=CARD, fg=MUTED, font=("Consolas", 11)).pack(side="left", padx=(12, 0), pady=(18, 0))

        # 概率条
        cv = tk.Canvas(self.result, width=450, height=64, bg=CARD, highlightthickness=0)
        cv.pack(anchor="w", padx=16, pady=(2, 4))
        x0, x1 = 14, 436
        cv.create_rectangle(x0, 28, x1, 38, fill="#ECE8DF", outline="")
        tx = x0 + (x1 - x0) * thr
        cv.create_line(tx, 22, tx, 44, fill=ORANGE, width=2)
        cv.create_text(tx, 47, text="阈值 %.2f" % thr, fill=ORANGE, font=("Consolas", 10), anchor="n")
        px = x0 + (x1 - x0) * prob
        color = NAVY if prob >= thr else (ORANGE if prob >= thr - 0.08 else GREY)
        cv.create_oval(px - 7, 26, px + 7, 40, fill=color, outline="white", width=2)
        cv.create_text(px, 22, text="%.3f" % prob, fill=color, font=("Consolas", 10, "bold"), anchor="s")

        # 结论
        if prob >= thr:
            vtext, vcolor = "● 进入人工复核清单（有潜力）", NAVY
        elif prob >= thr - 0.08:
            vtext, vcolor = "● 边界样本，建议顺手人工看一眼", ORANGE
        else:
            vtext, vcolor = "● 暂不进入复核清单", GREY
        tk.Label(self.result, text=vtext, bg=CARD, fg=vcolor, font=("Microsoft YaHei UI", 14, "bold"),
                 anchor="w").pack(fill="x", padx=16, pady=(2, 2))

        # 账号历史摘要
        info = "账号历史 {} 条（窗口 {} 条：{} ~ {}）· 历史中位数 {:.0f} 赞 · 拟发布距上条 {} 天".format(
            note["n_hist"], note["window"], note["date_from"], note["date_to"], note["median_digg"], note["gap_used"])
        tk.Label(self.result, text=info, bg=CARD, fg=MUTED, font=("Microsoft YaHei UI", 9),
                 anchor="w", wraplength=520, justify="left").pack(fill="x", padx=16, pady=(0, 8))

        tk.Frame(self.result, bg=LINE, height=1).pack(fill="x", padx=16)

        tk.Label(self.result, text="主要依据（贡献 = 标准化特征值 × 系数）", bg=CARD, fg=NAVY,
                 font=FONT_CN_B, anchor="w").pack(fill="x", padx=16, pady=(8, 4))

        grid = tk.Frame(self.result, bg=CARD)
        grid.pack(fill="x", padx=16)
        for j, (name, c, raw, z) in enumerate(contrib):
            cn = FEAT_CN.get(name, name)
            sign = "+" if c >= 0 else "-"
            tip = "推高概率" if c >= 0 else "拉低概率"
            tk.Label(grid, text=cn, bg=CARD, fg="#2A3442", font=FONT_CN, anchor="w", width=18).grid(row=j, column=0, sticky="w", pady=2)
            tk.Label(grid, text="原始值 %.2f" % raw, bg=CARD, fg=MUTED, font=FONT_MONO, anchor="e", width=12).grid(row=j, column=1, sticky="e", pady=2)
            tk.Label(grid, text="z=%+.2f" % z, bg=CARD, fg=MUTED, font=FONT_MONO, anchor="e", width=8).grid(row=j, column=2, sticky="e", pady=2)
            tk.Label(grid, text="贡献 %s%.3f（%s）" % (sign, abs(c), tip), bg=CARD,
                     fg=ORANGE if c >= 0 else NAVY, font=FONT_CN, anchor="w", width=22).grid(row=j, column=3, sticky="w", padx=(8, 0), pady=2)

        tk.Label(self.result, text="提醒：模型只做「是否多看一眼」的初筛，不是立项依据；选题价值、事实与知识点准确性仍需编辑判断。",
                 bg=CARD, fg=MUTED, font=("Microsoft YaHei UI", 8), anchor="w",
                 wraplength=560, justify="left").pack(fill="x", padx=16, pady=(8, 12))


def main():
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.25)
    except Exception:  # noqa: BLE001
        pass
    ClassifierApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
