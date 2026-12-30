#!/usr/bin/env python3
"""Koszt kroku wedlug kompilatora, z petlami liczonymi raz i rozwinietymi.

cost_analysis() w XLA liczy cialo petli RAZ, niezaleznie od liczby obiegow.
Ablacja i porownanie wariantow zasiegu podaja wiec wielkosc programu, a nie
wykonana prace. Ten skrypt podmienia lax.fori_loop na zwykla petle pythonowa
(tylko w tym procesie) i liczy koszt ponownie.

  --tryb jednostki : rozwija tylko petle po MAX_UNITS (cele dodatkowe, czary)
  --tryb wszystkie : rozwija tez fale zasiegu (dwie petle po 20 obiegow)

Niczego nie zapisuje; wynik idzie na stdout, jeden wiersz JSON na konfiguracje.

    cd homm3_modularny
    python3 narzedzia/koszt_petli.py --tryb jednostki
    python3 narzedzia/koszt_petli.py --tryb wszystkie --zestaw zasieg
"""
import argparse
import dataclasses
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import jax
import jax.numpy as jnp

import eksperymenty as e
from homm3 import rdzen
from homm3.konfiguracja import preset
from homm3.pomiar import analiza_kosztu

ORYGINALNA = jax.lax.fori_loop


def rozwijajaca(tryb):
    def petla(a, b, cialo, x, **kw):
        if tryb == "jednostki" and int(b) != rdzen.MAX_UNITS:
            return ORYGINALNA(a, b, cialo, x, **kw)
        for i in range(int(a), int(b)):
            x = cialo(jnp.int32(i), x)
        return x
    return petla


def plan(zestaw):
    R, bez = preset("odniesienie"), dataclasses.replace
    if zestaw == "zasieg":
        return [("macierz", bez(R, zasieg_gatherem=False)),
                ("odczyt sasiadow", bez(R, zasieg_gatherem=True))]
    if zestaw == "narastanie":
        return [(n, preset(n)) for n in ("rdzen", "III_II", "III_II_IV", "wszystko")]
    return ([("odniesienie", R)]
            + [(f"bez {m}", e._kfg_bez(m)) for m in e.MECHANIKI_III
               if m != "bez_kary_zwarcia"]
            + [("bez zdolnosci znoszacej kare", bez(R, bez_kary_zwarcia=False)),
               ("bez wszystkich wielocelowych",
                bez(R, oddech=False, trojglowy=False, dookolny=False)),
               ("rdzen", preset("rdzen"))])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tryb", choices=("jednostki", "wszystkie"), default="jednostki")
    p.add_argument("--zestaw", choices=("ablacja", "narastanie", "zasieg"),
                   default="ablacja")
    p.add_argument("--wsad", type=int, default=2048)
    p.add_argument("--czesc", default="0/1",
                   help="i/n: co n-ta konfiguracja od i, do liczenia rownolegle")
    a = p.parse_args()
    i, n = map(int, a.czesc.split("/"))
    for nazwa, kfg in plan(a.zestaw)[i::n]:
        w = {"konfiguracja": nazwa, "wsad": a.wsad, "tryb": a.tryb}
        for klucz, f in (("petle_raz", ORYGINALNA), ("rozwiniete", rozwijajaca(a.tryb))):
            jax.lax.fori_loop = f
            k = analiza_kosztu(e.zbuduj(kfg), a.wsad)
            w[klucz] = {x: round(k[x]) for x in
                        ("flopy_na_krok", "bajty_na_krok", "jadra",
                         "bajty_tymczasowe_na_krok")}
        print(json.dumps(w), flush=True)


if __name__ == "__main__":
    main()
