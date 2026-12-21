## Subtitle Transcriber v0.1.6 (predbežná verzia)

Oprava pre počítače, kde sa okno aplikácie neotvorí a aplikácia beží v prehliadači.

### Čo je nové
- **Okno sa otvorí aj v C:\Program Files.** Windows tam aplikácii nedovolí odblokovať súbory stiahnuté z internetu a .NET potom odmietol načítať knižnicu okna. Aplikácia má teraz nastavenie, ktoré to povolí.
- **Vybrať** a **Zmeniť** fungujú aj v prehliadači: otvorí sa bežné okno Windows na výber súboru.
- Keď sa okno nedá otvoriť, aplikácia hore vysvetlí prečo a čo s tým (napr. doinštalovať .NET Framework, presunúť priečinok bez diakritiky). Tlačidlo **Kopírovať podrobnosti** skopíruje technický popis na poslanie.
- Automatická skúška na Windowse overuje výber súboru aj v režime prehliadača.

### Upozornenia
- V prehliadači sa video nedá pretiahnuť myšou (prehliadač neprezradí, kde je súbor uložený), použite Vybrať.
- Aplikácia nie je digitálne podpísaná, Windows môže hlásiť varovanie (More info → Run anyway).
