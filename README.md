# Subtitle Transcriber

Desktopová aplikácia (Windows, macOS), ktorá z videa alebo audia urobí **prvý návrh skrytých titulkov (SRT)**
pomocou Gemini. Titulky potom stačí opraviť v SRT editore. Rozhranie je v **angličtine (predvolene), slovenčine a češtine**,
prompt pre AI sa píše vždy v jazyku rozhrania.

## Nastavenia (v okne, osobitne pre každý projekt/preset)
- **Veľkosť titulkov**: najviac znakov na riadok (predvolene 34) a najviac riadkov (predvolene 2).
- **Jazyky**: riadky „hovorený jazyk → jazyk titulkov“. Ľubovoľná kombinácia, napr. `sk → sk` + `cs → cs`
  (Slováci majú slovenské a Česi české titulky), alebo všetko do jedného jazyka (aj pri dvoch hovorených).
  „Akýkoľvek iný jazyk“ chytí zvyšok.
- **Spievané pasáže**: označenie prvého titulku piesne (predvolene `SONG: ` / `PESNIČKA: ` / `PÍSEŇ: ` podľa jazyka
  rozhrania) a vlastné limity: znakov na riadok (34) a riadkov (1).
- **Časovanie**: najkratší/najdlhší titulok a rýchlosť čítania. **Postavy** (`Meno = jazyk  # poznámka`) a popis relácie.
- Pravidlá: pomlčka pri zmene hovoriaceho, zvuky a hudba VEĽKÝMI PÍSMENAMI (vyhláška 318/2023 Z. z.).

## Cena
Pred spustením sa ukáže odhad ceny AI, po skončení skutočná (z tokenov, ktoré vrátilo API), aj v histórii projektu.

## Dôvernosť
Z videa sa vytiahne len zvuk (ffmpeg) a pošle sa po kúskoch do zvoleného Gemini API; nahraté súbory sa po spracovaní
mažú. Kľúč API je uložený len na tomto počítači a nič sa neloguje mimo neho.

## Vývoj
```
pip install -r requirements.txt pytest
python -m pytest -q tests
python desktop.py                 # okno
python devserver.py               # rozhranie v prehliadači: http://127.0.0.1:8765/index.html?dev=1
python build.py                   # .exe / .app (potrebuje pyinstaller)
```
Windows: stiahnite `SubtitleTranscriber-windows.zip` z Releases, rozbaľte a spustite `SubtitleTranscriber.exe` (návod v `PRECITAJ_SI.txt`). Ak ho Windows blokuje, spustite `run_windows.bat` (potrebuje Python).
