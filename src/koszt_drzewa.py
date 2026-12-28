#!/usr/bin/env python3
"""
Skad bierze sie koszt przeszukiwania drzewa w mctx.

PO CO
-----
cost_analysis() liczy cialo petli RAZ, niezaleznie od liczby obiegow. Bajtow
z kompilatora nie wolno wiec zestawiac z czasem calej decyzji ani wnioskowac
z nich, ze kopiowanie tablic drzewa jest wykluczone. Ten skrypt sprawdza to
pomiarem czasu, bez polegania na tamtej liczbie.

HIPOTEZA
--------
Petla `backward` w mctx to while_loop pod vmap. Warunek jest wtedy inny dla
kazdej gry, wiec JAX w kazdym obiegu wybiera (select) miedzy stara a nowa
wartoscia CALYCH tablic drzewa. Koszt jednego poziomu rosnie wtedy z rozmiarem
bufora, a nie z liczba zmienionych elementow.

CZESCI
------
  skladniki  czas samego kroku srodowiska, samej sieci i obu razem
  pojemnosc  GLOWNY TEST. Te same symulacje i to samo drzewo, zmienia sie
             tylko zarezerwowana pojemnosc bufora. Jesli czas rosnie, placimy
             za rozmiar tablic, a nie za prace przeszukiwania.
  polityki   PUCT c=1.25, PUCT c=20, Gumbel m=16 i m=64 przy tym samym N
  budzet     czas i glebokosc wobec N (punkty N zmierzone juz w pojemnosc
             i polityki nie sa powtarzane)

Dodatkowo z HLO wypisywane sa operacje o ksztalcie tablic drzewa.

ZAPIS
-----
Kazdy przebieg zaklada NOWY katalog pomiary/koszt_drzewa/<data>_<pid>/.
Istniejacy katalog lub plik konczy program bledem - nic nie jest nadpisywane.

UZYCIE (z korzenia repozytorium, w kontenerze)
    python3 src/koszt_drzewa.py
    python3 src/koszt_drzewa.py --probnie      # tylko czy startuje
"""

import sys
sys.dont_write_bytecode = True      # bez __pycache__ w repozytorium

import argparse
import gzip
import hashlib
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version

import numpy as np

import jax
import jax.numpy as jnp
import flax.linen as nn
import mctx

from benchark import foreign_processes, load_engine, machine_info
from glebokosc import depths_from_parents

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Zapis:
    """Dopisuje wiersze do wlasnego, swiezo utworzonego katalogu."""

    def __init__(self, nazwa):
        nadrzedny = os.path.join(KORZEN, "pomiary", "koszt_drzewa")
        os.makedirs(nadrzedny, exist_ok=True)
        self.kat = os.path.join(nadrzedny, nazwa)
        os.mkdir(self.kat)                      # istnieje -> blad
        self.plik = open(os.path.join(self.kat, "wyniki.jsonl"), "x")
        self._oddaj(nadrzedny)
        self._oddaj(self.kat)
        self._oddaj(self.plik.name)

    @staticmethod
    def _oddaj(sciezka):
        """Kontener dziala jako root; oddajemy tylko to, co sami tworzymy."""
        uid, gid = os.environ.get("HOST_UID"), os.environ.get("HOST_GID")
        if uid and gid:
            os.chown(sciezka, int(uid), int(gid))

    def wiersz(self, d):
        self.plik.write(json.dumps(d) + "\n")
        self.plik.flush()

    def hlo(self, nazwa, tekst):
        sciezka = os.path.join(self.kat, nazwa + ".txt.gz")
        with gzip.open(sciezka, "xt") as f:
            f.write(tekst)
        self._oddaj(sciezka)


def zbuduj_siec(mod):
    """Ta sama architektura co w benchark.py i glebokosc.py."""
    class Net(nn.Module):
        @nn.compact
        def __call__(self, x):
            for _ in range(3):
                x = nn.relu(nn.Conv(64, (3, 3), padding="SAME")(x))
            board = nn.Conv(8, (1, 1))(x).reshape((x.shape[0], -1))
            flat = x.reshape((x.shape[0], -1))
            h = nn.relu(nn.Dense(256)(flat))
            glob = nn.Dense(2)(h)
            return (jnp.concatenate([board, glob], axis=-1),
                    nn.tanh(nn.Dense(1)(h)).squeeze(-1))

    net = Net()
    params = net.init(jax.random.PRNGKey(0),
                      jnp.zeros((1, mod.BOARD_ROWS, mod.BOARD_COLS, mod.C)))
    return net, params


