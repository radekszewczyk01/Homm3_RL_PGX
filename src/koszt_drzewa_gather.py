#!/usr/bin/env python3
"""
Czy szybsza fala zasiegu skraca decyzje drzewa.

PO CO
-----
Sekcja 6 artykulu przyspiesza samo srodowisko (fala zasiegu odczytem sasiadow
zamiast iloczynu z gesta macierza), a sekcja 7 samo drzewo (rzadki backward).
Pomiary drzewa robiono jednak zawsze z GESTA fala. Tutaj mierzymy cztery
kombinacje: fala gesta / gather x backward mctx / rzadki.

Pliki silnika i biblioteki NIE sa zmieniane - obie podmiany zyja tylko
w procesie. Fala gather jest przepisana z homm3_modularny/homm3/rdzen.py.

CZESCI
------
  maski       obie fale daja te same maski zasiegu na losowych stanach
  skladniki   krok srodowiska, siec i oba razem, w obu wariantach fali
              (bez wznawiania epizodow, tak jak w koszt_drzewa.py)
  porownanie  cztery polityki x dwie fale x dwa backwardy; N = 100;
              akcje, rodzice i odwiedziny musza byc identyczne
  wsad        rzadki backward, obie fale, wieksze wsady

Zapis: nowy katalog pomiary/koszt_drzewa/<data>_<losowe>_gather/, nic nie jest
nadpisywane.

UZYCIE (z korzenia repozytorium, w kontenerze)
    python3 src/koszt_drzewa_gather.py
    python3 src/koszt_drzewa_gather.py --probnie

Czesci sa niezalezne, wiec mozna je puscic rownolegle, kazda na INNEJ karcie
(--czesci, --polityki). Obie fale jednego porownania licza sie zawsze w tym
samym procesie i na tej samej karcie.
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

from benchark import foreign_processes, load_engine, machine_info
from koszt_drzewa import (KORZEN, Zapis, geometria, opis_czasu,
                          zbuduj_decyzje, zbuduj_siec, zmierz)
from koszt_drzewa_rzadki import podmien

FALE = ("gesta", "gather")
POLITYKI = (("puct-c1.25", "puct", 1.25, None),
            ("puct-c20", "puct", 20.0, None),
            ("gumbel-m16", "gumbel", None, 16),
            ("gumbel-m64", "gumbel", None, 64))


def zbuduj_zasieg_gather(mod):
    """reachable_mask z jax_engine_v3 z jedna zmieniona linia (nxt = ...)."""
    sasiedzi = np.asarray(mod.NEIGHBOR_IDX)
    jest = jnp.asarray(sasiedzi >= 0)
    bezpieczne = jnp.asarray(np.where(sasiedzi >= 0, sasiedzi, 0))

    def reachable_mask(state, u_id):
        zbuduj_zasieg_gather.sledzen += 1
        stand = mod.standable_mask(state, u_id)
        my_f = state.pos_idx[u_id]
        spd = state.speed[u_id]

        def fly():
            return (mod.STATIC_DIST[my_f] <= spd) & stand

        def walk():
            init = jnp.zeros(mod.NUM_HEXES, dtype=jnp.bool_).at[my_f].set(True)

            def wave(i, r):
                nxt = jnp.any(r[bezpieczne] & jest, axis=1)
                return jax.lax.select(i < spd, r | (nxt & stand), r)

            return jax.lax.fori_loop(0, 20, wave, init)

        out = jax.lax.cond(state.is_flyer[u_id], fly, walk)
        return out.at[my_f].set(True)

    return reachable_mask


zbuduj_zasieg_gather.sledzen = 0


@contextlib.contextmanager
def fala(mod, wariant, nowa):
    """Na czas sledzenia programu podmienia fale zasiegu w silniku.

    Pamiec sledzenia JAX-a jest czyszczona przy kazdym przelaczeniu, a na
    koncu sprawdzamy, czy nowa fala zostala uzyta wtedy i tylko wtedy, gdy
    miala byc. Inaczej moglibysmy zmierzyc dwa razy to samo.
    """
    jax.clear_caches()
    przed = zbuduj_zasieg_gather.sledzen
    oryginal = mod.reachable_mask
    if wariant == "gather":
        mod.reachable_mask = nowa
    try:
        yield
    finally:
        mod.reachable_mask = oryginal
        jax.clear_caches()
    uzyta = zbuduj_zasieg_gather.sledzen > przed
    if uzyta != (wariant == "gather"):
        raise RuntimeError(f"podmiana fali nie zadzialala: {wariant}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wsad", type=int, default=512)
    ap.add_argument("--powtorzenia", type=int, default=3)
    ap.add_argument("--czesci", default="skladniki,porownanie,wsad")
    ap.add_argument("--polityki", default=",".join(p[0] for p in POLITYKI),
                    help="dotyczy czesci porownanie")
    ap.add_argument("--probnie", action="store_true",
                    help="male rozmiary, takze na procesorze; bez wartosci")
    a = ap.parse_args()
    czesci, wybrane = a.czesci.split(","), a.polityki.split(",")
    if set(czesci) - {"skladniki", "porownanie", "wsad"}:
        ap.error(f"nieznana czesc w: {a.czesci}")
    if set(wybrane) - {p[0] for p in POLITYKI}:
        ap.error(f"nieznana polityka w: {a.polityki}")
    if not a.probnie and jax.default_backend() != "gpu":
        sys.exit("JAX nie widzi karty - przerywam, czasy bylyby bez wartosci.")
    if len(jax.devices()) != 1:
        sys.exit("Potrzebna dokladnie jedna karta (KARTA=0).")

    B0 = 8 if a.probnie else a.wsad
    powt = 1 if a.probnie else a.powtorzenia
    N = 12 if a.probnie else 100
    wsady = [16] if a.probnie else [1024, 2048]

    os.chdir(KORZEN)
    env, mod = load_engine("v3")
    A = mod.MAX_ACTIONS
    net, params = zbuduj_siec(mod)
    klucz = jax.random.PRNGKey(0)
    gesta = mod.reachable_mask
    nowa = zbuduj_zasieg_gather(mod)

    znacznik = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    # losowe, nie pid: kontenery puszczone razem maja te same numery procesow
    zapis = Zapis(f"{znacznik}_{os.urandom(3).hex()}_gather"
                  f"{'_PROBA' if a.probnie else ''}")
    print(f"wyniki: {zapis.kat}", flush=True)
    zapis.wiersz({"czesc": "otoczenie", "maszyna": machine_info(),
                  "mctx": version("mctx"), "A": A, "argumenty": vars(a),
                  "cudze_procesy": foreign_processes()})
    problemy = 0

    # --- maski -------------------------------------------------------------
    def losowe_kroki(st, k):
        jednostki = jnp.arange(st.pos_idx.shape[1])

        def jeden(carry, _):
            st, k = carry
            k, k1, k2 = jax.random.split(k, 3)
            akcja = jax.random.categorical(
                k1, jnp.where(st.legal_action_mask, 0.0, -1e9))
            st = jax.vmap(env.step)(st, akcja, jax.random.split(k2, B0))
            m1, m2 = (jax.vmap(lambda s: jax.vmap(lambda u: f(s, u))(
                jednostki))(st) for f in (gesta, nowa))
            return (st, k), ((m1 != m2).any(axis=-1).sum(), m1.sum())
        return jax.lax.scan(jeden, (st, k), None, length=20)[1]

    stany = jax.jit(jax.vmap(env.init))(jax.random.split(klucz, B0))
    rozne, pol = jax.jit(losowe_kroki)(stany, klucz)
    masek = int(20 * B0 * stany.pos_idx.shape[1])
    rozne, pol = int(rozne.sum()), int(pol.sum())
    print(f"  maski      {masek} porownanych, roznych {rozne}, "
          f"srednio {pol / masek:.1f} pol", flush=True)
    zapis.wiersz({"czesc": "maski", "porownanych": masek, "roznych": rozne,
                  "srednio_pol": pol / masek})
    if rozne:
        zapis.wiersz({"czesc": "koniec", "problemow": 1})
        sys.exit("Fale daja rozne maski - dalszy pomiar nie ma sensu.")

    # --- skladniki ---------------------------------------------------------
    def petla(krok_srod, z_siecia):
        def jeden(carry, _):
            st, k, suma = carry
            k, k1, k2 = jax.random.split(k, 3)
            if krok_srod:
                akcja = jax.random.categorical(
                    k1, jnp.where(st.legal_action_mask, 0.0, -1e9))
                st = jax.vmap(env.step)(st, akcja, jax.random.split(k2, B0))
            if z_siecia:
                # suma w wejsciu: inaczej XLA wyniesie siec przed petle
                lg, v = net.apply(params, st.observation + 1e-9 * suma)
                suma = suma + lg.mean() + v.mean()
            return (st, k, suma), None
        return lambda st, k: jax.lax.scan(
            jeden, (st, k, jnp.float32(0)), None, length=N)[0]

    def skladnik(nazwa, wariant, s, n):
        kontekst = (fala(mod, wariant, nowa) if s
                    else contextlib.nullcontext())
        with kontekst:
            _, _, czasy = zmierz(petla(s, n), (stany, klucz), powt)
        us = 1e6 * min(czasy) / (B0 * N)
        print(f"  skladniki  {wariant:<6} {nazwa:<16} {us:9.3f} us/krok",
              flush=True)
        zapis.wiersz({"czesc": "skladniki", "nazwa": nazwa, "fala": wariant,
                      "wsad": B0, "krokow": N, "us_na_krok": us,
                      **opis_czasu(czasy),
                      "cudze_procesy": foreign_processes()})

    if "skladniki" in czesci:
        skladnik("siec", "-", False, True)
        for w in FALE:
            skladnik("srodowisko", w, True, False)
            skladnik("srodowisko+siec", w, True, True)

    # --- drzewo ------------------------------------------------------------
    def drzewo(czesc, wariant_fali, backward, nazwa, polityka, c, m, B):
        nonlocal problemy
        opis = {"czesc": czesc, "fala": wariant_fali, "backward": backward,
                "nazwa": nazwa, "polityka": polityka, "c": c, "m": m,
                "wsad": B, "N": N}
        wynik = None
        try:
            st = jax.jit(jax.vmap(env.init))(jax.random.split(klucz, B))
            f = zbuduj_decyzje(env, net, B, N, polityka, c or 1.25, m or 16)
            with fala(mod, wariant_fali, nowa), podmien(backward):
                _, wynik, czasy = zmierz(f, (params, st, klucz), powt)
                wynik = tuple(np.asarray(x) for x in wynik)
            opis.update(opis_czasu(czasy))
            opis.update(geometria(wynik[1], wynik[2], N))
            opis["us_na_symulacje"] = 1e6 * min(czasy) / (B * N)
            opis["krokow_srodowiska_na_s"] = B * N / min(czasy)
            print(f"  {czesc:<10} {wariant_fali:<6} {backward:<6} {nazwa:<11} "
                  f"B={B:<5} {min(czasy):9.4f} s "
                  f"{opis['us_na_symulacje']:8.2f} us/sym "
                  f"{opis['krokow_srodowiska_na_s']:9.0f} krokow/s "
                  f"drzewo={opis['skrot_drzewa']}", flush=True)
        except Exception as e:              # OOM w jednym punkcie to nie koniec
            problemy += 1
            wynik = None
            opis["blad"] = f"{type(e).__name__}: {str(e)[:500]}"
            print(f"  {czesc} {wariant_fali} {backward} {nazwa} B={B}: BLAD "
                  f"{opis['blad'][:200]}", flush=True)
        opis["cudze_procesy"] = foreign_processes()
        zapis.wiersz(opis)
        return opis, wynik

    def wniosek(czesc, nazwa, B, seria):
        """seria: {(fala, backward): (opis, wynik)}; wzorzec to pierwszy."""
        nonlocal problemy
        if any(w is None for _, w in seria.values()):
            return
        wzor = next(iter(seria.values()))[1]
        zgodne = all(np.array_equal(x, y) for _, w in seria.values()
                     for x, y in zip(wzor, w))
        problemy += not zgodne
        zysk = {}
        for b in {b for _, b in seria}:
            zysk[b] = (seria["gesta", b][0]["czas_min_s"]
                       / seria["gather", b][0]["czas_min_s"])
        print(f"  => {nazwa} B={B}: zysk z fali "
              + ", ".join(f"{b} {z:.3f}x" for b, z in sorted(zysk.items()))
              + f"; drzewa identyczne: {zgodne}", flush=True)
        zapis.wiersz({"czesc": czesc + "-wniosek", "nazwa": nazwa, "wsad": B,
                      "zysk_z_fali": zysk, "drzewa_identyczne": zgodne})

    for nazwa, p, c, m in POLITYKI:
        if "porownanie" not in czesci or nazwa not in wybrane:
            continue
        wniosek("porownanie", nazwa, B0, {
            (w, b): drzewo("porownanie", w, b, nazwa, p, c, m, B0)
            for b in ("mctx", "rzadki") for w in FALE})
    for nazwa, p, c, m in POLITYKI[1:3]:
        for B in (wsady if "wsad" in czesci else ()):
            wniosek("wsad", nazwa, B, {
                (w, "rzadki"): drzewo("wsad", w, "rzadki", nazwa, p, c, m, B)
                for w in FALE})

    zapis.wiersz({"czesc": "koniec", "problemow": problemy})
    print(f"KONIEC, problemow: {problemy}. Wyniki: {zapis.kat}", flush=True)
    sys.exit(1 if problemy else 0)


if __name__ == "__main__":
    main()
