#!/usr/bin/env python3
"""Fig. 4 artykulu: przepustowosc wariantu gestego i indeksowanego.

    python3 homm3_modularny/narzedzia/wykres_zasiegu.py \
        --katalog pomiary/zasieg_gesty/20261230-172058 --wyjscie fig_zasieg_krzywe.pdf

Nie nadpisuje istniejacego pliku.
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                              # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--katalog", required=True)
p.add_argument("--wyjscie", required=True)
p.add_argument("--plato", nargs=2, type=int, default=(6144, 11264))
a = p.parse_args()

plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(7.2, 3.6))
ax.axvspan(*a.plato, color="0.88", zorder=0)
szczyty = []
for plik, opis, kolor, znak in (
        ("klasa2.json", "dense matrix product", "#a3182f", "o"),
        ("klasa2_gather.json", "indexed neighbour read", "#2060a0", "s")):
    k = json.load(open(os.path.join(a.katalog, plik)))["wiersze"][0]["krzywa"]
    B = [w["wsad"] for w in k]
    T = [w["krokow_na_sekunde"] / 1e6 for w in k]
    ax.plot(B, T, znak + "-", color=kolor, linewidth=1.6, markersize=4.5, label=opis)
    i = T.index(max(T))
    ax.plot(B[i], T[i], "*", color=kolor, markersize=13)
    ax.annotate(f"{T[i]:.2f}M at $B={B[i]}$", (B[i], T[i]), xytext=(0, 9),
                textcoords="offset points", ha="center", color=kolor, fontsize=9)
    szczyty.append(T[i])
ax.text(0.42, 0.42, f"optimum to optimum\n$\\times${szczyty[1] / szczyty[0]:.2f}",
        transform=ax.transAxes, ha="center", fontsize=9)
ax.set_xscale("log", base=2)
t = [1024, 2048, 4096, 8192, 16384]
ax.set_xticks(t, [str(x) for x in t])
ax.minorticks_off()
ax.set_ylim(0, 1.95)
ax.set_xlabel("parallel instances $B$")
ax.set_ylabel("throughput [$10^6$ steps/s]")
ax.grid(True, linewidth=0.4, alpha=0.5)
ax.legend(frameon=False, fontsize=9, loc="upper left")
fig.tight_layout()
with open(a.wyjscie, "xb") as f:
    fig.savefig(f, format="pdf")
