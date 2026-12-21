## Subtitle Transcriber v0.1.7 (predbežná verzia)

Obsahuje aj všetky zmeny pripravené pre v0.1.6, ktorá samostatne nevyšla.

Oprava pre počítače, kde sa okno aplikácie neotvorí a aplikácia beží v prehliadači.

### Čo je nové
- **Kódovanie SRT:** predvolene ANSI (Windows-1250), ako ho čakajú bežné SRT editory pre slovenčinu a češtinu. V Nastaveniach → Veľkosť titulkov sa dá zvoliť UTF-8 alebo UTF-8 s BOM. Znaky, ktoré ANSI nemá (napr. ♪), sa nahradia podobným znakom a záznam na to upozorní.
- **Pomlčka s medzerou alebo bez:** voľba „Medzera za pomlčkou“ („- Text“ / „-Text“); do limitu znakov sa ráta podľa voľby.
- **Okno sa otvorí aj v C:\Program Files.** Windows tam aplikácii nedovolí odblokovať súbory stiahnuté z internetu a .NET potom odmietol načítať knižnicu okna. Aplikácia má teraz nastavenie, ktoré to povolí.
- **Vybrať** a **Zmeniť** fungujú aj v prehliadači: otvorí sa bežné okno Windows na výber súboru.
- Keď sa okno nedá otvoriť, aplikácia hore vysvetlí prečo a čo s tým (napr. doinštalovať .NET Framework, presunúť priečinok bez diakritiky). Tlačidlo **Kopírovať podrobnosti** skopíruje technický popis na poslanie.
- **Hotové úseky sa nestratia.** Keď prepis zlyhá (napr. dôjde kredit Gemini alebo je Gemini dlho preťažený), hotové úseky ostanú uložené v počítači. Po opätovnom spustení toho istého súboru s rovnakými nastaveniami sa do Gemini pošlú len chýbajúce úseky a znova sa neplatia.
- **Čiastočné titulky:** keď beh zlyhá alebo ho zrušíte, doteraz hotové titulky sa uložia vedľa cieľového súboru ako `názov.CIASTOCNE.srt`.
- Keď dôjde predplatený kredit Gemini, aplikácia to povie po slovensky s odkazom na doplnenie a zbytočne neopakuje.
- Pri preťažení Gemini skúša znova dlhšie (až ~15 minút, s rastúcim odstupom). Zrušiť funguje aj počas čakania.
- Najkratší/najdlhší titulok a rýchlosť čítania prijímajú desatinné čísla aj s čiarkou (napr. 3,8).
- Automatická skúška na Windowse overuje výber súboru aj v režime prehliadača.

### Upozornenia
- V prehliadači sa video nedá pretiahnuť myšou (prehliadač neprezradí, kde je súbor uložený), použite Vybrať.
- Aplikácia nie je digitálne podpísaná, Windows môže hlásiť varovanie (More info → Run anyway).
