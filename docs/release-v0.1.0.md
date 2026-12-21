## Subtitle Transcriber v0.1.0 (predbežná verzia)

Prvý návrh skrytých titulkov (SRT) z videa alebo audia cez Gemini. Titulky potom len opravíte v SRT editore.

### Čo aplikácia vie
- Z videa vytiahne len zvuk (ffmpeg), pošle ho po kúskoch s prekrytím do Gemini a zlepí výsledok do jedného SRT.
- Pravidlá titulkov podľa vyhlášky 318/2023 Z. z.: pomlčka pri zmene hovoriaceho, zvuky a hudba VEĽKÝMI PÍSMENAMI.
- Pred spustením ukáže odhad ceny AI, po skončení skutočnú (aj v histórii projektu).
- Rozhranie a prompt pre AI v angličtine (predvolene), slovenčine a češtine.

### Nastavenia (pre každý projekt)
- Najviac znakov na riadok (predvolene 34) a najviac riadkov (predvolene 2).
- Jazykové páry „hovorený jazyk → jazyk titulkov“: ľubovoľná kombinácia (napr. Slováci slovensky a Česi česky), alebo všetko do jedného jazyka.
- Spievané pasáže: označenie prvého titulku (SONG: / PESNIČKA: / PÍSEŇ:, vlastný text alebo vypnuté) a vlastné limity (predvolene 34 znakov, 1 riadok).
- Časovanie (najkratší/najdlhší titulok, rýchlosť čítania), postavy s jazykom, popis relácie, model AI.

### Upozornenia
- **Nepodpísané .exe**: Windows pri prvom spustení ukáže „Windows protected your PC“. Kliknite **More info → Run anyway**.
- **Netestované s reálnym Gemini API**: logika, limity riadkov a celý tok sú pokryté testami s falošným Gemini, ale s ostrým kľúčom sa to ešte nevyskúšalo. Najprv skúste krátky úryvok.
- Kľúč Gemini API zadáte v Nastaveniach; ukladá sa len na tomto počítači.
- Súbor len pre Windows. Verzia pre macOS sa zostavuje len pri značke vydania.
