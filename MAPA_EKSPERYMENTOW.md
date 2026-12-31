# Mapa eksperymentow: sekcja artykulu -> plik danych -> skrypt

Uzupelnia tabele z `README.md`. Stan weryfikacji: 2026-12-31, kazda liczba
z artykulu ICCS 2027 porownana z surowymi danymi.

Skroty: `W/` = `homm3_modularny/wyniki/`, `P/` = `pomiary/przepustowosc/`,
`L/` = `pomiary/liczniki/`.

## Sekcja po sekcji

| sekcja (plik .tex) | liczby | dane | skrypt |
|---|---|---|---|
| Environment (`srodowisko`) | D = 10479 B, 1322 / 2642 akcji, 12 kanalow | `W/zgodnosc.json`, `W/narastanie.json` | `eksperymenty.py zgodnosc` |
| | 68 testow, w tym 246 masek zasiegu bez roznic | stdout | `homm3_modularny/test_mechanik.py` |
| | 200 rolloutow bez naruszen; ktorych mechanik nikt w puli nie ma | stdout | `homm3_modularny/narzedzia/zlap_naruszenie.py --preset wszystko --gier 200` |
| Cost of a Mechanic (`koszt`) | Table 1, kolumna dense B = 2048: koszt klas w ms, 313023 krokow/s | `W/narastanie.json` | `eksperymenty.py narastanie --czas` |
| | Table 1, kolumny indexed B = 2048 i 8192; 837263 i 1032788 krokow/s | `W/klasy_gather_20261231-131935_B2048/`, `W/klasy_gather_20261231-131935_B8192/` | `eksperymenty.py narastanie --gather --czas --wsad B --powtorzenia 15` |
| | udzial regul 16 / 47 / 37%, ok. 4,2 ms zysku z fali (wiersz III: 5,74 - 1,55 ms) | te same trzy pliki | - |
| | pojedyncze mechaniki -0,40 do +1,02%, wszystkie dziewiec 4,4%, liderzy operacji i bajtow | `W/ablacja3.json` | `eksperymenty.py ablacja3 --czas` |
| | liderzy ablacji po rozwinieciu petli (sprawdzenie, liczb nie ma w artykule) | `pomiary/koszt_petli/` | `homm3_modularny/narzedzia/koszt_petli.py` |
| Throughput Cliff (`l2`) | szczyt 371011, spadek 1,78x | `P/bench_prog-fine_v3.json`, `P/bench_prog_v3.json` | `src/benchark.py` |
| | sigmoida L2: 99,91 -> 27,86%, srodek 2447, 83% pasma | `L/liczniki_s/` | `narzedzia/sweep2.sh`, `sweep3.sh`, `wykresy_l2.py` |
| | stale 23,2 +- 0,2% przy plukaniu cache | `L/liczniki/` | jw. |
| | udzial jadra 65-78%, jadra niezalezne od wsadu > 93% | `L/liczniki_pelne/` | jw. |
| | 1, 2, 3 karty | `P/bench_{1,2,3}gpu_v3.json` | `src/benchark.py` |
| | reimplementacja: 358040 (8 powtorzen), prog w 1,6% | `W/zgodnosc.json`, `W/skan_odniesienie/` | `eksperymenty.py zgodnosc --czas` |
| Testing the Scaling (`l2_walidacja`) | optimum 2048 / 8192 przy trzech D | `W/klasa2.json`, `W/klasa2_gather.json` | `eksperymenty.py klasa2` |
| | trafienia, progi, slad F, udzialy jader | `W/skan_*/rezydencja.json`, surowe `W/skan_*/liczniki_k*/` | `uruchom/04_liczniki_l2.sh`, `narzedzia/analiza_progu.py` |
| | scratch kompilatora | pole `bajty_tymczasowe_na_krok` w `W/*.json` | - |
| | Pgx (4 srodowiska + nasze) | `W/porownanie_pgx.json`, `W/skan_pgx_chess/` | `narzedzia/porownanie_pgx.py`, `uruchom/05_liczniki_pgx.sh` |
| Dense Formulation (`zasieg`) | operacje, bajty, scratch, szczyty z jednej sesji (4,20x) | `W/zasieg.json` | `eksperymenty.py zasieg` |
| | 4,13x, 3,62x, plato 6144-11264, Fig. 4 | `pomiary/zasieg_gesty/20261230-172058/` | `eksperymenty.py [--gather] klasa2 --preset odniesienie`, `narzedzia/wykres_zasiegu.py` |
| | operacje z wszystkimi obiegami, ok. 10x mniej | wyliczenie nizej, `pomiary/koszt_petli/zasieg.jsonl` | `narzedzia/koszt_petli.py` |
| Cost of Tree Search (`drzewo`) | 262275 -> 3433 / 15897 (z siecia) | `P/bench_moc-czysta_v3.json` | `src/benchark.py` |
| | N^2,40 i N^2,24 (B = 256, N = 50-600) | `P/bench_wykladnik_v3.json`, pole `sims_sweep` | `src/benchark.py` |
| | rezerwacja K, model T = aN + bL(K+1), glebokosci | `pomiary/koszt_drzewa/20261228-212535_58/` | `src/koszt_drzewa.py` |
| | aktualizacja rzadka 9-44x, drzewa identyczne | `pomiary/koszt_drzewa/20261230-083940_58_rzadki/` | `src/koszt_drzewa_rzadki.py` |
| | szybka fala w drzewie: 1,16-1,35x z rzadka aktualizacja, najwyzej 1,03x z oryginalna, razem 12-51x (B = 512, N = 100) | `pomiary/koszt_drzewa/20261231-1411*_gather/` (trzy katalogi, po jednym na karte) | `src/koszt_drzewa_gather.py` |
| | bufory a liczba akcji: 2535 / 1782 / 1518 (BEZ sieci, B = 128, N = 32) | `W/drzewo.json` | `uruchom/03_drzewo.sh` |
| | akcje legalne 1,39x, ponad 94% buforu puste | `W/akcje.json` | `eksperymenty.py akcje` |
| Agent (`trening`) | krzywe, wyniki koncowe, korzen | `future_work/analiza/pomiary_rozdzial8.csv`, `tabela_koncowa.tex`, `future_work/logi/` | `src/train8.py` |
| | turniej, remisy, wplyw drzewa przy ewaluacji | `future_work/analiza/turniej.csv` | `src/ewal8.py` |
| Pitfalls (`pulapki`) | reset 1,81 / 1,91 / 1,97 | `W/wznawianie.json` | `eksperymenty.py wznawianie` |
| | 139 epizodow na 204800 krokow | `P/kontrola.json` | `src/benchark.py` |
| Reproducibility | 28% kosztu operacji deterministycznych przy B = 2048 (371484 -> 266219; 18% przy B = 4096) | `pomiary/determinizm/20261230-185845/` | `eksperymenty.py klasa2` z `XLA_FLAGS=--xla_gpu_deterministic_ops=true` |