def zmierz(f, args, powt):
    """(skompilowany, wynik, czasy). Pierwsze wykonanie nie jest liczone."""
    komp = jax.jit(f).lower(*args).compile()
    t0 = time.perf_counter()
    wynik = jax.block_until_ready(komp(*args))
    rozgrzewka = time.perf_counter() - t0
    if rozgrzewka > 30:
        powt = min(powt, 2)
    czasy = []
    for _ in range(powt):
        t0 = time.perf_counter()
        wynik = jax.block_until_ready(komp(*args))
        czasy.append(time.perf_counter() - t0)
    return komp, wynik, czasy


def opis_czasu(czasy):
    return {"czas_min_s": min(czasy), "czas_mediana_s": float(np.median(czasy)),
            "czasy_s": czasy}


def zbuduj_decyzje(env, net, B, N, polityka, c=1.25, m=16, pojemnosc=None):
    """Decyzja mctx, ktora oddaje tez tablice rodzicow.

    `pojemnosc` > N rezerwuje wiekszy bufor, ale petla i tak wykonuje N
    symulacji. max_depth = N jest podane jawnie, zeby nie zmienialo sie
    razem z pojemnoscia. Tylko dla PUCT: u Gumbela liczba symulacji wchodzi
    do harmonogramu odwiedzin, wiec zmienilaby drzewo.
    """
    pojemnosc = pojemnosc or N
    if pojemnosc != N and polityka != "puct":
        raise ValueError("test pojemnosci tylko dla PUCT")

    def rekurencja(params, rng, akcja, st):
        gracz = st.current_player                 # stan RODZICA
        st = jax.vmap(env.step)(st, akcja, jax.random.split(rng, B))
        logity, wartosc = net.apply(params, st.observation)
        dysk = jnp.where(st.terminated, 0.0,
                         jnp.where(st.current_player == gracz, 1.0, -1.0))
        return mctx.RecurrentFnOutput(
            reward=st.rewards[jnp.arange(B), gracz].astype(jnp.float32),
            discount=dysk.astype(jnp.float32),
            prior_logits=jnp.where(st.legal_action_mask, logity,
                                   -1e9).astype(jnp.float32),
            value=wartosc.astype(jnp.float32)), st

    def petla(_od, _do, cialo, stan):
        return jax.lax.fori_loop(0, N, cialo, stan)

    def decyzja(params, stany, klucz):
        logity, wartosc = net.apply(params, stany.observation)
        korzen = mctx.RootFnOutput(
            prior_logits=jnp.where(stany.legal_action_mask, logity,
                                   -1e9).astype(jnp.float32),
            value=wartosc.astype(jnp.float32), embedding=stany)
        wspolne = dict(num_simulations=pojemnosc, max_depth=N, loop_fn=petla,
                       invalid_actions=~stany.legal_action_mask)
        if polityka == "puct":
            w = mctx.muzero_policy(params, klucz, korzen, rekurencja,
                                   pb_c_init=c, dirichlet_fraction=0.25,
                                   **wspolne)
        else:
            w = mctx.gumbel_muzero_policy(params, klucz, korzen, rekurencja,
                                          max_num_considered_actions=m,
                                          **wspolne)
        t = w.search_tree
        return w.action, t.parents, t.children_visits[:, 0, :]

    return decyzja


def geometria(rodzice, odwiedziny, N):
    """Ksztalt drzewa oraz liczba obiegow petli backward na decyzje.

    Pod vmap petla konczy sie dopiero, gdy skonczy NAJGLEBSZA gra we wsadzie,
    wiec liczy sie maksimum po wsadzie w kazdej symulacji. Symulacje, ktore
    trafily ponownie w istniejacy wezel, sa pominiete - to dolne oszacowanie.
    """
    rodzice = np.asarray(rodzice)[:, :N + 1]
    g = depths_from_parents(rodzice)
    return {
        "glebokosc_srednia": float(g[g >= 0].mean()),
        "glebokosc_max_srednia": float(g.max(axis=1).mean()),
        "glebokosc_max_globalna": int(g.max()),
        "obiegow_backward": int(np.maximum(g[:, 1:].max(axis=0), 0).sum()),
        "akcji_w_korzeniu": float((np.asarray(odwiedziny) > 0)
                                  .sum(axis=1).mean()),
        "skrot_drzewa": hashlib.sha256(rodzice.tobytes()).hexdigest()[:16],
    }


