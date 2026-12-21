## Subtitle Transcriber v0.1.1 (predbežná verzia)

Oprava distribúcie pre Windows: v0.1.0 (jednosúborové .exe) sa na niektorých počítačoch nedalo spustiť
(„Systém Windows nemôže získať prístup k zadanému súboru“). Windows build je teraz **ZIP s priečinkom**
(menej podozrivý pre antivírus), aplikácia sa inak nezmenila.

### Ako na to
1. Pravý klik na ZIP → Vlastnosti → zaškrtnúť **Odblokovať** → OK.
2. Rozbaliť celý ZIP (nie spúšťať z okna ZIPu) a spustiť `SubtitleTranscriber.exe`.
3. Ak ho Defender zablokuje: Zabezpečenie Windows → História ochrany → povoliť a pridať priečinok do vylúčení.
   Windows 11 s „Inteligentným ovládaním aplikácií“ blokuje všetky nepodpísané programy (aplikácia nie je podpísaná).
4. Alternatíva bez .exe: stiahnuť **SubtitleTranscriber-zdroje.zip** (je medzi súbormi tohto vydania), rozbaliť, nainštalovať Python z python.org a dvakrát kliknúť na `run_windows.bat` v rozbalenom priečinku.

Stále platí: netestované s reálnym Gemini API, najprv skúste krátky úryvok.
