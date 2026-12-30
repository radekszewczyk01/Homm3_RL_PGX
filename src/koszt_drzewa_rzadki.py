#!/usr/bin/env python3
"""
Czy da sie usunac koszt przepisywania calego drzewa w mctx.

PO CO
-----
src/koszt_drzewa.py pokazal, ze petla `backward` w mctx pod vmap kopiuje na
kazdym poziomie drzewa dwie cale tablice [B, N+1, |A|], choc kazda gra zmienia
w nich po jednym polu. Tutaj ta jedna funkcja jest zastapiona wersja, ktora
dziala od razu na calym wsadzie i zapisuje tylko odwiedzone pola. Gry, ktore
doszly juz do korzenia, dostaja indeks spoza tablicy i ich zapis jest pomijany
(mode="drop"), wiec nie potrzeba select na calych tablicach.

Biblioteka mctx NIE jest zmieniana na dysku - podmiana zyje tylko w procesie.

CZESCI
------
  porownanie  ta sama decyzja z oryginalnym i rzadkim backward, N = 100;
              sprawdza tez, czy akcje, rodzice i odwiedziny sa identyczne
  pojemnosc   test z koszt_drzewa.py dla wersji rzadkiej: czas NIE powinien
              juz rosnac z zarezerwowanym miejscem
  budzet      wersja rzadka dla N = 50, 200, 400
  wsad        wersja rzadka dla wiekszych wsadow

Zapis: nowy katalog pomiary/koszt_drzewa/<data>_<pid>_rzadki/, nic nie jest
nadpisywane.

UZYCIE (z korzenia repozytorium, w kontenerze)
    python3 src/koszt_drzewa_rzadki.py
    python3 src/koszt_drzewa_rzadki.py --probnie
"""

import sys
sys.dont_write_bytecode = True

import argparse
import contextlib
import os
from datetime import datetime, timezone
from importlib.metadata import version

import numpy as np

import jax
import jax.numpy as jnp
from mctx._src import search as mctx_search

from benchark import foreign_processes, load_engine, machine_info
from koszt_drzewa import (KORZEN, Zapis, geometria, operacje_na_drzewie,
                          opis_czasu, zbuduj_decyzje, zbuduj_siec, zmierz)


def backward_rzadki(tree, leaf_index):
    """Odpowiednik mctx backward dla calego wsadu, z zapisem punktowym.

    Dzialania sa te same i w tej samej kolejnosci co w mctx. Stan petli
    zawiera tylko tablice, ktore sie zmieniaja.
    """
    b = jnp.arange(leaf_index.shape[0])
    poza = tree.node_visits.shape[1]            # indeks poza tablica -> drop
    lisc = jnp.asarray(leaf_index, jnp.int32)

    def trwa(stan):
        return jnp.any(stan[-1] != tree.ROOT_INDEX)

    def poziom(stan):
        nv, nn, cv, cn, wartosc, i = stan
        aktywna = i != tree.ROOT_INDEX
        rodzic = jnp.where(aktywna, tree.parents[b, i], tree.ROOT_INDEX)
        akcja = tree.action_from_parent[b, i]
        n = nn[b, rodzic]
        nowa = (tree.children_rewards[b, rodzic, akcja]
                + tree.children_discounts[b, rodzic, akcja] * wartosc)
        srednia = (nv[b, rodzic] * n + nowa) / (n + 1.0)
        dziecko = nv[b, i]
        cel = jnp.where(aktywna, rodzic, poza)
        return (nv.at[b, cel].set(srednia, mode="drop"),
                nn.at[b, cel].add(1, mode="drop"),
                cv.at[b, cel, akcja].set(dziecko, mode="drop"),
                cn.at[b, cel, akcja].add(1, mode="drop"),
                jnp.where(aktywna, nowa, wartosc), rodzic)

    nv, nn, cv, cn, _, _ = jax.lax.while_loop(
        trwa, poziom,
        (tree.node_values, tree.node_visits, tree.children_values,
         tree.children_visits, tree.node_values[b, lisc], lisc))
    return tree.replace(node_values=nv, node_visits=nn,
                        children_values=cv, children_visits=cn)