`uruchom/kolejka.sh` odtwarza caly plan pomiarow silnika modularnego.

## Czego w repo nie ma

- Wczesniejszy gesty skan (`klasa2_odniesienie*.json`, 4,22x) zaginal i zostal
  zastapiony przez `pomiary/zasieg_gesty/20261230-172058/`. Nowy skan potwierdza
  szczyty i plato, ale NIE odtwarza rozrzutu 10,1% przy B = 12288 (0,05%), wiec
  twierdzenie o dwoch rezimach usunieto z artykulu.

## Pulapki przy czytaniu danych

1. **`cost_analysis()` liczy cialo petli raz.** Pola `flopy_na_krok`
   i `bajty_na_krok` opisuja wielkosc programu, nie wykonana prace. Fala
   zasiegu to DWIE petle po 20 obiegow. Cialo: 54450 operacji (macierz) i 4950
   (odczyt sasiadow); reszta kroku 32854, tak samo w obu wariantach
   (141754 - 2*54450 = 42754 - 2*4950). Z obiegami: ok. 2,21 mln wobec
   0,23 mln, czyli ok. 10x mniej, a nie 3,3x. Petla po celach dodatkowych ma
   14 obiegow. Bajtow z calego przebiegu nie wolno dzielic przez jego czas.
2. **Dwa rozne pliki `pomiary_rozdzial8.csv`.** Artykul uzywa
   `future_work/analiza/`, zgodnego z `future_work/logi/`. Plik
   `future_work/pomiary_rozdzial8.csv` to inna seria (np. `gumbel-m16-bez`
   konczy na 0,08-0,26) i nie nalezy go uzywac.
3. **Siec.** `bench_moc-czysta` i `koszt_drzewa` licza z siecia (2785739
   parametrow), `W/drzewo.json` z jednorodnym priorem i wartoscia zero.
4. **Dwa silniki.** `P/` i `L/` to silnik monolityczny (szczyt 371011),
   `W/` to modularny (358040). Oba gesty, chyba ze nazwa ma `gather`.
5. **Powtorzenia** roznia sie miedzy plikami (5, 7, 8 lub 15; `sims_sweep` 2).
   Zegar SM zapisany w `otoczenie`: 2550-2730 MHz, nie zawsze 2550.
   Sterownik: 580.178.04 w `W/`, 580.173.02 w `P/`,
   580.196.11 w `pomiary/zasieg_gesty/` i `W/klasy_gather_*/`.

6. **`pomiary/koszt_petli/`** policzono lokalnie (RTX 4060 Laptop, JAX 0.10.2),
   a nie na serwerze, wiec wartosci z petlami liczonymi raz roznia sie o ulamek
   procenta do kilku procent od `W/ablacja3.json`. Sluza do sprawdzenia
   kolejnosci mechanik, nie jako liczby do tabeli.

7. **Koszt klasy w ms** to roznica `czas_najkrotszy_s / kroki_w_serii` miedzy
   kolejnymi wierszami, dla calego wsadu, a nie jednej instancji. Klasy sa
   dokladane po kolei (III, II, IV, I), wiec wynik zalezy od tej kolejnosci.

8. **Drzewa przy B = 1024 i 2048** maja w `20261231-1411*_gather/` inne skroty
   niz w `20261230-083940_58_rzadki/` (trzy z czterech punktow), choc w obrebie
   jednego przebiegu obie fale daja drzewa identyczne. Przy B = 512 skroty
   zgadzaja sie takze miedzy przebiegami i tylko tego dotyczy artykul.
   Przyczyny nie sprawdzono.

## Dane, ktorych artykul nie uzywa

- `pomiary/stan/`: wczesniejszy test skalowania D w silniku monolitycznym, przez
  dolozenie 0 / 5240 / 10479 B. Trafienia L2 przy B = 2047 zostaja na 99,9%
  mimo podwojenia stanu, co niezaleznie potwierdza wniosek z `l2_walidacja`.
  Przepustowosc w tej serii jest nizsza (ok. 170-187 tys.), wiec nie
  zestawiac jej z reszta.
- `P/bench_depth*_v3.json`, `P/glebokosc_*.json`: wczesniejsze proby glebokosci.
