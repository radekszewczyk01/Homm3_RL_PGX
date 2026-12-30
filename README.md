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
  kosztuje 28 procent przepustowosci przy B = 2048 (`pomiary/determinizm/`), bo wymusza nieatomowe rozproszenia,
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
