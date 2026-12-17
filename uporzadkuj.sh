#!/usr/bin/env bash
# Porzadkuje repozytorium pod artykul: katalogi, README, commit, push.
# Uruchom z korzenia repozytorium. Uzywa git mv, wiec historia plikow zostaje.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

echo "==> katalogi"
mkdir -p pomiary/przepustowosc pomiary/liczniki pomiary/hlo pomiary/stan \
         narzedzia archiwum/stare

echo "==> pomiary przepustowosci"
git mv -k bench_*.json glebokosc_v3.json glebokosc_cpuct.json \
          przepustowosc_i_prog_wydajnosci.json kontrola.json greedy.json \
          wspolczynnik_n_v2 wspolczynnik_n_v3 pomiary/przepustowosc/ 2>/dev/null || true

echo "==> liczniki sprzetowe"
git mv -k liczniki liczniki_s liczniki_nc liczniki_pelne \
          ncu_8192_pelny.csv ncu_b2048.csv nsys_b2048.nsys-rep nsys_b2048.sqlite \
          pomiary/liczniki/ 2>/dev/null || true

echo "==> zrzuty HLO i skan po rozmiarze stanu"
git mv -k hlo_1536 hlo_4096 pomiary/hlo/ 2>/dev/null || true
git mv -k stan/* pomiary/stan/ 2>/dev/null || true; rmdir stan 2>/dev/null || true

echo "==> narzedzia"
git mv -k sweep.sh sweep2.sh sweep3.sh sweep_stan.sh probkuj.sh dock-run.sh \
          test_narzut.py wykresy_l2.py gui_reply.py narzedzia/ 2>/dev/null || true

echo "==> archiwum"
git mv -k archiwum_v1 replays_2026-08-01_09-36-28 jax_engine.py train.py \
          archiwum/stare/ 2>/dev/null || true

echo "==> smieci"
git rm -r -q --cached __pycache__ src/__pycache__ 2>/dev/null || true
rm -rf __pycache__ src/__pycache__ "=" 2>/dev/null || true
grep -qxF '__pycache__/' .gitignore 2>/dev/null || printf '__pycache__/\n*.pyc\n' >> .gitignore

echo "==> README"
[ -f README.md ] && cp README.md archiwum/stare/README.poprzedni.md
cat > README.md <<'MD'
# Homm3_RL_PGX

Tensorowy symulator walki taktycznej z *Heroes of Might and Magic III*,
napisany w JAX i kompilowany przez XLA, wraz z pomiarami kosztu
poszczegolnych mechanik, rezydencji w cache i narzutu przeszukiwania drzewa.

Repozytorium towarzyszy artykulowi zlozonemu na ICCS 2027.

## Gdzie co jest

| katalog | zawartosc |
|---|---|
| `homm3_modularny/` | symulator modularny: rdzen plus rejestr mechanik. Kazda konfiguracja kompiluje sie osobno, wiec wylaczona mechanika nie zostawia sladu w grafie. To na nim robione sa ablacje. |
| `src/` | silnik monolityczny i petla treningowa uzyte w czesci o jakosci agenta. |
| `data/` | tablica stworow (`homm3_static_lut.npy`, 191 pozycji) i jej zrodlo w CSV. |
| `pomiary/przepustowosc/` | surowe wyniki `bench_*.json`: przepustowosc, skany po wsadzie, po budzecie symulacji i po glebokosci drzewa. |
| `pomiary/liczniki/` | liczniki Nsight Compute (`ncu_*.csv`) i slady Nsight Systems. |
| `pomiary/hlo/` | zrzuty HLO dla dwoch wsadow, do sprawdzania co kompilator faktycznie wyemitowal. |
| `pomiary/stan/` | skan po rozmiarze stanu przy stalej pojemnosci cache. |
| `narzedzia/` | skrypty pomiarowe i rysujace. |
| `future_work/` | dane serii treningowej: turnieje, krzywe uczenia, protokol. |
| `demo/` | nagrania partii. |
| `archiwum/` | wczesniejsze wersje silnika i logi, zostawione dla przejrzystosci. |

## Ktory plik odpowiada ktoremu wynikowi

| wynik w artykule | plik |
|---|---|
| koszt kazdej z dziewieciu mechanik klasy III | `homm3_modularny` + `pomiary/przepustowosc/` |
| zalamanie przepustowosci i rezydencja L2 | `pomiary/przepustowosc/bench_l2-v3_v3.json`, `pomiary/liczniki/` |
| prog a rozmiar stanu | `pomiary/stan/` |
| wykladniki kosztu decyzji wobec budzetu symulacji | `bench_wykladnik_v3.json`, `bench_depth-ref_v3.json`, `bench_depth20_v3.json`, `bench_depth40_v3.json` |
| przesuniecie waskiego gardla do drzewa (PUCT i Gumbel) | `bench_moc-czysta_v3.json` |
| zwezanie korzenia przez PUCT | `glebokosc_cpuct.json` |
| rozklad liczby akcji dopuszczalnych | `bench_epizod_v3.json`, `bench_epizod-dlugi_v3.json` |
| jakosc agenta, PUCT wobec Gumbela | `future_work/` |

## Szczegoly pomiarowe, ktorych nie ma w artykule

- **Sprzet i oprogramowanie.** NVIDIA RTX 5000 Ada Generation, sterownik
  `580.178.04`, JAX i jaxlib `0.6.2`, CUDA `12.1`, zegar SM przypiety na
  2550 MHz. Metadane kazdego przebiegu sa w polu `otoczenie` w plikach JSON.
- **Determinizm.** `--xla_gpu_deterministic_ops` bylo WYLACZONE. Wlaczenie go
  kosztuje okolo 27 procent przepustowosci, bo wymusza nieatomowe rozproszenia,
  a kazdy zapis do pol jednostki jest rozproszeniem.
- **Ziarna.** Pomiary czasu to najszybszy z pieciu przebiegow dla ziaren 0, 1
  i 2. Wielkosci raportowane przez kompilator sa deterministyczne i zapisane
  raz, przy B = 2048.
- **CPU wobec GPU.** Epizody nie sa identyczne co do bitu: poczatkowe
  liczebnosci stosow licza sie przez obcinajace dzielenie zmiennoprzecinkowe,
  a kolejnosc zaokraglen potrafi przesunac stos o jedna jednostke.
- **Tablica stworow.** Przy jej braku silnik po cichu uzywa puli awaryjnej
  o dwunastu stworach i mowi o tym na stderr. Liczby zalezne od zawartosci
  puli beda wtedy inne.

## Uruchamianie

Pomiary odpalaja sie w kontenerze; patrz `Dockerfile` i
`homm3_modularny/uruchom/`. Kolejnosc etapow opisuje
`homm3_modularny/README.md`.
MD

echo "==> commit i push"
git add -A
git commit -m "Uporzadkowanie repozytorium pod artykul ICCS 2027"
git push
echo "==> gotowe"
