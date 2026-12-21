## Subtitle Transcriber v0.1.2 (predbežná verzia)

Oprava štartu na Windows: v0.1.1 sa spustila, ale okno spadlo s chybou
„Failed to resolve Python.Runtime.Loader.Initialize“ (pythonnet / .NET).

### Čo je nové
- Pri štarte sa z rozbalených súborov odstráni značka „stiahnuté z internetu“ (ako **Odblokovať**), ktorá bránila načítať DLL okna.
- **Záložný režim**: ak sa okno aj tak nedá otvoriť, aplikácia sa otvorí v predvolenom prehliadači (len na tomto počítači, 127.0.0.1) a po zatvorení karty sa sama ukončí. Dá sa vynútiť aj `SubtitleTranscriber.exe --browser`.
- Výber súborov funguje aj v záložnom režime.

### Upozornenia
- Aplikácia nie je digitálne podpísaná, Windows môže hlásiť varovanie (More info → Run anyway).
- Netestované s reálnym Gemini API a na Windowse len cez automatický build; najprv skúste krátky úryvok.
