# ssdmx

Mały sterownik w Pythonie do interfejsu **SoundSwitch DMX Micro** (USB `15E4:0053`) na Windowsie. Jeden plik, bez dodatkowych bibliotek. Wysyła 512 kanałów DMX.

> **Projekt nieoficjalny.** Nie jest zrobiony, zatwierdzony ani wspierany przez SoundSwitch. Nazwa mówi tylko, z jakim urządzeniem działa.

Pomysł i testy moje, kod pisało AI.

```python
import ssdmx

with ssdmx.Micro() as dmx:         # przez ok. 1,5 s wysyła 0 na wszystkie kanały
    frame = bytearray(512)         # frame[0] to adres DMX 1
    frame[0] = 255
    dmx.hold(bytes(frame), 2.0)    # powtarza klatkę 40 razy na sekundę
                                   # na końcu znów 0 na wszystkie kanały
```

## Zanim zaczniesz

- **Samo otwarcie interfejsu już coś wysyła:** 0 na wszystkie 512 kanałów. Lampy gasną. Sprawdź, czy 0 jest bezpieczne na każdym kanale wszystkiego, co masz podłączone.
- **Zamknij SoundSwitch.** Interfejsu może używać tylko jeden program naraz.
- **Uważaj na lasery, dym, ogień i stroboskopy.** Sterownik wyśle wszystko, co mu podasz, i nie ma żadnych ograniczeń bezpieczeństwa.
- Gdy program zostanie nagle przerwany, nic nie wyśle końcowego zera. Nie zmierzono, co wtedy robi interfejs, więc miej pod ręką wyłącznik prądu.

## Czego potrzebujesz

- Windowsa i Pythona 3.10 lub nowszego (sprawdzone na 3.13).
- Interfejsu ze sterownikiem **WinUSB**. U autora tak jest, z zainstalowanym SoundSwitchem. Innych ustawień nie sprawdzano.

Skopiuj `ssdmx.py` obok swojego programu. Sprawdzenie, czy interfejs jest widoczny, bez otwierania go i bez wysyłania czegokolwiek:

```
python ssdmx.py
```

`python example.py 1 80` rozjaśnia kanał 1 do 80 i ściemnia. To już prawdziwe światło.

Gdy zapis przekracza czas, zamknij program, odłącz interfejs, podłącz go ponownie i spróbuj jeszcze raz.

## Co sprawdzono

- `15E4:0053` na Windowsie 10 i Pythonie 3.13: wysyłanie działało na prawdziwych lampach w jednym pokoju, w poprzedniej wersji tego pliku, z wpisaną na stałe ścieżką urządzenia.
- Ta wersja, która sama wyszukuje interfejs, jest **niepotwierdzona.** Znalezienie i otwarcie się udało, ale pierwsza próba na prawdziwym interfejsie skończyła się przekroczeniem czasu zapisu (błąd Windows 121) i żadna lampa się nie zapaliła. Przyczyna nie jest jeszcze znana.
- `15E4:005A`: **niesprawdzone.** Inny projekt podaje ten sam protokół; szuka go `ssdmx.Micro(untested=True)`.
- Control One (`15E4:0054`), Linux i macOS: bez obsługi.

Testy nie potrzebują sprzętu: `python -m unittest`.

## Skąd jest protokół i jaka licencja

Pakiety startowe, nagłówek klatki i numer wyjścia pochodzą z [QLC+ SoundSwitch Integration](https://github.com/jloops412/qlcplus-soundswitch-integration), Copyright (c) 2026 QLC+ SoundSwitch Integration contributors, licencja Apache 2.0. Szczegóły są w plikach [NOTICE](NOTICE) i [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).

**Do użytku niekomercyjnego za darmo**, na licencji [PolyForm Noncommercial 1.0.0](LICENSE): prywatnie, hobbystycznie, do nauki, w szkole i organizacji charytatywnej. Możesz go zmieniać i przekazywać dalej na tych samych zasadach, razem z linią `Required Notice` z pliku [NOTICE](NOTICE).

**Chcesz na tym zarabiać?** Sprzedaż, użycie w płatnym produkcie albo w płatnej pracy wymaga osobnej zgody. Napisz w zakładce Issues.
