# Single Hand DJ — Σημειώσεις Έργου

**Τρέχον Status (20/12/2026):** `index.html` **`v3.01.65`** · `offline_bridge.py` **`v0.1.3`** (`main`)

## Ολοκληρώθηκαν
- **UI Modes (`v3.01.60`–`61`):** Προεπιλογή `Basic`, ξεχωριστό `History`, αποθήκευση custom overrides ανά mode + `↩️ Επαναφορά Mode`.
- **Κώδικας & Offline (`v3.01.55`–`59`):** Απλοποίηση Offline Settings, XSS escaping, error logging (`logCaught`), debounced αποθήκευση playlists.
- **Auto-DJ / AI DJ & Visualizer (`v3.01.62`–`63`):** Αυστηρό φίλτρο μουσικής (`categoryId=10`), AI DJ Genre/Language Lock, MP3 Visualizer + Fullscreen Party QR.
- **Μετρητές & Κοψίματα (`v3.01.63`–`65`):** Monospace μετρητές (λευκός + μπλε σε Decks/λίστα) & 1-click προσωρινή παράκαμψη κοψιμάτων (λίστα/Deck/κομμάτι) χωρίς διαγραφή των `✂️ Αρχή/Τέλος`.
- **PC Bridge & Fallback (`v3.01.64` / Bridge `v0.1.3`):** Αυτόματο fallback (cache/YouTube) αν κλείσει το Bridge χωρίς `🔒` + αθόρυβη εκκίνηση στο Windows System Tray (`offline_bridge.log`).

## Εκκρεμότητες
- Αντικατάσταση `offline_bridge.py` + `start_offline_bridge.bat` στο `C:\SHandDj\Tools\` & live δοκιμή του Windows System Tray σε Windows PC (δοκιμάστηκε μόνο σε Linux) + 🔄 Update στην εφαρμογή για `v3.01.65`.
