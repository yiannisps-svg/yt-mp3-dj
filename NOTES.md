# Single Hand DJ — Σημειώσεις Έργου

**Τρέχον Status (01/01/2027):** `index.html` **`v3.01.80`** · `offline_bridge.py` **`v0.1.5`** (`main`)

## Ολοκληρώθηκαν
- **Play Mode Κάρτες (`v3.01.80`):** Μόνο στο `Play Mode` (`body.ui-mode-play`) εμφανίζονται μόνο ο αριθμός (π.χ. `14.`) και ο πλήρης τίτλος/καλλιτέχνης σε συμπαγή γραμμή (κρύβονται YT/MP3/Offline/tick/Cue badges). Τα υπόλοιπα modes (`Basic`/`Advanced`) και όλη η λειτουργικότητα έμειναν ανέπαφα.
- **Δείκτης Αναζητήσεων YouTube (`v3.01.79`):** Badge `~99` στην καρτέλα `🎬 YouTube` + ένδειξη/reset στα Settings (τοπικός μετρητής ανά κλειδί/συσκευή, αυτόματο reset `10:00` Ελλάδας / `00:00 PT`, άμεσο `0` σε `quotaExceeded` & έξυπνο failover σε διαθέσιμο κλειδί).
- **Ήχος Direct Native (`v3.01.78`):** Προεπιλογή καθαρός native ήχος (`Direct`, χωρίς `AudioContext` / `createMediaElementSource` / compressor / `85% Trim`), με 1 αναστρέψιμο διακόπτη για ασφαλή `Auto-Level + Master Safety Limiter` (`latencyHint: 'playback'`, peak-safe stereo RMS, compensation στο auto-makeup gain του Chromium).
- **QR Party & Αναζήτηση (`v3.01.76`–`77`):** Αντικατάσταση `ntfy.sh` με διπλό MQTT-over-WSS relay (`HiveMQ` + `EMQX`, QoS 1 + retain + live ένδειξη `2/2 servers`), Bridge `POST /search` (`yt-dlp`, 0 quota) fallback, και καθαρά μηνύματα YouTube quota/key.
- **UI Modes (`v3.01.60`–`61`, `75`):** Προεπιλογή `Basic`, ξεχωριστό `History`, αποθήκευση custom overrides ανά mode + `↩️ Επαναφορά Mode` + `Shuffle`.
- **Κώδικας & Offline (`v3.01.55`–`59`):** Απλοποίηση Offline Settings, XSS escaping, error logging (`logCaught`), debounced αποθήκευση playlists.
- **Auto-DJ / AI DJ & Visualizer (`v3.01.62`–`63`):** Αυστηρό φίλτρο μουσικής (`categoryId=10`), AI DJ Genre/Language Lock, MP3 Visualizer + Fullscreen Party QR.
- **Μετρητές & Κοψίματα (`v3.01.63`–`65`):** Monospace μετρητές (λευκός + μπλε σε Decks/λίστα) & 1-click προσωρινή παράκαμψη κοψιμάτων (λίστα/Deck/κομμάτι) χωρίς διαγραφή των `✂️ Αρχή/Τέλος`.
- **PC Bridge & Fallback (`v3.01.64` / Bridge `v0.1.3`–`0.1.5`):** Αυτόματο fallback (cache/YouTube) αν κλείσει το Bridge χωρίς `🔒`, αθόρυβη εκκίνηση στο Windows System Tray (`offline_bridge.log`), `/delete` cleanup & `/search`.

## Εκκρεμότητες
- Δοκιμή `v3.01.78` (`Direct` ήχου) σε live PC/PA σύστημα και live δοκιμή του Party QR MQTT relay + ενημερωμένου `offline_bridge.py` (`v0.1.5`).