def operacje_na_drzewie(hlo, B, pojemnosc, A):
    """Zlicza w HLO operacje, ktorych wynik ma ksztalt [B, pojemnosc+1, A]."""
    ksztalt = f"[{B},{pojemnosc + 1},{A}]"
    wz = re.compile(r"^\s*(?:ROOT )?%?\S+ = (.*?) ([a-z][a-z0-9-]*)\(")
    licz = Counter()
    for w in hlo.splitlines():
        t = wz.match(w)
        if t and ksztalt in t.group(1):
            licz[t.group(2)] += 1
    return dict(licz)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wsad", type=int, default=512)
    ap.add_argument("--powtorzenia", type=int, default=3)
    ap.add_argument("--czesci", default="skladniki,pojemnosc,polityki,budzet")
    ap.add_argument("--probnie", action="store_true",
                    help="male rozmiary, takze na procesorze; bez wartosci")
    a = ap.parse_args()

    czesci = a.czesci.split(",")
    nieznane = set(czesci) - {"skladniki", "pojemnosc", "polityki", "budzet"}
    if nieznane:
        ap.error(f"nieznane czesci: {sorted(nieznane)}")
    if not a.probnie and jax.default_backend() != "gpu":
        sys.exit("JAX nie widzi karty - przerywam, czasy bylyby bez wartosci.")
    if len(jax.devices()) != 1:
        sys.exit("Potrzebna dokladnie jedna karta (KARTA=0).")

    B = 4 if a.probnie else a.wsad
    powt = 1 if a.probnie else a.powtorzenia
    N0 = 6 if a.probnie else 50
    pojemnosci = [6, 12] if a.probnie else [50, 100, 200, 400]
    N1 = 6 if a.probnie else 100
    budzety = [4, 6] if a.probnie else [25, 50, 100, 200]

    os.chdir(KORZEN)                    # silnik czyta data/ wzgledem korzenia
    env, mod = load_engine("v3")
    A = mod.MAX_ACTIONS
    net, params = zbuduj_siec(mod)
    klucz = jax.random.PRNGKey(0)
    stany = jax.jit(jax.vmap(env.init))(jax.random.split(klucz, B))

    znacznik = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    zapis = Zapis(f"{znacznik}_{os.getpid()}{'_PROBA' if a.probnie else ''}")
    print(f"wyniki: {zapis.kat}", flush=True)
    zapis.wiersz({"czesc": "otoczenie", "maszyna": machine_info(),
                  "mctx": version("mctx"), "wsad": B, "A": A,
                  "argumenty": vars(a), "cudze_procesy": foreign_processes()})

    bledy = 0

    def drzewo(czesc, nazwa, N, polityka, c=None, m=None, pojemnosc=None,
               zapisz_hlo=False):
        nonlocal bledy
        opis = {"czesc": czesc, "nazwa": nazwa, "polityka": polityka, "c": c,
                "m": m, "wsad": B, "N": N, "pojemnosc": pojemnosc or N}
        try:
            f = zbuduj_decyzje(env, net, B, N, polityka, c or 1.25, m or 16,
                               pojemnosc)
            komp, (_, rodz, odw), czasy = zmierz(f, (params, stany, klucz),
                                                 powt)
            hlo = komp.as_text()
            opis.update(opis_czasu(czasy))
            opis.update(geometria(rodz, odw, N))
            opis["us_na_symulacje"] = 1e6 * min(czasy) / (B * N)
            opis["krokow_srodowiska_na_s"] = B * N / min(czasy)
            opis["hlo_operacje_na_drzewie"] = operacje_na_drzewie(
                hlo, B, pojemnosc or N, A)
            opis["pamiec_tymczasowa_B"] = int(
                komp.memory_analysis().temp_size_in_bytes)
            if zapisz_hlo:
                zapis.hlo(f"hlo_{czesc}_{nazwa}", hlo)
            print(f"  {czesc:<10} {nazwa:<18} N={N:<4} "
                  f"poj={pojemnosc or N:<4} {min(czasy):9.4f} s  "
                  f"{opis['us_na_symulacje']:9.2f} us/sym  "
                  f"obiegow={opis['obiegow_backward']:<6} "
                  f"drzewo={opis['skrot_drzewa']}", flush=True)
        except Exception as e:          # jeden OOM nie kasuje reszty serii
            bledy += 1
            opis["blad"] = f"{type(e).__name__}: {str(e)[:500]}"
            print(f"  {czesc} {nazwa}: BLAD {opis['blad'][:200]}", flush=True)
        opis["cudze_procesy"] = foreign_processes()
        zapis.wiersz(opis)
        return opis

    if "skladniki" in czesci:
        K = 4 if a.probnie else 100

        def petla(krok_srod, z_siecia):
            def jeden(carry, _):
                st, k, suma = carry
                k, k1, k2 = jax.random.split(k, 3)
                if krok_srod:
                    akcja = jax.random.categorical(
                        k1, jnp.where(st.legal_action_mask, 0.0, -1e9))
                    st = jax.vmap(env.step)(st, akcja,
                                            jax.random.split(k2, B))
                if z_siecia:
                    # suma w wejsciu: inaczej XLA wyniesie siec przed petle
                    lg, v = net.apply(params, st.observation + 1e-9 * suma)
                    suma = suma + lg.mean() + v.mean()
                return (st, k, suma), None
            return lambda st, k: jax.lax.scan(
                jeden, (st, k, jnp.float32(0)), None, length=K)[0]

        for nazwa, s, n in (("srodowisko", True, False), ("siec", False, True),
                            ("srodowisko+siec", True, True)):
            _, _, czasy = zmierz(petla(s, n), (stany, klucz), powt)
            us = 1e6 * min(czasy) / (B * K)
            print(f"  skladniki  {nazwa:<18} {us:9.3f} us/krok", flush=True)
            zapis.wiersz({"czesc": "skladniki", "nazwa": nazwa, "wsad": B,
                          "krokow": K, "us_na_krok": us, **opis_czasu(czasy)})

    if "pojemnosc" in czesci:
        for c in (1.25, 20.0):
            seria = [drzewo("pojemnosc", f"puct-c{c:g}-poj{p}", N0, "puct",
                            c=c, pojemnosc=p, zapisz_hlo=(c == 1.25 and
                                                          p == pojemnosci[0]))
                     for p in pojemnosci]
            ok = [w for w in seria if "blad" not in w]
            if len(ok) > 1:
                te_same = len({w["skrot_drzewa"] for w in ok}) == 1
                wzrost = ok[-1]["czas_min_s"] / ok[0]["czas_min_s"]
                print(f"  => c={c:g}: drzewa identyczne: {te_same}; bufor "
                      f"x{ok[-1]['pojemnosc'] / ok[0]['pojemnosc']:.1f}, "
                      f"czas x{wzrost:.2f}", flush=True)
                zapis.wiersz({"czesc": "pojemnosc-wniosek", "c": c,
                              "drzewa_identyczne": te_same,
                              "wzrost_czasu": wzrost})

    if "polityki" in czesci:
        for nazwa, pol, c, m in (("puct-c1.25", "puct", 1.25, None),
                                 ("puct-c20", "puct", 20.0, None),
                                 ("gumbel-m16", "gumbel", None, 16),
                                 ("gumbel-m64", "gumbel", None, 64)):
            drzewo("polityki", nazwa, N1, pol, c=c, m=m)

    if "budzet" in czesci:
        for nazwa, pol, c, m in (("puct-c1.25", "puct", 1.25, None),
                                 ("puct-c20", "puct", 20.0, None),
                                 ("gumbel-m16", "gumbel", None, 16)):
            for N in budzety:
                if ("polityki" in czesci and N == N1) or (
                        "pojemnosc" in czesci and N == N0 and pol == "puct"):
                    continue
                drzewo("budzet", f"{nazwa}-N{N}", N, pol, c=c, m=m)

    zapis.wiersz({"czesc": "koniec", "bledow": bledy})
    print(f"KONIEC, bledow: {bledy}. Wyniki: {zapis.kat}", flush=True)
    sys.exit(1 if bledy else 0)


if __name__ == "__main__":
    main()