@contextlib.contextmanager
def podmien(wariant):
    """Na czas sledzenia programu podmienia backward w mctx."""
    if wariant == "mctx":
        yield
        return
    oryginal = mctx_search.backward
    mctx_search.backward = backward_rzadki
    try:
        yield
    finally:
        mctx_search.backward = oryginal


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wsad", type=int, default=512)
    ap.add_argument("--powtorzenia", type=int, default=3)
    ap.add_argument("--probnie", action="store_true",
                    help="male rozmiary, takze na procesorze; bez wartosci")
    a = ap.parse_args()
    if not a.probnie and jax.default_backend() != "gpu":
        sys.exit("JAX nie widzi karty - przerywam, czasy bylyby bez wartosci.")
    if len(jax.devices()) != 1:
        sys.exit("Potrzebna dokladnie jedna karta (KARTA=0).")

    B0 = 8 if a.probnie else a.wsad
    powt = 1 if a.probnie else a.powtorzenia
    N0, N1 = (8, 12) if a.probnie else (50, 100)
    pojemnosci = [8, 64] if a.probnie else [50, 100, 200, 400]
    budzety = [16] if a.probnie else [50, 200, 400]
    wsady = [16] if a.probnie else [1024, 2048]

    os.chdir(KORZEN)
    env, mod = load_engine("v3")
    A = mod.MAX_ACTIONS
    net, params = zbuduj_siec(mod)
    klucz = jax.random.PRNGKey(0)

    znacznik = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    zapis = Zapis(f"{znacznik}_{os.getpid()}_rzadki"
                  f"{'_PROBA' if a.probnie else ''}")
    print(f"wyniki: {zapis.kat}", flush=True)
    zapis.wiersz({"czesc": "otoczenie", "maszyna": machine_info(),
                  "mctx": version("mctx"), "A": A, "argumenty": vars(a),
                  "cudze_procesy": foreign_processes()})
    problemy = 0

    def drzewo(czesc, wariant, nazwa, N, polityka, c=None, m=None,
               pojemnosc=None, B=B0, hlo=False):
        nonlocal problemy
        K = pojemnosc or N
        opis = {"czesc": czesc, "wariant": wariant, "nazwa": nazwa,
                "polityka": polityka, "c": c, "m": m, "wsad": B, "N": N,
                "pojemnosc": K}
        wynik = None
        try:
            stany = jax.jit(jax.vmap(env.init))(jax.random.split(klucz, B))
            f = zbuduj_decyzje(env, net, B, N, polityka, c or 1.25, m or 16,
                               pojemnosc)
            with podmien(wariant):
                komp, wynik, czasy = zmierz(f, (params, stany, klucz), powt)
            wynik = tuple(np.asarray(x) for x in wynik)
            tekst = komp.as_text()
            opis.update(opis_czasu(czasy))
            opis.update(geometria(wynik[1], wynik[2], N))
            opis["us_na_symulacje"] = 1e6 * min(czasy) / (B * N)
            opis["krokow_srodowiska_na_s"] = B * N / min(czasy)
            opis["hlo_operacje_na_drzewie"] = operacje_na_drzewie(
                tekst, B, K, A)
            if hlo:
                zapis.hlo(f"hlo_{wariant}_{nazwa}", tekst)
            print(f"  {czesc:<10} {wariant:<6} {nazwa:<12} B={B:<5} N={N:<4} "
                  f"K={K:<4} {min(czasy):9.4f} s "
                  f"{opis['us_na_symulacje']:9.2f} us/sym "
                  f"{opis['krokow_srodowiska_na_s']:10.0f} krokow/s "
                  f"drzewo={opis['skrot_drzewa']}", flush=True)
        except Exception as e:              # OOM w jednym punkcie to nie koniec
            problemy += 1
            opis["blad"] = f"{type(e).__name__}: {str(e)[:500]}"
            print(f"  {czesc} {wariant} {nazwa} B={B} N={N}: BLAD "
                  f"{opis['blad'][:200]}", flush=True)
        opis["cudze_procesy"] = foreign_processes()
        zapis.wiersz(opis)
        return opis, wynik

    polityki = (("puct-c1.25", "puct", 1.25, None),
                ("puct-c20", "puct", 20.0, None),
                ("gumbel-m16", "gumbel", None, 16),
                ("gumbel-m64", "gumbel", None, 64))

    for nazwa, pol, c, m in polityki:
        o, wo = drzewo("porownanie", "mctx", nazwa, N1, pol, c, m)
        r, wr = drzewo("porownanie", "rzadki", nazwa, N1, pol, c, m,
                       hlo=(nazwa == "puct-c1.25"))
        if wo is None or wr is None:
            continue
        zgodne = {k: bool(np.array_equal(x, y)) for k, x, y in
                  zip(("akcje", "rodzice", "odwiedziny_korzenia"), wo, wr)}
        gry = float((wo[1] == wr[1]).all(axis=1).mean())
        przysp = o["czas_min_s"] / r["czas_min_s"]
        if not all(zgodne.values()):
            problemy += 1
        print(f"  => {nazwa}: {przysp:.2f}x szybciej, zgodnosc {zgodne}, "
              f"gier z identycznym drzewem {100 * gry:.1f}%", flush=True)
        zapis.wiersz({"czesc": "porownanie-wniosek", "nazwa": nazwa,
                      "przyspieszenie": przysp, "zgodnosc": zgodne,
                      "gier_identycznych": gry})

    for K in pojemnosci:
        drzewo("pojemnosc", "rzadki", "puct-c1.25", N0, "puct", 1.25,
               pojemnosc=K)
    for nazwa, pol, c, m in polityki[:3]:
        for N in budzety:
            if N == N0 and nazwa == "puct-c1.25":
                continue                    # zmierzone w czesci pojemnosc
            drzewo("budzet", "rzadki", nazwa, N, pol, c, m)
    for nazwa, pol, c, m in polityki[1:3]:
        for B in wsady:
            drzewo("wsad", "rzadki", nazwa, N1, pol, c, m, B=B)

    zapis.wiersz({"czesc": "koniec", "problemow": problemy})
    print(f"KONIEC, problemow: {problemy}. Wyniki: {zapis.kat}", flush=True)
    sys.exit(1 if problemy else 0)


if __name__ == "__main__":
    main()
