# MX-5 ND RF G184 Fahrsimulationsprojekt — Projektstand

Stand: 28.08.2026, geschrieben fuer die Fortsetzung in Claude Code
(vorher in Cowork/Claude Desktop bearbeitet)

**Sprachkonvention (2026-09-18):** wenn der Nutzer im Projekt von "wir"
spricht, meint das ihn als Fahrer und Tester und Claude als Entwickler
und Analyst.

## Kontext

Wir entwickeln schrittweise ein Fahrleistungs-/Fahrdynamikmodell fuer einen
Mazda MX-5 ND RF G184, Ziel ist perspektivisch eine Bestzeit-Berechnung
aus einem GPS-Track. Ein bereits weit entwickeltes Laengsdynamik-Modell
(0-100/Vmax/Schaltpunkte etc., urspruenglich mit MS Copilot gebaut)
existiert separat und ist NICHT Gegenstand der aktuellen Arbeit, ausser
gezielt danach gefragt wird.

Aktuell im Fokus: Schwingungsanalyse der IMU-Daten aus dem Handy
(Saugnapf-Halterung, rechts vom Infotainment-Display), um daraus
verlaessliche Quer-/Laengsbeschleunigung fuer eine spaetere
Quergrip-Schaetzung zu gewinnen.

## Datenzugang

- Google Drive Ordner "Loggs": enthaelt OBD-Fusion-Logs (CSV-Exporte und
  die zugrundeliegenden .dlg-SQLite-Datenbanken). Wurde in dieser Phase
  nicht mehr gebraucht, da die .dlg-Rohdaten ohnehin lokal landen.
- Lokaler Ordner: `/home/manuel/claude`

  **Verzeichnisstruktur (NEU, 29.08.2026 — Ordner umorganisiert, da
  weitere/aeltere Logs mit weniger Kanaelen erwartet werden):**
  ```
  claude/
  ├── PROJEKT_STAND.md
  ├── MX5_Aktueller_Kenntnisstand_2026-08-29.md   (externes Fahrleistungsmodell)
  ├── .venv/                  (lokale Python-Umgebung, siehe unten)
  ├── scripts/                (alle .py-Analyseskripte)
  ├── data/
  │   ├── raw/                (.dlg-Rohdateien, alt + neu)
  │   └── derived/            (pro Log erzeugte _imu_filtered.csv,
  │                            _vibration_summary.json, _gg_diagram.png, ...)
  └── results/                (fahrtuebergreifende Auswertungen: JSON-
                               Summaries + Diagramme aus allen Skripten
                               ab brake_event_analysis.py)
  ```
  **WICHTIG: alle Skripte werden vom Projekt-Wurzelverzeichnis
  (`claude/`) aus aufgerufen**, z.B.
  `.venv/bin/python scripts/vibration_analysis.py "<datei>.dlg"`
  (Dateiname ohne Pfad, Skript sucht automatisch in `data/raw/`).
  Alle Skripte wurden nach der Umorganisation gegen die vollen 7 Logs
  neu getestet - identische Ergebnisse wie vorher, keine Regression.

  Aktuell 7 Roh-Logs in `data/raw/` mit je einer `_vibration_summary.json`
  und `_imu_filtered.csv` in `data/derived/`:
    - 2026-08-25 170729.dlg (34,8 min)
    - 2026-08-26 082756.dlg (51,6 min)
    - 2026-08-26 154244.dlg (40,6 min)
    - 2026-08-27 081620.dlg (35,5 min)
    - 2026-08-27 170339.dlg (40,2 min)
    - 2026-08-28 143138.dlg (7,7 min)
    - 2026-08-28 151851.dlg (6,4 min)

  `vib_spectrogram.png` (in `results/`) — Spektrogramm aus einer
  frueheren Auswertung.

  Skripte in `scripts/` (Kurzueberblick, Details jeweils im Docstring):
  - `dlg_database.py` — Basis-Export .dlg -> kategorisierte CSV
  - `vibration_analysis.py` — Schwingungsanalyse (Hampel/Clip/Lowpass/
    Resonanz), Kernstueck der Pipeline
  - `calibrate_axes.py`, `estimate_axis_rotation.py` — fruehe/ueberholte
    Kalibrierversuche, nicht mehr fuer die Praxis gebraucht (siehe Punkt 4)
  - `brake_event_analysis.py` — Bremsereignisse + Achsenrotation (theta
    pro Log)
  - `grip_estimation.py` — Quer-/Laengsgrip-Schaetzung (a_lat-Kontinuum
    NICHT verlaesslich, siehe Punkt 3/4)
  - `corner_event_analysis.py` — isolierte, GPS+Gyro-bestaetigte Kurven
  - `braking_model.py` — Bremsmodell (Punkt 5 Roadmap)
  - `drivetrain_model_validation.py` — Validierung des externen
    Fahrleistungsmodells gegen echte Logs

  ERLEDIGT (29.08.2026): Alle 7 Logs sind mit der AKTUELLEN
  Skriptversion (inkl. Hampel-Filter) neu berechnet, JSON/CSV ueberall
  im neuen Format. Lokale venv unter `.venv/` angelegt (System-Python
  war "externally managed", pandas/scipy fehlten).

  **ERWEITERT (29.08.2026): gemeinsamer Datalake fuer alle Logs.**
  Nutzer hat 21 historische Logs als CSV bereitgestellt (`data/raw_csv/`,
  zwei Namenskonventionen: "YYYY-MM-DD HHMMSS.csv" und
  "CSVLog_YYYYMMDD_HHMMSS.csv", Zeitraum 17.-25.08.2026). Diese haben
  TEILWEISE andere Spaltennamen fuer dieselben Groessen (deutsch/
  englisch gemischt, z.B. "Motordrehzahl" vs. "Engine Revolutions Per
  Minute" vs. "EngineRPM") und teils andere Einheiten (Bremsdruck in
  bar statt kPa, GPS-Hoehe/-Genauigkeit in ft statt m).

  Neues Skript `scripts/build_datalake.py` normalisiert ALLE Logs
  (7x .dlg + 20x CSV, ein CSV uebersprungen als nachgewiesenes Duplikat
  einer .dlg-Datei - siehe unten) in ein gemeinsames Langformat-Schema
  (log_id, channel, channel_original, unit, t_elapsed_s, timestamp_local,
  value) in `data/datalake.duckdb` (DuckDB, neue Abhaengigkeit in
  `.venv`). Vollstaendige Namens-/Einheiten-Zuordnungstabelle (65
  beobachtete CSV-Spalten) im Skript-Docstring/Code dokumentiert.

  Vom Nutzer BESTAETIGTE Kanal-Gleichsetzungen (trotz unterschiedlicher
  Namen):
  - `Brake Fluid Pressure Sensor` = `Brake Fluid Line Hydraulic Pressure
    (Raw Value)` = `BFP_PRE_MZ` — ACHTUNG unterschiedliche Einheit (bar
    vs. kPa), wird auf kPa umgerechnet (x100).
  - `Air fuel ratio` = `Actual (AFR)` = `AFR_MZ`.
  - `Tatsaechlicher Gangstatus des Getriebes` = `Unterstuetzter
    tatsaechlicher Gangstatus des Getriebes` = `Transmission Actual Gear
    Status` = `TM_GEST`.

  EIGENE (nicht vom Nutzer bestaetigte) Entscheidung: `Getriebe
  Tatsaechliches Uebersetzungsverhaeltnis` (numerisches Verhaeltnis wie
  2.035) wurde NICHT mit TM_GEST zusammengelegt, sondern als eigener
  neuer Kanal `TransmissionActualGearRatio` gefuehrt (semantisch ein
  Verhaeltnis, kein Gang-Index) - bei Bedarf pruefen. Dieser Kanal ist
  potenziell wertvoll: eine DIREKT gemessene Ganguebersetzung zum
  Abgleich mit den Getriebeuebersetzungen aus
  `MX5_Aktueller_Kenntnisstand_2026-08-29.md`.

  Weitere neue Kanaele (nicht in den bisherigen 7 .dlg-Logs vorhanden):
  Reifendruck (4 Raeder), Tankfuellstand, Oeltemperatur, Batteriezustand,
  Kraftstoffdruck (Rail, commanded+actual), Katalysatortemperatur,
  Steuermodul-Spannung, Zuendungs-/Ventilzeitpunkt-Diagnosewerte.

  `2026-08-25 170729.csv` wurde beim Import uebersprungen — per
  Stichprobe nachgewiesenes Duplikat von `data/raw/2026-08-25 170729.dlg`
  (identische Dauer ~2080s, identische Hoechstgeschwindigkeit 219 km/h).

  Ergebnis: 27 Logs, ~12 Mio. Messwerte, 0 nicht zugeordnete Kanaele
  nach Bugfix (ein Parsing-Sonderfall: "Actual (AFR)" wurde zunaechst
  falsch als Name="Actual"+Einheit="AFR" zerlegt, da die generische
  "letzte Klammer = Einheit"-Heuristik hier versagt - per Sonderfall-
  Liste `RAW_HEADER_OVERRIDES` behoben). Einheiten-Umrechnung stichpro-
  benartig verifiziert (Bremsdruck CSV nach Umrechnung in derselben
  Groessenordnung wie .dlg: bis 5617 kPa; Hoehe nach Umrechnung 57-127m,
  plausibel fuer die Berliner Region, vorher waere es in ft ~190-420
  gewesen).

  Beobachtung (nicht untersucht): zwei grosse CSV-Logs (2026-08-22
  141753 und 154521, je >1,2 Mio. Messwerte) zeigen Bremsdruck-Maximum
  0.0 - moeglicherweise einfach keine Bremsung waehrend der Fahrt,
  nicht als Fehler bestaetigt.

  NOCH NICHT GEMACHT: die bestehenden Analyseskripte
  (vibration_analysis.py, brake_event_analysis.py, drivetrain_model_
  validation.py, ...) lesen weiterhin direkt aus einzelnen .dlg-Dateien,
  NICHT aus dem neuen Datalake. Eine Umstellung (oder zumindest
  `drivetrain_model_validation.py` um die zusaetzlichen CSV-Logs zu
  erweitern, gerade die kurzen "CSVLog_*"-Dateien mit nur RPM/Speed/
  Gang/ETC sehen sehr geeignet fuer die WOT-Validierung aus) waere ein
  guter naechster Schritt, aber noch offen.

  **Naechster Schritt laut Nutzer: ggf. werden noch weitere historische
  Logs nachgereicht** - einfach als .dlg nach `data/raw/` oder als .csv
  nach `data/raw_csv/` legen (Nutzer nennt diesen Ordner weiterhin
  "csv_old" - das ist derselbe Ordner, nur umbenannt/einsortiert im Zuge
  der Restrukturierung, dorthin sollen weitere historische CSV-Funde),
  dann `python scripts/build_datalake.py` erneut laufen lassen (baut die
  Datenbank jedes Mal komplett neu auf, keine inkrementellen Dubletten-
  Risiken). Bei bisher unbekannten Spaltennamen bricht das Skript NICHT
  ab, sondern fuehrt sie als `UNMAPPED:<name>` und warnt in der Konsolen-
  ausgabe - vor einer echten Analyse mit neuen Logs immer auf UNMAPPED-
  Warnungen pruefen.

  **ERWEITERT (29.08.2026): `drivetrain_model_validation.py` liest jetzt
  aus dem Datalake statt nur aus den 7 urspruenglichen .dlg-Dateien.**
  Damit fliessen automatisch alle 27 Logs ein (12 davon mit ausreichend
  RPM/Speed/Gang-Daten fuer den kinematischen Check, 7 mit APP-Kanal fuer
  den Volllast-Check plus 5 neue aus den historischen CSVs). Ergebnis
  deutlich robuster als zuvor:
  - Kinematischer Check (Drehzahl aus Geschwindigkeit+Gang): jetzt 12
    statt 7 Logs, u.a. zwei neue mit sehr grossen Stichproben (n=1301,
    n=1182) und sehr niedrigem Fehler (~0.00%, -0.05%) - starke
    zusaetzliche Bestaetigung von r_dyn/Getriebe-/Achsuebersetzung.
  - Volllast-Beschleunigung: jetzt 32 statt 23 Segmente (aus 7 Logs).
    Kernergebnis unveraendert bestaetigt: Korrelation 0.99, Modell
    ueberschaetzt weiterhin systematisch um ~8% (Median-Verhaeltnis
    gemessen/Modell jetzt 0.92, vorher ebenfalls 0.92) - mit mehr Daten
    stabil reproduziert, kein Zufallsbefund.

  **NEU (29.08.2026): automatische Google-Drive-Ueberwachung
  eingerichtet.** Nutzer moechte wissen, wenn im Drive-Ordner "Loggs"
  neue .dlg-Dateien auftauchen. Cloud-Routine (`schedule`-Skill) war
  NICHT geeignet - Cloud-Agenten haben keinen Zugriff auf lokale Dateien/
  Skripte. Stattdessen lokale Scheduled-Task eingerichtet (laeuft nur,
  waehrend die Desktop-App offen ist - bei geschlossener App holt sie den
  Check beim naechsten Start nach):
  - Task-ID: `check-drive-for-new-dlg-logs`, taeglich 21:07 Uhr lokal.
  - Ablauf pro Lauf: Drive-Ordner nach .dlg-Dateien durchsuchen, mit
    `data/raw/` abgleichen, neue Dateien herunterladen + speichern,
    `vibration_analysis.py` je neuer Datei, danach `build_datalake.py`
    neu aufbauen, Nutzer ueber Funde informieren.
  - Bearbeitet NUR .dlg (CSV/ZIP im selben Drive-Ordner werden ignoriert,
    das verwaltet der Nutzer manuell ueber `data/raw_csv/`).
  - Vollstaendiger Prompt in
    `/home/manuel/.claude/scheduled-tasks/check-drive-for-new-dlg-logs/SKILL.md`.
  - Bei Ersteinrichtung: einmal manuell "Jetzt ausfuehren" empfohlen, um
    die Google-Drive-Tool-Berechtigung zu erteilen, bevor der erste
    automatische Lauf ansteht.
  - `2026-08-25 081538.csv` (55 Kanaele, vom Nutzer nachgefragt) wurde
    per Hand aus Drive nachgeladen (`data/raw_csv/`), Datalake auf 28
    Logs / 12,4 Mio. Messwerte aktualisiert, 0 UNMAPPED. Drivetrain-
    Validierung mit dieser Datei erneut gelaufen: jetzt 34 Volllast-
    Segmente (vorher 32), Korrelation weiterhin 0.98, Verhaeltnis
    gemessen/Modell Median jetzt 0.93 (vorher 0.92) - Bias-Befund bleibt
    stabil.
  - OFFEN: die "Jetzt ausfuehren"-Empfehlung fuer die neue Scheduled Task
    ist eine UI-Aktion (Sidebar "Scheduled") - es gibt kein Tool dafuer,
    der Nutzer muss das selbst anstossen, bevor der erste automatische
    Lauf (taeglich 21:07 Uhr) ansteht, sonst pausiert der erste Lauf
    ggf. auf eine Berechtigungsabfrage fuer die Drive-Tools.

  Ergebnis der Neuberechnung: X-Achse (laengs) bleibt bei allen 7 Logs
  konsistent bei ~21-23 Hz (Resonanz bestaetigt). Neuer Auffaelligkeits-
  Fall: 2026-08-27 17:03:39, Y-Achse, Peak bei 0,54 Hz statt der
  ueblichen ~18-19 Hz — gleiches Muster wie der bekannte 15:18-Ausreisser
  (kurzzeitige Fahrdynamik dominiert globalen PSD-Peak), noch nicht
  einzeln untersucht. Betrifft Punkt 2 unten (Mehrfachpeak-Erkennung).

## Stand der Schwingungsanalyse (`vibration_analysis.py`)

Datenbasis: GPS-Rate ist hart auf ~1,0 Hz limitiert (aus .dlg-Rohzeit-
stempeln verifiziert). IMU-Beschleunigung laeuft mit ~50-60 Hz, wird im
Skript auf 50 Hz uniform resampled.

### Bestaetigter Befund: feste mechanische Halterungsresonanz bei ~21-23 Hz

Ueber alle 7 Logs verglichen (siehe Analyse vom 28.08.): auf der
X-Achse (laengs) liegt der dominante PSD-Peak in 6 von 7 Fahrten
konsistent zwischen 21,0 und 23,3 Hz (Mittelwert 21,96 Hz, Streuung nur
±0,87 Hz), bei durchweg niedriger Korrelation zur Zuendfrequenz (max.
0,31, weit unter der 0,5-Motorordnung-Schwelle). Das ist ein robuster
Beleg fuer eine feste mechanische Resonanz der Halterung (nicht
Motoranregung) — stabil ueber vier Tage und verschiedene Fahrten, die
Frequenz "wandert" nicht. Y und Z waren zunaechst weniger sauber, weil
die Resonanz dort energetisch schwaecher ist und teils ein
trip-spezifischer niederfrequenter Peak (echte Fahrdynamik) das globale
PSD-Maximum gewann. NACHTRAG 29.08.2026: behoben durch Bandbeschraenkung
der Resonanzsuche, siehe "Naechste Schritte", Punkt 2 — Y liegt jetzt in
fast allen Logs ebenfalls im ~18-23 Hz-Bereich.

### Ausreisser-Log 2026-08-28 15:18:51

Faellt aus dem Muster: dominanter Peak liegt auf allen 3 Achsen bei
~0,9-1,1 Hz statt ~21 Hz, mit auffaellig hoher Streuung der lokalen
Peak-Frequenz und moderater negativer Korrelation (~-0,5) zur
Zuendfrequenz. Zur Kontrolle wurde VehicleSpeed/RPM direkt aus der .dlg
gezogen: keine Rangier-/Standfahrt, sondern normale Fahrt mit
Autobahnanteil (0-98 km/h, Ø 40,5 km/h). Im Rohsignal gibt es zwei
auffaellige Cluster: t≈92-131s (Beschleunigungsphase, betrifft v.a.
Y/Z) und t≈330-346s (Ausrollen/Anhalten am Fahrtende, X bis -17,2
m/s²). Kurze Fahrten (dieses Log: 187 Mittelungsfenster, 14:31-Log: 229)
haben deutlich weniger Mittelung als lange Fahrten (1000+ Fenster) —
wenige grosse Stoesse bzw. reale, kraeftige Tempowechsel (0→98→0 km/h
in 6,4 min) koennen das gesamte Welch-Spektrum dominieren und den
echten Resonanz-Peak ueberdecken.

### NEU umgesetzt: Hampel-Filter + physikalisches Clipping + Kreuzvalidierung

Vor jeglicher Frequenzanalyse durchlaeuft das resamplte Rohsignal jetzt:

1. **Hampel-Filter** (gleitender Median/MAD, Fenster 0,3s = 15 Samples
   @50Hz, Schwelle 4σ, `HAMPEL_*`-Konstanten im Skript) — robuste,
   frequenzunabhaengige Ausreissererkennung, ersetzt Ausreisser durch
   lokalen Median (keine Sprungstellen).
2. **Physikalisches Clipping** bei ±12 m/s² (`PHYSICAL_CLIP_MS2`) als
   hartes Sicherheitsnetz danach, mit vollstaendigem Event-Logging
   (Zeitpunkt, Rohwert, Dauer) statt stillem Verwerfen.
3. **Kreuzvalidierung**: jedes erkannte Hampel-/Clip-Ereignis wird gegen
   eine grobe dv/dt-Schaetzung aus dem OBD-Kanal VehicleSpeed (~2Hz,
   lineare Ausgleichsgerade im ±1s-Fenster) geprueft. Passt die
   Geschwindigkeitsaenderung nicht zum IMU-Ausschlag -> Flag
   "IMU-only (moeglich Halterungs-/Sensorartefakt)".

Ergebnisse & Grenzen des Ansatzes (validiert an den beiden 28.08.-Logs):

- **14:31-Log** (der bekannte ~17 m/s²-Restausreisser nach Tiefpass):
  sank auf 12,66 m/s² (nah an der Clip-Grenze, Rest ist Filter-Ringing
  an der Clipping-Kante). Alle grossen Clip-Events bei t≈168-180s und
  t≈213s zeigen OBD-dv/dt ≈ 0 -> sauber als Halterungsartefakt
  bestaetigt. Resonanzerkennung blieb korrekt bei ~21-23 Hz.
- **15:18-Log**: Die grossen Einzelspitzen am Fahrtende (t≈330-346s,
  OBD-Geschwindigkeit praktisch konstant) wurden ebenfalls klar als
  Artefakt erkannt. ABER: der dominante Peak bleibt trotzdem bei ~1 Hz.
  Der Hampel-Filter flaggt dort zusaetzlich ungewoehnlich viele (372)
  sehr kurze Einzelereignisse rund um t≈170-195s (die ~90-97 km/h
  Autobahn-Passage) — das sieht eher nach einer echten, zeitweise
  staerkeren Schwingung aus, die in viele Mikro-Ereignisse zerlegt wird,
  statt nach Einzelstoessen. Fazit: der Filter behebt zuverlaessig
  Zeitbereichs-Ausreisser (validiert durch OBD-Kreuzcheck), aber NICHT
  die Peak-Fehlklassifikation bei kurzen/dynamischen Fahrten — dafuer
  braeuchte es eine Mehrfachpeak-Suche oder eine Bandbeschraenkung der
  Resonanzsuche auf >5 Hz (siehe naechste Schritte).

## Naechste Schritte (offen, Prioritaet in dieser Reihenfolge)

1. ~~Die uebrigen 5 Logs mit der aktuellen Skriptversion neu durchrechnen~~
   ERLEDIGT am 29.08.2026, siehe oben.
2. ~~Mehrfachpeak-Erkennung bzw. Bandbeschraenkung der Resonanzsuche~~
   ERLEDIGT am 29.08.2026 (Kombination aus beiden vorgeschlagenen
   Optionen):
   - Neue Konstante `RESONANCE_SEARCH_MIN_HZ = 5.0`: die fuer Notch-
     Entscheidung und Motorordnungs-Korrelation massgebliche
     "Resonanz-Peak"-Suche laeuft jetzt nur noch oberhalb 5 Hz (sowohl
     im Gesamtspektrum als auch pro Fenster in
     `resonance_vs_engine_order`). Der bisherige unbeschraenkte Peak
     bleibt als "global_peak_hz" separat im JSON erhalten (rein
     diagnostisch), mit Flag `global_vs_resonance_peak_mismatch`, falls
     beide auseinanderfallen.
   - Neue Funktion `find_top_peaks()`: echte Mehrfachpeak-Suche
     (Top-5, min. 1 Hz Abstand), als `top_peaks_hz` im JSON.
   - Alle 7 Logs damit neu durchgerechnet. Ergebnis: die vorher
     "unsauberere" Y-Achse liegt jetzt in fast allen Logs im selben
     ~18-23 Hz-Bereich wie X (Resonanz axenuebergreifend bestaetigt).
     Der bekannte 15:18-Ausreisser zeigt jetzt korrekt 21-22 Hz auf
     allen 3 Achsen (vorher faelschlich ~0,9-1,1 Hz), mit
     `global_vs_resonance_peak_mismatch=true` als Hinweis auf die
     kurze/dynamische Fahrt. Gleiches beim vorher unauffaelligen
     17:03-Log: Y-Achse jetzt 22,51 Hz statt der falschen 0,54 Hz.
   - Venv-Hinweis: Aufrufe laufen ueber `.venv/bin/python
     vibration_analysis.py "<datei>.dlg"` (siehe oben, Punkt 1).
3. **ERSTE VERSION FERTIG (29.08.2026):** Quergrip-/Laengsgrip-Schaetzung
   (urspruenglich aus GPS-Kruemmung geplant, bei 1Hz-GPS unzuverlaessig —
   direkte IMU-Messung ist der bessere Weg). Skript: `grip_estimation.py`.

   Vorarbeit (davor erledigt):
   - Geprueft: die IMU-Werte sind bereits gravitationskompensierte
     "lineare Beschleunigung" (Mittelwert ueber die volle Fahrt liegt bei
     allen 7 Logs auf allen 3 Achsen nahe 0, keine Tilt-Kompensation
     noetig).
   - Gefunden: jeder Log-Anfang hat ein ~1,5s-Einschwingartefakt (z.B.
     Y laeuft von -9,35 auf ~0 herunter) — bekanntes Verhalten der
     Android-Sensor-Fusion (Rotation-Vector-Filter braucht kurz zum
     Konvergieren nach Sensor-Start), kein echtes Fahrsignal. Wird jetzt
     in `grip_estimation.py` per `STARTUP_SKIP_S` weggeschnitten.

   Methodik: `a_long`/`a_lat` per Rotation (theta = Fahrzeug-Vorwaerts-
   Winkel PRO LOG aus `brake_event_summary.json`, siehe Punkt 4) aus dem
   lowpass-gefilterten X/Z gebildet, dann in g umgerechnet. Kennzahlen:
   Maximum, Perzentile (p50/90/95/99), Zeit oberhalb 0.3/0.5/0.7/0.9g,
   getrennt fuer quer/laengs/kombiniert (Traction-Circle-Betrag). Zusaetz-
   lich ein g-g-Diagramm (Scatter) pro Log als PNG.

   Wichtiger Zwischenschritt: die ersten "max_g"-Werte waren unplausibel
   hoch (bis 1.79g quer/kombiniert — kein Strassenreifen schafft das).
   Stichprobe zeigte: der Maximalwert eines Logs fiel EXAKT mit einem
   bereits von `vibration_analysis.py` als "IMU-only /
   Halterungsartefakt" geflaggten physical-clip-Ereignis zusammen
   (Rohwerte bis 30 m/s², von der OBD-Kreuzvalidierung bereits als nicht
   plausibel markiert). Fix: `grip_estimation.py` schliesst jetzt alle
   Zeitfenster um bekannte physical-clip-Ereignisse (beide Achsen X/Z)
   aus, bevor die Grip-Kennzahlen berechnet werden (deutliche
   Verbesserung, z.B. ein Log von 1.57g auf 0.65g max korrigiert).
   VERBLEIBENDE EINSCHRAENKUNG: einige Logs zeigen weiterhin max-Werte
   um 1.3-1.4g (fuer Strassenreifen an der Glaubwuerdigkeitsgrenze) —
   moeglicherweise Restartefakte, die nicht in den (auf Top-25 pro
   Achse begrenzten) geloggten Clip-Events erfasst sind. **p95/p99 sind
   die verlaesslicheren Kennzahlen, "max" nur mit Vorsicht verwenden.**

   WEITERE EINSCHRAENKUNGEN (siehe Docstring in `grip_estimation.py`):
   - Vorzeichen von a_lat (links/rechts) ist NICHT validiert — die
     Achsenkalibrierung kam nur aus Bremsereignissen (reine
     Laengsrichtung). Fuer den Grip-BETRAG irrelevant, fuer eine
     spaetere Links/Rechts-Unterscheidung waere ein zusaetzlicher
     Abgleich noetig (z.B. Lenkwinkel-PID falls vorhanden, oder GPS-Spur).
   - theta stammt aus bremseignisbasierter Kalibrierung PRO LOG - bei
     Logs mit wenigen Bremsereignissen (z.B. 151851: nur 3) entsprechend
     unsicherer (R als Guetemass mit ausgegeben, siehe Punkt 4).
   - g-g-Diagramme visuell geprueft (2026-08-27 170339): plausible
     Form, dichter Kern um 0 mit natuerlicher Streuung nach aussen,
     keine auffaelligen Artefaktmuster.

   **NACHTRAG 29.08.2026 — Links/Rechts-Vorzeichen-Klaerung deckte
   tieferes Problem auf, a_lat grundlegend ueberarbeitet:**

   Bei dem Versuch, das Vorzeichen von a_lat zu validieren, zeigte sich:
   a_lat aus der X/Z-Rotation korreliert bei KEINEM der 7 Logs mit
   echter Kurvenfahrt (getestet gegen GPS-Kursaenderung UND Gyroskop
   RotationRateY, beide unabhaengig, Korrelationen durchweg ~0, teils
   leicht negativ). Arbeitshypothese: die Halterung reagiert unter
   Seitenlast (Kurve) anders als unter Laengslast (Bremsen) - das aus
   Bremsereignissen gewonnene theta beschreibt nur die Laengsachse
   zuverlaessig. a_long selbst bleibt unberuehrt (weiterhin ueber viele
   Bremsereignisse validiert).

   Als Ersatz wurde a_lat = v*omega (kinematisch, "coordinated turn")
   probiert, mit omega aus RotationRateY. Die Kalibrierung (Vorzeichen +
   Skalierung) wurde erst gegen GPS-Kursaenderung geprueft und war dort
   stark (Korrelation -0.54 bis -0.90 ueber alle 7 Logs, konsistent).
   ABER: als KONTINUIERLICHES Signal ueber die ganze Fahrt angewendet,
   ergaben sich absurde Werte (bis 7.76g, t>0.5g fuer hunderte Sekunden).
   Ursache gefunden: bei einer eindeutig GERADEN Autobahnfahrt (143 km/h,
   stabile Geschwindigkeit) schwankt das rohe Gyroskop trotzdem zwischen
   -30 und +35 deg/s (Std=14) — die Halterung "wackelt" bei normaler
   Fahrt staerker als die tatsaechliche (kleine) Fahrzeug-Gierrate, das
   Rauschen dominiert das Signal. Die vorherige GPS-Validierung hatte
   nur funktioniert, weil sie gezielt auf Segmente mit SEHR STARKER,
   eindeutiger Kurvenfahrt beschraenkt war (|heading_rate|>6-8°/s,
   v>12m/s) - dort ist das echte Signal gross genug, um das Wackel-
   Rauschen zu dominieren.

   **Konsequenz: eine kontinuierliche Quergrip-/g-g-Auswertung ueber
   die ganze Fahrt ist mit der aktuellen Halterung NICHT zuverlaessig
   moeglich** (weder per X/Z-Rotation noch per Gyroskop). Die fruehere
   Version von `grip_estimation.py` (kontinuierliches a_lat) ist damit
   ueberholt, `grip_estimation.py` selbst enthaelt jetzt die kinematische
   Variante mit vollem Hintergrund im Docstring, wird aber fuer die
   Praxis durch `corner_event_analysis.py` ersetzt/ergaenzt (naechster
   Absatz).

   **Loesung (Nutzerentscheidung): nur isolierte, klar bestaetigte
   Kurven auswerten** — neues Skript `corner_event_analysis.py`, gleiches
   Prinzip wie `brake_event_analysis.py`: nur Ereignisse werten, bei
   denen GPS-Kursaenderung UND Gyroskop im Vorzeichen uebereinstimmen
   UND beide klar ueber ihrer Rauschschwelle liegen
   (|heading_rate|>8°/s, v>10m/s). Ergebnis ueber alle 7 Logs: nur
   **6 bestaetigte Kurven** (bei insgesamt ~4.5h Fahrzeit!) — zeigt, wie
   selten das Signal das Halterungsrauschen dominiert:
   - 2026-08-25 170729: 1 (rechts)
   - 2026-08-26 082756: 0
   - 2026-08-26 154244: 3 (1 rechts, 2 links)
   - 2026-08-27 081620: 0
   - 2026-08-27 170339: 2 (beide rechts)
   - 2026-08-28 143138 / 151851: 0
   |a_lat_peak| ueber diese 6 Ereignisse: median 1.12g, max 2.47g -
   **Betraege mit Vorsicht zu geniessen** (nur 2-5 GPS-Samples/Ereignis,
   "peak" ist ein Einzelsample, "mean" pro Ereignis etwas robuster,
   Details in `corner_event_summary.json`).

   **Was jetzt gesichert ist:** das Vorzeichen von a_lat (positiv =
   Rechtskurve, negativ = Linkskurve) ist ueber zwei unabhaengige
   Sensoren (GPS-Kurs, Gyroskop) kreuzvalidiert und damit deutlich
   verlaesslicher als die exakte Groessenordnung.

   OFFEN: Quergrip als durchgehende Zeitreihe bräuchte entweder (a)
   eine steifere/andere Handyhalterung (aktuelle Kugelkopf-Klemmung
   scheint die Ursache des Wackel-Rauschens), oder (b) einen echten
   Lenkwinkel-/Querbeschleunigungs-Kanal vom Fahrzeug selbst (aehnlich
   wie BFP_PRE_MZ fuer die Laengsrichtung) - in den aktuellen 7 Logs
   nicht vorhanden (PID-Liste geprueft, kein Steering-Kanal).

   **NACHTRAG (getestet, verworfen): Hampel/Clip/Lowpass auf die
   Rotationsachsen anwenden (wie bei den Beschleunigungsachsen).**
   Macht keinen Sinn - Begruendung + Test:
   - Anders als bei den Beschleunigungsachsen (scharfe, klar abtrennbare
     Resonanz bei ~21-23Hz) liegt das Gyro-Wackelrauschen BREITBANDIG
     im selben Frequenzband wie die echte Gierrate (<6Hz) - ein
     Tiefpass aendert die Standardabweichung praktisch nicht (bereits
     getestet, siehe oben). Hampel ist fuer kurze, stossartige
     Ausreisser gebaut, nicht fuer kontinuierliches Wackeln ueber
     Sekunden/Minuten - waere hier wirkungslos.
   - Alternativ getestete Theorie: quasi-statische Verformung der
     Halterung proportional zur aktuellen Beschleunigungslast (statt
     Vibration) - schnell getestet per Korrelation |Gyro| vs.
     |a_long|/|a_horiz| ueber alle 3 Rotationsachsen und alle 7 Logs:
     Korrelationen durchweg nur 0.03-0.23 (Rauschniveau, keine
     belastbare Kopplung) - Theorie verworfen. Das Wackeln ist
     vermutlich echtes, lastunabhaengiges Vibrationsrauschen (Motor,
     Fahrbahn, mechanisches Spiel im Kugelgelenk), keine per Software
     korrigierbare Groesse.
4. **Achsenausrichtung des Handys relativ zum Fahrzeug — AKTUELL DRAN,
   TEILWEISE GEKLAERT (29.08.2026).**

   Halterungsgeometrie (Nutzerangabe): Saugnapf an Scheibe -> ca. 10cm
   fester Arm -> Kugelkopf mit Rendelschraube geklemmt -> Schale (leicht
   Richtung Fahrer gedreht) -> Handy steht hochkant in der Schale, unten
   aufliegend, von 2 Backen links/rechts geklemmt.

   **Y-Achse = vertikal: BESTAETIGT.** Geprueft ueber die rohe
   `AccelerationWithGravityX/Y/Z` (inkl. Erdbeschleunigung, im Gegensatz
   zu `AccelerationX/Y/Z` NICHT gravitationskompensiert) waehrend echter
   Stillstandsphasen (VehicleSpeed=0, >=3s, gefunden in allen 7
   bestehenden Logs). Ergebnis: |g|~9.86 m/s^2 liegt fast vollstaendig
   auf Y (9.83-9.86), X/Z-Restkomponenten unter ±0.5 m/s^2 (~<3°
   Restneigung). Bestaetigt die Nutzerbeschreibung direkt aus den Daten.
   Die Restneigung variiert leicht zwischen Logs (X-Rest z.B. -0.33 bis
   +0.51) — Hinweis, dass die Halterung zwischen Fahrten nicht 100%
   identisch ausgerichtet ist (wie vom Nutzer erwartet).

   **X/Z-Aufteilung (laengs vs. quer in der Horizontalebene): GELOEST
   (29.08.2026), ueber echten Bremsdruck statt dedizierter
   Kalibrierfahrt.**

   Erste zwei Versuche (Regression gegen OBD-dv/dt, Gyro-basiert) waren
   nicht erfolgreich — Details siehe Git-History/vorherige Version
   dieses Abschnitts falls interessant, kurz: OBD-Geschwindigkeit zu
   grob (R^2~0), Gyro-Ansatz unklar (Halterung evtl. nicht perfekt
   starr). Der Durchbruch kam durch einen bisher ungenutzten Kanal in
   den .dlg-Dateien: **`BFP_PRE_MZ`** ("Brake Fluid Pressure Sensor",
   Mazda-CAN-PID, kPa) — echter, hochaufgeloester Bremsdruck direkt vom
   Fahrzeug, viel besser als die grobe OBD-Geschwindigkeit.

   Methode (siehe `brake_event_analysis.py`): fuer jedes klare
   Bremsereignis (Dauer 1-6s, Spitzendruck >=1000 kPa) wird der
   GEMITTELTE horizontale Beschleunigungsvektor (X,Z, lowpass-gefiltert)
   ueber die Kernphase des Ereignisses (Druck > 70% des Spitzenwerts)
   gebildet. Dieser Vektor zeigt in Bremsrichtung (= negative
   Fahrzeug-Laengsrichtung). Ueber alle Ereignisse eines Logs ergibt der
   betragsgewichtete zirkulaere Mittelwert die Fahrzeug-Vorwaertsrichtung
   in der IMU-X-Z-Ebene.

   **Ergebnis pro Log** (Fahrzeug-vorwaerts-Winkel in der X-Z-Ebene,
   0°=+X-Achse, 90°=+Z-Achse; R=Konzentrationsmass, 1=perfekt):
   | Log | Winkel | R | n Ereignisse |
   |---|---|---|---|
   | 2026-08-25 170729 | 64.2° | 0.908 | 18 |
   | 2026-08-26 082756 | 69.8° | 0.916 | 26 |
   | 2026-08-26 154244 | 67.8° | 0.923 | 29 |
   | 2026-08-27 081620 | 41.8° | 0.841 | 19 |
   | 2026-08-27 170339 | 48.3° | 0.851 | 28 |
   | 2026-08-28 143138 | 63.3° | 0.855 | 6 |
   | 2026-08-28 151851 | 64.3° | 0.919 | 3 |

   Spanne 41.8°-69.8° (Median ~64°), Streuung Std=9.8° ueber die 7 Logs.
   **WICHTIG: theta ist PRO LOG zu verwenden, nicht global gemittelt** —
   bestaetigt die Nutzererwartung, dass die Halterung zwischen Fahrten
   nicht exakt gleich ausgerichtet ist, aber R=0.84-0.92 zeigt: INNERHALB
   einer Fahrt ist die Ausrichtung sehr stabil, die Methode also
   zuverlaessig. Die Streuung der EINZELNEN Ereigniswinkel innerhalb
   eines Logs (vor der Mittelung) wird u.a. auf Trail-Braking
   zurueckgefuehrt (Bremsen in der Kurve mischt Laengs-/Queranteil).

   Transformation: `a_long = X*cos(theta) + Z*sin(theta)`,
   `a_lat = -X*sin(theta) + Z*cos(theta)` mit theta = Vorwaerts-Winkel
   aus obiger Tabelle (log-spezifisch!). Rohdaten/Details:
   `brake_event_summary.json`.

   Alte Tools (Regression-Versuche, dedizierte Kalibrierfahrt) bleiben
   nutzbar/verfuegbar, werden aber fuer die weitere Arbeit nicht mehr
   gebraucht: `estimate_axis_rotation.py`, `calibrate_axes.py`.

   OFFEN / NICHT WEITER GEPRUEFT: ob theta auch bei Logs OHNE
   ausreichend viele/klare Bremsereignisse (z.B. sehr kurze Fahrten)
   zuverlaessig ist — dort ggf. auf den zuletzt bekannten Wert
   zurueckfallen oder eine dedizierte Kalibrierfahrt nachholen.

   Tool bereitgestellt: `calibrate_axes.py "<kalibrierfahrt>.dlg"` ->
   plottet AccelerationX/Y/Z + VehicleSpeed uebereinander (erste 1,5s
   automatisch weggeschnitten, siehe Punkt 3), als
   `<datei>_axis_calibration.png`. Damit laesst sich per Sichtpruefung
   ablesen, welche Achse bei welchem Manoever ausschlaegt.

   Vorgeschlagenes Fahrprotokoll (an sicherem, ruhigem Ort, z.B. leerer
   Parkplatz/wenig befahrene Strecke):
   1. Vor Start ~5s still stehen (Puffer vor dem Einschwingartefakt).
   2. Kurz geradeaus beschleunigen, dann eine kontrollierte, deutliche
      Bremsung bis fast zum Stillstand (Laengsachse isolieren).
   3. ~3-5s Pause/Stillstand (erleichtert spaeter die Zuordnung im Plot).
   4. Geradeaus anfahren, eine sauberer Rechtskurve mit moderatem Tempo
      (Querachse isolieren).
   5. ~3-5s Pause.
   6. Gleiches nochmal als Linkskurve (Vorzeichen der Querachse
      pruefen/bestaetigen).
   7. Aufzeichnung stoppen.

   Nach der Fahrt: `.venv/bin/python calibrate_axes.py "<neue-datei>.dlg"`
   ausfuehren, PNG ansehen und mit der obigen Manoever-Reihenfolge
   abgleichen (z.B. "grosser negativer Ausschlag zeitgleich mit
   fallendem VehicleSpeed" -> das ist die Laengsachse und ihr Bremsvor-
   zeichen). Ergebnis hier im Dokument festhalten, danach Punkt 3
   fortsetzen.
5. Urspruengliche Roadmap (Holdout-Struktur fuers Laengsmodell,
   Kruemmungspipeline fuer GPS-Tracks, Bremsmodell, Rundenzeit-
   Zusammenfuehrung):

   **Bremsmodell: ERSTE VERSION FERTIG (29.08.2026).** Neues Skript
   `braking_model.py`, baut auf `brake_event_summary.json` auf
   (BFP_PRE_MZ-Ereignisse aus `brake_event_analysis.py`).

   Wichtiger Zwischenbefund: der geglaettete IMU-a_long bleibt bei
   ALLEN Bremsereignissen nahe 0 (Median 0.01g), obwohl OBD im selben
   Fenster klare Verzoegerung zeigt (Median 0.15g, bis 0.48g bei harten
   Bremsungen) - Korrelation OBD vs. IMU nur ~0.31. Ursache: waehrend
   harter Bremsungen zeigt a_long eine ausgepraegte Nick-Schwingung
   (Bremsen: Nase runter, Loesen: Nase rauf/Rebound, ~2.5-3Hz, deutlich
   unterhalb der bekannten 21-23Hz-Halterungsresonanz) - am erhoehten
   Sensorort (weit vom Fahrzeugschwerpunkt/Nickpol) durch Hebelarm-
   Effekt stark verstaerkt. Ein einfacher Fenster-Mittelwert/Peak
   ueber a_long faengt Brems- und Loesephase gemeinsam ein und mittelt
   sich damit fast zu Null. Sichtbar auch im Streudiagramm
   `braking_pressure_vs_decel.png`: OBD-Seite zeigt klaren Zusammenhang
   Druck->Verzoegerung, IMU-Seite bleibt flach bei ~0 unabhaengig vom
   Druck. WICHTIG: die RICHTUNG/das Vorzeichen von a_long (und damit
   die theta-Kalibrierung aus Punkt 4) ist davon nicht betroffen - nur
   die Betragsgroesse ist unzuverlaessig. **`obd_avg_decel_g` (aus dem
   OBD-Geschwindigkeitsabfall) ist deshalb die einzige verlaessliche
   Verzoegerungs-Kennzahl in diesem Modell, IMU-Werte nur zum Vergleich.**

   Ausserdem gefunden: sehr kurze Druck-Ereignisse (<1s) koennen wegen
   der 1 km/h-OBD-Quantisierung absurd hohe Scheinverzoegerungen
   vortaeuschen (Beispiel: 3 km/h Abfall in 0.14s -> "0.6g", tatsaechlich
   Rauschen, a_long war sogar positiv) - deshalb `EVENT_MIN_DURATION_S
   = 1.0` als Filter ergaenzt.

   Ergebnis (229 auswertbare Bremsmanoever ueber alle 7 Logs, nach
   Filterung auf Dauer 1-12s und Geschwindigkeitsabfall >=3 km/h):
   - Mittlere Verzoegerung: p50=0.15g, p95=0.31g, max=0.48g (haerteste
     Bremsung: 123->63 km/h, 2026-08-27 170339).
   - 4 echte Vollbremsungen bis zum Stillstand erfasst (v_start
     20-95 km/h) mit Bremsstrecke/-zeit, z.B. 95 km/h -> Stillstand in
     6.78s ueber 93m bei 0.40g - intern konsistent mit v²=2*a*s-Physik.
   - Klarer Zusammenhang Bremsdruck -> Verzoegerung sichtbar (steigt von
     ~0.1g bei 500 kPa auf ~0.35-0.48g bei 3500-5500 kPa), mit
     realistischer Streuung.

   Offen/nicht gemacht: Holdout-Struktur fuers (separate, pausierte)
   Laengsmodell, Kruemmungspipeline fuer GPS-Tracks (nach den Erfahrungen
   mit 1Hz-GPS-Rauschen bei den Kurven-Ereignissen vermutlich nicht
   vielversprechend), Rundenzeit-Zusammenfuehrung.

## Weitere historische Logs nachgeladen (29.08.2026, Abend)

Nutzer hatte 27 weitere historische CSVs in Google Drive ("Loggs"-Ordner)
abgelegt (26 davon neu, `CSVLog_YYYYMMDD_HHMMSS.csv` im Zeitraum
29.07.-13.08.2026, plus eine bisher übersehene ältere
`2026-08-19 164751.csv` im Bare-Namensformat). Alle per Google-Drive-Tool
heruntergeladen (grosse Dateien ueber einen Subagenten, um den
Hauptkontext nicht mit Base64-Daten zu fluten) und in `data/raw_csv/`
gespeichert (jetzt 48 CSVs, vorher 21).

`build_datalake.py` neu gelaufen: **54 Logs, 12.889.736 Messwerte, 0
UNMAPPED**. Die neuen CSVLog_*-Dateien sind durchweg kurz (4-8 Kanäle,
ueberwiegend nur Zeit/Geschwindigkeit/Gang/Bremsdruck/ETC/RPM/GPS) -
passend zur bereits dokumentierten Einschätzung, dass diese schlanken
Logs vor allem für die Volllast-/WOT-Validierung des
Antriebsstrangmodells geeignet sind (siehe Cross-Validierung unten).

**ERLEDIGT: `drivetrain_model_validation.py` mit dem 54-Log-Datalake neu
gelaufen.**

Kinematischer Check: jetzt 25 statt 12 Logs mit ausreichend Daten (viele
der neuen kurzen CSVLog_*-Logs haben genau die dafuer noetigen Kanaele
RPM/Speed/Gang). Fehler durchweg <10% Streuung, mit EINER Ausnahme:
**`2026-08-25 081538` zeigt 65% Streuung / 32% Median-Fehler**, deutlich
schlechter als alle anderen Logs. NUTZER-ENTSCHEIDUNG: erstmal ignorieren,
**Erinnerung: gemeinsam nochmal anschauen** (noch nicht untersucht, ob
z.B. Gangerkennung oder Datenqualitaet in diesem Log fehlerhaft ist).

**NACHTRAG 29.08.2026 — Ausreisser-Log 2026-08-25 081538 gemeinsam
untersucht und geloest.** Visualisierung zeigte: die beiden TM_GEST-
Quellspalten widersprechen sich zu 96,5% (eine meldet konstant Gang 3,
die andere konstant Gang 5, statt normal durch 1-6 zu laufen). Noch
tiefer geprueft: **auch der dritte, direkt gemessene Kanal
`TransmissionActualGearRatio` ist fuer dieses Log eingefroren**
(fast durchgehend 1.286 = Gang 5) - alle drei unabhaengigen Gang-Signale
sind fuer dieses Log unbrauchbar, vermutlich ein PID-/Kommunikations-
fehler dieser einen Aufzeichnungssession.

Nutzer-Loesung: Gang aus Drehzahl+Geschwindigkeit rueckrechnen (implizite
Uebersetzung = RPM*2*pi*r_dyn/(60*v*Achsuebersetzung), naechstliegender
der 6 bekannten Gaenge, >3% Abweichung -> verworfen). **Wichtige
Einschraenkung dabei erkannt und beruecksichtigt:** fuer den
KINEMATISCHEN Check waere das zirkulaer (die genau zu pruefende
RPM-aus-Speed+Gang-Beziehung wuerde als Annahme eingehen) - deshalb NUR
fuer den Volllast-/Beschleunigungscheck eingesetzt, wo eine unabhaengige
Groesse (OBD-Beschleunigung) geprueft wird. Log 2026-08-25 081538 bleibt
also weiterhin zurecht aus dem kinematischen Check ausgeschlossen
(nicht "repariert", sondern als grundsaetzlich ungeeignet fuer DIESE
eine Pruefung erkannt) - Erinnerungs-Memory dazu aktualisiert.

Umgesetzt in `drivetrain_model_validation.py`:
`infer_gear_from_rpm_speed()` + `gear_channel_is_reliable()` (Heuristik:
<3 verschiedene Gaenge im Log -> TM_GEST gilt als unplausibel). In
`wot_segments()` automatisch als Fallback aktiv, wenn TM_GEST unplausibel
ist. Ergebnis: 2 neue Volllast-Segmente aus 2026-08-25 081538 (Gang 5,
115-146 und 134-199 km/h, sehr nah am Modell: 1.71 vs 1.44 m/s² und 1.10
vs 1.11 m/s²). Die Erweiterung deckte dabei NEBENBEI zwei weitere Logs
mit demselben TM_GEST-Problem auf (`2026-08-22 141753`,
`2026-08-22 154521`) - fuer diese ergaben sich aber keine zusaetzlichen
Volllast-Segmente (kein APP>90% im Datenbestand).

**Ergebnis: 44 statt 38 Volllast-Segmente** (40 ueber APP [inkl.
rueckgerechnetem Gang wo noetig] + 4 ueber ETC+Lambda-Fallback),
Korrelation jetzt 0.99, Verhaeltnis gemessen/Modell Median 0.92 (vorher
0.94) - Bias-Befund bleibt stabil, keine Verzerrung durch die neue
Methode.

Volllast-Check (Historie, vor obigem Fund): die neuen CSVLog_*-Logs haben KEINEN APP-Kanal, daher
zunaechst keine zusaetzlichen Segmente (weiterhin 34). Nutzer-Hinweis
dazu: **ETC_ACT allein ist KEIN verlaesslicher Volllast-Indikator** -
ETC_ACT kann bereits ~86° erreichen, deutlich bevor APP 80% erreicht
(vermutlich nichtlineares Pedal-Drosselklappen-Mapping). Verlaesslich ist
erst **fette Gemischanreicherung (Lambda/AFR_MZ < 0.9)**, ein bekanntes
Bauteilschutz-Verhalten bei echter Volllast. `AFR_MZ` ist im Datalake
Lambda-artig um 1.0 skaliert (nicht die absolute AFR).

Umgesetzt: `drivetrain_model_validation.py` hat jetzt einen Fallback -
fehlt der APP-Kanal, wird stattdessen `ETC_ACT>80% UND AFR_MZ<0.9`
(konstanter Gang, Mindestdauer 1.5s) verwendet, mit `ETC_WOT_MIN`/
`LAMBDA_WOT_MAX`-Konstanten im Skript. Nur 3 der neuen Logs haben
ueberhaupt den dafuer noetigen AFR_MZ-Kanal
(`CSVLog_20260813_165235/172140`, `CSVLog_20260817_082405`) - davon
lieferte nur `CSVLog_20260813_172140` tatsaechlich qualifizierende
Segmente. **Ergebnis: 38 statt 34 Volllast-Segmente** (34 APP + 4
ETC+Lambda-Fallback), Korrelation weiterhin 0.98, Verhaeltnis
gemessen/Modell Median jetzt 0.94 (vorher 0.93) - die neuen
Fallback-Segmente bestaetigen den bekannten ~6-7%-Bias, keine
Ausreisser. Jede Segment-Zeile im JSON traegt jetzt ein `detection`-Feld
("APP" oder "ETC+Lambda") zur Nachvollziehbarkeit.

## Cross-Validierung mit externem Fahrleistungsmodell (29.08.2026)

Der Nutzer hat `MX5_Aktueller_Kenntnisstand_2026-08-29.md` bereitgestellt
(separates, unabhaengiges Analysedokument: Antriebsstrang-/Fahrleistungs-
modell + eine eigene IMU-Methode "MX5_IMU_METHOD_V1.0"). Wichtigste
Punkte daraus:

- Enthaelt Masse (1180.705 kg), Radradius (0.2985 m), Achsuebersetzung
  (2.866), alle 6 Gangverhaeltnisse, Volllast-Drehmomentkurve
  (1000-7500 U/min), CdA (0.647 m²), Crr (0.013), eta (0.93) - CdA/eta
  dort explizit als "gekoppelt, nicht unabhaengig identifiziert"
  markiert (deren eigener offener Punkt 1).
- Deren IMU-Methode nutzt `yaw_right = -RotationRateY` - **identisch**
  mit unserer heute empirisch (via GPS) hergeleiteten Konvention, gute
  gegenseitige Bestaetigung. Resonanz-Startkandidat 20.629 Hz liegt in
  unserem gefundenen Bereich (21.0-23.3 Hz).
- ABER: deren Achstransformation ergibt einen Vorwaerts-Winkel in der
  X-Z-Ebene von ~17.4° - unsere aus 229 Bremsereignissen kalibrierten
  Werte liegen bei 42°-70° je nach Log. Deutliche Diskrepanz, NICHT
  aufgeloest (Nutzer-Entscheidung: unser Bremsdruck-kalibriertes Modell
  gilt als Referenz, die Diskrepanz wurde nicht weiter verfolgt).
- Deren Prioritaet 2 ("Absolute IMU-Laengs-/Querskalierung validieren")
  deckt sich mit unserer eigenen Einschaetzung: braucht gezielte
  Kalibrierfahrten.

**Durchgefuehrt: Validierung von deren Antriebsstrang-/Aero-Modell
gegen unsere 7 echten Logs** (Skript `drivetrain_model_validation.py`,
nutzt APP, ETC_ACT, EngineRPM, TM_GEST, VehicleSpeed - alle Kanaele
in den Logs vorhanden und wertegleich mit der Dokumentbeschreibung,
z.B. ETC_ACT max 86.26° ≈ dortiges "ETC_open ca. 86°"):

1. **Kinematischer Check** (Drehzahl aus Geschwindigkeit+Gang+
   Radradius+Uebersetzungen vs. gemessene EngineRPM, unabhaengig von
   Motor/Aero): ueber alle 7 Logs mittlerer Fehler nur -0.6% bis -1.3%,
   Median|Fehler| 0.4-0.7%. **Bestaetigt r_dyn/Getriebe-/Achsuebersetzung
   mit echten Daten** (im Dokument als "validiert" markiert - jetzt
   unabhaengig gegengeprueft).
2. **Dynamischer Check** (Volllast-Beschleunigung, APP>90%, konstanter
   Gang, >=1.5s, 23 Segmente aus 5 Logs): Korrelation gemessen vs.
   Modell **0.99** (sehr stark!). Verhaeltnis gemessen/Modell im Median
   **0.92** - das Modell UEBERSCHAETZT die reale Beschleunigung
   systematisch um ca. 8-9% (Gaenge 2-5 konsistent bei 0.91-0.94, Gang 6
   nur n=3, weniger belastbar). Deutet darauf hin, dass CdA und/oder eta
   (oder die Volllast-Drehmomentkurve selbst) etwas zu guenstig
   angesetzt sind - genau der im Fremd-Dokument offene Punkt 1.
   Streudiagramm: `drivetrain_model_vs_measured.png`.

Damit ist ein konkreter, datengestuetzter Beitrag zur Fahrleistungs-
modell-Fortentwicklung geleistet, ohne neue Messfahrten zu brauchen.
Eine Aufteilung des 8-9%-Bias auf CdA vs. eta vs. Drehmomentkurve ist
mit den vorhandenen Daten NICHT moeglich (bleibt weiterhin "gekoppelt"),
dafuer braeuchte es die im Fremd-Dokument selbst genannten kontrollierten
Hochgeschwindigkeits-/Ausrollmessungen.

## Höhendaten / Digitales Geländemodell (NEU, 29.08.2026)

Nutzer hat Höhendaten für ausgewählte Hochgeschwindigkeitspassagen bereitgestellt:
`höhendaten/` mit 11 ZIP-Kacheln (`als_<E_km>-<N_km>.zip`), je eine
ALS-Punktwolke (Airborne Laserscanning, LAS 1.4/.laz, ~1x1km, ~9-12 Mio.
Bodenpunkte/Kachel) von der LGB (Landesvermessung und Geobasisinformation
Brandenburg). CRS bestätigt: EPSG:25833 (ETRS89/UTM33N), Bodenpunktdichte
weit über dem für <1m-Auflösung nötigen Niveau. Kacheln liegen verstreut
(E 378-382km, N 5833-5842km, ~Region A11 nördlich Berlin), passend zu den
GPS-Koordinaten (`Breite`/`Länge`) der bestehenden Logs.

Neue Abhängigkeiten in `.venv`: `laspy`, `lazrs` (LAZ-Dekompression, reines
Python), `pyproj` (WGS84<->UTM33-Transformation).

**Neues Skript `scripts/elevation_model.py`:** liest alle Kacheln, filtert
Bodenpunkte (LAS-Klasse 2), rastert auf gemeinsames 1m-Gitter (Mittelwert/
Zelle), cached als `data/elevation/dgm_grid.npz` (9000x4000 Zellen, 30%
Abdeckung der Bounding Box - erwartungsgemäß, da die Kacheln gezielt
einzelne Passagen abdecken, kein zusammenhängendes Gebiet). Stellt
`ElevationModel` bereit mit `get_elevation(e, n)` (UTM33, bilinear
interpoliert), `get_elevation_latlon(lat, lon)` (WGS84, inkl.
Koordinatentransformation) für die Nutzung durch andere Skripte (z.B.
Steigungskorrektur, spätere Streckensimulation - noch nicht umgesetzt,
Modul ist bewusst allgemein gehalten). Aufruf zum (Neu-)Aufbau:
`.venv/bin/python scripts/elevation_model.py --rebuild`.

**Plausibilitätscheck (im Skript integriert) gegen geloggte GPS-Höhe**
(Kanal `Höhe` im Datalake, 3285 Punkte aus 10 Logs innerhalb der
Kachelabdeckung): GPS-Höhe liegt systematisch **~38,2m ueber** der
DGM-Höhe (Median), Streuung nur ±2,2m. Interpretiert als bekannter
geodätischer Effekt, kein Fehler: Handy-GPS meldet vermutlich
**ellipsoidische Höhe (WGS84)**, das ALS-DGM ist **orthometrische Höhe
(DHHN2016)** - die Differenz entspricht der für die Region typischen
Geoidundulation (~40m). Die geringe Streuung NACH Abzug dieses
Konstant-Offsets bestätigt eine gute räumliche Passung von DGM und
gefahrener Strecke. **Für Höhenänderungen/Steigungen entlang der Strecke
ist das DGM deutlich verlässlicher als die geloggte GPS-Höhe** (Phone-GPS-
Höhe ist bekannt verrauscht) - bei Bedarf spätere Analysen auf DGM-Werte
stützen, GPS-Höhe nur als groben Vergleich nutzen.

**NACHTRAG 29.08.2026 — Brücken-Problem geklärt und gelöst.**

Nutzer-Arbeitshypothese war: die Höhendaten erfassen die Fahrbahn OBEN auf
der Brücke. **Empirisch widerlegt.** Test an echten Brücken (Rohpunktwolke,
nicht nur das gemittelte Gitter):

- An einer Bahnbrücke mit klarer Geländestufe zeigen die als "Boden"
  (Klasse 2) klassifizierten Punkte im Brückenbereich ZWEI getrennte
  Höhen-Cluster (~44,7m Umgebung/Damm vs. ~33,8m Talsohle darunter, Sprung
  über nur ~70m - physikalisch unmöglich als Brückengefälle). Die
  Boden-Klassifizierung folgt dem GELÄNDE UNTER der Brücke, nicht der
  Fahrbahnoberkante. Direkt über der Brücke selbst meist gar keine
  Boden-Punkte (Lücke im Gitter), da die Fahrbahn als künstliches Bauwerk
  aus der Boden-Klasse ausgeschlossen wird.
- Relevanzprüfung gegen die echten Logs: die A111/A10-Anschlussstelle
  (Berlin-Reinickendorf-Bereich) mit Brücken-/Rampenbauwerk wird in 9 von
  21 Logs tatsächlich befahren (GPS-Spur bis auf 8,1m an die
  Brückengeometrie). Dort kleinerer Effekt (kein tiefes Tal), aber
  trotzdem grossteils Lücken (NaN) im Höhenprofil direkt über der Rampe.

**Lösung (Nutzerentscheidung): automatische Brückenerkennung + Interpolation.**
`scripts/elevation_model.py` erweitert:
- `fetch_osm_bridges()`/`build_bridge_cache()`: lädt befahrbare Brücken
  (`highway`+`bridge`=*) über die Overpass-API für die Bounding Box des
  DGM-Gitters, cached als `data/elevation/osm_bridges.json` (aktuell 53
  Brücken-Wege). Wird automatisch bei `--rebuild` mit aufgebaut.
- Neue Methode `ElevationModel.get_elevation_along_track(e, n)`: markiert
  Punkte im 15m-Puffer (`BRIDGE_BUFFER_M`) um eine OSM-Brücke sowie normale
  Datenlücken, interpoliert linear nach zurückgelegter Strecke zwischen
  den nächsten gültigen Nachbarpunkten (kein Extrapolieren an den
  Trajektorien-Rändern), gibt zusätzlich eine `is_interpoliert`-Maske
  zurück. **Für Höhenprofile entlang einer Fahrt ist diese Funktion zu
  verwenden, NICHT `get_elevation()` direkt** (liefert an Brücken sonst
  Lücken oder falsche, zu tiefe Werte) - im Modul-Docstring so vermerkt.
- End-to-End getestet an der A111-Rampe mit echten Log-Koordinaten
  (2026-08-27 170339): rohe Werte an 3 von 4 Punkten NaN, korrigiertes
  Profil glatt und plausibel (42.71 -> 42.04 -> 41.55 -> 41.05 m).

**NACHTRAG 29.08.2026 — zwei offene Lücken bei der Anschlussstelle Stolpe
gefunden (Nutzer hat per Kartenausschnitt nachgefragt, ob Unter-/
Überführungen dort erfasst sind).**

Nutzer fuhr per Screenshot fort: A111 führt an der Anschlussstelle Stolpe
(Ausfahrt 2b) sowie an den Rampen zum Rasthof Stolper Heide über/unter
weitere Straßen. Prüfung ergab **zwei getrennte, beide noch offene
Probleme** - relevant, da **8 von 21 Logs** die Anschlussstelle Stolpe
tatsächlich befahren (GPS-Punkte bis auf 274m an das geschätzte
Interchange-Zentrum E=380900/N=5834800 heran):

1. **Echte Kachel-/Datenlücke (kein Brücken-Problem):** in `höhendaten/`
   fehlen die Kacheln **`33380-5834`, `33380-5835`, `33381-5833`** - genau
   im Bereich der Anschlussstelle/des Rasthofs. Dort existieren aktuell
   GAR KEINE ALS-Rohdaten (weder Boden- noch sonstige Punkte), unabhängig
   von der Brücken-Logik. **Nutzer laedt diese 3 Kacheln bereits nach**
   (von https://data.geobasis-bb.de/geobasis/daten/als/laz/, siehe
   Abschnitt "Quelle für weitere Kacheln" oben) - Downloads liefen beim
   Verfassen dieser Notiz noch, Ergebnis steht noch aus.
2. **Lücke in der automatischen OSM-Brücken-Erkennung:** im
   `osm_bridges.json`-Cache sind ALLE Brücken mit `ref=A 111` auf der
   HAUPTFAHRBAHN (highway=motorway, nicht -link) ausschließlich bei der
   weiter nördlich gelegenen A111/A10-Anschlussstelle (Reinickendorf-
   Bereich, N≈5837300-5840960) - KEINE bei Stolpe (N≈5834800). Nur zwei
   RAMPEN dort sind als Brücke getaggt (`motorway_link`, OSM-IDs
   23391758 und 23391759). Falls die Hauptfahrbahn an der Anschlussstelle
   Stolpe tatsächlich über eine Querstraße führt (im Screenshot als
   Kreuzungsbauwerk bei "2b"/Hennigsdorfer Chaussee erkennbar), fehlt
   dafür in OpenStreetMap ein `bridge`-Tag auf dem Hauptfahrbahn-Way -
   unsere automatische Erkennung (`fetch_osm_bridges`, sucht
   `way["highway"]["bridge"]`) würde diese Stelle daher NICHT erkennen
   und `get_elevation_along_track()` könnte dort einen falschen
   Höhenwert statt einer sauberen Interpolation liefern.

**Nächster Schritt, sobald die 3 Kacheln vorliegen:**
- `höhendaten/` ergänzen, `python scripts/elevation_model.py --rebuild`
  (baut DGM-Gitter UND OSM-Brücken-Cache neu auf).
- Dann gezielt pruefen, ob an der Stolpe-Anschlussstelle (bei der
  Hauptfahrbahn-Kreuzung) im ROHEN Punktwolken-Profil ein aehnlicher
  Bodensprung wie beim Bahnbruecken-Testfall (siehe oben, ~11m Sprung)
  auftritt. Falls ja: die betroffene Stelle fehlt in OSM und muss der
  Bruecken-Liste manuell hinzugefuegt werden (z.B. als zusaetzlicher
  Eintrag in `data/elevation/osm_bridges.json` oder ueber eine
  projektspezifische Ergaenzungsliste im Skript), da sich nicht
  automatisch auf vollstaendiges OSM-Tagging verlassen werden kann.

**NACHTRAG 29.08.2026 — vollstaendige Kachel-Abdeckung ueber ALLE Logs
ermittelt, Speicherstruktur auf kachelbasiert umgestellt, neue Datenluecke
(Berlin) gefunden.**

Nutzer-Auftrag: alle Logs durchsuchen (nicht nur B96/Germendorf) und
fehlende Kacheln nachladen, danach eine erweiterbare, performante
Speicherstruktur bauen.

**Ergebnis der Log-Analyse:** die "ueblichen" Fahrten sind KEIN Ausreisser-
Einzeltrip, sondern eine wiederkehrende grosse Schleife ueber ~30x25km
(E 360-389 km, N 5821-5850 km) - B96/Germendorf ist nur ein Teilstueck
davon. Insgesamt **101 Kacheln** werden gebraucht, um die GPS-Spuren aller
21 Logs mit gueltigen Koordinaten (98.251 Punkte) abzudecken.

**Download-Status:** 74 von 101 Kacheln erfolgreich geladen (Brandenburg-
Quelle, siehe oben). **27 Kacheln liefern eine 404-Fehlerseite statt
Daten** (alle exakt 876 Byte HTML statt ZIP) - geografisch geprueft: lat
52.53-52.62, lon 13.25-13.37, das liegt in **BERLIN** (Nordost-Bereich,
etwa Pankow/Weissensee/Marzahn-Hellersdorf), nicht in Brandenburg. Die
LGB-Quelle deckt nur Brandenburg ab, Berlin ist eigenstaendig.
**Berlin hat ein eigenes, ebenfalls offenes ALS/DGM-Angebot** (bestaetigt
per Websuche): Berlin Geoportal (gdi.berlin.de), gleiches CRS EPSG:25833,
DGM1/DOM1 seit Ende 2021 frei verfuegbar, Punktdichte 5P/m² (aktuell) bzw.
1P/m² (historisch 2008-2012), ABER **andere Kachelgroesse (2x2km statt
1x1km)** und vermutlich ein anderer Download-Mechanismus (Geoportal/
FIS-Broker statt flacher Verzeichnis-Index) - noch NICHT integriert,
braucht eigene Recherche zur genauen Download-URL/Struktur, wenn
gewuenscht. Die 27 Fehlerseiten wurden aus `höhendaten/` entfernt (waren
keine echten Kacheln).
Kleiner Hinweis am Rande: eine vom Nutzer manuell angestossene Kachel
(`33380-5857`) taucht in keinem Log auf - vermutlich Zahlendreher, kein
Blocker.

**Neue Speicherstruktur (kachelbasiert statt ein grosses dichtes Gitter):**
`scripts/elevation_model.py` grundlegend umgebaut:
- Jede Kachel wird EINZELN zu einem 1000x1000-Gitter gerastert und als
  eigene Datei `data/elevation/tiles/<e_km>_<n_km>.npz` gespeichert (statt
  einem gemeinsamen dichten Array ueber die komplette Bounding Box - waere
  bei 101 verstreuten Kacheln unbrauchbar gross geworden, siehe
  Performance-Diskussion oben).
- `build_all_tiles()`: rein additiv/inkrementell - baut nur Kacheln, die
  noch nicht in `tiles/` liegen. Neue Kachel-ZIP dazulegen + `--rebuild`
  reicht, kein Neuaufbau bestehender Kacheln.
- Fehlertolerant: unvollstaendige/beschaedigte ZIP-Dateien (z.B. noch
  laufender Download oder wie hier eine 404-Seite) werden uebersprungen
  und geloggt statt das ganze Skript abzubrechen.
- `ElevationModel` laedt Kacheln jetzt lazy on-demand mit LRU-Cache
  (`tile_cache_size`, Standard 64 Kacheln ~256MB) statt beim Start alles
  ins RAM zu laden - Init jetzt <1ms statt ~0.8s vorher, RAM skaliert mit
  tatsaechlich abgefragten statt allen vorhandenen Kacheln.
- Bilineare Interpolation jetzt pro Kachel (an Kachel-Raendern wird auf
  die naechste Zelle INNERHALB der Kachel geklemmt statt echter
  kachel-uebergreifender Interpolation - Fehler <1m, vernachlaessigbar).
- Oeffentliche API (`get_elevation`, `get_elevation_latlon`,
  `get_elevation_along_track`, Bruecken-Handling) unveraendert - end-to-end
  gegen die alte Implementierung verifiziert (identisches Ergebnis am
  bekannten A111-Bruecken-Testfall).
- Alter Cache `data/elevation/dgm_grid.npz` entfernt (durch `tiles/`
  ersetzt).

**ABSCHLUSS Downloads (29.08.2026, 19:xx Uhr):** 76 von 101 benoetigten
Brandenburg-Kacheln erfolgreich geladen und in `data/elevation/tiles/`
eingebaut (210MB verarbeitete Gitter aus 7,2GB Rohdaten in `höhendaten/`).
Bruecken-Cache final ueber alle 76 Kacheln neu aufgebaut: **209 befahrbare
Bruecken-Wege** (vorher 53 bei nur 15 Kacheln). Init von `ElevationModel`
bei voller Groesse weiterhin 2ms (bestaetigt: Lazy-Loading skaliert wie
gewollt).

**Finaler Plausibilitaetscheck ueber alle Logs:** 71.235 von 98.251
gueltigen GPS-Punkten (72,5%, vorher nur 3,3% mit den ersten 11 Kacheln)
liegen jetzt in der Kachelabdeckung, 20 von 21 Logs betroffen (nur ein Log
faellt komplett in die Berlin-Luecke). Median-Differenz GPS-Hoehe minus
DGM-Hoehe weiterhin stabil bei ~40,8m (vorher 38,2m bei kleinerer
Stichprobe) mit geringer Streuung (±2,9m trotz 6x groesserer, geografisch
verteilterer Stichprobe) - bestaetigt den vermuteten Ellipsoid/
Orthometrisch-Versatz (siehe oben) und die raeumliche Konsistenz des
gesamten Datensatzes.

3 Kacheln (`33380-5832`, `33380-5838`, `33381-5833`) haetten laut
Nutzer-Angabe manuell nachgeladen werden sollen, sind aber noch nicht in
`höhendaten/` angekommen (Stand dieser Notiz) - bei Gelegenheit
nachpruefen/nachlegen + `--rebuild`.

OFFEN:
- Berlin-Luecke (27 Kacheln, siehe oben) schliessen, falls gewuenscht -
  eigene Recherche zur Berlin-Geoportal-Download-URL/Kachelschema (2x2km,
  anderer Mechanismus als Brandenburgs flacher Verzeichnis-Index) noetig.
- Die 3 oben genannten Kacheln nachpruefen, sobald verfuegbar.
- konkrete fachliche Anwendung (Steigungskorrektur fuer a_long im
  Vergleich mit dem Antriebsstrangmodell, spaetere Streckensimulation)
  weiterhin offen, Modul jetzt aber vollstaendig fuer den Massstab
  vorbereitet.

**Quelle für weitere Kacheln:** https://data.geobasis-bb.de/geobasis/daten/als/laz/
- Offener, flacher Verzeichnis-Index, ~500+ Kacheln für ganz Brandenburg,
  gleiches Namensschema (`als_<E_km>-<N_km>.zip`) wie die bereits
  vorhandenen 11. Lizenz: Data Lizenz Deutschland - Namensnennung 2.0.
- Bei Bedarf (neue Logs/Passagen außerhalb der aktuellen Abdeckung):
  benötigten Kachelnamen aus UTM33-Koordinaten ableiten (E/N auf km
  abrunden, Format wie bei den Bestandskacheln, z.B. E=378500,
  N=5839200 -> `als_33378-5839.zip`), Datei von obiger URL laden und
  nach `höhendaten/` legen, dann `elevation_model.py --rebuild`.

## Bereifung (NEU, 30.08.2026)

**Nankang NS-R2, 205/40/R17** (semi-slick Strecken-/Trackday-Reifen,
Nutzerangabe). Cross-Check ueber die Reifengroesse: statischer Radius aus
Breite/Seitenverhaeltnis/Felge = 82,0mm Seitenwand + 431,8mm Felgendurchmesser
=> **0,2979 m** - passt sehr gut zu den im Modell verwendeten Werten
(r_dyn=0,2985m in `drivetrain_model_validation.py`, r_ref=0,2997m im
externen Dokument, Abweichung jeweils nur wenige mm) - unabhaengige
Bestaetigung der Radradius-Annahme.

Relevant fuer die offene Kurvengeschwindigkeits-/Quergrip-Frage (siehe
"Naechste Schritte" Diskussion 30.08.2026): ein Semi-Slick wie der NS-R2
hat deutlich hoehere Grenz-Querbeschleunigung als ein normaler Strassenreifen
(grobe Literatur-Einordnung dieser Reifenklasse: oft 1,0-1,3g im Trockenen,
je nach Fahrbahn/Temperatur/Reifenzustand) - falls eine grobe, literaturbasierte
Kurvengeschwindigkeitsgrenze (Plan-Option 2/4) umgesetzt wird, sollte sie auf
dieser Reifenklasse basieren, NICHT auf generischen Strassenreifen-Werten wie
bisher pauschal angenommen. Reifenzustand (Alter/Profiltiefe) und Fahrbahn-
temperatur zum Zeitpunkt der Fahrten sind nicht dokumentiert - bei Bedarf
beim Nutzer nachfragen, bevor ein konkreter mu-Wert festgelegt wird.

**Reifenzustand/Betrieb (Nutzerangabe, 30.08.2026):**
- DOT-Alter: 2 Jahre.
- Profiltiefe: ca. 4mm.
- Kaltdruck: 1,8-1,85 bar, pendelt sich im Betrieb auf 2,0-2,1 bar ein.
  Ueber 2,1 bar wird nachjustiert, da der Grip in Kurven dann spuerbar
  nachlaesst.
- Cross-Check gegen die geloggten `TirePressureWheel1-4`-Kanaele (8 Logs):
  Mittelwerte 189-202 kPa (1,89-2,02 bar), Maxima 211-220 kPa (2,11-2,20 bar)
  - deckt sich gut mit der beschriebenen Praxis (vereinzelt leicht ueber
  2,1 bar, bevor nachjustiert wird).
- Fahrbahntemperatur zu den einzelnen Fahrten weiterhin nicht dokumentiert.

## Fahrzeuggewicht

**Leergewicht (ohne Fahrer, ohne Benzin): 1073 kg.** Das im externen
Fahrleistungsmodell verwendete Gesamtgewicht (1180.705 kg, siehe
"Cross-Validierung" oben) ist demnach ein spezifischer Beladungszustand
(Fahrer+Tank) und NICHT identisch mit dem Leergewicht.

**WICHTIG fuer neue Logs: bei Eintreffen eines neuen Logs (egal ob
automatisch per Drive-Ueberwachung oder manuell nachgereicht) beim
Nutzer nach dem tatsaechlichen Gesamtgewicht bei dieser Fahrt fragen**
(Fahrer + Tankfuellstand/Zuladung), bevor gewichtsabhaengige Berechnungen
(z.B. `drivetrain_model_validation.py`, Beschleunigungsvergleiche) mit
diesem Log durchgefuehrt werden — Gewicht schwankt je nach Fahrer/
Tankstand und ist nicht automatisch aus den Logs ablesbar.

## 0-Vmax Fahrleistungssimulation (NEU, 29.08.2026)

Neues Skript `scripts/performance_simulation.py` - Nutzeranfrage: "haben
wir ein Modell um einen Vollgas-Run zu simulieren, 0 bis Vmax?". Baut
NICHT auf einer neuen Physik auf, sondern integriert das bereits in
`drivetrain_model_validation.py` validierte Beschleunigungsmodell
(Volllast-Drehmomentkurve, Getriebe-/Achsuebersetzung, CdA, Crr, eta,
Masse - Werte importiert, nicht dupliziert) ueber die Zeit, inkl.
Schaltlogik (optimaler Schaltpunkt = naechster Gang beschleunigt
staerker, mit Redline-Sicherheitsnetz bei 7500 U/min) und den
gangspezifischen ATTACK-Zugkraftunterbrechungen aus dem externen
Dokument (0.15/0.15/0.17/0.23/0.25s).

Rechnet zwei Szenarien: "raw" (reines Modell) und "bias-korrigiert"
(Antriebskraft skaliert mit dem in `drivetrain_model_validation.py`
gemessenen Median-Verhaeltnis gemessen/Modell = 0.92, aus 44 echten
Volllast-Segmenten).

Erste Ergebnisse:
- raw: 0-100 5.80s, 0-200 24.95s, Vmax 231.7 km/h
- bias-korrigiert: 0-100 6.31s, 0-200 28.46s, Vmax 222.8 km/h

Bemerkenswert: die bias-korrigierte 0-100-Zeit (6.31s) liegt sehr nah
an der im externen Dokument genannten historischen Simulation (6.29s,
aus separatem Excel-Modell, nicht als Kalibrierziel gedacht) - gute
Plausibilisierung, auch wenn methodisch unabhaengig entstanden.

BEKANNTE EINSCHRAENKUNG (bewusst nicht eingebaut): kein Traktions-/
Launch-Modell (Reifenhaftung bei niedriger Geschwindigkeit in Gang 1).
Das externe Dokument nennt einen historischen Launch-Wert (mu_eff=0.88,
Traktionsfaktor Gang 1 = 0.90, mittlere Launch-Beschleunigung 5.54 m/s²)
explizit als "historische Evidenz, nicht aus der aktuellen IMU-Methode
neu bestaetigt" - um Diagnose- und Simulationslogik nicht zu vermischen,
NICHT eingebaut. 0-100-Zeit dadurch ggf. leicht optimistisch.

Outputs: `results/performance_simulation.png` (v-t-Kurven beide
Szenarien mit Schaltmarkern), `results/performance_simulation_summary.json`
(Kennzahlen + Schaltpunkte), `results/performance_simulation_raw.csv` /
`_bias-korrigiert.csv` (volle Zeitreihen).

Aufruf: `.venv/bin/python scripts/performance_simulation.py`

OFFEN: kein Vergleich gegen echte volle 0-Vmax-Fahrten (die realen Logs
enthalten keine durchgehende Vollgasfahrt von 0 bis Vmax ueber alle
Gaenge, nur einzelne Volllast-Segmente) - Validierung bleibt indirekt
ueber die bereits geprueften Einzelsegmente.

## Gang-6-/Vmax-Validierung mit Gefaellekorrektur (NEU, 29.08.2026)

Neues Skript `scripts/top_speed_validation.py` - Nutzeranfrage: "suche in
den Logs nach Situationen, bei denen wir im 6. Gang bis Vmax fahren,
validiere den Bereich im Modell, beachte ggf. das Gefaelle." Anders als
der bestehende Volllast-Check (kurze Segmente, alle Gaenge, Gang 6 dort
nur n=3) sucht dieses Skript gezielt LANGE Gang-6-WOT-Phasen (>=3s,
muss mind. einmal 170 km/h erreichen), ohne die Anforderung "Geschwindigkeit
steigt monoton" (fuer Vmax-Naehe irrelevant). Gemessene Beschleunigung
per linearer Regression von VehicleSpeed(t) ueber das ganze Segment
(robuster als Endpunkt-Differenz bei kleinen Beschleunigungen).

Steigungskorrektur nutzt das bestehende DGM (`elevation_model.py`,
bruecken-sicheres `get_elevation_along_track`): GPS-Fixe im Segment
(gefiltert auf `Horz Genauigkeit` <=20m), mittlere Steigung aus
Hoehenaenderung/GPS-Strecke, als Gravitationsterm
`a_gravity = -g*grade_frac` zur Modellbeschleunigung addiert.

**Ergebnis: 6 Segmente in 3 Logs gefunden** (2026-08-21 160418: 2x,
2026-08-21 211326: 3x, 2026-08-26 154244: 1x), Dauer 7-24s, Tempo 135-201
km/h, alle innerhalb der DGM-Kachelabdeckung (Steigung -1.36% bis +0.89%).
**Kein Segment zeigt tatsaechlich Stillstand der Beschleunigung (echtes
Vmax/Plateau)** - alle noch mit +0.46 bis +0.90 m/s² im Bereich 135-201
km/h unterwegs, die Logs enthalten also keine sustained Top-Speed-Phase
nahe des geschaetzten Vmax (~215-225 km/h bias-korrigiert). Modell bleibt
damit indirekt validiert (ueber die Beschleunigungsrate in diesem
Geschwindigkeitsbereich), Vmax selbst weiterhin nicht direkt durch einen
Plateau-Messwert bestaetigt.

Bias-korrigiertes Modell trifft die gemessene Beschleunigung in diesem
Bereich gut (RMSE ohne Gefaellekorrektur 0.195 m/s², **mit
Gefaellekorrektur 0.164 m/s² - 16% Verbesserung**). Bei staerkerem
Gefaelle (-1.36% beim 211326-Segment) ist der Effekt am deutlichsten:
Modell ohne Korrektur unterschaetzt dort die Beschleunigung deutlich
(0.481 vs. gemessen 0.844 m/s²), mit Korrektur naeher dran (0.615 m/s²).
Grade-adjustierte Vmax-Schaetzungen liegen je nach Segment zwischen 215.9
und 232.9 km/h (bias-korrigiert) - Streuung spiegelt die
Steigungsabhaengigkeit wider, nicht Modellunsicherheit.

Outputs: `results/top_speed_validation.png` (Streudiagramm Modell vs.
Messung, mit/ohne Gefaellekorrektur), `results/top_speed_validation_summary.json`
(alle Segmente inkl. Steigung, Vmax-Schaetzungen raw+bias-korrigiert).

Aufruf: `.venv/bin/python scripts/top_speed_validation.py`

OFFEN: keine echten Plateau-Segmente vorhanden, um Vmax selbst direkt zu
pruefen - dafuer waere eine laengere Autobahn-Vollgasfahrt noetig, bei der
die Geschwindigkeit ueber mehrere Sekunden nicht mehr steigt.

## Echte Vmax-Plateaus gefunden - 08.08.2026-Logs (NEU, 30.08.2026)

Nutzer-Vermutung: "in den Logs vom 08.08.2026 waren Vmax-Fahrten dabei"
- bestaetigt. Die 4 Logs dieses Tages (`CSVLog_20260808_142621/145611/
214117/232259`) gehoeren zum kurzen CSVLog_*-Format (nur 7 Kanaele:
BFP_PRE_MZ/Breite/ETC_ACT/EngineRPM/Laenge/TM_GEST/VehicleSpeed - KEIN
APP, KEIN AFR_MZ) und wurden deshalb vom bisherigen `top_speed_validation.py`
komplett uebersprungen (WOT-Erkennung brauchte bisher APP oder AFR_MZ).

**Fix:** `top_speed_validation.py` um dritten WOT-Fallback "ETC_only"
erweitert (ETC_ACT>=85°, strenger als der 80°-Schwellwert des
ETC+Lambda-Fallbacks, da hier keine Lambda-Bestaetigung moeglich ist -
Segmente klar als "Diagnosewert, nicht unabhaengig bestaetigt"
gekennzeichnet, gemaess bestehender Nutzer-Vorgabe "ETC allein ist kein
verlaesslicher WOT-Nachweis"). Damit von 6 auf **68 Segmente in 13 Logs**
(vorher nur Logs mit APP/AFR_MZ).

**Zwei echte Vmax-Plateaus gefunden** (Beschleunigung ueber viele Sekunden
praktisch null, nicht nur ein weiteres Beschleunigungssegment):
- `CSVLog_20260808_145611`, t=875-922s (**47s**), v=226-236 km/h,
  a_gemessen=+0.037 m/s² (praktisch flach).
- `CSVLog_20260808_214117`, t=861-954s (**93s!**), v=202-230 km/h,
  a_gemessen=+0.052 m/s².

Beide gegengeprueft: ETC_ACT=86° (voll offen, exakt der dokumentierte
ETC_open-Wert) durchgehend, TM_GEST=6, EngineRPM 5900-6050 (mitten im
gut abgesicherten Drehmomentkurven-Bereich, keine Randextrapolation),
danach klarer Gaswegnahme-Abfall (ETC->~10-11°) am Ende - eindeutig ein
gezielter Vmax-Testlauf, kein Zufallsbefund. Zusaetzlich per GPS-Positions-
differenzierung gegengeprueft (unabhaengig von OBD): mittlere GPS-Speed
229.3 bzw. 219.9 km/h vs. OBD-Mittel 232.5 bzw. 224.0 km/h - im Rahmen
des erwarteten 1Hz-GPS-Rauschens konsistent, kein Hinweis auf OBD-
Messfehler/Artefakt.

**Wichtiger, ungeloester Befund:** diese sustained 226-236 km/h liegen
UEBER dem RAW-Modell-Vmax (231.7 km/h flach, aus `performance_simulation.py`)
und deutlich ueber dem bias-korrigierten Vmax (~222-223 km/h) - also
GENAU ENTGEGENGESETZT zum bekannten ~8%-Bias aus den mittleren
Geschwindigkeitsbereichen (dort ueberschaetzt das Modell die Beschleunigung).
Der pauschale Bias-Korrekturfaktor 0.92 extrapoliert demnach NICHT
zuverlaessig in den extremen Vmax-Bereich (>220 km/h) - moeglicherweise
skaliert der zugrundeliegende Fehler (CdA/eta/Drehmomentkurve) nicht
gleichfoermig mit v². OFFENER PUNKT, nicht weiter aufgeloest.

**Einschraenkung:** beide Plateaus liegen GENAU in der bekannten
Berlin-DGM-Luecke (145611: E382-385/N5839-5840, Pankow/Weissensee-Bereich;
214117: E395-400/N5830-5832, weiter oestlich Richtung Marzahn-Hellersdorf/
Kaulsdorf) - keine Steigungskorrektur moeglich, ein Gefaelle-Beitrag zur
hohen Geschwindigkeit kann NICHT ausgeschlossen werden. Bei 47s bzw. 93s
Dauer ueber mehrere Kilometer waere ein einzelnes, gleichmaessiges Gefaelle
ueber die GESAMTE Strecke zwar möglich aber nicht der einzig plausible
Erklaerungsansatz - bleibt offen, haengt am bekannten offenen Punkt
"Berlin-Luecke schliessen" (siehe Hoehendaten-Abschnitt oben).

Weitere Beobachtung: `CSVLog_20260731_151724` allein enthaelt 24 der 68
Segmente - offenbar eine dedizierte, laengere Autobahn-Session mit
wiederholten Volllastphasen bei 180-230 km/h (keine DGM-Abdeckung dort
auch, gleiche Einschraenkung).

Outputs: `results/top_speed_validation_summary.json` (jetzt 68 statt 6
Segmente), `results/top_speed_20260808_plateaus.png` (v(t) + ETC_ACT(t)
fuer die zwei Plateau-Logs, Ad-hoc-Plot, nicht Teil eines Skripts).

## Nachtrag: Gefaellekorrektur der 08.08.2026-Plateaus + wichtiger Bias-Befund bei Vmax (30.08.2026)

Nutzer-Nachfrage: "schau nochmal ins Webverzeichnis, ob es fuer die Bereiche
wirklich keine Kacheln gibt" (Zweifel an der vorherigen "Berlin-Luecke"-
Einschaetzung fuer die beiden Vmax-Plateau-Logs). **Berechtigter Zweifel:**
direkte HTTP-Pruefung (curl -I) gegen `data.geobasis-bb.de` zeigte, dass
**9 von 13 fuer die beiden Plateaus benoetigten Kacheln tatsaechlich
existieren** und nur schlicht noch nicht heruntergeladen waren - nur 4
Kacheln (`33395-5832`, `33396-5831`, `33396-5832`, `33397-5831`, echtes
Berlin-Gebiet) sind tatsaechlich nicht vorhanden. Die vorherige pauschale
Einschaetzung "beide Plateaus liegen in der Berlin-Luecke" war also nur
fuer einen Teil zutreffend.

Alle 9 verfuegbaren Kacheln nachgeladen (parallele Downloads noetig, sehr
langsame Verbindung zum LGB-Server an diesem Abend, ~1-2 Stunden fuer
~640MB), `elevation_model.py --rebuild` gelaufen (jetzt 88 statt 79
Kacheln, 618 statt 209 Bruecken-Wege), `top_speed_validation.py` erneut
gelaufen: **18 statt 13 Segmente jetzt mit Gefaellekorrektur** (RMSE
0.161 statt 0.177 m/s², 9% Verbesserung).

**Beide 08.08.2026-Plateaus jetzt (teilweise) gefaellekorrigiert:**
- `CSVLog_20260808_145611`, t=875-922s (47s, 226-236 km/h): Gefaelle
  -0.42% (leicht abschuessig). Gemessen +0.037 m/s².
- `CSVLog_20260808_214117`, t=861-954s (93s, 202-230 km/h): Gefaelle
  +0.11% (praktisch eben). Gemessen +0.052 m/s².
  (Einzelne Teilabschnitte dieses langen Laufs, z.B. t=660-701s, liegen
  weiterhin in der echten Berlin-Restluecke - "unbekannt".)

**WICHTIGER, UEBERGREIFENDER BEFUND:** Bei beiden Plateaus (und
systematisch ueber alle 33 Segmente mit v_max>=215 km/h) trifft das
**RAW-Modell (Bias-Faktor 1.0, KEINE Korrektur) die Realitaet deutlich
besser** als das bias-korrigierte Modell (Faktor 0.92):
- RAW: mittlere Abweichung gemessen-Modell nur -0.018 m/s², RMSE 0.083 m/s².
- Bias-korrigiert (0.92): mittlere Abweichung +0.101 m/s² (Modell
  UNTERSCHAETZT jetzt systematisch), RMSE 0.130 m/s² - schlechter als roh!

**Der 8-9%-Bias-Korrekturfaktor aus den mittleren Geschwindigkeitsbereichen
(130-200 km/h, `drivetrain_model_validation.py`) extrapoliert NICHT in
den Vmax-Bereich (>215 km/h) - dort ist das unkorrigierte Modell die
bessere Vorhersage.** Wahrscheinliche Erklaerung: der zugrunde liegende
Fehler (vermutlich CdA und/oder eta, siehe Cross-Validierungs-Abschnitt
oben) skaliert nicht gleichfoermig mit v² ueber den gesamten
Geschwindigkeitsbereich - ein einzelner globaler Korrekturfaktor ist also
eine Vereinfachung, die im Hochgeschwindigkeitsbereich nicht mehr passt.
**Konsequenz fuer `performance_simulation.py`:** die dortige
"bias-korrigiert"-Kurve ist im Bereich nahe Vmax vermutlich zu
pessimistisch - die "raw"-Kurve duerfte dort naeher an der Realitaet
liegen. Nicht weiter aufgeloest (kein geschwindigkeitsabhaengiger
Korrekturfaktor implementiert), aber wichtiger Caveat fuer jede
Vmax-Aussage aus dem Modell.

**Nebenrecherche: gibt es ALS-Daten auch fuer Berlin?** Ja, aber anders
organisiert. Offiziell dokumentiert (fbinter.stadt-berlin.de/fb_daten/
beschreibung/dgm1.html): DGM1, XYZ-Format (nicht LAZ-Punktwolke wie
Brandenburg), 2x2km-Kacheln, EPSG:25833, Hoehenbezug DHHN2016 (gleiches
System wie Brandenburg - kompatibel). Der dokumentierte "Downloaddienst
(Atom)" liess sich per automatisierter Suche NICHT auffinden (mehrere
plausible URLs probiert, alle 404, auch der interaktive Karten-Viewer
gdi.berlin.de/view/dgm1 zeigt keinen offensichtlichen Bulk-Download-Button).
**Gefunden und live getestet: WMS-Dienst
`https://gdi.berlin.de/services/wms/dgm1` (Layer `c_dgm1`)
mit funktionierender GetFeatureInfo-Abfrage** - liefert echte Hoehenwerte
per Einzelpunkt-Abfrage (getestet: 48.04m bei E=395500/N=5830500, mitten
in der bekannten Luecke). Waere als Live-Fallback fuer einzelne
GPS-Punkte in der Berlin-Luecke nutzbar (kein Bulk-Download noetig, aber
Netzwerkaufruf pro Punkt/Batch statt lokaler Daten) - NICHT implementiert,
nur als moegliche Option dokumentiert, falls die verbleibende
Rest-Luecke (4 Kacheln um E395-397/N5831-5832) spaeter geschlossen werden
soll.

Outputs: `results/top_speed_validation_summary.json`/`.png` aktualisiert
(68 Segmente, 18 mit Gefaellekorrektur).

## Berlin-Hoehendaten-Fallback implementiert (30.08.2026)

Nutzer-Auftrag: "nutze zukuenftig, wenn noetig, die Moeglichkeit auch
Hoehendaten aus Berlin abzufragen. speicher Abfragen aus Berlin ab und
pruefe vor Abfragen, ob Daten fuer die Koordinaten schon im Speicher
sind." Umgesetzt in `scripts/elevation_model.py`:

- Neue Funktion `query_berlin_wms(e, n)`: Live-GetFeatureInfo-Abfrage
  gegen `https://gdi.berlin.de/services/wms/dgm1` (Layer `c_dgm1`,
  siehe Nebenrecherche oben) fuer einen einzelnen UTM33-Punkt. Faengt
  Netzwerkfehler/Timeouts ab (liefert NaN statt Absturz).
- Neuer persistenter Cache `data/elevation/berlin_wms_cache.json`
  (Key: auf Meter gerundete "E,N"-Koordinate). **Vor jeder Live-Abfrage
  wird zuerst der Cache geprueft** - auch NaN-Ergebnisse (Punkt liegt
  auch ausserhalb der Berliner Abdeckung) werden gecacht, um sinnlose
  wiederholte Abfragen dafuer zu vermeiden.
- Automatisch eingebunden in `ElevationModel.get_elevation()`: fuer
  jeden Punkt, der nach der lokalen Kachel-Abfrage NaN bleibt, wird
  (innerhalb eines groben Sicherheitsrahmens um Berlin/Umgebung,
  `BERLIN_WMS_BBOX_E/N`) automatisch der Berlin-Fallback versucht - keine
  Aenderung an aufrufendem Code noetig, `get_elevation_along_track()`
  profitiert automatisch mit (Bruecken-Handling bleibt unveraendert
  wirksam).

Getestet: Live-Abfrage an einem bekannten Luecken-Punkt (E=395500,
N=5830500) liefert 48.06m (0.23s), zweite Abfrage aus Cache (0.000s,
persistiert ueber Prozessgrenzen). `top_speed_validation.py` erneut
gelaufen: **20 statt 18 Segmente jetzt mit Gefaellekorrektur** (RMSE
0.158 statt 0.161 m/s², kleine weitere Verbesserung). Cache enthaelt
nach diesem Lauf 199 abgefragte Punkte, davon 81 mit echtem Berlin-
Hoehenwert (Rest NaN - liegt ausserhalb auch der Berliner Abdeckung,
z.B. andere, noch unbekannte Brandenburg-Luecken wie die Kacheln um
E387-390/N5838 in dieser Route, die weder lokal noch bei Berlin
vorliegen und ein eigener, unabhaengiger offener Punkt bleiben).

## Zwei weitere 31.07.2026-Logs nachgeladen (30.08.2026)

Nutzer-Hinweis: "ich habe dir weitere csv vom 31.07. ins Googledrive
gelegt". Gefunden: `CSVLog_20260731_090658.csv` (945KB, ~5:06h Fahrzeit,
Start 09:06:59) und `CSVLog_20260731_141854.csv` (69KB, Start 14:18:55) -
beide vorher nicht lokal vorhanden (4 andere 31.07.-Logs waren es schon).
Per Google-Drive-Tool heruntergeladen - **Stolperstein: `download_file_content`
liefert den Inhalt base64-kodiert, nicht als Klartext** (trotz
`text/comma-separated-values`-MIME-Type) - beim ersten Versuch versehentlich
direkt als Text gespeichert (0 Zeilen, eine lange Base64-Zeile), per
Nachtraeglichem `base64.b64decode()` korrigiert, Dateigroessen stimmen jetzt
exakt mit den Drive-Originalen ueberein. **Fuer kuenftige Downloads ueber
dieses Tool beachten: IMMER base64-dekodieren.**

`build_datalake.py` neu gelaufen: **56 Logs (vorher 54), 13.024.577
Messwerte, 0 UNMAPPED**. `drivetrain_model_validation.py`: unveraendert 44
Volllast-Segmente (die 2 neuen Logs liefern keine APP/AFR_MZ-Daten fuer
diesen Check). `top_speed_validation.py`: **83 statt 68 Segmente** (15
neue, v.a. aus dem 5-stuendigen 090658-Log) - RMSE weiterhin stabil
(0.158 m/s² mit Gefaellekorrektur).

## Vollstaendige Kachel-Luecken-Analyse (30.08.2026)

Nutzerfrage: "welche Kacheln fehlen jetzt noch?" Alle GPS-Punkte im
gesamten Datalake (56 Logs, ~146.000 Punkte) gegen die 88 lokal
vorhandenen Kacheln geprueft.

**Wichtiger Nebenbefund:** ein Teil der Logs (`CSVLog_20260731_151724`,
`_175702`, `_061727`, `_070928`, `CSVLog_20260729_171909`) faehrt weit
ausserhalb der ueblichen Berlin-Brandenburg-Schleife - GPS-Koordinaten
reichen bis lat~46.4/lon~11.2 (**Suedtirol/Alpenraum**) ueber Bayern
zurueck nach Brandenburg. Das war vorher als "eine lange Autobahn-Session"
missgedeutet - tatsaechlich eine laengere Urlaubsfahrt. Fuer diesen Bereich
waeren komplett andere Geodatenquellen noetig (Bayern/Oesterreich/Suedtirol
haben eigene Portale) - AUSSERHALB des Betrachtungsbereichs dieser Analyse,
nicht weiter verfolgt ausser bei Bedarf.

**Kernregion (E350-410km/N5810-5855km, die eigentliche Berlin-Brandenburg-
Schleife):** 116 von insgesamt benoetigten Kacheln fehlen noch lokal.
Automatisch gegen den neuen Berlin-WMS-Fallback geprueft: **54 davon sind
durch die Berlin-Integration bereits automatisch abgedeckt** (kein
Download noetig, wird live+gecacht abgefragt, siehe Abschnitt oben).
**Ergebnis der Pruefung gegen den LGB-Brandenburg-Server
(`data.geobasis-bb.de`, HTTP-HEAD auf alle 62): ALLE 62 sind HTTP 200 -
verfuegbar, nur noch nicht heruntergeladen. 0 echte 404 in der
Kernregion.** Vollstaendiges Bild ueber alle 116 fehlenden Kacheln der
Kernregion:
- 54 durch den neuen Berlin-WMS-Fallback bereits automatisch abgedeckt
  (kein Download noetig).
- 62 bei der LGB Brandenburg verfuegbar, aber noch nicht heruntergeladen
  (Liste: 383-5850, 383-5847, 382-5848, 384-5850, 379-5840, 381-5846,
  382-5849, 387-5838, 388-5838, 380-5840, 381-5840, 389-5838, 381-5848,
  382-5846, 381-5849, 386-5839, 361-5820, 361-5816, 361-5817, 361-5819,
  363-5832, 365-5838, 362-5826, 365-5837, 381-5850, 359-5813, 360-5815,
  362-5825, 364-5834, 359-5810, 359-5812, 361-5818, 362-5827, 364-5835,
  365-5841, 386-5838, 359-5811, 361-5823, 362-5829, 362-5830, 365-5839,
  365-5840, 363-5833, 362-5828, 362-5822, 383-5848, 360-5814, 390-5838,
  365-5836, 382-5847, 362-5821, 383-5849, 361-5824, 362-5831, 363-5831,
  359-5814, 362-5824, 361-5815, 361-5821, 364-5836, 364-5833, 361-5822 -
  Format `<e_km>-<n_km>`, Praefix `als_33` + Suffix `.zip` fuer die
  Download-URL).
- **0 Kacheln echt fehlend (404) in der Kernregion** - Brandenburg +
  Berlin zusammen decken die gesamte Kernregion lueckenlos ab.

Noch nicht heruntergeladen (Nutzer-Entscheidung offen, ob gewuenscht -
waere ~6-7GB bei den bisher beobachteten Kachelgroessen, langsame
Verbindung an diesem Abend beachten).

## Suedtirol-Rueckfahrt 31.07.2026 - Vollanalyse ueber Nacht (30.08.2026)

Nutzer-Auftrag (Nacht-Session, Nutzer nicht verfuegbar, "folge deiner
Empfehlung" bei offenen Fragen): Hochgeschwindigkeitsabschnitte der
Suedtirol-Heimfahrt analysieren, dafuer wenn moeglich echte Hoehendaten
beschaffen (mit Quellenangabe, keine erfundenen Werte), untersuchen warum
das Antriebsstrangmodell unter 200 km/h zu optimistisch ist, und das
Modell an die Realdaten annaehern.

### Fahrzeugmasse fuer diese Fahrt

**1299 kg** = Leergewicht 1073kg + Fahrer **86kg** (nutzerbestaetigt
30.08.2026, ab jetzt Standard-Fahrergewicht bis anderslautende Angabe,
siehe Memory) + Beifahrer 70kg (nutzerangabe) + Gepaeck 50kg
(Nutzerangabe) + Tank **~20kg** (ANNAHME: halb voll im Mittel ueber die
~1600km-Fahrt, NICHT bestaetigt - groesste verbleibende Unsicherheit
dieser Massenschaetzung). Betrifft alle 7 Logs dieser Fahrt (29./31.07.2026:
`CSVLog_20260729_171909`, `CSVLog_20260731_061727/070928/090658/141854/
151724/175702`) - in `top_speed_validation.py` als `SUEDTIROL_TRIP_LOGS`/
`SUEDTIROL_TRIP_MASS_KG` hinterlegt, `performance_simulation.accel()` jetzt
mit optionalem `mass_kg`-Parameter.

### Streckenverlauf (aus GPS rekonstruiert)

Suedtirol/Bozen-Gebiet (29.-31.07. vormittags, lat~46.4-46.6, nur Landstrasse/
Ortsverkehr, v_max 106 km/h) -> Brenner/Inn-Tal Oesterreich (keine Segmente
gefunden - 130 km/h-Limit macht hohe WOT-Geschwindigkeiten dort unplausibel/
nicht vorhanden) -> Bayern (ab Kufstein-Grenze, lat>47.6) -> Thueringen ->
Sachsen-Anhalt -> Brandenburg/Berlin. **Alle 58 gefundenen Hochgeschwindig-
keits-WOT-Segmente liegen in Deutschland** (lat>=47.6), keine in Oesterreich/
Suedtirol.

### Hoehendaten-Quellen fuer die neuen Bundeslaender (NEU in `elevation_model.py`)

Erweiterung um `get_elevation_germany_wide(lat, lon)` - Dispatcher, der der
Reihe nach Brandenburg-Kacheln, Berlin-WMS (bestehend), dann NEU Bayern,
Thueringen, Sachsen-Anhalt probiert, liefert `(Hoehe, Quelle)`:

| Bundesland | Mechanismus | Format/Aufloesung | CRS | Quelle/Lizenz |
|---|---|---|---|---|
| Bayern | Datei-Download on-demand (`load_bavaria_tile`), 1km-Kacheln, lokal in `data/elevation/bayern_tiles/` | GeoTIFF, DGM1 (1m) | EPSG:25832 | `download1.bayernwolke.de/a/dgm/dgm1/<e>_<n>.tif`, Bayerische Vermessungsverwaltung, frei ohne Anmeldung. Tile-Liste per Metalink verifiziert: `geodaten.bayern.de/odd/a/dgm/dgm1/meta/metalink/09.meta4` |
| Thueringen | Datei-Download on-demand (`load_thueringen_tile`), 1km-Kacheln, lokal in `data/elevation/thueringen_tiles/` | ZIP mit XYZ-Text, DGM2 (2m, KEIN DGM1 oeffentlich per Direktlink gefunden), Jahrgang 2010-2013 | EPSG:25832 | `geoportal.geoportal-th.de/hoehendaten/DGM/dgm_2010-2013/dgm2_<e>_<n>_1_th_2010-2013.zip`, gefunden ueber den Download-Client `geoportal.geoportal-th.de/gaialight-th/_apps/dladownload/dl-dhm.html` (Netzwerk-Requests inspiziert), Datenlizenz Deutschland - Namensnennung 2.0 |
| Sachsen-Anhalt | LIVE Web Coverage Service (WCS 2.0.1), gecacht in `data/elevation/sachsen_anhalt_wcs_cache.json` | GeoTIFF (Multipart-MIME-Antwort, manuell geparst), DGM1 (1m) | EPSG:25832 | `geodatenportal.sachsen-anhalt.de/ows_INSPIRE_LVermGeo_ATKIS_EL_DGM_WCS`, Coverage "Coverage1", LVermGeo Sachsen-Anhalt. **Kein praktikabler Bulk-Download gefunden** (DGM1 nur als 4 Gesamt-Kacheln je 8-11GB fuer das ganze Land - deshalb WCS statt Datei-Download) |
| Brandenburg/Berlin | wie bisher | LAZ-Punktwolke / WMS | EPSG:25833 | siehe oben im Dokument |

Fuer Bayern/Thueringen: 30 bzw. 25 (von 27, 2 lagen tatsaechlich noch in
Bayern) Kacheln gezielt fuer die benoetigten Streckenabschnitte
heruntergeladen (nicht das ganze Bundesland). rasterio neu in `.venv`
(fuer GeoTIFF-Lesezugriff).

### Bruecken-/Ueberfuehrungsproblem NEU aufgetreten - nur teilweise geloest

Wie schon in Brandenburg bekannt (Anschlussstelle Stolpe): das DGM zeigt an
Bruecken/Talquerungen das GELAENDE UNTER der Bruecke, nicht die Fahrbahn.
Fuer Bayern/Thueringen/Sachsen-Anhalt gibt es KEINE dedizierte Kachel-eigene
Bruecken-Logik wie fuer Brandenburg - stattdessen in `top_speed_validation.py`
zwei generische Schutzmassnahmen ergaenzt:
1. **OSM-Bruecken-Cache fuer den ganzen Fahrtkorridor** (lat/lon-basiert,
   bundeslandunabhaengig, `data/elevation/osm_bridges_trip_corridor.json`,
   75.134 Bruecken-Wege, bbox lat 47.5-52.9/lon 11.0-13.2) - deckt aber NUR
   in OSM als `bridge=yes` getaggte Wege ab (bekanntlich unvollstaendig).
2. **Physikalischer Plausibilitaetsfilter** (`STEP_GRADE_MAX=15%`): ein
   Hoehensprung zwischen zwei aufeinanderfolgenden ~1Hz-GPS-Punkten, der
   einer Steigung >15% entspraeche, ist bei einer echten Autobahnfahrt
   physikalisch ausgeschlossen -> wird als Bruecken-Artefakt erkannt,
   Segment wird am Sprung getrennt und nur der laengste zusammenhaengende
   Abschnitt behalten (`MIN_CLEAN_RUN_FRACTION=60%` sonst komplett verworfen).
   Empirisch bestaetigt: ein Sprung 669.75m->612.48m innerhalb von nur
   ~40m Fahrstrecke (Bayern, t=10854-10855s in `CSVLog_20260731_090658`) -
   eindeutig eine Talbruecke, keine reale Steigung.

**Trotz beider Massnahmen bleibt Bayern-DGM1 in diesem Datensatz
unzuverlaessig**: RMSE mit Gefaellekorrektur 0.256 m/s² vs. 0.146 m/s² ohne
(also schlechter!) ueber 12 Segmente, grade range weiterhin -5.9% bis +5.1%
- vermutlich weitere, von unseren Filtern nicht erkannte Bruecken/
Ueberfuehrungen ODER genuin steile, aber kurze Alpenvorland-Abschnitte, die
sich mit den verfuegbaren Mitteln nicht zuverlaessig von Artefakten trennen
lassen (das Bayern-Streckenstueck liegt in echtem Mittelgebirgs-/
Alpenvorland-Gelaende, anders als das flache Brandenburg/Sachsen-Anhalt).
**Ergebnis gemaess Nutzer-Vorgabe ("keine Werte erfinden"): Bayern-Segmente
werden NICHT fuer die Gefaellekorrektur verwendet** (im JSON weiterhin mit
Rohwerten sichtbar, aber explizit als unzuverlaessig gekennzeichnet/aus der
Gesamt-RMSE-Bewertung ausgeschlossen). Thueringen (hilft: RMSE 0.187->0.125)
und Sachsen-Anhalt (neutral: 0.154->0.156) werden verwendet.

**Gesamtergebnis (60 von 83 Top-Speed-Segmenten mit vertrauenswuerdiger
Gefaellekorrektur, Bayern ausgeschlossen):** RMSE 0.171 -> 0.154 m/s² (~10%
Verbesserung) - Gefaellekorrektur hilft insgesamt, aber bescheiden.

### Warum ist das Modell unter 200 km/h zu optimistisch? (Kernfrage beantwortet)

Kombinierte Analyse aller 127 verfuegbaren echten Volllast-Segmente (44 aus
`drivetrain_model_validation.py` + 83 aus `top_speed_validation.py`, Gaenge
2-6, v=18-65 m/s): das Verhaeltnis `F_erforderlich/F_modell`
(F_erforderlich = aus gemessener Beschleunigung zurueckgerechnete
Antriebskraft, F_modell = Drehmoment x Gang- x Achsuebersetzung x eta/r_dyn)
faellt klar systematisch MIT dem Gang:

| Gang | n | F_erforderlich/F_modell (Median) |
|---:|---:|---:|
| 2 | 3 | 0.84 |
| 3 | 7 | 0.93 |
| 4 | 8 | 0.93 |
| 5 | 16 | 0.96 |
| 6 | 93 | 0.97 |

**Das ist genau die Signatur einer Kraft-OBERGRENZE, nicht eines
pauschalen Modellfehlers** (ein pauschaler eta-/Drehmomentkurven-Fehler
waere bei jedem Gang gleich gross relativ zur Radkraft - ist es nicht).
Bei kleinen Gaengen (hohe Drehmoment-Multiplikation) wird eine Kraftgrenze
erreicht/ueberschritten; bei Gang 6/hoher Geschwindigkeit liegt die
Modell-Radkraft ohnehin fast immer darunter, daher kaum Abweichung - deckt
sich mit dem bereits dokumentierten Befund, dass das ROHE (unkorrigierte)
Modell die Vmax-Segmente am besten trifft.

**Empirischer Fit:** `F_erforderlich = min(F_modell, F_max)` mit
**F_max=4450N** (Suche 3000-8000N in 50N-Schritten, minimales RMSE) trifft
alle 127 Segmente besser (RMSE 0.158 m/s²) als sowohl das rohe Modell
(0.195) als auch der bisherige pauschale Bias-Faktor 0.92 (0.169).
Impliziertes mu = F_max/(m*g) = 0.38 - niedriger als ein reiner
Reifenhaftungs-Koeffizient (typisch 0.8-1.1+), daher NICHT als sauber
isolierter Reifen-mu zu interpretieren, sondern vermutlich eine Mischung
aus echtem Traktionslimit, ECU-Drehmomentmanagement/Anfahrschlupfregelung
und ggf. weiteren nicht einzeln modellierten Verlusten. Unabhaengig vom
bereits dokumentierten historischen Launch-Wert (mu_eff=0.88 im externen
Dokument) - beide NICHT verrechnet/gleichgesetzt.

**Umgesetzt in `performance_simulation.py`:** neues drittes Szenario
"traktionsbegrenzt" (`TRACTION_MAX_FORCE_N=4450`, `accel()` hat jetzt
optionalen `f_max`-Parameter). Ergebnis-Vergleich:

| Szenario | 0-100 | 0-200 | Vmax |
|---|---:|---:|---:|
| raw | 5.80s | 24.95s | 231.7 km/h |
| bias-korrigiert (0.92) | 6.31s | 28.46s | 222.8 km/h |
| **traktionsbegrenzt (NEU)** | **8.16s** | **27.31s** | **231.7 km/h** |

Das neue Modell trifft **beide** bekannten Befunde gleichzeitig: langsamerer
Start (Traktionslimit in Gang 1/2, deutlich langsamer als beide bisherigen
Varianten) UND korrektes Vmax (identisch mit raw, da die Kraftgrenze bei
Gang 6/hoher Geschwindigkeit nie erreicht wird) - der pauschale Bias-Faktor
konnte das nie beides gleichzeitig leisten (druecke Vmax faelschlich mit
herunter). **Empfehlung: "traktionsbegrenzt" als neuen Standard fuer
Fahrleistungs-Vorhersagen verwenden statt des pauschalen Bias-Faktors.**

### Zusammenfassung aller in dieser Session gespeicherten/verwendeten externen Quellen

- Bayern-Hoehendaten: `download1.bayernwolke.de` (Bayerische Vermessungsverwaltung, oeffentlich, ohne Lizenzangabe auf der Kachel-Ebene selbst einsehbar - Portal nennt keine Registrierungspflicht)
- Thueringen-Hoehendaten: `geoportal.geoportal-th.de` (Kompetenzzentrum GDI-Th, Datenlizenz Deutschland - Namensnennung 2.0)
- Sachsen-Anhalt-Hoehendaten: `geodatenportal.sachsen-anhalt.de` (LVermGeo Sachsen-Anhalt, INSPIRE-WCS, oeffentlich)
- Berlin-Hoehendaten (bereits dokumentiert): `gdi.berlin.de` (Senatsverwaltung fuer Stadtentwicklung)
- Brandenburg-Hoehendaten (bereits dokumentiert): `data.geobasis-bb.de` (LGB Brandenburg)
- OSM-Bruecken-Daten: Overpass API (`overpass-api.de`), OpenStreetMap-Mitwirkende
- Alle uebrigen Werte (Fahrzeugmasse-Komponenten, Modellkonstanten) stammen aus Nutzerangaben oder den bereits dokumentierten Projektdateien (siehe jeweilige Abschnitte oben) - keine weiteren externen Quellen in dieser Session.

Outputs: `results/top_speed_validation_summary.json`/`.png` (83 Segmente),
`results/performance_simulation_summary.json`/`.png`/`.csv` (3 Szenarien).

OFFEN: Sachsen-Anhalt/Thueringen-Bruecken theoretisch moeglich aber nicht
einzeln verifiziert (nur der physikalische Plausibilitaetsfilter greift
dort); Bayern-Gefaellekorrektur weiterhin ungeloest; Tankfuellstand-Annahme
(20kg) fuer die Suedtirol-Fahrt unbestaetigt; F_max=4450N ist eine
empirische Anpassung an DIESEN Datensatz, keine unabhaengig hergeleitete
physikalische Konstante - bei deutlich mehr/anderen Daten ggf. neu fitten.

## Nachtrag: Kernregion komplett + Bug im Berlin-WMS-Fallback gefunden und behoben (30.08.2026, spaet nachts)

Die 62 Brandenburg-Kacheln aus dem "welche Kacheln fehlen" Auftrag sind
fertig geladen (Hintergrund-Task, waehrend an der Suedtirol-Analyse
gearbeitet wurde). `elevation_model.py --rebuild`: **150 Kacheln gesamt**
(vorher 88), 3588 Bruecken-Wege. Abdeckung der Kernregion jetzt **98,8%**
der GPS-Punkte (98038/99189, vorher 72533/98251 zu Sessionbeginn) - die
Berlin-Brandenburg-Schleife ist damit praktisch lueckenlos abgedeckt.

**Beim Rebuild-Plausibilitaetscheck fiel ein Bug auf:** StdAbw der
GPS-Hoehe-vs-DGM-Differenz sprang von ~2,9m auf 535,7m (Mean von 40,3m auf
69,0m) - deutliches Warnsignal. Ursache gefunden: **der Berlin-WMS-
Fallback (`query_berlin_wms`, aus dem Berlin-Abschnitt oben) hat den
NODATA-Sentinel-Wert `-9999` des Dienstes ungefiltert als echte Hoehe
akzeptiert und gecacht** (Regex matchte "-9999.00" anstandslos). Betraf
Punkte ausserhalb auch der Berliner eigenen Abdeckung (z.B. lat~52.65-52.68,
noerdliches Berlin/Grenzbereich) - 238 von damals ~10.900 gecachten
Eintraegen betroffen.

**Behoben:** `query_berlin_wms()` verwirft jetzt Werte <= -1000 als NaN.
Cache bereinigt (238 Eintraege entfernt). `top_speed_validation.py`
danach erneut gelaufen - **Kernbefunde bleiben unveraendert** (60->63
vertrauenswuerdige Segmente, RMSE-Verbesserung durch Gefaellekorrektur
weiterhin ~8-10%; die Traktionsgrenzen-Diagnose F_max=4450N war ohnehin
unabhaengig von Hoehendaten und daher nicht betroffen) - der Bug hat also
KEINE der bereits berichteten Kernaussagen verfaelscht, nur einzelne
Zwischenwerte im Cache waren vor der Bereinigung falsch.

**Lehre/Reminder:** bei jeder neuen Live-Hoehenquelle (WMS/WCS) pruefen,
ob der Dienst NODATA-Sentinel-Werte verwendet, BEVOR sie produktiv genutzt
wird - Sachsen-Anhalt-WCS wurde stichprobenartig gegengeprueft (siehe
gefundene Werte oben, alle plausibel im 100-700m-Bereich), aber nicht
systematisch auf Sentinel-Werte getestet - bei Auffaelligkeiten dort
gleiche Pruefung wie hier durchfuehren.

## Teillastmodell (NEU, 30.08.2026)

Nutzerfrage: "haben wir ein Teillastmodell?" - Antwort war bis dahin nein
(sowohl `drivetrain_model_validation.py` als auch `performance_simulation.py`
kennen nur Volllast; auch das externe Dokument fuehrt das Teillastkennfeld
als offenen Punkt 4 - "insbesondere ETC=60 Grad direkt messen", da dort
keine passenden Segmente vorlagen). Auftrag: vorhandene Daten pruefen und
ein Teillastmodell bauen.

**Ueberraschender Fund:** ein bisher ungenutzter Kanal `ActualEnginePercentTorque`
("Tatsaechlicher Motor-Drehmoment in Prozent", CAN-PID) ist in **14 von 56
Logs** vorhanden (64.211 Messwerte). Validierung ueber echte APP-bestaetigte
Volllast-Phasen (7 Logs): der Kanal liegt dort bei median 89-98% (p10
81-97%) - bestaetigt empirisch, dass er Prozent des Volllast-Drehmoments BEI
DER JEWEILIGEN DREHZAHL angibt. Damit laesst sich das im externen Dokument
gewuenschte Teillastkennfeld DIREKT aus vorhandenen Logs messen, ohne neue
Kalibrierfahrten.

**Neues Skript `scripts/partial_load_model.py`:**

1. **Datenbasis:** 35.331 gefilterte Punkte (Kupplung nicht getreten, keine
   Bremsung, Drehzahl>1000, v>3m/s, gueltiger Gang) aus den 14 Logs mit
   `ActualEnginePercentTorque`.
2. **Kennfeld** (ETC_ACT, Drehzahl) -> Prozent-Drehmoment: robuste Bin-Mediane
   (5°x250 U/min-Raster, nur Bins mit >=3 Punkten, 218 robuste Bins), darauf
   lineare Interpolation (Nearest-Neighbor-Fallback ausserhalb der
   Datenabdeckung). WICHTIG: ETC- und RPM-Achse muessen vor der Distanz-
   berechnung auf ihre Bin-Schrittweite normiert werden - ohne diese
   Normierung dominierte die absolut groessere RPM-Skala die Nearest-
   Neighbor-Distanz komplett, was bei (hohe Drehzahl, niedriges ETC) - ein
   Bereich ohne echte Messpunkte, da man selten hohe Drehzahl bei
   geschlossener Drossel haelt - zu einem deutlichen Artefakt fuehrte
   (faelschlich hohes Drehmoment gemeldet). Nach dem Fix sieht das Kennfeld
   physikalisch plausibel aus: Drehmoment steigt mit ETC, faellt zu sehr
   hohen Drehzahlen hin leicht ab (konsistent mit der Volllastkurve).
3. **Kreuzvalidierung** (leave-one-log-out, 14 Logs): Gesamt-RMSE **7.2
   Prozentpunkte** ueber alle ausgelassenen Logs - das Kennfeld generalisiert
   also ueber verschiedene Tage/Fahrten hinweg, kein reines Ueberfitten auf
   eine einzelne Fahrt.
4. **Physikalische Validierung** ueber echte Teillast-Beschleunigungssegmente
   (2553 Segmente aus allen 56 Logs mit ETC_ACT, >=3s, ETC 5-80°, konstanter
   Gang, keine Bremsung/Kupplung, gemessene Beschleunigung per linearer
   Regression von VehicleSpeed(t)) - drei Modellvarianten verglichen:

   | Variante | n | Korrelation | RMSE | mittl. Diff (Mess-Modell) |
   |---|---:|---:|---:|---:|
   | naiv (immer Volllast-Drehmoment) | 2553 | 0.22 | 1.699 m/s² | -1.432 m/s² |
   | **Teillast-Kennfeld (ETC+RPM)** | 2553 | **0.57** | **0.406 m/s²** | -0.166 m/s² |
   | direkt gemessen (Teilmenge mit Drehmoment-Kanal) | 631 | 0.79 | 0.234 m/s² | -0.023 m/s² |

   Klare Bestaetigung: die bisher implizite Annahme "Volllast-Drehmoment
   ueberall" ist bei Teilgas grob falsch (RMSE 1.7 m/s², ueberschaetzt
   systematisch). Das neue Kennfeld verbessert das um Faktor ~4 (RMSE 0.41
   statt 1.70). Die verbleibende Luecke zum "direkt gemessen"-Fall (0.23
   m/s², nahezu unverzerrt: -0.023 m/s²) zeigt, dass die physikalische Kette
   (eta/CdA/Crr, bereits bei Volllast validiert) auch bei Teillast gut haelt
   - die Restungenauigkeit des Kennfeld-Ansatzes kommt vor allem aus der
   ETC->Drehmoment-Zuordnung selbst (Datenluecken bei mittlerem ETC, siehe
   unten), nicht aus falschen Fahrzeugparametern.

**Outputs:** `results/partial_load_kennfeld.png` (Kennfeld-Heatmap),
`results/partial_load_model_vs_measured.png` (Streudiagramm naiv vs.
Kennfeld vs. Messung), `results/partial_load_model_summary.json` (Kennfeld-
Bins, Kreuzvalidierung, alle Segmente).

**Aufruf:** `.venv/bin/python scripts/partial_load_model.py`

**EINSCHRAENKUNGEN:**
- Datendichte bei mittlerem ETC (20-70°) deutlich duenner als bei sehr
  niedrigem ETC (<10°, ueberwiegt zahlenmaessig: reales Fahren ist meist
  Cruisen oder kurze Vollgasstoesse) - manche Bins basieren auf wenigen
  Punkten, Kreuzvalidierung (Punkt 3) ist der verlaesslichste
  Gesamtgenauigkeits-Indikator.
- Keine Steigungskorrektur fuer die Validierungssegmente (anders als
  `top_speed_validation.py`) - koennte einzelne Segmente verzerren.
- `ActualEnginePercentTorque`-Semantik (exakter Referenzwert) nur empirisch
  ueber den WOT-Abgleich plausibilisiert, nicht aus einer Mazda-Spezifikation
  verifiziert.
- NOCH NICHT gemacht (Stand vor der Integration, siehe naechster Abschnitt):
  Nutzung in `performance_simulation.py`.

## Teillastmodell integriert in performance_simulation.py (NEU, 30.08.2026)

Nutzerauftrag im Anschluss an das Teillastmodell: "integriere das in
performance_simulation.py".

**Umgesetzt:**
- `accel()` (bisher nur Volllast) hat jetzt einen optionalen `etc_deg`-
  Parameter. Ohne ihn (Default `None`) unveraendertes Verhalten - die drei
  bestehenden Volllast-Szenarien ("raw", "bias-korrigiert",
  "traktionsbegrenzt") sind exakt reproduziert (0-100/0-200/Vmax-Werte
  identisch zum Stand vor der Aenderung, per Testlauf verifiziert). Mit
  `etc_deg` wird stattdessen `partial_load_model.build_kennfeld_predictor()`
  (neu exportierte Funktion, faengt Datalake-Query+Fit einmal pro Prozess ab,
  danach gecacht) fuer das Drehmoment verwendet, statt der vollen
  Volllast-Kennlinie.
- Neue Funktion `find_equilibrium_speed(gear, etc_deg, ...)` - wie
  `find_vmax()`, aber bei konstantem Teillast-ETC statt Volllast (liefert
  die Cruise-/Gleichgewichtsgeschwindigkeit in diesem Gang bei diesem
  Drosselklappenwinkel).
- Neue Funktion `simulate_constant_throttle(etc_deg, label, mass_kg=...)` -
  wie `simulate()`, aber bei konstantem Teillast-ETC statt Vollgas, gleiche
  Schaltlogik (naechster Gang, sobald staerkere Beschleunigung). KEIN
  zusaetzlicher Bias-/Traktionsfaktor (die bestehenden Faktoren wurden
  spezifisch fuer die Volllast-Kennlinie hergeleitet - das Teillast-Kennfeld
  ist bereits direkt an echten Beschleunigungsdaten validiert, siehe
  `partial_load_model.py`). Sicherheitsnetz: bricht ab und meldet
  "kommt nicht von der Stelle", falls die Kraft in Gang 1 bei diesem ETC
  nicht mal ausreicht, um ueber 1 m/s zu beschleunigen.
- `main()` rechnet zusaetzlich drei Demo-Szenarien bei konstantem ETC (30°,
  50°, 70° - Spanne innerhalb des gut abgedeckten Teillastbands, klar
  unterhalb der ~80° Volllastschwelle):

  | ETC | 0-100 | 0-200 | Gleichgewicht Gang 6 |
  |---|---:|---:|---:|
  | 30° | 9.73s | nicht erreicht (v_ende 195.8 km/h nach 90s) | 200.4 km/h |
  | 50° | 7.82s | 44.58s | 214.1 km/h |
  | 70° | 7.12s | 34.01s | 218.9 km/h |

  Physikalisch plausibel: monoton steigend mit ETC, naehert sich bei 70° schon
  deutlich dem raw-WOT-Vmax (231.7 km/h) an, bei 30° sehr langsame
  asymptotische Annaeherung an die Gleichgewichtsgeschwindigkeit (realistisch
  - Beschleunigung klingt nahe dem Kraftgleichgewicht exponentiell ab).

**Outputs:** `results/performance_simulation_partial_load.png` (v-t-Kurven
der drei Teillast-Szenarien, separat vom bestehenden Volllast-Plot),
`results/performance_simulation_summary.json`/CSVs jetzt mit allen 6
Szenarien (3 Volllast + 3 Teillast).

**EINSCHRAENKUNG (bewusst nicht geloest):** konstantes ETC ueber die ganze
Simulation ist eine Vereinfachung - reale Fahrer variieren den Pedalweg
kontinuierlich (z.B. Kurvenausfahrt mit zunehmendem Gas). Fuer eine echte
Rundenzeit-/GPS-Track-Simulation waere ein zeitlich variabler ETC-Verlauf
(aus einem Fahrmodell oder einer Optimierung) noetig - das ist der
naheliegende naechste Schritt in Richtung des urspruenglichen Projektziels
("Bestzeit-Berechnung aus GPS-Track"), aber bewusst NICHT Teil dieser
Aenderung.

## Spreewaldring Training Center - Streckenrekonstruktion aus OSM (NEU, 30.08.2026)

Nutzerauftrag: "kannst du aus den OSM Daten das Spreewaldring Training
Center als Track rekonstruieren?" - erster Schritt weg von den bisher
GPS-rausch-limitierten Kurvendaten (nur 6 bestaetigte Kurven aus echten
Fahrten) hin zu einer PRAEZISE VERMESSENEN Streckengeometrie, die
unabhaengig von den 56 bisherigen Fahrt-Logs ist (die Logs decken alle die
Berlin-Brandenburg-Alltagsschleife/Suedtirol-Rueckfahrt ab, NICHT den
Spreewaldring - eigenstaendige Vorarbeit, falls dort spaeter tatsaechlich
gefahren/geloggt wird).

**Fund:** Standort in OSM als `way 110163355` (leisure=sports_centre,
Waldhaus 2, 15910 Schoenwald/Waldow-Brand, website stc-motodrom.de)
verzeichnet - nur die Gelaendeflaeche. Die eigentliche Streckenfuehrung
liegt separat als `highway=raceway`-Wege vor. Das Gelaende ist MODULAR:
- **Kartbahn** (sport=karting, mehrere Ways, oestlicher Gelaendeteil) -
  nicht Teil dieser Rekonstruktion.
- **Hauptschleife fuer Motorsport** (sport=motor): way 172927499 (26
  Knoten) + way 172927073 (95 Knoten) teilen sich einen exakten Knoten
  (0,0m Abstand, beide `oneway=yes`) - eindeutig eine durchgehende
  Fahrtrichtung, zusammen 2873m OSM-Original-Laenge.
- **Alternative kuerzere Streckenfuehrung** (sport=motor): way 243040316 +
  243040319, quert die Hauptschleife als Sehne/Abkuerzung in der Mitte -
  nur referenziert, NICHT separat rekonstruiert.

**Neues Skript `scripts/spreewaldring_track.py`:**
1. Laedt die Hauptschleife per Overpass-API (gecacht in
   `data/track/spreewaldring_osm_raceways.json`), transformiert nach
   UTM33 (EPSG:25833).
2. **WICHTIGE EINSCHRAENKUNG:** die Hauptschleife ist selbst kein
   geschlossener Weg - zwischen ihrem Ende und Anfang klafft eine 209m
   Luecke (vermutlich Start-/Zielgerade bzw. Boxengasseneinfahrt). Nahe
   `service`/`driveway`-Wege (Boxengasse/Paddock) liegen an beiden
   Luecken-Enden (30-70m entfernt), verbinden sie aber nicht saubere durch
   einen einzelnen kartierten Weg. Die Rekonstruktion schliesst die Luecke
   mit einer GERADEN (nicht aus OSM, Annahme - im Plot/JSON explizit als
   `closing_segment_approx` markiert).
3. Resampling auf 3m Bogenlaenge, Kruemmungsradius per 3-Punkt-Kreis
   (Menger-Kruemmung, 15m Fenster vor/hinter jedem Punkt - robuster gegen
   OSM-Knotenrauschen als reine Nachbarpunkt-Kruemmung).
4. Kurven = Abschnitte mit Radius <100m (eng beieinanderliegende
   Kandidaten werden zu einer Kurve zusammengefasst, sonst zerlegt eine
   Schwellwert-Ueberschreitung eine S-Kurven-Sequenz kuenstlich in mehrere
   "Kurven").
5. GROBE Kurvengeschwindigkeits-Bracket v=sqrt(mu*g*r) mit mu=1,0-1,3
   (Literatur-Bandbreite fuer den Nankang NS-R2 Semi-Slick, siehe Memory
   "mx5-tires") - NICHT validiert, reine Groessenordnung.

**Ergebnis (ERSTE Version, ueberholt):** Gesamtlaenge 3086,5m (davon 209,1m
angenommene Schliessgerade), 14 Kurven.

**NUTZER-KORREKTUR (30.08.2026, per Google-Maps-Satellitenbild + OSM-
Standardkartenansicht):** die kleine enge Schleife oben rechts (way
172927499), die in der ersten Version faelschlich als Fortsetzung der
Ideallinie behandelt wurde (exakter gemeinsamer Knoten mit 172927073s
Start liess das wie eine durchgehende Fahrtrichtung aussehen), ist
tatsaechlich die **Boxengasse** - klassisches Layout: parallel zur
Start-/Zielgerade, muendet exakt an der Stelle wieder ein, wo 172927073
beginnt. Damit war auch die 209m-Schliessgerade der ersten Version zu lang/
falsch konstruiert.

**Zweite Nutzer-Korrektur (Satellitenbild-Ausschnitt der Boxenausfahrt,
Gelb/Gruen-Markierung):** noch nicht zufrieden - der Nutzer zeigte, dass
Start-Ziel-Gerade UND Boxengasse VOR der grossen Kurve zusammentreffen
("beide muenden in Kurve 1"), nicht exakt an ihr. Genauere Analyse der
rohen Knotenkoordinaten von way 172927073 ergab den eigentlichen Fund:
**Knoten-Index 3 und der allerletzte Knoten (Index 94) sind EXAKT derselbe
OSM-Punkt** (auf 7 Nachkommastellen identisch). Die Rundstrecke schliesst
sich also bereits VOLLSTAENDIG in den OSM-Daten selbst - **keine
Verbindungsgerade/Annahme mehr noetig.** Knoten 0-1-2-3 (123,5m) sind ein
separater Boxenausfahrt-Verbindungsweg, der bei Index 3 auf die
geschlossene Runde trifft (ein Auto ohne Boxenstopp durchfaehrt ihn nie).
Nebenbefund: way 172927073 enthaelt selbst einen einzelnen 134,7m-Abschnitt
ohne Zwischenknoten (Index 91->92, schnurgerade) - vermutlich die
tatsaechliche Start-Ziel-Gerade, von OSM nur mit 2 Endknoten kartiert.

**Finales Ergebnis:** Rundstrecke = way 172927073, Knoten 3 bis 94(=3),
**vollstaendig aus OSM, keine Annahme mehr**. Boxengasse + Ausfahrt-
Verbindung weiterhin im Plot gezeigt (gepunktet), aber nicht Teil der
Rundenlaenge. **Gesamtlaenge 2488,3m** (realistischer als beide vorherigen
Versuche mit erfundener Gerade). **11 Kurven**, Radien 11,1m bis ~73m,
Geschwindigkeitsbraetter 38-110 km/h. Keine verdaechtigen Artefakte mehr am
Schliesspunkt (letzte Kante ist eine reale, kurze 21,3m-OSM-Kante statt
einer erfundenen Geraden) - Kurve 1 (s=0m, R=24,6m) liegt jetzt genau dort,
wo laut Satellitenbild Start-Ziel-Gerade und Boxenausfahrt zusammentreffen
und in die erste Kurve fuehren.

**Outputs:** `results/spreewaldring_track.png` (Streckenplot, farbcodiert
nach Kruemmungsradius, Boxengasse gepunktet), `results/spreewaldring_track_summary.json`
(vollstaendige Punktliste UTM33 + Radius + Kurvenliste).

**Aufruf:** `.venv/bin/python scripts/spreewaldring_track.py`

## Orthofoto-Verfeinerung der Streckengeometrie (NEU, 30.08.2026)

Nutzerfrage: "Laut Betreiber hat die Strecke eine Breite von 10m. Kannst du
mit Hilfe Satellitenbild den Streckenverlauf feiner aufgeloest
interpolieren?" Die 91 OSM-Knoten sind an manchen Stellen weit auseinander
(einzelne Kanten bis 167m ohne Zwischenpunkt) - fuer eine praezise
Kruemmung zu grob.

**Fund:** Brandenburg (LGB) stellt wie beim Hoehenmodell auch amtliche,
exakt georeferenzierte Orthofotos oeffentlich bereit (20cm Bodenaufloesung,
`data.geobasis-bb.de/geobasis/daten/dop/rgb_jpg/`, gleiches Kachelschema
wie die ALS-Hoehendaten: `dop_<E_km>-<N_km>.zip`, JPEG + .jgw World-File).
Der komplette Spreewaldring passt in eine einzige Kachel (`dop_33409-5761`)
- anders als beim Hoehenmodell, wo an dieser Stelle keine Kachel verfuegbar
war.

**Methodik** (in `scripts/spreewaldring_track.py` integriert):
1. Kachel herunterladen/cachen (`data/orthophoto/`).
2. Referenzfarbe der Fahrbahn adaptiv aus dem Bild selbst gelernt (Median+
   Streuung an allen 829 vorhandenen OSM-Streckenpunkten abgetastet, RGB
   Median [141, 147, 141]).
3. Pro Streckenpunkt: senkrechter Scan zur lokalen Tangente (±8m, 0,2m/Pixel-
   Schritte), zusammenhaengender Fahrbahn-Abschnitt naechst am Nulldurchgang
   wird genommen, dessen Mittelpunkt = verfeinerter Punkt, Laenge = lokale
   Breite.
4. Kruemmung/Kurven auf der verfeinerten Linie neu berechnet.

**Ergebnis:** 829/829 Punkte (100%) erfolgreich verfeinert. Visuell folgt
die neue Linie im Plot sehr praezise dem tatsaechlichen Asphalt ueber die
gesamte Runde (keine Kontamination durch Nachbarstrecken). Streckenlaenge
jetzt **2529,5m** (OSM-Naeherung: 2488,3m). **13 statt 11 Kurven** (die
feinere Aufloesung findet zusaetzliche Kurvenkomplexe, die die grobe
OSM-Linie geglaettet hatte). Gemessene Fahrbahnbreite: **Median 8,0m**
(Betreiberangabe: 10m) - Farbschwellwert dafuer von anfangs 2,5 auf 4,0
Standardabweichungen gelockert (Median stieg von 6,6m auf 8,0m), dann NICHT
weiter Richtung 10m gedrueckt, um keine Kontamination/Verzerrung des
Farbklassifikators zu riskieren nur um eine Zielzahl zu treffen.

**EINSCHRAENKUNG:** die verbleibende Luecke zur Betreiberangabe (8,0m vs.
10m) ist NICHT aufgeloest - plausible Erklaerung: der bildbasierte Ansatz
erfasst vermutlich nur den farblich einheitlichen "Kern" der Asphaltflaeche
(exklusive Aufhellungen an Fahrbahnmarkierungen/Uebergaengen zum Bankett),
waehrend die Betreiberangabe die volle befahrbare Breite inkl. Kerbs/
Uebergangsbereich meinen koennte - NICHT verifiziert. Fuer die
Kruemmungsberechnung (Zentrallinie) ist diese Differenz unkritisch, fuer
eine spaetere Streckenrand-/Randstein-Modellierung waere sie relevant.

### Nachtrag: Glaettung der Mittellinie (NEU, 30.08.2026)

Nutzer-Feedback: "ignoriere die 10m Betreiberangabe, ich bin mit der
Verteilung der Punkte auf Start-Ziel- und Gegengerade noch nicht ganz
zufrieden. Entwickle ein Verfahren, wie wir das gemeinsam verbessern
koennen."

**Erste Diagnose war ein Fehlalarm:** Ein Test auf s=476-563m (per
"Radius>100m"-Heuristik als "Gerade" identifiziert) zeigte 4,7m Abweichung
von einer Ausgleichsgeraden - stellte sich aber als eine ECHTE sanfte
Kurve heraus (R~210m ueber 87m Bogenlaenge erklaert genau diese Abweichung
rechnerisch, `d ~ L^2/(8R)`). Kein Rauschen, sondern korrekt erkannte
Kruemmung.

**Sauberer Test:** stattdessen ein Abschnitt gewaehlt, der laut den ROHEN
OSM-Knoten selbst GARANTIERT gerade ist (way 172927073, Original-Index
91->92, einzelne 134,7m-Kante ohne Zwischenknoten, s=2255-2389m nach der
Umindizierung). Dort zeigte sich echtes Rauschen: **1,98m max. Abweichung,
Std 0,86m** - das Problem war real, nur die erste Messstelle war falsch
gewaehlt.

**Ursache:** jeder Streckenpunkt wurde bisher UNABHAENGIG von seinen
Nachbarn per einzelnem Farb-Scan bestimmt - kleinste Bildstoerungen
(Schatten, Reifenabrieb, einzelne Pixel) lassen die Linie punktweise
wackeln, ohne Kontinuitaetszwang.

**Loesung:** Savitzky-Golay-Glaettung auf dem senkrechten Versatz-Signal
(nicht direkt auf x/y - numerisch sauberer), zyklisch gepolstert fuer die
geschlossene Schleife. Fenstergroesse **empirisch** bestimmt: an 6 bekannten
engen Kurven (Radius 11-25m) blieb die Radius-Aenderung selbst bei einem
200m-Fenster unter 1m - Kurven sind also ueberraschend robust gegen grosse
Glaettungsfenster, waehrend das Geraden-Rauschen kontinuierlich sinkt.
Gewaehlt: **90m-Fenster** (Kompromiss). Ergebnis am Referenzabschnitt:
Abweichung von 1,98m auf **0,44m**, Streuung von 0,86m auf **0,20m**
reduziert.

Zoom-Kontrollen (`results/spreewaldring_zoom_start_ziel_gerade.png`,
`results/spreewaldring_zoom_gegengerade.png`) zeigen: die geglaettete Linie
folgt jetzt sichtbar praezise dem echten Asphalt auf beiden Geraden,
deutlich besser als die grobe OSM-Linie. `spreewaldring_track_summary.json`
enthaelt weiterhin sowohl die rohe (`track_points_utm33_refined_raw`) als
auch die geglaettete Linie sowie die einzelnen linken/rechten
Rand-Versaetze (`offset_left_m`/`offset_right_m`) zum Vergleich.

**OFFEN:** Nutzer hat angeboten, beim Auffinden der Fahrbahngrenzen direkt
mitzuhelfen (z.B. per Markierung auf Bildausschnitten) - noch nicht
umgesetzt, da die automatische Glaettung das urspruengliche Problem
groesstenteils geloest zu haben scheint. Rueckfrage an den Nutzer, ob damit
zufrieden oder ob es noch konkrete Problemstellen gibt, bei denen eine
manuelle Korrektur sinnvoll waere.

**Outputs:** `results/spreewaldring_track_refined.png` (Orthofoto-Hintergrund
mit alter OSM-Linie + neuer verfeinerter Linie), `results/spreewaldring_track_summary.json`
Feld `orthophoto_refinement` (Referenzfarbe, gemessene Breiten pro Punkt,
verfeinerte Kurvenliste/Punkte).

**EINSCHRAENKUNGEN (verbleibend):**
- Kruemmung basiert auf der kartierten StreckenMITTELLINIE, nicht auf einer
  idealen Rennlinie (die haette in Kurven einen groesseren Radius).
- Keine Hoehendaten: Spreewaldring liegt bei E~409,8km/N~5761,6km,
  deutlich ausserhalb der bestehenden Brandenburg-DGM-Kachelabdeckung
  (E350-410km/N5810-5855km, das ist die Berlin-Brandenburg-Stammschleife).
  Versuch, die naheliegende Kachel `als_33409-5761.zip` direkt zu laden,
  ergab 404 - offen, ob echte Datenluecke oder falsche Kachel, nicht
  weiter verfolgt.
- Kurvengeschwindigkeits-Braetter sind reine Literaturschaetzung fuer die
  Reifenklasse (siehe Memory "mx5-tires"), NICHT aus echten Messungen
  dieses Fahrzeugs/dieser Strecke.
- Die exakte Lage des 134,7m-Straight-Abschnitts (Index 91->92 innerhalb
  von 172927073) wurde nicht gesondert validiert - plausibel als
  Start-Ziel-Gerade eingeordnet, aber nicht durch ein zweites Satellitenbild
  bestaetigt.

## Erste Rundenzeit-Simulation Spreewaldring (NEU, 30.08.2026)

Nutzerauftrag: "Jetzt wuerde ich tatsaechlich versuchen, ob wir eine
schnelle Runde auf der berechneten Strecke simulieren koennen." Erste
Zusammenfuehrung aller bisherigen Bausteine: Streckengeometrie
(orthofoto-verfeinerte, geglaettete Mittellinie), Volllast-/Traktionsmodell
(`performance_simulation.py`, "traktionsbegrenzt"-Variante), Reifen-Grip-
Bandbreite (Nankang NS-R2, siehe Memory "mx5-tires").

**Neues Skript `scripts/spreewaldring_lap_simulation.py`:** klassisches
quasi-stationaeres Punktmassen-Rundenzeitmodell (Standardansatz im
Motorsport-Engineering, kein neues physikalisches Modell):
1. Kurvengeschwindigkeits-Grenze v=sqrt(mu*g*R) pro Streckenpunkt.
2. Beschleunigungs-Einhuellende = Maximum ueber alle 6 Gaenge des
   traktionsbegrenzten Modells aus `performance_simulation.py`.
3. Brems-Verzoegerung = mu*g (konstant, gleiche Reifen-Grip-Annahme wie
   bei Kurven - NICHT die 0,48g aus den geloggten Alltagsbremsungen,
   siehe Einschraenkungen).
4. Zwei-Pass-Algorithmus (Vorwaerts=Beschleunigung, Rueckwaerts=Bremsen,
   Start am langsamsten Punkt, 2 Iterationen fuer Konvergenz).

**Ergebnis (zwei Szenarien, mu=1.0/1.3):**

| Szenario | Rundenzeit | Topspeed | Schnitt |
|---|---:|---:|---:|
| konservativ (mu=1.0) | 110,52 s | 162,5 km/h | 81,1 km/h |
| optimistisch (mu=1.3) | 99,54 s | 172,9 km/h | 90,0 km/h |

Geschwindigkeitsprofil physikalisch sehr plausibel: Topspeed exakt auf der
Gegengerade (s~800m), staerkste Verzoegerung vor der enges ten Kurve
(s=1633m, R=11,5m, v_min 38-44 km/h je nach Szenario).

**Outputs:** `results/spreewaldring_lap_speed_map.png` (Strecke
geschwindigkeits-eingefaerbt), `results/spreewaldring_lap_speed_trace.png`
(v(s)-Verlauf beide Szenarien), `results/spreewaldring_lap_simulation_summary.json`.

**Aufruf:** `.venv/bin/python scripts/spreewaldring_lap_simulation.py`

**WICHTIGSTE EINSCHRAENKUNG:** die Simulation faehrt die geometrische
Streckenmittellinie, NICHT eine optimierte Ideallinie (die haette in
Kurven einen groesseren effektiven Radius) - die Rundenzeit ist dadurch
SYSTEMATISCH PESSIMISTISCH (zu langsam), vermutlich der groesste einzelne
Fehlerfaktor. Weitere Einschraenkungen: kein kombinierter Reifenkraftkreis
(Laengs-/Quergrenzen unabhaengig behandelt), kein Gewichtstransfer,
Schaltzeiten ignoriert, mu-Bandbreite ist Literaturschaetzung fuer die
Reifenklasse (nicht an diesem Auto/dieser Strecke gemessen), keine
Boxengasse, kein realistischer Fahrerfehler (=theoretisches Maximum bei
perfekter Ausfuehrung).

**Nutzer moechte sich spaeter noch einmal mit der Frage beschaeftigen, wie
die Strecke/Ideallinie berechnet werden soll** (vertagt, siehe vorheriger
Abschnitt zur Punkte-Glaettung) - diese Rundenzeit-Simulation ist ein
erster Wurf darauf aufbauend, kein finales Ergebnis.

## Fahrbahn als Flaeche statt Mittellinie (NEU, 30.08.2026)

Nutzerauftrag: "ich wuerde gerne versuchen mit dir das orthophoto zu
analysieren und die grenzen der Strecke zu erfassen und statt einer linie die
fahrbahn abzubilden." Ausfuehrliche gemeinsame Bildanalyse (mehrere
Zoomstufen, User-Annotationen) vor der Umsetzung:

- Nutzer-Beobachtung: Fahrbahn zeigt sich in verschiedenen Grautoenen, ist
  aber durchgehend durch eine WEISSE Linie begrenzt. Pixel-Stichproben
  (an `crop_straight.png`) bestaetigten: Asphalt UND Linie haben durchweg
  NIEDRIGE Saettigung (Asphalt 0.03-0.08, Linie 0.05-0.11), das trockene
  Gras deutlich hoehere (0.17-0.30) - **Saettigungsschwelle statt
  Farbabstand zu einer gelernten Referenzfarbe** (wie im alten
  `refine_centerline_with_orthophoto()`) ist robuster gegen die
  Grauton-Variation UND erfasst die Linie automatisch mit als Teil der
  Fahrbahn.
- Ueber mehrere von Nutzer bereitgestellte annotierte Bilder aufgeklaert:
  zwei bisher nur referenzierte, nicht rekonstruierte OSM-Wege
  (`SHORTCUT_WAY_IDS` 243040316 + 243040319) sind zwei separate,
  Pylon-abgesperrte Verbindungsstuecke ("A"=obere Abkuerzung,
  "C"=untere Abkuerzung) - im Rennstreckenbetrieb (volle Runde)
  abgesperrt, koennen aber auch als zwei kleinere Teilstrecken/
  Trainingsvarianten genutzt werden. Nutzer hat die Pylon-Positionen
  (20 Punkte, aus 4 Gate-Gruppen) im Bild markiert und digitalisiert
  (`data/track/spreewaldring_pylon_gates.json`, per Farberkennung + LGB-
  World-File-Transformation aus dem Bild extrahiert). WICHTIGE ERKENNTNIS:
  diese Pylon-Reihen sind KEINE Fahrbahnraender entlang der Strecke,
  sondern Quer-Absperrungen an den beiden Enden jeder Abkuerzung (volle
  Fahrbahnbreite an einem Querschnitt, 12.6-15.1m - breiter als die
  Regelbreite, weil die Einmuendungen trichterartig aufgeweitet sind).
  Boxengasse (way 172927499) wird jetzt ebenfalls als eigenes
  Flaechenpolygon erfasst (bisher nur gepunktete Linie im Plot).
- Nutzer-Entscheidung: automatische Randerkennung soll durchgehend
  versucht werden (auch fuer die beiden Verbindungsstuecke, die Gate-
  Punkte dienen nur als Plausibilitaets-Validierung an den beiden Enden,
  kein hartes Pinning) - "die Einmuendungsbereiche sind fuer die
  Ideallinie ohnehin irrelevant, Interpolation reicht".

**Neues Skript `scripts/spreewaldring_track_surface.py`:**
`detect_pavement_edges()` - gleicher senkrechter Scan wie im Basisskript,
aber Klassifikation per `PAVEMENT_SAT_THRESHOLD = 0.13`. Vier Segmente
verarbeitet: Hauptschleife (nutzt die BEREITS orthofoto-verfeinerte+
geglaettete Mittellinie aus `spreewaldring_track_summary.json`, keine
Neuberechnung der Mittellinie selbst), Boxengasse, Verbindungsstueck A,
Verbindungsstueck C (letzte drei: neue Funktionen `resample_open_path()`/
`smooth_offset_open()` fuer offene, nicht-geschlossene Pfade, randgepolstert
statt zyklisch geglaettet).

**Ergebnis (alle 4 Segmente, 100% Erkennungsrate):**
| Segment | Breite Median/Mittel | Laenge |
|---|---:|---:|
| Hauptschleife | 9.60m / 9.83m | 2489.9m |
| Boxengasse | 11.80m / 11.03m | 389.1m |
| Verbindungsstueck A | 9.90m / 12.18m | 57.2m |
| Verbindungsstueck C | 9.40m / 11.66m | 84.7m |

Hauptschleifen-Breite jetzt 9.60-9.83m (vorher 8.0m mit der alten
Farbabstands-Methode) - deutlich naeher an der Betreiberangabe (10m),
bestaetigt die Vermutung, dass die alte Methode an der weissen Linie
stoppte statt sie mit einzuschliessen.

**Gate-Validierung** (automatisch erkannte Breite an der naechstgelegenen
Streckenstelle vs. Pylon-Spannweite): an allen 4 Querschnitten liegt die
Automatik (15-18m) etwas ueber der Pylon-Spannweite (12.6-15.1m) - plausibel
(Automatik rutscht an den Einmuendungstrichtern tendenziell zu breit), aber
richtige Groessenordnung. Laut Nutzer fuer die Ideallinie irrelevant, daher
nicht weiter optimiert.

**Outputs:** `results/spreewaldring_track_surface.png` (vier Flaechen-
polygone auf Orthofoto-Hintergrund), `results/spreewaldring_track_surface_summary.json`
(Mittellinie, linker/rechter Rand, Polygon, Breiten-Array pro Punkt, Gate-
Validierung je Segment).

**Aufruf:** `.venv/bin/python scripts/spreewaldring_track_surface.py`

**NACHTRAG (30.08.2026) - Glaettungsfenster fuer Randbreite korrigiert:**
Nutzer markierte die echten weissen Linien in zwei Kurven (Screenshot-
Annotation) und bemerkte: Polygone wirken zu grob, folgen der Kurve nicht
eng genug. Diagnose: `offset_left_m`/`offset_right_m` wurden mit dem von
`spreewaldring_track.py` uebernommenen `SMOOTH_WINDOW_M=90m` geglaettet -
das war fuer die MITTELLINIEN-Position kalibriert (Rauschen durch
Farbklassifikation auf Geraden), nicht fuer die RANDBREITE, die sich an
Kurven/Einmuendungen auf viel kuerzerer Distanz aendert (an der
Verbindungsstueck-C-Einmuendung z.B. real 8.2m->16.0m Breitensprung
innerhalb von ~15m Bogenlaenge - ein 90m-Fenster mittelt das komplett weg).
Test verschiedener Fenster gegen die Rohbreite (Residuum-Statistik):
90m -> std 0.70m/max 4.73m, 15m -> std 0.45m/max 2.69m, kleiner als 15m
keine weitere Verbesserung (Rauschboden erreicht, da 15m bereits die
kleinste vom bisherigen Code erlaubte Fenstergroesse war). Neue eigene
Konstante `EDGE_SMOOTH_WINDOW_M = 15.0`, nur fuer die Randerkennung -
`SMOOTH_WINDOW_M=90m` bleibt unveraendert fuer die Mittellinien-Position
(dort weiterhin richtig). Ergebnis visuell bestaetigt: Polygon folgt jetzt
eng am echten Asphalt, auch direkt an der Verbindungsstueck-C-Einmuendung.

**NACHTRAG (30.08.2026) - Kiesbett-/Auslaufzonen-Korrektur:** Nutzer
markierte mehrere Kurven-Kiesbetten (Randbereiche, Uebergang zu heller
Kies-/Sandflaeche), wo die Randerkennung ungenau war (Polygon "schnitt
Ecken" bzw. wuchs zu weit ins Kiesbett). DIAGNOSE (an einer konkreten
Scanlinie): Kiesbett hat AEHNLICH NIEDRIGE Saettigung wie Asphalt
(0.08-0.14), ist aber deutlich HELLER (~180-220 vs. ~135-155 auf echtem
Asphalt) - reine Saettigung kann beide nicht trennen. Reine
Helligkeitsobergrenze wuerde aber auch die weisse Randlinie selbst
abschneiden (Peak-Helligkeit ~160-190, im selben Bereich wie Kies) -
Unterscheidung stattdessen ueber die AUSDEHNUNG: Linie nur ~0.6-0.8m breit
(3-4 Pixel), Kiesbett durchgehend ueber mehrere Meter hell. Neue Funktion
`_trim_sustained_bright_run()`: beim Auswaertslaufen vom Streckenmittelpunkt
wird der Rand am Beginn eines ANHALTEND hellen Laufs abgeschnitten, kurze
helle Spitzen (Linie) bleiben unangetastet. Schwellwert ADAPTIV pro
Scanlinie (lokale Asphalt-Referenzhelligkeit + `GRAVEL_BRIGHTNESS_MARGIN`
= 30) statt fest (ein fester Wert von 160 erwies sich als zu aggressiv -
schnitt an manchen Kurven auch legitim etwas helleren Feldrand/Boden mit
ab). Visuell an allen vom Nutzer markierten Stellen bestaetigt: Polygon
folgt jetzt exakt der Asphalt-Kies-Grenze.

**Boxengasse am Boxengebaeude - haerterer Fall, NICHT vollstaendig
geloest:** Nutzer skizzierte zusaetzlich Korrekturen an der Boxengasse
(Polygon wuchs an mehreren Stellen ins Gebaeude hinein). Diagnose: das
weisse Wellblechdach des Boxengebaeudes hat AEHNLICH niedrige Saettigung
UND aehnliche Helligkeit wie die Boxengassen-Fahrbahn selbst (kein
sauberer Helligkeitssprung wie beim Kiesbett) - die Kies-Korrektur greift
hier nicht zuverlaessig (Ausreisser bis 24m "Breite" blieben bestehen).
Workaround: eigenes, schmaleres Scanfenster nur fuer die Boxengasse
(`PIT_LANE_SCAN_HALF_WIDTH_M = 6.0`, vorher gemeinsam mit den
Verbindungsstuecken bei 12.0) - verhindert wenigstens, dass der Scan das
Dach ueberhaupt erreichen kann (Ausreisser sanken auf max. 12m). Ergebnis
an den vom Nutzer markierten Stellen deutlich besser, Boxengasse insgesamt
aber weiterhin unruhiger/ungenauer als die Hauptschleife - offene Frage an
den Nutzer, ob weitere Verfeinerung (z.B. dachspezifische Helligkeits-
heuristik oder manuelle Korrektur wie bei den Pylon-Gates) gewuenscht ist.

**EINSCHRAENKUNGEN:**
- Saettigungsschwelle nur an EINER Stichprobe kalibriert, nicht
  systematisch an allen Bildbereichen geprueft - Schattenkreuzungen der
  Hochspannungsleitung sind eine bekannte Grauzone (Saettigung dort
  uneindeutig 0.07-0.19), werden aber durch die Glaettung ueberbrueckt.
- Boxenmauer (rot/weiss) auf der Boxengassen-Seite: nicht gesondert
  behandelt, implizit ueber dieselbe Saettigungsschwelle erfasst, nicht
  gegen ein Referenzfoto verifiziert.
- Kein Graph-Modell der Streckennetz-Topologie (wo genau Verbindungsstueck
  A/C an die Hauptschleife andockt) - die drei Zusatzflaechen werden
  unabhaengig berechnet/geplottet, nicht automatisch mit der Hauptschleife
  verschmolzen.
- Randerkennung an den Verbindungsstueck-Enden (Einmuendungstrichter)
  unsicherer als in der Mitte, siehe Gate-Validierung oben - laut Nutzer
  fuer die Ideallinie ohnehin irrelevant.

## Erster Ideallinien-Versuch fuer den MX-5 ND (NEU, 30.08.2026)

Nutzerauftrag: "Moechtest du mal einen ersten Anlauf unternehmen fuer das
gruene Polygon eine Ideallinie ... zu berechnen?" Direkte Folgearbeit auf
der neuen Fahrbahn-Flaeche (`spreewaldring_track_surface.py`) und der
bestehenden Rundenzeit-Simulation (`spreewaldring_lap_simulation.py`, dort
schon als "systematisch pessimistisch" markiert, weil bisher nur die
Mittellinie gefahren wurde).

**Neues Skript `scripts/spreewaldring_racing_line.py`:** Kruemmungs-
minimierung ("elastic band") statt vollem Minimalzeit-Optimalsteuerungs-
problem - Linie als seitlicher Versatz n(s) von der Mittellinie, begrenzt
durch den Fahrbahnkorridor (linker/rechter Rand aus
`spreewaldring_track_surface_summary.json`) minus Sicherheitsabstand fuer
die halbe MX-5-Breite (ANNAHME 1.74m, nicht G184-spezifisch verifiziert).
Iterativ (3000 Iterationen) wird jeder Punkt in Weltkoordinaten Richtung
Mittelpunkt seiner Nachbarn gezogen, dann auf den Korridor zurueckgeclippt -
konvergiert zu einer glatten Linie, die klassisches "Aussen-Innen-Aussen"
zeigt, OHNE dass Kurvenein-/-ausgaenge explizit programmiert wurden (reines
Resultat der Kruemmungsminimierung unter den Korridor-Grenzen).

**Bewertung:** Ergebnis auf gleichmaessige Bogenlaenge resampled,
Kruemmungsradius neu berechnet (gleiche Methode wie ueberall im Projekt),
durch das UNVERAENDERTE Rundenzeit-Modell aus `spreewaldring_lap_
simulation.py` gejagt (gleiches Traktionsmodell, gleiche mu-Bandbreite
1.0-1.3) - direkter Vergleich zur Mittellinie moeglich.

**Ergebnis:**
| Szenario | Rundenzeit Mittellinie | Rundenzeit Ideallinie | Verbesserung |
|---|---:|---:|---:|
| konservativ (mu=1.0) | 110.52s | 100.51s | 10.0s (9.1%) |
| optimistisch (mu=1.3) | 99.54s | 90.99s | 8.55s (8.6%) |

Ideallinien-Laenge 2369.1m (Mittellinie: 2490.0m) - kuerzer, wie erwartet
durch Kurvenschneiden. Plot (`results/spreewaldring_racing_line.png`)
zeigt visuell plausibles Aussen-Innen-Aussen an allen Kurven, keine
Selbstueberschneidungen/Oszillationen.

**Outputs:** `results/spreewaldring_racing_line.png` (Ideallinie
kruemmungsradius-eingefaerbt auf Orthofoto), `results/spreewaldring_racing_
line_speed_trace.png` (Geschwindigkeitsvergleich Mittellinie/Ideallinie),
`results/spreewaldring_racing_line_summary.json`.

**Aufruf:** `.venv/bin/python scripts/spreewaldring_racing_line.py`

**EINSCHRAENKUNGEN:**
- Kruemmungsminimierung ist ein bekannter, aber NAEHERUNGSWEISER Proxy fuer
  minimale Rundenzeit, kein echtes Optimalsteuerungsproblem - an Kurven mit
  sehr unterschiedlicher Geschwindigkeit vorher/nachher waere eine
  zeitoptimale Linie tendenziell anders (spaeterer Scheitelpunkt fuer
  bessere Kurvenausgangsbeschleunigung).
- Fahrzeugbreite (1.74m) ist eine Annahme, nicht fuer G184 verifiziert.
- Gleiche Einschraenkungen wie `spreewaldring_lap_simulation.py` (kein
  kombinierter Reifenkraftkreis, kein Gewichtstransfer, mu-Bandbreite ist
  Literaturschaetzung).
- Nur Hauptschleife (gruenes Polygon) - keine Ideallinie fuer Boxengasse/
  Verbindungsstuecke.
- Geschwindigkeitsvergleich-Plot legt beide Kurven ueber dieselbe
  s-Achse, obwohl Ideallinie (2369m) und Mittellinie (2490m)
  unterschiedliche Gesamtlaenge haben - Positionen sind daher nur
  naeherungsweise vergleichbar, kein Punkt-fuer-Punkt-Abgleich.

## Alternierende Linie/Geschwindigkeits-Optimierung + interaktive Visualisierung (NEU, 30.08.2026)

Nutzerfrage: "Wie aufwendig wird das, wenn ich dich bitte, eine tatsaechliche
Bestzeitrunde ... zu berechnen." Empfehlung (vor Umsetzung mit Nutzer
abgestimmt): kein volles Optimalsteuerungsproblem, sondern ein alternierendes
Verfahren (Linie<->Geschwindigkeit abwechselnd, plus kombinierter
Reifenkraftkreis) - Nutzer stimmte zu, bat zusaetzlich um eine visuelle
Darstellung des Optimierungsprozesses zum Zusehen.

**Neues Skript `scripts/spreewaldring_racing_line_optimal.py`:**
- `simulate_lap_combined_friction()`: wie das bisherige Zweipass-Rundenzeit-
  modell, aber mit KOMBINIERTEM Reifenkraftkreis (a_long_verfuegbar =
  sqrt((mu*g)^2 - a_lat^2), a_lat=v^2/R) statt unabhaengiger Laengs-/
  Quergrenze - reduziert sich bei a_lat=0 exakt auf das alte Modell. "Nicht
  bremsen wenn Vollgas moeglich" war schon im alten Zweipass-Modell erfuellt
  (keine neue Arbeit noetig).
- `optimize_alternating()`: 24 aeussere Iterationen (Geschwindigkeit bei
  fixierter Linie loesen -> Linie anhand Querbeschleunigungs-Auslastung
  lokal nachjustieren, hoeher ausgelastete Punkte staerker Richtung
  groesserem Radius gezogen). Bei jeder Iteration wird ein Snapshot
  gespeichert (fuer die Visualisierung).
- WICHTIGER BEFUND: das Verfahren konvergiert NICHT monoton - Rundenzeit
  verbessert sich zunaechst stark (Iteration 0->3: 99.6s->88.4s bei
  mu=1.3), driftet danach ueber weitere Iterationen wieder leicht nach oben
  (bis 91.8s bei Iteration 23). Fix: beste ueber alle Iterationen gefundene
  Linie wird verwendet (`best_snapshot`), nicht blind die letzte.

**Ergebnis:**
| Modell | mu=1.0 | mu=1.3 |
|---|---:|---:|
| Mittellinie | 110.52s | 99.54s |
| Kruemmungsminimierung | 100.51s | 90.99s |
| Alternierend optimiert | 96.03s | 86.98s |

Nochmal ~4.5% schneller als reine Kruemmungsminimierung (Iteration 3 von 24,
mu=1.3 waehrend der Optimierung selbst verwendet).

**Interaktive Visualisierung** (Nutzerwunsch "dem Optimierungsprozess
zusehen"): da die gesamte Rechnung nur ~3.5s dauert, ist eine ECHTE
Live-Ansicht waehrend der Rechenzeit nicht sinnvoll - stattdessen alle 24
Iterations-Snapshots gespeichert und als abspielbare/scrubbare Animation
aufbereitet (Canvas-Zeichnung, kein Orthofoto-Hintergrund - bewusst
schematische Streckendarstellung statt Foto, siehe unten). Als Artifact
veroeffentlicht: https://claude.ai/code/artifact/7e889184-86c6-4e0d-b8fd-bdf83798accc
(Titel "Ideallinie Spreewaldring") - Track-Ribbon + nach Geschwindigkeit
eingefaerbte Linie je Iteration, Konvergenz-Sparkline mit Markierung der
besten Iteration, Play/Pause/Scrub-Steuerung, Endergebnis-Vergleichstabelle
beider mu-Szenarien.

Design: dunkles "Telemetrie-Konsolen"-Thema (bewusst einthemig, kein Hell/
Dunkel-Umschalten - passend zum Motorsport-Telemetrie-Referenzpunkt),
Big Shoulders Display/IBM Plex Sans/IBM Plex Mono. Beim Bau zwei Bugs
gefunden+behoben: fehlendes `<meta charset="utf-8">` (Sonderzeichen wie
"·"/"ü" wurden falsch dargestellt), und eine zu weit gefasste CSS-Regel
(`canvas{position:absolute...}` traf ALLE Canvas-Elemente statt nur die
Hauptkarte, riss die kleine Konvergenz-Sparkline aus ihrem Panel) - beide
lokal per Preview-Server nachgestellt und verifiziert, bevor final
veroeffentlicht.

**Outputs:** `results/spreewaldring_racing_line_optimal_summary.json`
(finale Linie, alle 24 Snapshots, Vergleichszahlen beider mu-Szenarien).

**Aufruf:** `.venv/bin/python scripts/spreewaldring_racing_line_optimal.py`

**EINSCHRAENKUNGEN:**
- Weiterhin NICHT das volle Optimalsteuerungsproblem - die Linien-Update-
  Heuristik ist ein plausibler, nicht mathematisch bewiesener Proxy fuer
  "Richtung minimaler Rundenzeit".
- Kraftkreis nutzt EINEN mu-Wert fuer Laengs- UND Querrichtung (isotroper
  Reifen).
- Kein Gewichtstransfer, keine Aero - gleiche Einschraenkungen wie die
  vorherigen Rundenzeit-Modelle.
- Fahrzeugbreite (1.74m) weiterhin Annahme.
- Konvergenz ueber feste Iterationsanzahl (24), kein formales
  Abbruchkriterium - "beste gefundene Iteration" ist ein Sicherheitsnetz,
  kein Beweis lokaler Optimalitaet.
- Animation nutzt nur das mu=1.3-Szenario (mit dem optimiert wurde) fuer
  die Snapshot-Sequenz; die Vergleichstabelle zeigt aber beide Szenarien
  (mu=1.0 separat auf der finalen Linie berechnet, nicht animiert).

## Lokale Kurven-Nachoptimierung + Orthofoto/Kurvennummern in der Animation (NEU, 30.08.2026)

Nutzerfragen: (1) "koennen wir ... auch einzelne kurven optimieren lassen?
also die optimierung nicht auf den gesamten kurs anwenden?", (2) "kannst du
mir das luftbild hinter die strecke legen und die kurven nummerieren?",
(3) "kannst du mir das auch lokal starten lassen ohne artifact?"

**Lokale Kopie ohne Artifact:** `results/spreewaldring_racing_line_animation.html`
ist eine vollstaendig eigenstaendige Kopie derselben Seite (alle Daten
eingebettet) - kann direkt per Doppelklick/Drag&Drop in einen Browser
geoeffnet werden, kein Server noetig (einzige externe Abhaengigkeit: Google
Fonts, faellt bei fehlender Verbindung auf System-Schrift zurueck). Wird bei
jeder Aktualisierung mit-aktualisiert.

**Orthofoto-Hintergrund + Kurvennummern:** Crop der LGB-Orthofoto-Kachel
(Fahrbahn-Bounding-Box + 20m Rand, auf 1400px Kantenlaenge verkleinert,
JPEG q=82, ~330KB) als Base64 in die Seite eingebettet, per Canvas
`drawImage()` hinter der Streckenkontur gezeichnet (dezentes Scrim
rgba(18,23,27,0.32) darueber fuer Lesbarkeit von Linie/Zahlen). Fahrbahn-
Ribbon-Fill entfernt (nur noch Konturlinie), damit das Foto durchscheint.
Kurvennummern aus der bereits vorhandenen Kurvenerkennung
(`corners_refined` in `spreewaldring_track_summary.json`), nach s_apex_m
sortiert, durchnummeriert - EINE Korrektur noetig: die letzte Kurve (s=2487m)
und die erste (s=0m) sind wegen des zyklischen Schliesspunkts dieselbe
physische Kurve (nur 2.8m auseinander, die lineare Merge-Logik in
`find_corners()` erkennt das nicht, da sie nicht zyklisch ueber den
Array-Rand hinweg prueft) - manuell in der Export-Logik zusammengefuehrt
(11 statt 12 Kurven). Kurve 1 liegt korrekt am Start-Ziel-/Boxengassen-
Bereich (top-rechts, UTM ~409975/5761665) - passt zur urspruenglichen
Streckenrekonstruktion.

**Neues Skript `scripts/spreewaldring_racing_line_corner.py`:** lokale
Nachoptimierung EINER Kurve, aufbauend auf der besten globalen Iteration
(3) aus `spreewaldring_racing_line_optimal.py`. Nur Punkte in einem
Fenster um die Kurve werden bewegt (Hann-Fenster/Cosinus-Rampe fuer
sanften Uebergang zur eingefrorenen Restrecke), der Rest bleibt exakt
eingefroren - Geschwindigkeitsloesung laeuft weiterhin ueber die GESAMTE
Runde (Bremszonen haengen von der naechsten Kurve ab).

WICHTIGE BESONDERHEIT Kurve 1: liegt genau am Schliesspunkt der Schleife
(Index 0 = Index 829) - das Fenster muss ZYKLISCH ueber den Schliesspunkt
gebildet werden, sonst fehlt die Anfahrt von der Start-Ziel-Geraden
(Nutzerwunsch: "Kurve 1 wirklich von aussen anfahren, nahe der
Boxenmauer"). Geloest ueber Modulo-Indizierung (Fenster s=[-150m,+216.5m]
relativ zum Apex, wickelt sich um Index 0 herum in die letzten ~150m der
Start-Ziel-Geraden) - OHNE die globale Streckenparametrisierung
(LOOP_START_NODE_IDX) zu aendern, die in allen anderen Skripten/JSON-
Dateien verwendet wird.

BUG GEFUNDEN+BEHOBEN waehrend der Entwicklung: erster Versuch der
Endauswertung vergass, die lokal veraenderte Linie vor der Rundenzeit-
Berechnung auf gleichmaessige Bogenlaenge zu resamplen (die Punktabstaende
im Fenster sind nach der Optimierung nicht mehr exakt 3m) - `simulate_lap()`
nimmt aber Gleichverteilung an, dadurch zunaechst absurde Ergebnisse
(Rundenzeit schien um 5s schlechter zu werden, obwohl die interne,
ds-korrekte Kraftkreis-Simulation eine leichte Verbesserung zeigte). Fix:
wie im globalen Skript vor der Endauswertung `resample_closed_loop()`
anwenden.

**Ergebnis Kurve 1** (R=24.0m, moderate Kurve, war bereits Teil der
globalen Optimierung): Verbesserung nur marginal (+0.04s bei mu=1.0,
-0.02s/leicht schlechter bei mu=1.3 - im Rauschbereich der Diskretisierung).
Nachvollziehbar: Kurve 1 ist keine besonders enge Kurve, die globale
Optimierung hatte sie schon gut erfasst. Fuer eine deutlichere Demonstration
waere eine engere Kurve (z.B. Kurve 8, R=11.5m) ein besserer Kandidat -
noch nicht probiert.

**Animation erweitert um zweite Phase:** `results/spreewaldring_racing_line_animation.html`
zeigt jetzt Phase 1 (Iterationen 0-23, globale Optimierung) UND Phase 2
(ab Iteration 24, lokale Kurve-1-Nachoptimierung) in derselben Zeitleiste/
demselben Scrubber - Phasenbezeichnung im Readout, gestrichelte Trennlinie
in der Konvergenz-Sparkline, aktives Optimierungsfenster wird auf der
Karte dezent hervorgehoben (nur waehrend Phase 2 sichtbar). "Beste
gefundene Iteration" wird jetzt dynamisch ueber BEIDE Phasen berechnet
(nicht mehr aus der alten, nur-global gueltigen `best_iteration`-Kennzahl).

**Aufruf:** `.venv/bin/python scripts/spreewaldring_racing_line_corner.py`
(optimiert aktuell Kurve 1, siehe `CORNER_WINDOWS_M` fuer weitere Kurven -
Fenstergrenzen muessen pro Kurve manuell festgelegt werden, kein
automatisches Fenster-Sizing).

**Outputs:** `results/spreewaldring_racing_line_corner1_summary.json`.

## Zwei neue Logs vom 31.08.2026 + Ausrollversuch-Fund (31.08.2026)

Zwei neue .dlg-Logs aus Google Drive nachgeladen: `2026-08-31 081916.dlg`
(morgens, 08:19 Uhr) und `2026-08-31 152038.dlg` (nachmittags, 15:20 Uhr).
Masse pro Log NICHT pauschal angenommen, sondern aus dem geloggten
Tankfuellstand-Kanal `FLI` bestimmt (Nutzerangabe: Tankvolumen 45l, nur
Fahrer 86kg, kein Beifahrer/Gepaeck): Mittel aus Start-/End-FLI-Wert je
Fahrt * 45l * ~0.745 kg/l Benzindichte. Ergebnis: 081916 -> 1176.5 kg
(FLI 54.3%->50.0%), 152038 -> 1174.8 kg (FLI 50.0%->44.1%). Als
`LOG_MASS_OVERRIDE_KG`-Dict in `drivetrain_model_validation.py` UND
`top_speed_validation.py` hinterlegt (gleiches Muster wie der bestehende
Suedtirol-Sonderfall), alle massenabhaengigen Berechnungen fuer diese
beiden Logs nutzen jetzt diesen Wert statt der pauschalen MASS_KG=1180.705.

**Volle Standard-Pipeline auf beiden Logs durchlaufen:**
- `vibration_analysis.py` (IMU): beide bestaetigen die bekannte
  Halterungsresonanz sauber auf allen 3 Achsen (081916: 20.46 Hz;
  152038: 20.85-21.39 Hz) - kein Ausreisser, passt ins etablierte
  21-23 Hz-Muster.
- `brake_event_analysis.py` (Achsenrotation theta): 081916 -> 65.2°
  (R=0.789, n=14, im ueblichen Bereich). **152038 -> 80.4° (R=0.671,
  n=29)** - liegt am oberen Rand der bisherigen Spanne (41.8-80.4°) UND
  mit spuerbar niedrigerer Konzentration (R) als sonst ueblich
  (0.84-0.92) - moeglicherweise die Halterung zwischendurch leicht
  verstellt oder mehr Trail-Braking/gemischte Ereignisse in dieser
  Fahrt. Nicht weiter untersucht, aber bei spaeterer a_lat/a_long-Nutzung
  dieses Logs im Hinterkopf behalten.
- `corner_event_analysis.py` (Kurven): 081916 -> 1 bestaetigte Kurve
  (links, 60.9 km/h, |a_lat| peak 0.36g). 152038 -> 3 bestaetigte Kurven
  (alle rechts, 42-56 km/h, |a_lat| peak 0.82-1.07g). Beide unauffaellig,
  passend zur bisherigen Beobachtung "wenige eindeutige Kurven pro Fahrt".
- `partial_load_model.py` (Teillast): beide Logs liefern brauchbare
  `ActualEnginePercentTorque`-Daten (jetzt 16 statt 14 Logs Kennfeld-Basis),
  Leave-one-log-out-RMSE fuer beide im ueblichen Rahmen (081916: 6.3%,
  152038: 7.0% - Median-Fehler beider unter dem Gesamt-RMSE von 7.1
  Prozentpunkten).
- `drivetrain_model_validation.py` (Vollast): kinematischer Check beider
  Logs unauffaellig (Median|Fehler| 0.40% / 0.44%, wie alle Kern-Logs).
  Volllast-Segmente: 081916 nur 1 (kurze Fahrt/wenig Vollgas), 152038
  gleich 8 Segmente. Gesamtstatistik jetzt 53 statt 44 Segmente,
  Korrelation weiterhin 0.99, Verhaeltnis gemessen/Modell Median 0.94 -
  der bekannte ~6-8%-Bias bleibt stabil, keine Verzerrung durch die
  neuen Logs.
- `top_speed_validation.py`: ein neues Gang-6-WOT-Segment aus 152038
  (154->181 km/h, 11.3s, +0.96% Steigung) - Modell trifft mit
  Gefaellekorrektur gut (gemessen 0.668 vs. Modell bias-korr. 0.500 m/s²,
  im ueblichen Streubereich).

**Besonderer Fund (Nutzeranfrage): echter Ausrollversuch bei 160-175 km/h
im Nachmittagslog.** Neues Skript `scripts/coastdown_analysis.py`
gebaut, um das systematisch zu erfassen (findet automatisch jede Phase
mit Gang=0, APP=0, Kupplung=0, keine Bremsung, in JEDEM Log - nicht nur
diesem einen). Ergebnis ueber alle 58 Logs: **3 solche Ereignisse**, davon
das mit Abstand aussagekraeftigste exakt das vom Nutzer vermutete:

**`2026-08-31 152038`, t=1756.8-1767.3s (10.5s), 166->144 km/h.** Ablauf
(aus den Rohdaten rekonstruiert): bei ~168 km/h im 6. Gang Gas
weggenommen, ausgekuppelt, in Neutral geschaltet (t=1756.2s), Motor
faellt von ~3520 U/min frei (nicht mehr an Antriebsstrang gekoppelt) auf
Leerlaufdrehzahl (~1050-1250 U/min, stabilisiert sich bereits bei 160
km/h) - ab da bis 144 km/h ein sauberes, durchgaengiges Leerlauf-Ausrollen
ueber 10.5s, danach wieder eingekuppelt/Gang eingelegt.

Physikalisch besonders wertvoll: OHNE Motoreingriff wirkt NUR Luft- +
Rollwiderstand auf die Verzoegerung - im Gegensatz zu allen bisherigen
Volllast-/Teillast-Checks ist das Ergebnis **komplett unabhaengig vom
Wirkungsgrad eta** (der bisher mit CdA "gekoppelt, nicht unabhaengig
identifiziert" im externen Referenzdokument als offener Punkt gilt).

**Gefaelle/Steigung UND Wind geprueft (beides Nutzer-Nachfragen) und
beruecksichtigt:** `coastdown_analysis.py` nutzt fuer die Steigung
dieselbe DGM-Infrastruktur wie `top_speed_validation.py`
(`segment_grade()`, bruecken-sicher). Ergebnis fuer dieses Segment:
**-0.18% Gefaelle** ueber 375m (10 GPS-Punkte, Quelle Brandenburg-ALS/
Berlin-WMS) - praktisch eben, nur -21N Gravitationsanteil, erklaert die
Diskrepanz NICHT.

**Wind war der eigentlich grosse Faktor.** Nutzer-Nachfrage "nicht dass
wir Rueckenwind hatten" (31.08.2026) - berechtigt: `coastdown_analysis.py`
fragt jetzt historische Stundenwinddaten (Open-Meteo Archive-API, 10m
Hoehe, gecacht in `data/weather/openmeteo_wind_cache.json`) fuer Ort+
Zeit jedes Ereignisses ab und berechnet die Rueckenwind-Komponente
entlang der Fahrtrichtung (Kanal `Lager` = GPS-Kurs). Fuer dieses
Segment (31.08.2026, 15:50 Uhr lokal, ~52.648°N/13.243°E, noerdlich
Berlin/Kremmen-Korridor, Fahrtrichtung ~5°=Nord): **Wind 16.2 km/h aus
224° (Suedwest)**, das ergibt eine **Rueckenwind-Komponente von +12.6
km/h** (effektive Anstroemgeschwindigkeit v_air also 142 statt 155 km/h
ueber Grund) - ein erheblicher Teil der urspruenglich gefundenen
Diskrepanz war schlicht Wind, kein CdA/Crr-Fehler.

Least-Squares-Fit von CdA/Crr an die gemessene, gefaelle- UND
windkorrigierte v(t)-Kurve (RK4-Integration, Luftwiderstand haengt jetzt
von v_air statt v_ground ab, Details im Skript-Docstring):

| | CdA [m²] | Crr | RMSE v(t) |
|---|---|---|---|
| gefittet (mit Wind+Gefaelle) | 0.444 | 0.0248 | 0.26 km/h |
| Projekt-Referenz, MIT Windkorrektur | 0.647 | 0.0130 | 1.02 km/h |
| Projekt-Referenz, OHNE Windkorrektur (alter Stand) | 0.647 | 0.0130 | 2.89 km/h |

Bei mittlerer Geschwindigkeit (155 km/h, Gefaelleanteil -21N bereits
herausgerechnet): **gemessene Gesamt-Widerstandskraft ~694 N (Luft 408 +
Roll 286). Referenzmodell MIT Windkorrektur sagt 745 N voraus (Luft 595 +
Roll 150) - Ueberschaetzung nur noch ~7%** (vorher, ohne Windkorrektur,
faelschlich auf 855N/~23% geschaetzt - der Wind erklaert also den
GROSSTEIL der urspruenglichen Diskrepanz, aber nicht alles).

**Wichtige Einordnung fuer den bekannten ~6-8%-Bias:** die verbleibende
~7%-Ueberschaetzung des Widerstands (nach Wind+Gefaelle-Korrektur) liegt
GENAU in der Groessenordnung des bereits bekannten WOT-Bias (gemessen/
Modell=0.94). Das ist auf den ersten Blick verlockend als "beide Effekte
sind derselbe CdA/Crr-Fehler" zu lesen - stimmt aber bei genauer
Vorzeichenbetrachtung NICHT: ein zu hoch angesetzter Widerstand wuerde
das WOT-Modell tendenziell UNTERschaetzen lassen (mehr Kraft geht
"verloren"), der beobachtete WOT-Bias geht aber in die GEGENTEILIGE
Richtung (Modell UEBERschaetzt die Beschleunigung). Damit die beiden
Effekte (zu hoher Modell-Widerstand UND Modell-Overshoot bei WOT)
gleichzeitig stimmen, muss der Fehler bei eta (Wirkungsgrad, aktuell
0.93 angenommen) sogar GROESSER sein als der rohe 6-8%-Bias vermuten
laesst - die Ausroll-Messung wirkt dem WOT-Bias entgegen, nicht mit ihm.
Diese Schlussfolgerung ist nach der Windkorrektur inhaltlich UNVERAENDERT
(nur die Groessenordnung der CdA/Crr-Abweichung selbst ist jetzt viel
moderater: ~7% statt der urspruenglich faelschlich ermittelten ~23%).
NICHT weiter aufgeloest (eta selbst wurde nicht neu gefittet).

**Einschraenkung:** ein einzelnes ~22 km/h breites Ausrollfenster
constrained CdA und Crr nur schwach gegeneinander (beide wirken im selben
Geschwindigkeitsbereich aehnlich stark) - die GESAMT-Widerstandskraft bei
der gemittelten Geschwindigkeit ist die verlaesslichere Kennzahl als die
einzelnen gefitteten CdA/Crr-Werte. Die Windkorrektur selbst hat eigene
Unsicherheiten (Open-Meteo-Stundenwerte auf 0.1°-Ortsraster interpoliert,
10m-Referenzhoehe statt tatsaechlicher Fahrzeughoehe, als ueber die
~10.5s konstant angenommen) - bei einer verbleibenden Diskrepanz von nur
~7% ist Restunsicherheit aus der Windabschaetzung selbst nicht
auszuschliessen. Die zwei anderen gefundenen Ereignisse (2026-08-27
170339 bei 43-52 km/h mit sehr starkem Rueckenwind +15.8 km/h, und ein
kuerzeres 4.6s-Fenster 144->136 km/h im selben 152038-Log) sind zu
kurz/langsam fuer einen belastbaren CdA-Fit (CdA lief beim Fit an die
untere Grenze 0.1 m² - Geschwindigkeitsbereich zu schmal, um Luft- von
Rollwiderstand zu trennen) - nur das Hauptereignis (166->144 km/h) ist
belastbar genug fuer die obige Einordnung.

Outputs: `results/coastdown_analysis_summary.json`,
`results/coastdown_2026-08-31_152038_1757s.png` (Hauptereignis, jetzt mit
Wind-Referenzlinien), plus zwei weitere PNGs fuer die schwaecheren
Ereignisse. Wind-Rohdaten gecacht in `data/weather/openmeteo_wind_cache.json`
(ein API-Aufruf pro Tag+Ort, weitere Analysen brauchen kein erneutes Netz).

**NAECHSTER SCHRITT (Empfehlung, nicht umgesetzt):** falls der Nutzer
gezielt weitere Ausrollversuche faehrt (Vollgas freikuppeln von hoher
Geschwindigkeit moeglichst bis zum Stillstand, mehrfach), liesse sich CdA
und Crr sauber getrennt bestimmen und der eta-Verdacht direkt pruefen -
waere die naechste sinnvolle Messfahrt fuer dieses Projekt.

## Vier neue Logs vom 01.09.2026: Lenkwinkel-Kanal endlich da + zweiter Ausrollversuch-Fund

Vier neue .dlg-Logs: `2026-09-01 070451.dlg`, `152031.dlg`, `162514.dlg`,
`164308.dlg`. Masse wie etabliert aus `FLI` bestimmt, diesmal robuster
(Median der ersten/letzten 10 Samples statt Einzelwert - noetig, weil
`162514` sehr verrauschte FLI-Werte zeigt, vermutlich Tanksloshing bei
einer dynamischeren Fahrt): 1172.6 / 1171.3 / 1168.3 / 1169.4 kg.

**GROSSER FUND: `STEER_ANGL_EPS` (Lenkwinkel) + `STEER_SPD_EPS`
(Lenkgeschwindigkeit) sind in allen 4 Logs vorhanden!** Der Nutzer hatte
einen gezielten Versuch angekuendigt, das ist das Ergebnis - erfolgreich.
Werteplausibilisiert: Bereich ca. ±390 bis ±527°, Nullpunkt nahe 0
(Mittelwerte -55 bis +8° je Log) - passt zu einem Lenkradwinkel bei einem
Auto mit ~2.5-3 Lenkradumdrehungen von Anschlag zu Anschlag (MX-5 ND).

**Sofort-Kreuzvalidierung gegen die bereits bestaetigten Kurven aus
`corner_event_analysis.py`** (5 Rechtskurven in `2026-09-01 152031`):
4 von 5 zeigen waehrend des Kurvenfensters klar NEGATIVE
`STEER_ANGL_EPS`-Werte (bis -150°) - konsistentes Vorzeichen
(negativ=rechts in dieser PID-Konvention) ueber alle vier. Die fuenfte
(t=1602-1604s, v=71.7 km/h, nur 0.61g peak - die schwaechste der 5,
vermutlich sanfte Autobahn-Ausfahrt) zeigt nur 0.2-3.7° - physikalisch
plausibel (bei hoher Geschwindigkeit reicht ein kleiner Lenkwinkel fuer
denselben Kurvenradius). **Erste Einschaetzung: das Signal sieht sauber
und belastbar aus** - im Gegensatz zum bisherigen Gyroskop-Ansatz
(Halterungswackeln dominiert dort das Signal bei normaler Fahrt, siehe
"Quergrip-/g-g-Auswertung"-Abschnitt oben) sollte ein direkter
Lenkwinkelsensor davon UNABHAENGIG und damit potenziell fuer eine
KONTINUIERLICHE Kurvenerkennung/-analyse geeignet sein - noch nicht
weiter ausgebaut (Kalibrierung Lenkuebersetzung -> Radeinschlag,
Korrelation gegen GPS-Kurs bei schwachen Kurven, Vorzeichenkonvention
end-to-end pruefen), aber ein sehr vielversprechender naechster Schritt
fuer die Quergrip-Frage.

**Standard-Pipeline durchgelaufen** (IMU/Kurven/Bremsereignisse/
Teillast/Vollast), alle 4 Logs unauffaellig:
- IMU: 17.8-22.4 Hz Resonanz auf allen Achsen, passt ins bekannte Muster.
- Achsenrotation theta: 78.2°/59.0°/40.8°/83.1° (R=0.75-0.96) - im
  bisherigen Streubereich (jetzt [40.8, 83.1]° ueber 13 Logs).
- Kurven: 0/5/0/0 bestaetigte Kurven (152031 die einzige mit laengerem
  kurvigem Streckenabschnitt).
- Teillast-Kennfeld: jetzt 20 statt 16 Logs mit Drehmoment-Kanal,
  Gesamt-RMSE 7.0pp (stabil). Alle 4 neuen Logs unauffaellig (RMSE
  5.8-7.1%). NEBENBEFUND (nicht abschliessend geklaert): `2026-08-25
  081538` zeigt in dieser Kreuzvalidierungsrunde nur noch n=242 statt
  vorher n=4453 bei aehnlichem RMSE - vermutlich verschiebt sich die
  Menge der "robusten" (ETC,RPM)-Bins durch die neuen Logs, noch nicht
  tiefer untersucht, keine Aenderung am Kennfeld-Ergebnis selbst.
- Vollast: 57 statt 53 Segmente (4 neue aus 152031 (3x) und 164308
  (1x)), Korrelation 0.98, Verhaeltnis gemessen/Modell Median weiterhin
  0.94 - Bias bleibt stabil.
- Kein neues Gang-6-Vmax-Segment (keine der 4 Fahrten mit sustained
  >=170 km/h in Gang 6).

**Zweiter, WEIT BESSERER Ausrollversuch gefunden:
`2026-09-01 152031`, t=2464.3-2487.2s, 145->104 km/h, 23.0s.** Mit
Abstand das breiteste bisher gefundene Fenster (41 km/h Spanne
statt vorher max. 22 km/h) - deutlich bessere CdA/Crr-Trennschaerfe.
Gefaelle -0.17% (vernachlaessigbar), Fahrtrichtung sehr stabil bei 338°
(Std nahezu 0 ueber die ganze Ereignisdauer, siehe Rohdaten-Check).

**Ueberraschung: das Referenzmodell (CdA=0.647 m², Crr=0.013) trifft
die Messung hier PERFEKT, aber NUR OHNE Windkorrektur** (RMSE ohne Wind
0.40 km/h, MIT Wind-Korrektur 1.97 km/h - deutlich schlechter). Open-Meteo
meldete fuer diesen Zeitpunkt/Ort einen Gegenwind-Anteil von -7.0 km/h
(Wind 20.7 km/h aus 268°, Fahrtrichtung 338°) - dieser scheint fuer das
konkrete 23s-Fenster nicht zuzutreffen (Stundenaufloesung von Open-Meteo
kann kurzfristige Boeen/lokale Windverhaeltnisse nicht abbilden, siehe
Boen bis 40+ km/h an manchen Tagen dieser Woche). Gefitteter CdA=0.531 m²/
Crr=0.0163 liegt nahe an den Referenzwerten - der Fit “kompensiert”
teilweise den fehlerhaften Windterm, ist also selbst nicht 100% sauber,
aber die Kernaussage (Referenzmodell OHNE Wind passt hier fast perfekt)
ist robust, weil sie direkt aus den Rohdaten ablesbar ist (Plot, siehe
unten), nicht nur aus dem Fit.

Physikalische Gegenprobe ohne jedes Modell: Δv=41 km/h=11.39 m/s in
23.0s -> a=0.495 m/s² -> F=580 N bei 1171.3 kg. Referenzmodell (CdA=0.647,
Crr=0.013, ohne Wind) bei v_mean=124.5 km/h sagt 607 N voraus - Differenz
nur 27N (~4.5%), passt gut zur obigen Einschaetzung.

**Einordnung im Vergleich zum ersten Ausrollversuch (31.08., siehe oben):
das Bild ist jetzt weniger eindeutig als zunaechst gedacht.** Der erste
(schmalere, 22 km/h) Versuch zeigte eine ~7%-Widerstandsueberschaetzung
NACH Windkorrektur. Der zweite (breitere, statistisch deutlich
belastbarere, 41 km/h) Versuch zeigt dagegen eine nahezu PERFEKTE
Uebereinstimmung mit dem Referenzmodell, aber nur OHNE Windkorrektur -
und die Windkorrektur-Qualitaet selbst (Open-Meteo Stundenwerte) ist bei
kurzen Ereignissen (Sekunden bis Minuten) offenkundig nicht praezise
genug, um verlaesslich zwischen "kleiner CdA/Crr-Fehler" und
"Windschaetzungs-Unsicherheit" zu unterscheiden. **Vorlaeufiges Fazit:
CdA=0.647/Crr=0.013 sind wahrscheinlich naeher an der Realitaet als der
erste Versuch (mit seiner grossen Windkorrektur) vermuten liess** - die
eta-Hypothese fuer den ~6-8%-WOT-Bias bleibt die einfachste Erklaerung
(sauberer sogar: wenn CdA/Crr korrekt sind, muss der GESAMTE WOT-Bias auf
eta zurueckgehen, keine Gegenrechnung mehr noetig), ist aber weiterhin
NICHT abschliessend bewiesen. Fuer eine robuste Antwort waeren mehrere
breite (>=30 km/h) Ausrollversuche noetig, idealerweise bei WENIG Wind
(Wetterbericht vorher pruefen) oder mit einer praeziseren lokalen
Windmessung als stuendlichen Reanalyse-Daten.

Zwei weitere, schmalere Ausrollfenster im selben Log (116->109 km/h,
5.3s und 103->94 km/h, 8.0s) sind wie erwartet zu schmal fuer einen
belastbaren CdA-Fit (Crr lief beim Fit an die untere Grenze 0) - nicht
weiter verwertet.

Outputs: `results/coastdown_2026-09-01_152031_2464s.png` (das breite,
aussagekraeftige Ereignis), zwei weitere PNGs fuer die schmalen
Ereignisse, `results/coastdown_analysis_summary.json` aktualisiert (6
Ereignisse gesamt ueber 62 Logs).

**NACHTRAG (Nutzer-Einwand, berechtigt): Windschatten-Effekt (Draften
hinter einem Vordermann) nicht ausschliessbar - macht die Sache eher
UNSICHERER, nicht sicherer.** Position des breiten Ereignisses:
52.726-52.732°N / 13.216-13.212°E (noerdlich Berlin, Richtung 338°=NNW,
vermutlich A10-Ring oder B-Strasse im ueblichen Fahrgebiet). Die Logs
enthalten KEINEN Abstands-/Radarsensor oder sonstigen Kanal, der die
Anwesenheit eines Vorderfahrzeugs pruefen koennte - weder bestaetigbar
noch ausschliessbar mit den vorhandenen Daten.

Wichtig fuer die Einordnung: Windschatten wuerde den gemessenen
Luftwiderstand KUENSTLICH SENKEN - genau in dieselbe Richtung wie ein zu
klein angesetztes CdA. Das bedeutet: die vorherige Schlussfolgerung "das
breite Ereignis bestaetigt CdA=0.647/Crr=0.013 als vermutlich korrekt"
ist NICHT robust gegen diesen Effekt - waere waehrend dieses Ereignisses
tatsaechlich gedraftet worden, wuerde das echte (windschatten-freie) CdA
sogar HOEHER als 0.647 liegen, nicht niedriger, und die "perfekte
Uebereinstimmung ohne Windkorrektur" waere dann eher Zufall (zwei sich
teilweise aufhebende Effekte: echtes CdA hoeher als angenommen,
Windschatten senkt den gemessenen Wert wieder auf den angenommenen
Referenzwert) statt eine echte Bestaetigung.

**Konsequenz: das Gesamtbild aus den bisherigen 2 aussagekraeftigen
Ausrollversuchen bleibt uneindeutig - nicht nur wegen der
Windschaetzungs-Genauigkeit (siehe oben), sondern jetzt zusaetzlich wegen
des nicht kontrollierbaren Windschatten-Risikos.** Fuer eine wirklich
belastbare CdA/Crr-Bestimmung braucht es weiterhin mehrere breite
Ausrollversuche - UND dabei nach Moeglichkeit auf freier Strecke ohne
Vorderfahrzeug in Sichtweite (Nutzer kann das beim Fahren selbst
sicherstellen/vermerken, auch ohne zusaetzliche Sensorik). Bis dahin
sind BEIDE bisherigen CdA/Crr-Ablesungen aus den Ausrollversuchen mit
Vorsicht zu behandeln, die eta-Hypothese fuer den WOT-Bias bleibt eine
plausible, aber nicht bewiesene Arbeitshypothese.

## Kontinuierliche Quergrip-Schaetzung aus Lenkwinkel — erste Version (01.09.2026)

Nutzeranfrage nach der Gyro/Lenkwinkel-Korrelationspruefung (siehe oben):
"kannst du das bauen, bitte" - gemeint war ein Modell, das den neuen
Lenkwinkel-Kanal (`STEER_ANGL_EPS`) nutzt, um KONTINUIERLICH (nicht nur
in den paar bestaetigten Kurvenereignissen) eine Querbeschleunigung zu
schaetzen. Neues Skript `scripts/steering_lateral_model.py`.

**Methodik:** einfaches kinematisches Modell ohne Schwimmwinkel-Korrektur,
`Giergeschwindigkeit = k * Lenkwinkel * Geschwindigkeit`, `a_lat = v *
Giergeschwindigkeit`. k (fasst Lenkuebersetzung und Radstand in einer
Konstante zusammen, beide nicht einzeln bekannt) wird gegen die bereits
GPS+Gyro-kreuzvalidierten Kurven aus `corner_event_analysis.py` kalibriert
(lineare Regression ohne Achsenabschnitt).

**Wichtiger Nebenfund/Bugfix beim Kalibrieren:** der erste Kalibrierlauf
zeigte einen deutlichen Ausreisser (Lenkwinkel nahezu 0° bei angeblich
+18.9°/s bestaetigter Gierrate, physikalisch nicht plausibel) -
Ueberpruefung der Rohdaten (`2026-09-01 152031`, t=1602-1604s) zeigte:
GPS-Genauigkeit (`Horz Genauigkeit`) lag kurz vor Fensterbeginn bei
**200m** (vermutlich frisch wiedererlangter GPS-Empfang), noch bei
8.7m am Fensterbeginn - `corner_event_analysis.py` hatte bisher GAR
KEINEN Genauigkeitsfilter (nur eine Mindestbasisstrecke als grobe
Plausibilitaets-Annahme). **Fix in `corner_event_analysis.py`:** neuer
Filter `GPS_MAX_HORZ_ACC_M = 20.0` (gleicher Schwellwert wie in
`top_speed_validation.py`), verwirft GPS-Fixe mit schlechterer Genauigkeit
VOR der Kursberechnung. Ergebnis nach Neulauf: **13 statt 15 bestaetigte
Kurven insgesamt** - der beschriebene Ausreisser ist weg (152031: 4 statt
5 Kurven), UND eine zusaetzliche, vermutlich ebenfalls unsichere Kurve in
`2026-08-31 081916` (war ohnehin die schwaechste dort, 0.36g peak) fiel
ebenfalls raus. **Direkter Nutzen des neuen Lenkwinkel-Kanals: deckt einen
echten methodischen Fehler in einem etablierten Skript auf**, nicht nur
ein neues Feature.

**Kalibrierergebnis (nach dem Fix):** n=4 Kalibrierpunkte (alle aus
`2026-09-01 152031`, ALLE Rechtskurven - keine Linkskurve in einem
Lenkwinkel-Log verfuegbar), k=0.01727, R²=-0.04 (schwach - siehe
Kalibrierplot `results/steering_lateral_calibration.png`: zwei
erkennbare Geschwindigkeits-Cluster (~40 und ~65 km/h), innerhalb derer
die Punkte grob konsistent sind, zwischen denen die einfache lineare
Form aber nicht perfekt passt - klassisches Untersteuerungs-Signatur-
Muster, das ein einfaches `k*Lenkwinkel*v`-Modell ohne
geschwindigkeitsabhaengigen Nenner nicht abbilden kann). Leave-one-out
RMSE 5.03°/s bei gemessenen Werten von 12-22°/s (~25-40% relativer
Fehler) - **k selbst ist noch UNSICHER, dringend mehr/breitere
Kalibrierpunkte noetig (v.a. Linkskurven!), sobald weitere Logs mit
Lenkwinkel UND bestaetigten Kurven vorliegen.**

**Aber: die eigentliche Staerke zeigt sich unabhaengig von der k-Praezision.**
Kontinuierliche a_lat-Spur ueber die ganze `2026-09-01 152031`-Fahrt
(46 Minuten) sieht sauber aus (`results/steering_lateral_2026-09-01_152031_trace.png`):
klarer Nulldurchgang bei Geradeausfahrt, deutliche, plausible Ausschlaege
bei echten Manoevern (Stadtverkehr 0-10 min, Kurvenpassagen 17-25 min,
Autobahnabschnitt ab 35 min ruhig), die 4 Kalibrierpunkte fallen sichtbar
mit den groessten Peaks zusammen. Rauschboden bei bestaetigter
Geradeausfahrt (|Lenkwinkel|<10°) ueber alle 4 Lenkwinkel-Logs: p95
zwischen 0.002g und 0.16g, std 0.001-0.06g - **deutlich sauberer als
der alte Gyro-Ansatz** (dort ~14°/s Wackel-Rauschen bei ebenfalls
bestaetigter Geradeausfahrt, siehe Abschnitt oben). Das ist der
eigentliche Fortschritt: nicht die absolute Praezision (die haengt noch
an der unsicheren k-Kalibrierung), sondern dass zum ersten Mal ein
DURCHGEHEND rauscharmes, plausibles Signal ueber eine ganze Fahrt
vorliegt statt nur einer Handvoll isolierter Ereignisse.

Pro Log Kennzahlen (|a_lat| ueber Fahrtabschnitte mit v>3m/s):
| Log | p50 | p90 | p99 | max | Rauschboden p95 (Geradeaus) |
|---|---|---|---|---|---|
| 070451 | 0.04g | 0.12g | 0.25g | 0.34g | 0.151g |
| 152031 | 0.03g | 0.14g | 0.35g | 0.79g | 0.160g |
| 162514 | 0.12g | 0.22g | 0.35g | 0.41g | 0.046g |
| 164308 | 0.19g | 0.56g | 1.49g | 1.57g | 0.002g |

(164308 faellt auf: deutlich hoehere Werte UND gleichzeitig der
sauberste Rauschboden - passt zu einer kurzen, dynamischen Fahrt mit
vielen echten Kurvenmanoevern, siehe auch die auffaellig verrauschten
FLI-Werte in diesem Log oben, moeglicherweise dieselbe "sportliche"
Fahrweise als gemeinsame Ursache. NICHT weiter untersucht.)

Outputs: `results/steering_lateral_model_summary.json`,
`results/steering_lateral_calibration.png`, vier
`results/steering_lateral_<log>_trace.png`.

**OFFEN / naechste Schritte:**
1. Mehr Kalibrierdaten sammeln (v.a. Linkskurven! aktuell 0 vorhanden)
   sobald weitere Lenkwinkel-Logs mit bestaetigten Kurven vorliegen -
   `steering_lateral_model.py` neu laufen lassen, kein Codeaenderung
   noetig (liest automatisch aus dem aktuellen Datalake/JSON).
2. Geschwindigkeitsabhaengigen Nenner (Untersteuerungsgradient) ins
   Modell aufnehmen, sobald genug Kalibrierpunkte ueber einen breiteren
   Geschwindigkeitsbereich vorliegen (aktuell nur 2 Cluster ~40/~65 km/h -
   zu wenig fuer einen zweiten freien Parameter).
3. Vorzeichen-/Symmetrieannahme (Links=Rechts) noch nicht empirisch
   geprueft - siehe Punkt 1.
4. Sobald k besser abgesichert ist: g-g-Diagramme, Kombination mit
   a_long aus der bestehenden Bremsdruck-Kalibrierung fuer ein
   vollstaendiges Traction-Circle-Bild ueber die GANZE Fahrt statt nur
   Bremsereignisse+Kurvenereignisse getrennt.

## Nachtrag: Kreisverkehre uebersehen, Geschwindigkeitsschwelle korrigiert - Kalibrierung springt auf R²=0.91 (01.09.2026)

Nutzer-Nachfrage: "hast du dir die kurzen logs mal angeschaut? ich bin
zumindest links um einen oder zwei Kreisverkehre gefahren" - berechtigt,
hatte ich nicht (die beiden kurzen 01.09.-Logs `162514`/`164308` zeigten
0 bestaetigte Kurven trotz eindeutiger Lenkmanoever).

**Ursache gefunden:** `corner_event_analysis.py` hatte `SPEED_MIN_MS =
10.0` (36 km/h) - Kreisverkehre werden aber typischerweise deutlich
langsamer gefahren (in den Logs: 11-34 km/h). Rohdaten-Check bestaetigte
das direkt: beide kurzen Logs zeigen mehrfach Lenkwinkel-Ausschlaege bis
ueber ±500° (praktisch Vollausschlag) bei 8-35 km/h - eindeutig echte
Kurvenmanoever, die die alte Schwelle komplett ausblendete.

**Fix:** `SPEED_MIN_MS` auf 3.0 m/s (10.8 km/h) gesenkt. Begruendung: der
eigentliche Verlaesslichkeits-Schutz ist ohnehin
`GPS_MIN_DISPLACEMENT_M=15m` ueber das 4s-Kursfenster (impliziert
rechnerisch bereits eine Mindestgeschwindigkeit von ~3.75 m/s) - der
zusaetzliche 36 km/h-Cutoff war unbegruendet konservativ. Vor der
Uebernahme verifiziert: alle neu auftauchenden Kurven in den beiden
kurzen Logs haben durchweg saubere GPS-Genauigkeit (~7.6m, weit unter der
20m-Schwelle) - kein Wiederauftreten des 200m-Fehlalarm-Musters von oben.

**Ergebnis nach Neulauf ueber alle 62 Logs: 80 statt 13 bestaetigte
Kurven** - deutlich reichhaltiger UND jetzt mit gesunder Links/Rechts-
Mischung ueberall (vorher stark rechtslastig, u.a. weil die schnelleren
Autobahn-Passagen im Datensatz zufaellig mehr Rechtskurven enthielten).
Alle a_lat-Werte bleiben physikalisch plausibel (0.03g bis 2.47g).

**Direkte Auswirkung auf `steering_lateral_model.py`:** Kalibrierbasis
springt von 4 auf **25 Punkte** (alle 4 Lenkwinkel-Logs jetzt vertreten,
9 Rechts- + 16 Linkskurven statt vorher 4x Rechts+0x Links). Kalibrierung
jetzt **k=0.01631, R²=0.906** (vorher R²=-0.04!) - siehe
`results/steering_lateral_calibration.png`: Links- und Rechtskurven
liegen sauber symmetrisch auf derselben Ursprungsgeraden, bestaetigt die
Symmetrie-Annahme (dieselbe Konstante fuer beide Richtungen) erstmals
empirisch. LOO-RMSE weiterhin ~5°/s, aber jetzt gegen einen viel breiteren
Wertebereich (10-24°/s) und mit deutlich hoeherer Gesamt-Erklaerungskraft.
**Die Kreisverkehr-Frage des Nutzers war also nicht nur berechtigt,
sondern hat direkt die Kalibrierungsqualitaet des neuen Modells geloest.**

Aktualisierte pro-Log-Kennzahlen (kaum veraendert gegenueber der
schwachen Kalibrierung vorher - erwartungsgemaess, da k sich nur wenig
verschoben hat: 0.01727 -> 0.01631):
| Log | p50 | p90 | p99 | max | Rauschboden p95 |
|---|---|---|---|---|---|
| 070451 | 0.04g | 0.12g | 0.24g | 0.32g | 0.142g |
| 152031 | 0.03g | 0.14g | 0.33g | 0.74g | 0.151g |
| 162514 | 0.11g | 0.21g | 0.33g | 0.39g | 0.043g |
| 164308 | 0.18g | 0.53g | 1.40g | 1.48g | 0.002g |

Outputs aktualisiert: `results/corner_event_summary.json` (80 Ereignisse),
`results/steering_lateral_model_summary.json`,
`results/steering_lateral_calibration.png`, alle vier
`results/steering_lateral_<log>_trace.png`.

**Bleibt offen:** mit n=25 (immer noch alles aus den 4 Logs vom 01.09.)
ist die Kalibrierung deutlich besser abgesichert als vorher, aber
weiterhin nicht unabhaengig ueber mehrere Tage/Bedingungen geprueft -
bei neuen Lenkwinkel-Logs erneut laufen lassen und beobachten, ob k
stabil bleibt.

## Nutzer-Bestaetigung zur 2.47g-Kurve (27.08.2026, A111-Auffahrt) — wichtige methodische Einordnung

Nutzer erkannte die Kurve sofort (Koordinaten + GPS-Plot vorgelegt): "Das
ist die Auffahrt zur A111. Ja, die Kurve bin ich durchaus an der
Haftgrenze gefahren. Teils auch an der Grenze, wo das Heck schon quer
stand."

**Das erklaert eine bisher unbemerkte methodische Schwaeche:** das
Kernereignis hat `a_lat_mean=+1.21g` aber `a_lat_peak=+2.47g` - eine
grosse Luecke zwischen Mittel- und Spitzenwert, die bei den anderen
bestaetigten Kurven so nicht auftritt (naechstgroesster mean/peak-Abstand
liegt deutlich enger beieinander, siehe `corner_event_summary.json`).
**Erklaerung: `a_lat = v*omega` (kinematische "coordinated turn"-Formel,
verwendet in `corner_event_analysis.py` UND `steering_lateral_model.py`)
setzt voraus, dass kein nennenswerter Schwimmwinkel vorliegt** (Fahrzeug-
Geschwindigkeitsvektor = Fahrzeug-Laengsachse). Genau das gilt beim vom
Nutzer beschriebenen Manoever NICHT mehr - wenn das Heck quersteht, dreht
sich das Fahrzeug (hohe Giergeschwindigkeit vom Gyro gemessen) staerker,
als es der reinen Kurvenkruemmung/dem Radius entspraeche. Die Formel
verwechselt in diesem Moment einen Teil der Drehbewegung (Gieren durch
Schleudern) mit "echter" Kurvenbeschleunigung und ueberschaetzt dadurch
den Spitzenwert.

**Konsistenzcheck, der das stuetzt:** `a_lat_mean=1.21g` (gemittelt ueber
die ganzen 4s des Ereignisses, weniger anfaellig fuer einen kurzen
Schwimmwinkel-Spike) liegt GENAU im per Literatur erwarteten Bereich fuer
die Nankang NS-R2 Semi-Slicks (~1.0-1.3g, siehe Bereifung-Abschnitt) -
plausibel als echte, an der Haftgrenze gefahrene Kurve. Der Peak-Wert
(2.47g) ist dagegen physikalisch nicht als reine Reifenhaftungsgrenze
zu interpretieren, sondern zu einem Teil ein Methodenartefakt des
Schleuderns.

**Konsequenz fuer die gesamte a_lat-Datenbasis (`corner_event_analysis.py`,
`steering_lateral_model.py`, alle darauf basierenden Percentile/Max-
Kennzahlen):** `a_lat_peak` ist bei Ereignissen NAHE oder UEBER der
Haftgrenze (Schleudern/Uebersteuern) tendenziell ueberschaetzt, waehrend
`a_lat_mean` robuster bleibt. Bereits in `PROJEKT_STAND.md` an anderer
Stelle als generelle Vorsichtsmassnahme vermerkt ("peak nur ein
Einzelsample, mean etwas robuster") - jetzt mit einer konkreten,
nutzerbestaetigten physikalischen Begruendung dahinter, nicht nur einer
statistischen Vermutung. **Fuer jede kuenftige Reifengrenzwert-/
mu-Schaetzung: `a_lat_mean` bevorzugen, `a_lat_peak` nur zur groben
Einordnung ("war das ueberhaupt eine harte Kurve") nutzen, nicht als
prezise g-Zahl.**

OFFEN: keine systematische Korrektur umgesetzt (z.B. Schwimmwinkel-
Schaetzung, um a_lat waehrend eines Schleuderns korrekt von der reinen
Rotation zu trennen) - waere mit den vorhandenen Sensoren (kein direkter
Schwimmwinkel-/Beschleunigungssensor am Schwerpunkt) ohnehin nur grob
moeglich. Bei Bedarf spaeter vertiefen.

## Zwei neue Logs vom 02.09.2026: fuenf weitere Ausrollereignisse + STEER_ANGL_EPS-Nullpunkt-Bug entdeckt (automatischer Lauf, 02.09.2026)

Automatische Verarbeitung von `2026-09-02 102031` (34.6 Min, FLI
~32.4%->24.8%) und `2026-09-02 150720` (39.4 Min, FLI ~27.7%->20.3%).
Masse ueber FLI-Median-Methode: 1168.6 kg bzw. 1167.1 kg. **Annahme
(unbeaufsichtigter Lauf, nicht pruefbar): nur Fahrer (86kg), keine
Passagiere/Zuladung** - bei Bedarf vom Nutzer korrigieren.

IMU-Resonanz beider Logs unauffaellig (18.9-21.8 Hz, alle 3 Achsen).
Achsenrotation: 150720 theta=64.1°/R=0.806 unauffaellig; 102031
theta=87.1°/R=0.837 - liegt knapp ausserhalb der bisherigen Spanne
(40.8-83.1°), aber R gesund, kein weiterer Handlungsbedarf. Keine neuen/
unbekannten Kanaltypen, keine UNMAPPED-Kanaele. 8 neue bestaetigte Kurven
(88 gesamt). Teillast-RMSE beider Logs (5.8%/7.1%) im ueblichen Rahmen.
Kinematischer Fehler <0.5% bei beiden. 11 neue Volllast-Segmente, Verhaeltnis
gemessen/Modell weiterhin Median 0.95 - kein Ausreisser. Keine neuen
Gang-6-Segmente.

**Auffaelligkeit 1 - Kurve mit hohem peak/mean-Verhaeltnis:** `102031`
t=1990.2-1993.2s, a_lat mean=+0.75g, peak=+2.40g (Verhaeltnis 3.2x) -
gleiches Muster wie die nutzerbestaetigte A111-Schleuderkurve (27.08.,
siehe oben). Vermutlich wieder ein Schwimmwinkel-Effekt (Peak durch
Drehbewegung ueberschaetzt), mean-Wert (0.75g) plausibel fuer eine harte,
aber kontrollierte Kurve. Nicht weiter geprueft (keine Nutzerbestaetigung
in diesem automatischen Lauf moeglich).

**Auffaelligkeit 2 - fuenf neue Ausrollereignisse** (bisher nur 6 ueber 62
Logs, jetzt 11 ueber 64 Logs - ungewoehnlich ergiebiger Lauf):
- `102031` t=1111.5-1130.7s (19.2s, 82->65 km/h): Referenzmodell
  (CdA=0.647/Crr=0.013) trifft nahezu perfekt (306-307N vs. gefittet 309N,
  Wind vernachlaessigbar bei diesem Ereignis) - bestaetigt erneut die
  Referenzwerte.
- `102031` t=1179.9-1216.5s (36.5s, 93->56 km/h): mit 37 km/h Spanne das
  zweitbreiteste Fenster ueberhaupt (nach dem 41 km/h-Fund vom 01.09.).
  Gefittetes CdA/Crr (0.272/0.0241) weicht von der Referenz ab, aber die
  Gesamtwiderstandskraft trifft sich gut (340N gefittet vs. 299-312N
  Referenz, ~10% Differenz) - stuetzt tendenziell die Referenzwerte,
  nicht den Einzelfit (gleiches Muster wie beim 41km/h-Fund: CdA/Crr
  einzeln unsicher, Gesamtkraft robust).
- `150720`: drei weitere Ereignisse (12.0s/111->92km/h, 12.9s/70->62km/h,
  21.6s/44->30km/h) - alle deutlich schmaler, das 12.9s-Fenster liefert
  einen schlechten Fit (Crr an unterer Grenze 0.1 m² CdA) und ist nicht
  verwertbar. Die anderen beiden liegen tendenziell nahe an der Referenz.
  Insgesamt bestaetigt dieser Lauf das bisherige, vorsichtige Fazit
  (Referenzwerte plausibel, Windkorrektur bei kurzen Fenstern weiterhin
  unsicher) eher, als es zu aendern.

**Auffaelligkeit 3 (wichtig) - STEER_ANGL_EPS-Nullpunkt-Offset in beiden
neuen Logs entdeckt:** Kalibrierung von `steering_lateral_model.py`
verschlechterte sich deutlich (k: 0.01631->0.015045, R²: 0.906->0.732,
n=25->33). Nach Vorgabe (siehe Abschnitt "Kalibrierung springt auf
R²=0.91") Rohdaten des staerksten Ausreissers geprueft: `150720`
t=1008-1012s, als "rechts" klassifizierte Kurve mit *positivem*
Lenkwinkel (+92 bis +150°) - **entgegengesetztes Vorzeichen** zum in
allen bisherigen 4 Lenkwinkel-Logs empirisch bestaetigten Muster
(rechts=negativ, links=positiv). Ursache gefunden: **`STEER_ANGL_EPS`
hat in `150720` ueber fast die gesamte Fahrt einen Offset von ca. +148°
statt eines Nullpunkts um 0°** (Bucket-Mittelwerte 120s-weise ueberwiegend
142-151°, teils mit sehr niedriger Streuung <2° bei vermutlich echten
Geradeausfahrt-Abschnitten - das ist NICHT Rauschen, sondern ein
systematischer Versatz). `102031` zeigt denselben Effekt schwaecher
(Offset ca. +20° in ruhigen Fahrtabschnitten). Die vorherigen 4
Lenkwinkel-Logs (070451, 152031, 162514, 164308) hatten diesen Offset
nicht (Mittelwert nahe 0°) - **neues Phaenomen, vermutlich weil der
Lenkwinkelsensor bei diesen beiden Fahrten nicht neu genullt/gelernt
wurde** (z.B. nach Batterie-Trennung, Werkstattbesuch, oder ECU-Reset -
nicht rekonstruierbar aus den Logs). Erklaert vollstaendig sowohl das
Vorzeichenproblem der Kalibrierpunkte als auch die physikalisch
unmoeglichen a_lat-Kennzahlen der kontinuierlichen Spur fuer `150720`
(p50=1.14g, p99=8.09g, max=9.35g - siehe `results/steering_lateral_model_summary.json`).
**Nicht automatisch korrigiert** (`steering_lateral_model.py` unveraendert
gelassen, da eine Korrektur - z.B. dynamische Nullpunkt-Schaetzung pro
Log aus Geradeausfahrt-Perioden - eine Modellaenderung waere, die ausserhalb
dieser Routine-Verarbeitung liegt). **Empfehlung fuer naechste manuelle
Session:** pro Log einen Offset-Korrekturschritt einbauen (z.B. Median
von `STEER_ANGL_EPS` waehrend bestaetigter, langsamer Geradeausfahrt
subtrahieren) BEVOR kalibriert wird, und/oder `150720` (grosser Offset)
vorerst aus der Kalibrierbasis ausschliessen.

Outputs: neue `data/derived/*_vibration_summary.json` fuer beide Logs,
`results/corner_event_summary.json` (88 Ereignisse), `results/coastdown_analysis_summary.json`
(11 Ereignisse), `results/partial_load_model_summary.json`,
`results/drivetrain_model_validation_summary.json`,
`results/top_speed_validation_summary.json`,
`results/steering_lateral_model_summary.json` (alle aktualisiert),
diverse neue PNGs in `results/`.

## Nachtrag: STEER_ANGL_EPS-Nullpunkt per OSM-Geradeausfahrt korrigiert (02.09.2026, Nutzeranfrage)

Nutzeranfrage nach dem obigen Offset-Fund: "Kannst du mal schauen, ob du
mit hilfe von osm gerade strecken auszumachen und darueber eine
nullpunkt korrektur vornehmen?" - genau umgesetzt.

**Neues Skript `scripts/steering_zero_offset.py`:** laedt OSM-
Strassengeometrie (Overpass, alle Ways `highway` in
motorway/trunk/primary/secondary/tertiary(+_link)/unclassified) fuer
eine Box um alle bisherigen Lenkwinkel-Logs (52.45-52.85°N/13.10-13.45°E,
gecacht unter `data/track/osm_roads_steering_corridor.json`, 25083
Ways). Jede Strassenlinie wird lokal in Meter projiziert, mit 5m-Schritt
resampelt, und pro Punkt die Kursaenderung ueber ein 60m-Fenster
geprueft (<4° = "gerade"). Die gefahrene GPS-Spur (nach 20m-Genauigkeits-
filter) wird per KD-Baum gegen diese "geraden" Punkte gematcht
(Toleranz 12m) UND muss dabei >8 m/s (29 km/h) schnell sein (schliesst
Rangieren/Ampeln aus); zusammenhaengende Treffer-Fenster >=3s werden
gruppiert. Der Median von `STEER_ANGL_EPS` ueber alle so bestaetigten
Geradeausfahrt-Fenster ist die Nullpunkt-Schaetzung pro Log.

**Ergebnis, WICHTIGER ZUSATZFUND: nicht nur die zwei neuen Logs haben
einen Offset, sondern 4 von 6 Lenkwinkel-Logs insgesamt:**

| Log | Offset (Median) | n Samples | Fenster |
|---|---|---|---|
| 070451 | +3.6° | 2294 | 37 |
| 152031 | +2.9° | 2219 | 37 |
| 162514 | -29.1° | 406 | 12 |
| 164308 | -43.0° | 455 | 9 |
| 102031 | +20.1° | 2019 | 34 |
| 150720 | +147.8° | 2706 | 28 |

Die -29.1°/-43.0°-Offsets von `162514`/`164308` waren VORHER unbemerkt
(die alte R²=0.906-Kalibrierung vom 01.09. war also selbst schon leicht
verzerrt, nur weniger dramatisch, weil diese zwei Logs nur 10 von 25
Kalibrierpunkten stellten und kein einzelner Offset so extrem war wie
bei `150720`). Nur `070451`/`152031` waren tatsaechlich nahe am echten
Nullpunkt. Per Zeit-Bucket-Check gegengeprueft (30s-Fenster): `162514`
haelt ueber mehrere Minuten stabil -26 bis -34° (std teils <1°), `164308`
stabil -42 bis -43° (std teils <1°) - eindeutig ein systematischer
Versatz, kein Rauschen.

**Korrektur eingebaut in `steering_lateral_model.py`:** neue Funktion
`load_zero_offsets()` liest `results/steering_zero_offset.json` (nur
Logs mit `trusted=True`, d.h. >=50 Samples - hier alle 6) und zieht den
Offset sowohl vor der Kalibrierpunkt-Mittelung (`build_calibration_set`)
als auch vor der kontinuierlichen a_lat-Berechnung (`apply_continuous`)
vom Rohwert ab. Fehlt die Offset-Datei, verhaelt sich das Skript wie
zuvor (Offset=0).

**Ergebnis nach Korrektur: k=0.016833, R²=0.920 (vorher unkorrigiert:
k=0.015045, R²=0.732; alte Kalibrierung vor den zwei neuen Logs:
k=0.01631, R²=0.906) - BESSER als je zuvor, trotz (eigentlich wegen)
mehr Kalibrierpunkten (n=33 statt 25).** LOO-RMSE faellt von 8.36 auf
4.54 °/s. Alle `150720`-Kalibrierpunkte haben jetzt das erwartete
Vorzeichen (rechts=negativ). Die kontinuierliche a_lat-Spur von `150720`
ist jetzt physikalisch plausibel (p50=0.01g, p99=0.22g, max=0.45g -
vorher p50=1.14g, p99=8.09g, max=9.35g). Alle a_lat-Kennzahlen aller 6
Logs in `results/steering_lateral_model_summary.json` sind mit dieser
Korrektur aktualisiert (durchweg niedriger/plausibler als vorher, da
auch `070451`/`152031`/`162514`/`164308` jetzt die kleinen, aber realen
Offsets abgezogen bekommen).

**Einordnung/Grenzen:** die OSM-Methode ist unabhaengig vom Lenkwinkel-
Kanal selbst (nutzt nur GPS+Strassengeometrie) und liefert fuer alle 6
Logs `trusted=True` (227-1449s Geradeausfahrt-Basis je Log) - deutlich
robuster als der vorherige Ad-hoc-Bucket-Check. Nicht geprueft: ob der
Offset INNERHALB einer Fahrt driftet (aktuell EIN Median pro ganzem
Log) - fuer `150720` deutete der fruehere Bucket-Check (Std bis 45° in
einzelnen 120s-Fenstern trotz meist stabiler ~148°) auf gelegentliche
kurze Abweichungen hin, vermutlich echte kurze Lenkmanoever zwischen den
laengeren geraden Abschnitten, nicht auf Offset-Drift - aber nicht
explizit ausgeschlossen. Bei neuen Logs ausserhalb der aktuellen Box
(52.45-52.85°N/13.10-13.45°E) muesste `CORRIDOR_BBOX` erweitert und der
OSM-Cache geloescht werden.

Outputs: `results/steering_zero_offset.json`,
`data/track/osm_roads_steering_corridor.json` (OSM-Cache, 25083 Ways),
`results/steering_lateral_model_summary.json` + alle
`results/steering_lateral_*.png` (aktualisiert).

## Nachtrag: Offset-Drift INNERHALB einer Fahrt geprueft - kein Drift (02.09.2026, Nutzeranfrage)

Nutzeranfrage zum offenen Punkt "Offset-Drift innerhalb einer Fahrt nicht
ausgeschlossen" (siehe vorheriger Abschnitt): gezielt im Nachmittagslog
`2026-09-02 150720` pruefen - dem Log mit dem groessten Offset (+147.8°),
also dem Fall, in dem ein Drift die groessten Folgen haette.

**Neues Skript `scripts/steering_offset_drift.py`:** nutzt exakt dieselbe,
vom Lenkwinkel unabhaengige OSM-Geradeausfahrt-Erkennung wie
`steering_zero_offset.py` (alle Konstanten von dort importiert, kein
zweiter Schwellwertsatz), bildet aber statt EINES Medians pro Log einen
Median pro 120s-Zeitbucket (min. 15 Samples/Bucket). Das ist bewusst
feiner als die Fenster-Gruppierung des Basisskripts - dort umfasst ein
einzelnes "Fenster" in diesem Log 908s (Autobahnetappe) und wuerde einen
Drift in sich selbst verstecken. Ausgewertet werden: gewichtete lineare
Regression (Bootstrap-KI ueber die Buckets), bester Stufenpunkt (ein
Neu-Nullen waehrend der Fahrt saehe eher wie eine Stufe als eine Rampe
aus), Kontrollkorrelation gegen die Bucket-Geschwindigkeit, und die
Umrechnung des gefundenen Drifts in a_lat-Fehler (wirkt quadratisch mit
v, siehe `steering_lateral_model.py`).

**Ergebnis fuer `2026-09-02 150720`: KEIN Drift.** 16 auswertbare Buckets
ueber t=184-2222s (deckt die Fahrt bis auf die ersten ~3 und letzten ~2
Minuten ab), 2706 Geradeaus-Samples:
- Bucket-Mediane liegen zwischen **+146.9° und +149.0°** (Std nur 0.5°)
  um den verwendeten Einzel-Offset von +147.8° - kein erkennbarer Verlauf.
- Linearer Trend **+0.17°/h, 95%-KI [-1.53, +2.21]°/h** - nicht
  signifikant. Ueber die erfassten 34 Minuten waeren das +0.1°.
- Residuenstreuung sinkt durch den Trendterm nicht (0.5° -> 0.5°), der
  Trend erklaert also praktisch nichts.
- Bester Stufenpunkt: +0.5° bei t=32 min - im Rauschen, keine Stufe.
- Kontrolle Offset vs. Bucket-Tempo: r=+0.22 (33-138 km/h) - kein
  relevanter Geschwindigkeits-/Fahrbahnquerneigungs-Zusammenhang.

**Power-Check (wichtig, damit "kein Drift gefunden" nicht mit "Methode zu
stumpf" verwechselt wird):** kuenstliche Rampen auf dieselben Bucket-
Mediane addiert und neu gefittet - +2.0°/h wird als +2.17°/h [KI
+0.47…+4.21] erkannt, +5°/h und +10°/h ebenso sauber. Die Methode wuerde
einen Drift ab ca. 2°/h also zuverlaessig sehen; der gemessene liegt bei
0.17°/h.

**Praktische Groessenordnung:** die volle beobachtete Bucket-Spanne (2.1°,
also die Obergrenze inkl. allem Rauschen) entspricht im a_lat-Modell
0.012g bei 50 km/h, 0.049g bei 100 km/h, 0.109g bei 150 km/h. Der
eigentliche Trend-Drift (0.1°) liegt bei 0.001-0.005g - vernachlaessigbar
gegenueber der Kalibrierunsicherheit von k (LOO-RMSE 4.54°/s).

**Alle 6 Lenkwinkel-Logs gegengeprueft** (gleicher Lauf ohne Argument):
| Log | Offset | Bucket-Spanne | Trend | signifikant? |
|---|---|---|---|---|
| 070451 | +3.6° | +2.5…+4.8° | +1.43°/h [+0.23,+2.90] | ja (aber 0.8° gesamt) |
| 152031 | +2.9° | +1.8…+4.8° | +0.02°/h [-2.19,+2.19] | nein |
| 162514 | -29.1° | -29.4…-28.9° | -1.66°/h [-15.97,+5.22] | nein (nur 4 Buckets) |
| 164308 | -43.0° | -43.1…-42.6° | +0.38°/h [-4.62,+26.50] | nein (nur 4 Buckets) |
| 102031 | +20.1° | +19.3…+20.3° | +0.89°/h [+0.21,+1.67] | ja (aber 0.5° gesamt) |
| **150720** | **+147.8°** | **+146.9…+149.0°** | **+0.17°/h [-1.53,+2.21]** | **nein** |

Zwei Logs (070451, 102031) zeigen einen formal signifikanten, aber
winzigen Trend (0.5-0.8° ueber die ganze Fahrt, entspricht <0.02g bei 100
km/h) - unterhalb jeder praktischen Relevanz und moeglicherweise ohnehin
nur Strecken-/Fahrbahneffekt statt Sensordrift (070451 zeigt r=-0.49
gegen die Bucket-Geschwindigkeit).

**Fazit: der Ein-Offset-pro-Log-Ansatz in `steering_zero_offset.py` ist
gerechtfertigt** - der Offset ist innerhalb einer Fahrt stabil (auch und
gerade im Extremfall +148°), er entsteht offenbar EINMALIG beim
Sensor-/ECU-Start und bleibt dann konstant. Der bisher offene Punkt ist
damit geschlossen; kein Codeaenderungsbedarf an
`steering_lateral_model.py` oder `steering_zero_offset.py`.

**Nebenbefund zur Einordnung des frueheren Verdachts:** der urspruengliche
Drift-Verdacht kam aus einem Ad-hoc-Bucket-Check ueber ALLE Samples (dort
Std bis 45° in einzelnen 120s-Fenstern). Beschraenkt auf die
OSM-bestaetigten Geradeausfahrt-Samples faellt die Streuung IM Bucket auf
typisch 1.4° - die grosse Streuung waren also tatsaechlich echte
Lenkmanoever zwischen den geraden Abschnitten, wie damals vermutet, kein
Offset-Wackeln.

**Einschraenkungen:** (a) die beiden kurzen Logs `162514`/`164308` haben
nur 4 Buckets ueber 5-6 Minuten - dort ist die Drift-Aussage schwach
(breite KIs), aber bei so kurzen Fahrten waere ein Drift ohnehin klein;
(b) geprueft ist Drift ueber die Fahrtdauer, NICHT ein moeglicher Sprung
in den ersten ~3 Minuten vor dem ersten Geradeaus-Fenster (Stadtverkehr,
keine bestaetigte Gerade); (c) die Buckets sind ungleich ueber die Fahrt
verteilt (mehr Samples in den Autobahnabschnitten), die Gewichtung nach
Samplezahl beruecksichtigt das, kann es aber nicht vollstaendig ausgleichen.

**Aufruf:** `.venv/bin/python scripts/steering_offset_drift.py` (alle
Lenkwinkel-Logs) oder mit Log-ID als Argument fuer ein einzelnes Log.
**Outputs:** `results/steering_offset_drift.json`, sechs
`results/steering_offset_drift_<log>.png`.

## Kurvenradius aus dem Lenkwinkel - Genauigkeitscheck (02.09.2026, Nutzerfrage)

Nutzerfrage: "kannst du aus dem lenkwinkel daten den kurvenradius
abschaetzen, oder reicht dafuer die genauigkeit nicht?"

**Herleitung:** aus dem bestehenden kinematischen Modell in
`steering_lateral_model.py` (`omega[deg/s] = k*Lenkwinkel[deg]*v[m/s]`)
folgt fuer eine stationaere Kurve (omega[rad/s]=v/R):
`R = v/omega_rad = 1/radians(k*Lenkwinkel)`. **Wichtig: in diesem Modell
haengt R NICHT von v ab** - reine Folge davon, dass omega linear in v
angesetzt ist (Ackermann-/Bicycle-Modell ohne Schwimmwinkel-/
Untersteuerungsterm). Geometrisch plausibel, aber die bereits
dokumentierte "Untersteuerungs-Signatur" (siehe Kalibrierungs-Abschnitt
oben, zwei Geschwindigkeitscluster passten nicht perfekt auf eine
Gerade) deutet an, dass reale Radien bei hoeherer Geschwindigkeit fuer
denselben Lenkwinkel groesser sind (Reifenschlupf) - das kann dieses
einfache Modell nicht abbilden.

**Neues Skript `scripts/steering_radius_estimate.py`:** beantwortet die
Frage empirisch statt nur theoretisch. Nutzt dieselben 33
Kalibrierpunkte wie `steering_lateral_model.py` (bestaetigte Kurven aus
`corner_event_analysis.py`, GPS+Gyro-kreuzvalidiert, UNABHAENGIG vom
Lenkwinkel) und vergleicht:
- `R_gemessen = v/radians(|heading_rate_mean_deg_s|)` (GPS+Gyro, Ground
  Truth)
- `R_lenkwinkel = 1/radians(k*|Lenkwinkel|)` (nur Lenkwinkel)

Keine neue Kalibrierung - derselbe Datensatz, nur in Radius- statt
Gierraten-Einheiten ausgedrueckt (relevant, weil R=1/omega nichtlinear
ist: kleine Gierraten/grosse Radien vergroessern den Fehler
ueberproportional).

**Ergebnis: Median-Fehler 19.8%, p90 45.3%, Einzelfaelle bis 160%**
(n=33). Sensor-Aufloesung ist mit 0.1° NICHT der limitierende Faktor
(gepr. an 6 Logs). Keine klare Korrelation des Fehlers mit Geschwindigkeit
(r=-0.12) oder Radius (r=-0.14) - der Fehler kommt also nicht primaer aus
der (noch unbestaetigten) Untersteuerung, sondern aus der grundsaetzlichen
Kalibrierunsicherheit von k selbst (LOO-RMSE 4.54°/s gegen Gierraten von
10-24°/s, siehe Kalibrierungs-Abschnitt) - schwache Signale (kleiner
Lenkwinkel/kleine Gierrate) sind dabei anteilig staerker betroffen
(corr(|Fehler|, Lenkwinkel)=-0.28).

**Wichtigste Einschraenkung: Abdeckungsluecke.** Die Kalibrierbasis deckt
nur R=10.8-81.7m und v=11.2-71.8 km/h ab - ausschliesslich enge,
langsame Kurven/Kreisverkehre (siehe Kalibrierungs-Abschnitt oben, kein
einziger bestaetigter Highway-Sweeper in der aktuellen Basis). Fuer
GROESSERE Radien (Autobahnkurven, Rennstrecken-Kurven bei Tempo, genau
der fuer die Rundenzeit-Simulation interessante Bereich) liegt **keine
einzige unabhaengige Validierung vor** - dort waere die Extrapolation
zusaetzlich durch die unbestaetigte Untersteuerungs-Nichtlinearitaet
gefaehrdet (bei hoher Geschwindigkeit vermutlich systematisch zu kleiner
Radius, siehe Herleitung oben), nicht nur durch die hier gemessene
20%-Grundunsicherheit.

**Fazit: eine grobe Radius-Schaetzung (Faktor ~1.2, also z.B. "eher 20m
als 40m") ist mit den aktuellen Daten moeglich, eine praezise
Streckengeometrie-Rekonstruktion (wie sie z.B. `spreewaldring_track.py`
aus OSM+Orthofoto liefert) NICHT** - dafuer waere die Genauigkeit zu
gering und der validierte Bereich zu schmal. Fuer den urspruenglichen
Zweck des Lenkwinkelmodells (kontinuierliche a_lat-Abschaetzung) ist das
unproblematisch (dort wird a_lat direkt aus Lenkwinkel*v berechnet, ohne
den Umweg ueber Radius), aber als eigenstaendiger Radius-Sensor sollte
man es nicht verwenden, ohne den grossen Unsicherheitsbereich zu
kommunizieren.

**Aufruf:** `.venv/bin/python scripts/steering_radius_estimate.py`.
**Outputs:** `results/steering_radius_estimate.json`,
`results/steering_radius_estimate.png` (Streudiagramm R_gemessen vs.
R_lenkwinkel, plus Fehler-vs-Radius mit deutlicher Kennzeichnung der
fehlenden Abdeckung oberhalb 82m).

## Automatischer Lauf: 3 neue Logs verarbeitet (03.09.2026)

Scheduled Task, unbeaufsichtigt. Neue Logs: `2026-09-03 081930` (~37min),
`2026-09-03 163254` (~21min), `2026-09-03 165821` (~23min).

**Masse (FLI, SOLO-Annahme):** 081930=1165.1kg (FLI ~20.3%->15.8%),
163254=1164.1kg (FLI ~15.6%->14.8%), 165821=1189.3kg (FLI ~90.2%->90.2%,
zwischen 163254 und 165821 offensichtlich aufgetankt). In
`LOG_MASS_OVERRIDE_KG` in `drivetrain_model_validation.py` und
`top_speed_validation.py` ergaenzt.

**Kernzahlen:** IMU-Resonanz 081930/163254 unauffaellig (18.6-21.0 Hz X/Y/Z);
165821 AUFFAELLIG s.u. Achsenrotation theta 66.9-72.3 Grad (R=0.701-0.858,
081930 mit R=0.701 knapp an der 0.7-Grenze). 16 neue bestaetigte Kurven
(081930: 7, 163254: 2, 165821: 7) - Gesamtzahl jetzt 104. UNMAPPED-Kanaele:
0. Teillast-RMSE der 3 Logs 5.9-6.9% (Referenz ~6.9%). Kinematischer Fehler
Median|Fehler| 0.36-0.83% (normal). 12 neue Volllast-Segmente (081930: 3,
165821: 9). Vollast-Verhaeltnis gemessen/Modell gesamt jetzt Median=0.96
(vorher 0.94, kein deutlicher Sprung). Keine neuen Gang-6/Top-Speed-Segmente.

**Auffaellig 1 - IMU-Resonanz 165821 Z-Achse:** AccelerationZ zeigt
7.52 Hz statt der ueblichen 18-23 Hz (X/Y in diesem Log normal bei
21.0 Hz). Ursache nicht untersucht (ausserhalb Routine-Scope) - bei
naechster manueller Session Rohdaten pruefen.

**Auffaellig 2 - neuer Ausrollversuch-Fund:** `2026-09-03 081930`
t=1132.1-1145.8s, v=101->83 km/h (13.8s), Masse=1165.1kg. Gefittet:
CdA=0.606 m² Crr=0.0205 (RMSE=0.27 km/h) vs. Referenz CdA=0.647/Crr=0.0130
- CdA nah an Referenz (-6%), Crr etwas hoeher (typisch fuer kurze
Ereignisse, siehe [[mx5_coastdown_analysis]]). Gegenwind-korrigiert
(+2.5 km/h Rueckenwind). Jetzt 12 Ausrollereignisse insgesamt (vorher 11).
Plot: `results/coastdown_2026-09-03_081930_1132s.png`.

**Auffaellig 3 - neuer Kanalsatz in 081930 (18 bisher unbekannte
PidNames):** `AFR_ACT_MZ, BATT_SOC, BRK_F_P_R, CatalystTemperatureBank1Sensor1,
CommandedFuelRailPressureA, ControlModuleVoltage,
FuelPressureControlSystemSupported, FuelRailPressureA, FuelRailTemperatureA,
OIL_TEMP_MZ, Rpm, TransmissionActualGearRatio, TransmissionActualGearStatus,
TransmissionActualGearStatusSupported, WU1-4_P_TPM_IC` (Reifendruck pro Rad).
Aber: jeweils nur ~5 Samples (ControlModuleVoltage nur 1) - vermutlich
einmaliger OBD-Scan-Tool-Abruf waehrend der Fahrt, keine durchgaengige neue
Logging-Konfiguration. WU1-4_P_TPM_IC (Reifendruck, roh 166-178) und
TransmissionActualGearRatio (1.286 = Gang 5, plausibel) koennten bei
Bedarf spaeter als Kanaele erschlossen werden, aktuell zu duenn fuer
Analysen. build_datalake.py meldet dafuer kein UNMAPPED (Identitaets-
Mapping fuer neue .dlg-PidNames), keine Code-Aenderung noetig.

**Auffaellig 4 - Lenkwinkelmodell:** alle 3 neuen Logs haben
STEER_ANGL_EPS (Gesamtzahl Logs mit Kanal jetzt 9 statt 6).
`steering_lateral_model.py` liefert danach k=0.017143, R²=0.930, n=49
Kalibrierpunkte (vorher k=0.016833, R²=0.920, n=33) - Verbesserung, kein
Fehlalarm, daher gemaess Routine-Vorgabe KEINE Rohdaten-Tiefenpruefung
noetig. Ad-hoc-Bucket-Check (nicht Teil der Routine, aber zur Einordnung
der auffaellig hohen "Rauschboden Geradeausfahrt"-Werte von 081930
[p95=0.286g] und 165821 [p95=0.551g] gegenueber sonst ueblichen 0.03-0.04g
gemacht): Median-STEER_ANGL_EPS liegt bei 081930 ~-11.5°, 163254 ~-17.1°,
165821 ~+9.5° (Referenz 070451 nahe Null: ~+3.9°) - alle 3 neuen Logs haben
also moderate, ueber die Fahrt stabile Nullpunkt-Offsets (deutlich kleiner
als der Extremfall 150720 mit +148°, aber in der gleichen Groessenordnung
wie die zuvor gefundenen -29/-43°-Faelle). `steering_zero_offset.py`
wurde bewusst NICHT erneut ausgefuehrt (nicht Teil dieser Routine) - die
3 neuen Logs sind also NICHT offset-korrigiert in der aktuellen
`steering_lateral_model_summary.json`. Empfehlung: bei naechster
manueller Session `steering_zero_offset.py` fuer die jetzt 9 Logs neu
laufen lassen und `steering_lateral_model.py` danach erneut ausfuehren.

## Nachtrag: Nullpunkt-Korrektur fuer die 3 neuen 03.09.2026-Logs nachgezogen (03.09.2026)

Offener Punkt aus dem automatischen Lauf vom 03.09.2026 (siehe oben,
Auffaelligkeit 4) abgearbeitet: `steering_zero_offset.py` und danach
`steering_lateral_model.py` fuer alle jetzt 9 Lenkwinkel-Logs neu
gelaufen.

**Offsets fuer die 3 neuen Logs** (per OSM-Geradeausfahrt-Methode,
bestaetigen die vorherige Ad-hoc-Schaetzung aus dem automatischen Lauf
in der richtigen Groessenordnung):
| Log | Offset (Median) | n Samples | Fenster |
|---|---|---|---|
| 081930 | -11.7° | 2033 | 33 |
| 163254 | -17.3° | 539 | 12 |
| 165821 | +9.6° | 1673 | 25 |

**Kalibrierung nach Korrektur: k=0.016968, R²=0.935 (vorher
unkorrigiert: k=0.017143, R²=0.930; letzte vollstaendig korrigierte
Kalibrierung mit 6 Logs: k=0.016833, R²=0.920, n=33).** LOO-RMSE=3.92°/s
(vorher 4.54°/s) bei n=49 Kalibrierpunkten (33 Rechts-/Linkskurven aus 6
alten + 16 aus den 3 neuen Logs) - weitere Verbesserung, bestaetigt den
bisherigen Trend "mehr Kalibrierpunkte + korrekte Nullpunkte = bessere
Kalibrierung".

Alle a_lat-Kennzahlen in `results/steering_lateral_model_summary.json`
und alle 9 `results/steering_lateral_<log>_trace.png` sind aktualisiert.
`165821` (die auffaellig hohen Rauschboden-Werte aus dem automatischen
Lauf, p95=0.551g) zeigt nach Korrektur einen deutlich plausibleren
Rauschboden (p95=0.144g) - noch nicht auf dem sehr sauberen Niveau der
laengsten/ruhigsten Logs (070451: 0.075g), aber im erwartbaren Rahmen.

Damit ist der offene Punkt "Nullpunkt-Korrektur fuer die 3 neuen Logs
nachziehen" aus dem letzten automatischen Lauf erledigt.

## Nachtrag: Ursache der 18 duennen Zusatz-PIDs in 081930 geklaert - Datenrate-Effekt bestaetigt (03.09.2026)

Nutzer bestaetigte: die 18 zusaetzlichen, nur ~5s lang geloggten PIDs in
`2026-09-03 081930` (siehe "Auffaellig 3" oben) stammen daher, dass er
morgens kurz das OBD-Fusion-Dashboard geoeffnet hatte, um den Reifendruck
zu pruefen, und es nach ca. 5s wieder geschlossen hat. Fusion loggt alle
gelesenen PIDs in die Datenbank, auch nur kurzzeitig/interaktiv
abgefragte.

**Nutzerfrage: sinkt in diesen ~5s die Datenrate der bekannten OBD-PIDs
messbar?** Direkte SQL-Analyse der rohen `.dlg`-SQLite-Datei (nicht ueber
den Datalake, der die genauen Rohzeitstempel aggregiert): der
Dashboard-Abruf umfasst 86 Datenpunkte ueber **5.33s** (passt exakt zur
Nutzerschaetzung "ca. 5s").

**Ergebnis: ja, deutlich messbar.** Abtastrate der regulaeren, ueber
denselben OBD-Bus geloggten Kanaele (VehicleSpeed, EngineRPM, ETC_ACT,
BFP_PRE_MZ, TM_GEST, STEER_ANGL_EPS):
| Phase | mittleres Intervall | Rate |
|---|---:|---:|
| davor (Baseline, ~10s) | 0.50s | ~2.0 Hz |
| waehrend des Dashboard-Abrufs | 1.07s | ~0.94 Hz |
| danach (erste ~9s, Erholphase) | 0.60s | ~1.67 Hz |
| danach (~30-40s spaeter) | ~0.50s | ~2.0 Hz |

Rate halbiert sich fast genau waehrend der 5.3s, braucht danach noch
~10-15s Nachlauf bis zur vollen Erholung auf die ~2Hz-Baseline.
**Gegencheck:** `AccelerationX` (Handy-eigener IMU-Sensor, nicht ueber
den OBD-Bus) bleibt in diesem Fenster unveraendert bei ~50Hz (263 vs. 264
vs. 263 Samples in den drei Fenstern) - der Effekt betrifft eindeutig nur
den seriellen OBD-Adapter/Bus (Bandbreite wird mit den 16-18
Dashboard-PIDs geteilt), nicht die Aufzeichnung insgesamt. Bestaetigt:
die anderen beiden 03.09.-Logs (`163254`, `165821`) haben keine dieser
Zusatz-PIDs.

**Praktische Einordnung:** fuer die bestehenden Analysen irrelevant (nur
86 von tausenden Samples im 37-Minuten-Log betroffen, kein Skript wurde
deswegen geaendert), aber als generelle methodische Erkenntnis notiert:
**laufende Dashboard-Nutzung waehrend der Aufzeichnung verschlechtert
kurzzeitig (Dauer + kurzer Nachlauf) die Datendichte der Kernkanaele um
etwa Faktor 2** - bei kuenftigen kurzen/duennen Log-Abschnitten mit
auffaellig geringer Datenrate als moegliche Erklaerung im Hinterkopf
behalten.

## Tankstand-Kalibrierung: FLI-Sensor liest nichtlinear, unterschaetzt v.a. nahe voll (03.09.2026)

Nutzer-Info zum Nachtanken zwischen den beiden Nachmittagslogs (`2026-09-03
163254` und `165821`): 35,89l vollgetankt, Restreichweite laut Bordanzeige
am Ende von `163254` nur 4km, tatsaechliche Restmenge laut Zapfsaeule
**9,11l**.

**Erster echter Ground-Truth-Abgleichspunkt fuer die FLI-basierte
Massenschaetzung** (bisher immer nur die Annahme "level_pct/100 * 45l"
verwendet, nie gegen eine echte Zapfsaeulen-Messung geprueft):

Rohdaten direkt aus den .dlg-Dateien (Median der letzten/ersten 10 Samples,
etablierte Methode):
- Ende `163254`: FLI=14,84% -> lineare Annahme sagt 6,68l voraus,
  **tatsaechlich 9,11l** (Zapfsaeule) -> Sensor unterschaetzt um 2,43l
  (~26,7% relativ, ~5,4 Prozentpunkte).
- Start `165821` (direkt nach dem Volltanken): FLI=90,23% -> lineare
  Annahme sagt 40,61l voraus, **tatsaechlich 45,00l** (= 9,11l + 35,89l,
  bemerkenswert glatte Zahl - bestaetigt nebenbei die angenommene
  45l-Tankkapazitaet sehr gut) -> Sensor unterschaetzt um 4,40l (~9,8%
  relativ, ~9,8 Prozentpunkte).

**Kein einfacher konstanter Offset** (2,43l bei ~15% FLI vs. 4,40l bei
~90% FLI) - die Unterschaetzung waechst zum vollen Tank hin. Klassisches,
bei Kfz-Tankgebern haeufiges Verhalten: der Schwimmer-/Geberweg pro Liter
ist nahe der Fuellstandsgrenzen (voll UND je nach Bauform auch leer)
geringer als im mittleren Bereich (Tankform, Ausdehnungsraum,
konservative Volltank-Anzeige) - kein Fehler in unserer Methodik, sondern
eine echte Geber-Nichtlinearitaet.

**Konsequenz:** alle bisherigen FLI-basierten `LOG_MASS_OVERRIDE_KG`-Werte
(alle Logs seit 31.08.2026) unterschaetzen die tatsaechliche Kraftstoffmasse
leicht, staerker bei vollerem Tank. Groessenordnung des Effekts (2,4-4,4l
=> 1,8-3,3kg bei 0.745kg/l) ist klein gegenueber der Gesamtmasse (~1170kg,
<0,3%) und liegt deutlich unter der Genauigkeit der ohnehin bekannten
Modellunsicherheiten (5-8% WOT-Bias) - **kein Grund, die 60+ bestehenden
Logs rueckwirkend zu korrigieren**, nur die zwei direkt betroffenen mit
echten Messwerten:
- `2026-09-03 163254`: Endstand jetzt mit 9,11l statt 6,68l verrechnet
  (Startschaetzung unveraendert, dafuer keine Ground Truth) -> Masse
  1164,1kg -> **1165,0kg**.
- `2026-09-03 165821`: Startstand jetzt mit 45,00l statt 40,61l verrechnet
  (Endschaetzung unveraendert) -> Masse 1189,3kg -> **1190,9kg**.
Beide Werte in `LOG_MASS_OVERRIDE_KG` (`drivetrain_model_validation.py`
UND `top_speed_validation.py`) aktualisiert, beide Skripte neu gelaufen
(Ergebnis-Aenderung erwartungsgemaess vernachlaessigbar, <0,2kg-Effekt auf
Masse-abhaengige Kennzahlen).

**OFFEN:** mit nur diesen 2 Ankerpunkten (~15% und ~90%) ist keine
vollstaendige nichtlineare FLI->Liter-Kurve rekonstruierbar (fehlt v.a.
der Bereich nahe leer/0% und mittlere Fuellstaende 30-70%) - falls der
Nutzer kuenftig oefter vor dem Volltanken die Restmenge an der Zapfsaeule
mitteilt, liesse sich eine echte Kalibrierkurve aufbauen. Bis dahin bleibt
die lineare Annahme die beste verfuegbare Naeherung fuer alle anderen Logs.

## Automatischer Lauf: 2 neue Logs verarbeitet (05.09.2026)

Scheduled Task, unbeaufsichtigt. Neue Logs: `2026-09-05 102714` (~98.3min),
`2026-09-05 144153` (~103.7min).

**Masse (FLI, SOLO-Annahme):** 102714=1183.2kg (FLI ~90.2%->54.3%),
144153=1171.1kg (FLI ~54.3%->18.0%) - Verlauf konsistent mit dem
Volltanken vor `165821` (03.09., 90.2%) und seitdem fortlaufendem
Verbrauch. In `LOG_MASS_OVERRIDE_KG` (`drivetrain_model_validation.py`
UND `top_speed_validation.py`) ergaenzt.

**Kernzahlen:** IMU-Resonanz beider Logs unauffaellig (18.3-21.7 Hz X/Y/Z).
14 neue bestaetigte Kurven (102714: 7, 144153: 7) - Gesamtzahl jetzt 118.
UNMAPPED-Kanaele: 0. Keine wirklich neuen Kanaltypen (das duenne
Dashboard-PID-Set in `144153` ist bereits aus `081930` vom 03.09. bekannt).
Teillast-RMSE der 2 Logs 4.7-5.1% (Referenz-Gesamt-RMSE 6.7%, beide neuen
Logs also ueberdurchschnittlich gut). Kinematischer Fehler
Median|Fehler|=0.21%/0.24% (sehr gut). 34 neue Volllast-Segmente (102714:
23, 144153: 11). Vollast-Verhaeltnis gemessen/Modell gesamt jetzt
Median=0.97 (vorher 0.94-0.96, kein deutlicher Sprung). Keine neuen
Gang-6/Top-Speed-Segmente. Kein neues Ausrollereignis (weiterhin 12
insgesamt).

**Auffaellig 1 - Achsenrotation `102714` mit R=0.504:** deutlich unter der
0.7-Grenze (theta=62.1 Grad, n=13 Bremsereignisse). Liegt aber innerhalb
der ueblichen theta-Spanne (40.8-87.1 Grad ueber alle Logs) - vermutlich
schlicht wenige/verstreute Bremsereignisse in diesem Log, nicht weiter
untersucht (ausserhalb Routine-Scope, Praezedenzfall siehe `152038` mit
R=0.671).

**Auffaellig 2 - a_lat_peak/a_lat_mean-Verhaeltnis >2x bei mehreren
Kurven:** in `102714` zwei Kurven bei Autobahntempo (t=5383-5392s,
v=74.5km/h, mean=0.47g/peak=1.43g, Verhaeltnis=3.0x; t=5550-5554s,
v=56.7km/h, mean=0.23g/peak=0.62g, Verhaeltnis=2.7x) - moeglich kurze
Lastwechsel/Unebenheiten in schneller Kurve, kein automatischer Fehler
(siehe Praezedenzfall 2.47g-Kurve in PROJEKT_STAND.md). In `144153` zwei
weitere mit Verhaeltnis>2x, aber auf niedrigem Niveau (0.20g/0.43g und
0.16g/0.33g) - eher Rauschen als echtes Schleudern.

**Auffaellig 3 - Lenkwinkelmodell, R² gesunken:** beide neuen Logs haben
STEER_ANGL_EPS (Gesamtzahl Logs mit Kanal jetzt 11 statt 9).
`steering_zero_offset.py` liefert Offsets -18.2° (102714) und -2.7°
(144153), im ueblichen Rahmen. `steering_lateral_model.py` danach:
k=0.016947, R²=0.921, n=63 Kalibrierpunkte (vorher k=0.016968, R²=0.935,
n=49) - k praktisch unveraendert, R² aber um 0.014 gesunken. Gemaess
Routine-Vorgabe Rohdaten des staerksten Ausreissers geprueft: staerkster
LOO-Fehler (+15.18°/s) gehoert zu `144153` t=6199-6201s (v=19km/h,
gemittelter Lenkwinkel=-297.4°). Rohe STEER_ANGL_EPS-Werte in diesem
Fenster (unkorrigiert) zeigen einen sehr schnellen Richtungswechsel
(+214° auf -341° innerhalb von ~1s, danach wieder auf +393° elf Sekunden
spaeter) - klassisches Muster eines Wende-/Einparkmanoevers bei
Schrittgeschwindigkeit, KEIN GPS-Genauigkeits-Fehlalarm wie am 01.09.
(dort war die Ursache eine andere). Das stationaere Lenkwinkel-Modell
(konstanter Winkel -> proportionale Gierrate) passt bei so schnellen
Lenkbewegungen strukturell schlecht, weil die 2s-Kalibrierfenster-Mittelung
den tatsaechlich stark schwankenden Winkel verwischt. Einordnung: erklaerte,
nachvollziehbare Verschlechterung durch einen einzelnen schwierigen
Kalibrierpunkt, keine neue Fehlerklasse - keine weitere Aktion noetig.

## Nachtrag: SOLO-Annahme fuer die 05.09.2026-Logs war falsch - Beifahrer 75kg ergaenzt (06.09.2026)

Nutzer-Korrektur: fuer beide Logs vom 05.09.2026 (`102714`, `144153`) war
tatsaechlich ein Beifahrer (75kg) an Bord - die vom automatischen Lauf
gemaess Routine-Vorgabe getroffene SOLO-Annahme (nur Fahrer, siehe
Memory "mx5-weight-check-on-new-logs") war fuer diese beiden Logs falsch.
Genau der Fall, fuer den die Routine explizit den SOLO-Hinweis in ihrem
Bericht mitgibt, damit der Nutzer ihn bei Bedarf korrigieren kann - hat
hier funktioniert wie vorgesehen.

**Korrektur in `LOG_MASS_OVERRIDE_KG`** (`drivetrain_model_validation.py`
UND `top_speed_validation.py`): einfach +75kg auf die bisherigen
FLI-basierten Werte:
- `2026-09-05 102714`: 1183.2kg -> **1258.2kg**
- `2026-09-05 144153`: 1171.1kg -> **1246.1kg**

`drivetrain_model_validation.py`, `top_speed_validation.py` UND
`partial_load_model.py` (nutzt Masse ebenfalls fuer die
Beschleunigungs-Validierungssegmente, anders als bei der kleinen
Tankstand-Korrektur vom 03.09. hier keine vernachlaessigbare Groessenordnung:
+75kg ist ~6.3% der Fahrzeugmasse) neu gelaufen.

**WICHTIGES ERGEBNIS:** `drivetrain_model_validation.py` Vollast-Verhaeltnis
gemessen/Modell springt von Median **0.97 auf 1.00** (Korrelation weiterhin
0.98, jetzt 115 statt 34 Segmente betroffen zaehlend). Die beiden
05.09.-Logs stellen 34 der 115 Vollast-Segmente (~30%) - die falsche
SOLO-Masse hatte das gemessene/Modell-Verhaeltnis in genau diesem
Teildatensatz nach unten verzerrt (zu wenig angenommene Masse -> zu wenig
noetige Kraft -> zu niedriges gemessen/Modell-Verhaeltnis). **Einordnung:
der seit Ende August dokumentierte ~5-8%-WOT-Bias ("Modell ueberschaetzt
die Beschleunigung") ist damit zu einem relevanten Teil auf einen
Massenfehler zurueckzufuehren, nicht zwingend auf CdA/eta wie bisher
vermutet** - die bestehende Diskussion zu CdA/eta/Drehmomentkurve
(Cross-Validierungs-Abschnitt, Ausrollversuche) bleibt zwar grundsaetzlich
gueltig, sollte aber nicht mehr unhinterfragt auf der alten 0.94-0.97-Zahl
aufbauen. `partial_load_model.py` (Gesamt-RMSE weiterhin 6.7pp) und
`top_speed_validation.py` (RMSE 0.177 statt 0.173 m/s², im Rauschen, keine
Gang-6-Segmente in den betroffenen Logs) zeigen keine vergleichbare
Verschiebung.

**Lehre fuer die Routine:** ein einzelner falscher Massen-Wert (hier: SOLO-
Annahme statt Beifahrer) kann bei ausreichend vielen Segmenten eine
projektweite Kennzahl sichtbar verschieben - die Nutzer-Korrekturmoeglichkeit
fuer die SOLO-Annahme (siehe Memory "mx5-weight-check-on-new-logs") ist
damit kein Nice-to-have, sondern fuer die Aussagekraft des WOT-Bias-Befunds
direkt relevant.

## Neue Hoehendaten-Quelle gefunden: DGM-XYZ (LGB Brandenburg) schliesst Luecken der ALS-Punktwolken (06.09.2026)

Nutzerfrage: "hast du dir die benoetigten Hoehendaten geholt?" - Anlass:
`top_speed_validation.py` zeigte 5 Top-Speed-Segmente ohne
Steigungskorrektur (13 insgesamt, 5 davon in neuem, bisher unkartiertem
Gebiet). Geprueft: 4 der 5 betroffenen Segmente (`2026-09-02 102031`,
`2026-09-05 102714` 2x, `2026-09-05 144153` 2x) liegen deutlich suedlich
der bisherigen Kernregion (lat 51.84-52.68°N statt der ueblichen
52.3-52.9°N) - Richtung Lübbenau/Spreewald bzw. Koenigs-Wusterhausen,
offenbar eine neue Fahrtroute.

**4 benoetigte Kacheln identifiziert, davon nur 1 bei der bisherigen
ALS-Punktwolken-Quelle verfuegbar:**
- `als_33417-5807.zip`: HTTP 200 - heruntergeladen, normal verarbeitet.
- `als_33426-5743.zip`, `als_33407-5772.zip`, `als_33407-5776.zip`: HTTP 404
  (auch bei +-1 Nachbarkacheln getestet, kein Rundungsfehler - echte
  Luecke der ALS-Quelle, trotz eindeutiger Lage in Brandenburg).

**Fund: die LGB bietet PARALLEL ein bereits fertig gerastertes 1m-DGM als
XYZ-Text an** (`https://data.geobasis-bb.de/geobasis/daten/dgm/xyz/
dgm_<E_km><zone>-<N_km>.zip`, "E N Z" pro Zeile, 1000x1000 Punkte, exakt
gleiches Gitter/CRS wie die ALS-Rasterung). Alle 3 vorher fehlenden
Kacheln dort verfuegbar (HTTP 200) - vermutlich publiziert die LGB das
fertige DGM flaechendeckender als die rohen Punktwolken. Deutlich kleiner
(~4MB statt ~180MB) UND kein Klassifizierungsschritt noetig (schon
fertiges Gitter, keine Bodenpunkt-Filterung wie bei ALS-Punktwolken).

**Umgesetzt in `scripts/elevation_model.py`:** neue Funktion
`build_tile_from_xyz()` + `DGM_XYZ_TILE_NAME_RE`, `build_all_tiles()`
verarbeitet jetzt zusaetzlich `hoehendaten/dgm_*.zip` (gleicher Ordner wie
die ALS-Zips) fuer Kacheln OHNE ALS-Abdeckung (ALS hat Vorrang, keine
bestehende Kachel wird ueberschrieben) - erzeugt identisches npz-Schema,
fuer den Rest von `ElevationModel` voellig transparent. Bugfix waehrend
der Umsetzung: eine der 3 Kacheln nutzte Komma statt Leerzeichen als
Trennzeichen (offenbar je nach Erstellungsjahr/Exportlauf unterschiedlich)
- Parser jetzt robust gegen beide Varianten (Komma vor `np.loadtxt` durch
Leerzeichen ersetzt).

**Ergebnis (direkt an den 5 betroffenen Segmenten getestet, nicht ueber
den vollen Skriptlauf - siehe Einschraenkung unten): 4 von 5 bekommen
jetzt eine echte Steigungskorrektur** (vorher alle `None`):
- `102714` t=1767-1774s: -0.87% (leicht abschuessig)
- `102714` t=4542-4555s: +0.21% (praktisch eben)
- `144153` t=2517-2524s: -0.01% (eben)
- `144153` t=2607-2612s: +0.47%
Das 5. Segment (`102031` t=587-591s) bleibt `None` - war aber NIE ein
Kachel-Problem (Quelle war schon vorher vorhanden), sondern ein
unabhaengiger, nicht weiter untersuchter Filter-Edge-Case (nur n=4 Punkte/
132m Strecke - vermutlich zu kurz fuer eine robuste Steigungsschaetzung).

**Bruecken-Cache neu aufgebaut** (`build_bridge_cache()`, jetzt bbox lat
51.82-52.80° statt vorher enger gefasst): 6807 statt vorher ~618
Bruecken-Wege (deutlich mehr, da die neue Suedregion viel mehr Flaeche
abdeckt).

**NACHTRAG: dritter Lauf erfolgreich durchgelaufen (~4 Minuten statt der
vorherigen 15-25+ Minuten)** - bestaetigt die Vermutung oben: die beiden
vorherigen, abgebrochenen Laeufe hatten die Live-Abfrage-Caches
(`berlin_wms_cache.json`, `sachsen_anhalt_wcs_cache.json`) bereits
groesstenteils aufgewaermt (Caches werden inkrementell gespeichert, auch
bei Abbruch bleibt der bis dahin erreichte Fortschritt erhalten), daher
lief der dritte Versuch schnell durch. **`results/top_speed_validation_summary.json`
ist jetzt aktuell (06.09.2026, 13:24 Uhr):** 85 statt vorher 81 Segmente
mit Steigungskorrektur, nur noch 9 statt 13 ohne DGM-Abdeckung. RMSE mit
Gefaellekorrektur (73 Segmente ohne die unzuverlaessigen Bayern-Segmente):
0.170 m/s², weiterhin ~5% besser als ohne Korrektur - stabil, keine
Verzerrung durch die neuen Kacheln/den groesseren Bruecken-Cache.

**Naechster Schritt (Empfehlung, nicht umgesetzt):** die DGM-XYZ-Quelle
ist generell attraktiv (kleiner, schneller, evtl. vollstaendigere
Brandenburg-Abdeckung als ALS) - bei Gelegenheit pruefen, ob sie
systematisch als PRIMAERE Quelle statt nur als Luecken-Fallback taugt,
das waere fuer neue Kacheln in Zukunft schneller.

## Variable Handyhalterung: automatische Pro-Log-Achsenerkennung gebaut (06.09.2026)

Nutzer-Ansage: zwei neue Logs (`2026-09-06 142931`, `145116`), Telefon
diesmal ANDERS verbaut - liegt "auf dem Ruecken" (Display nach oben) in
der Mittelkonsole links vom Schalthebel, obere Kante leicht zur
Fahrtrichtung verdreht. WICHTIG: die Halterungsposition kann sich ab jetzt
**von Fahrt zu Fahrt aendern** - keine feste Konvention mehr.

**Bestaetigt per Gravitationsvektor im Stillstand (spaetes Fenster, nicht
das erste - das ist oft durch Montage/Handling verunreinigt): Z ist jetzt
die Vertikalachse** (Z≈9.84-9.85 m/s², X/Y≈0, Std 0.15-0.38) - vorher
immer Y. Zweite Konsequenz bestaetigt: die Gierrate kommt jetzt aus
`RotationRateZ` statt `RotationRateY` (Korrelation zur echten
GPS-Kursaenderung: -0.76/-0.80, exakt dasselbe Muster wie zuvor bei Y).

**Neues, zentrales Modul [scripts/imu_orientation.py](scripts/imu_orientation.py):**
`detect_vertical_axis(db_path)` bestimmt PRO LOG automatisch die
Vertikalachse (Gravitationsvektor-Methode, faellt auf Y zurueck falls kein
AccelerationWithGravity*-Kanal oder keine eindeutige Standphase existiert -
korrekt fuer alle 70+ Logs vor der neuen Halterung). `horizontal_axes()`
liefert die zwei uebrigen Achsen in fester Reihenfolge X<Y<Z, `yaw_channel()`
den zugehoerigen RotationRate-Kanal.

**Umgebaut, um die Achsen PRO LOG statt fest anzunehmen:**
- `brake_event_analysis.py`: Achsenrotation (theta) nutzt jetzt das per Log
  erkannte Horizontalachsenpaar statt fest X/Z. Ergebnis-JSON traegt jetzt
  `vertical_axis`/`horizontal_axes` fuer Transparenz.
- `corner_event_analysis.py`: Gierraten-Kanal jetzt `RotationRate<erkannte
  Achse>` statt fest RotationRateY.
- `grip_estimation.py`: beides zusammen (theta-Rotation + Gierraten-Kanal).

**Regressionsfrei fuer alle Logs vor 2026-09-06 verifiziert:** z.B.
`2026-08-27 170339` liefert nach dem Umbau exakt denselben Wert wie vorher
dokumentiert (48.3°, R=0.851, n=28) - die Refaktorierung aendert nichts an
bestehenden Ergebnissen, nur neue Logs mit anderer Halterung werden jetzt
korrekt behandelt statt (unbemerkt) falsch in die alte X/Z-Formel gepresst
zu werden.

**Ergebnis fuer die 2 neuen Logs (Ebene=X/Y statt X/Z):**
| Log | theta (Vorwaerts) | R | n Bremsereignisse | n Kurven |
|---|---|---|---|---|
| 142931 | 227.6° | 0.79 | 6 | 7 |
| 145116 | 281.1° | 0.96 | 8 | 5 |

Beide plausibel (R>0.75). `grip_estimation.py` liefert fuer beide jetzt
physikalisch plausible Werte (max 0.78g/1.00g Quer) statt der Absturz-
/Garbage-Werte, die die alte, fest verdrahtete X/Z-Formel produziert haette.

**Performance-Bug gefunden+behoben waehrend der Umsetzung:** die erste
Version von `detect_vertical_axis()` lud jeden Gravitationskanal NEU pro
Kandidaten-Standfenster (bei Logs mit vielen Ampel-/Stauphasen also
mehrfach denselben ~100k-Zeilen-Kanal) - fuehrte zu stark aufgeblaehter
Laufzeit. Fix: jeder Kanal wird jetzt EINMAL pro Log geladen, Fenster nur
noch in-memory gefiltert. Isolierter Test bestaetigt: einzelne Logs
brauchen 6-25s (vorher teils 35s+ durch die Mehrfachladung). Trotz Fix
liefen die vollen Skript-Durchlaeufe heute ungewoehnlich lange (teils 20-60
Minuten statt ueblicher 1-3) - Ursache NICHT im eigenen Code, sondern
massive Fremdlast auf der Maschine (mehrere parallele Claude-Sessions,
Firefox, PyCharm etc. gleichzeitig aktiv, load average ~3.3) - per
isoliertem Timing-Test an mehreren "haengend wirkenden" Logs bestaetigt
(jeweils nur 12-25s bei direktem Aufruf).

**Masse fuer die 2 neuen Logs:** 1165.6kg (142931, solo, FLI 20.3%->19.1%)
und 1239.5kg (145116, +75kg Beifahrer nutzerbestaetigt, FLI 18.4%->14.6%)
- in `LOG_MASS_OVERRIDE_KG` ergaenzt.

**Volle Pipeline durchgelaufen:** `build_datalake.py` (71 Logs, 0
UNMAPPED), `drivetrain_model_validation.py` (122 Segmente, Verhaeltnis
weiterhin Median 1.00), `partial_load_model.py` (RMSE weiterhin 6.7pp),
`coastdown_analysis.py` (kein neues Ereignis, weiterhin 12), alle drei
oben umgebauten Skripte, `steering_zero_offset.py` (13 Logs mit
STEER_ANGL_EPS, neue Offsets 142931=+4.3°/145116=+4.2°, beide klein/
plausibel), `steering_lateral_model.py` (k=0.01630, R²=0.917, n=75 statt
63 - kleine, unauffaellige Verschiebung von k=0.01695/R²=0.921).

**OFFEN:** die Annahme "GYRO_SIGN_SCALE=-1.0 gilt fuer JEDE erkannte
Vertikalachse" ist bisher nur fuer Y und Z empirisch bestaetigt, NICHT
fuer X (kein solcher Log bisher aufgetreten) - falls ein Log mit X=vertikal
auftaucht, Korrelation gegen GPS-Kursaenderung nachpruefen statt blind zu
vertrauen.

## Kurvendetektion fuer schnelle Grossradius-Kurven ("Autobahn-Sweeper") repariert (06.09.2026, Nutzeranfrage)

Anlass: Nutzer fuhr 5 Kurven mit Tempomat (konstant 92-94 km/h, R=100-376m)
im letzten Log des Tages und fragte, ob diese Daten fuer ein
"Kurvenfahrmodell"/Rennrunden-Simulationen taugen. Antwort: ja, gerade weil
Tempomat a_long≈0 garantiert (sauberste Isolation des reinen Lenkwinkel-
Gierraten-Zusammenhangs) UND weil diese Kurven genau die bisher
unvalidierte Radius-/Geschwindigkeitsluecke fuellen (siehe
[[mx5_steering_angle]]: bisherige Kalibrierbasis nur R=11-82m/v=11-72km/h).
Voraussetzung: `corner_event_analysis.py` musste diese Kurven erst
zuverlaessig ERKENNEN - tat es nicht (0 von 5 im Katalog).

**Root Cause 1 - Fenster-Verwaesserung:** das feste ±4s-GPS-Kursfenster
(`HEADING_WINDOW_S`) mittelt bei hoher Geschwindigkeit (kurze Kurvendauer
relativ zum Fenster) die wahre Spitzen-Gierrate weg - ein Sweeper mit
echtem Peak ~13-15°/s zeigte im gemessenen Kurs nur 7.99°/s, hauchduenn
unter der Schwelle `HEADING_RATE_MIN_DEG_S=8.0`. Fix: Fenster jetzt
adaptiv pro Sample, `window_s = clip(GPS_MIN_DISPLACEMENT_M / v, 2.0, 4.0)`
- bei niedriger Geschwindigkeit (Kreisverkehre etc.) unveraendert bei 4.0s,
bei hoher Geschwindigkeit schrumpft es auf minimal 2.0s.

**Root Cause 2 - Luecken zerreissen scharfe Kurven:** das kuerzere Fenster
kann bei SEHR scharfen Kurven (z.B. der ESP-Kurve aus log 145116,
t=1037-1041s) fuer ein einzelnes ~1Hz-GPS-Sample die Mindestbasisstrecke
knapp verfehlen (Sehnen- statt Bogenlaenge bei schneller Kursaenderung) -
das zerreisst ein durchgehendes Ereignis in zwei zu kurze Fragmente, die
BEIDE unter `MIN_EVENT_DURATION_S` fallen und komplett verschwinden (genau
das ist der ESP-Kurve zunaechst passiert). Fix: `group_events()` ueber-
brueckt jetzt Luecken bis 2.5s (`MAX_GAP_S`) zwischen zwei Kandidaten-
Laufen, bevor die Mindestdauer geprueft wird.

**Root Cause 3 - Mindestdauer zu hoch fuer 1Hz-GPS:** `MIN_EVENT_DURATION_S`
war 1.5s - bei ~1Hz-Sampling verlangt das de facto 3 Samples, obwohl 2
aufeinanderfolgende, cross-validierte Samples (GPS-Kurs UND Gyroskop
stimmen im Vorzeichen ueberein) bereits ein plausibles, kurzes Ereignis
sind und nur ~1.0s aufspannen. Auf 0.9s gesenkt - laesst den 2-Sample-Fall
zu, verwirft aber weiterhin echte Einzelsample-Ausreisser (duration=0).

**Nebenbug gefunden+behoben:** Richtungsbestimmung nutzte `np.mean()` statt
`np.nanmean()` ueber das (jetzt teils ueberbrueckte, NaN-haltige) Segment -
ein einzelner NaN-Wert in der Luecke kippte `np.mean()` auf NaN, was
`> 0` immer als False auswertet und die Kurve faelschlich als "links"
statt "rechts" markierte (an der ESP-Kurve entdeckt).

**Ergebnis:** 130 -> 234 bestaetigte Kurven ueber alle 22 Logs (Regressions-
check: der bekannte 2.47g-Referenzwert aus log `170339` bleibt exakt
erhalten, nur jetzt als EIN durchgehendes statt zwei fragmentierte
Ereignisse; keine neuen Ausreisser - max. Peak unter den neu hinzu-
gekommenen Ereignissen 1.06g bei 61km/h, plausibel). 3 der 5 Tempomat-
Sweeper jetzt erfasst (die 2 sehr sanften bleiben bewusst unterhalb der
Schwelle, siehe Projekt-Philosophie "nur eindeutige Kurven").

**Lenkwinkel-Kalibrierung neu gerechnet mit erweitertem Katalog:**
`steering_lateral_model.py`: n=75->128 Kalibrierpunkte, **k=0.016305->
0.017706, R²=0.917->0.936, LOO-RMSE=4.28->3.91°/s**. Mehrere neue Punkte
bei v=82-92 km/h / R=75-150m (z.B. `145116` t=164s: v=92km/h, R≈114m;
`144153` t=5517s: v=84km/h, R≈150m) liegen jetzt klar ueber dem alten
Maximum (v=72km/h/R=82m) - die dokumentierte "Autobahn-Sweeper"-Luecke ist
damit nicht mehr komplett unvalidiert, auch wenn die Stichprobe dort noch
duenn ist (Einzelpunkte, kein systematisches Sweep).

**Nachtrag: `top_speed_validation.py` fuer die 2 neuen 06.09.-Logs nachgeholt**
(war beim urspruenglichen Lauf uebersprungen worden, Zeitstempel-Check
zeigte den Skript-Output noch auf dem Stand vor deren Verarbeitung).
Ergebnis: 0 neue Gang-6-Segmente (beide Logs blieben unter 93 km/h, weit
unter der 170 km/h-Schwelle - erwartungsgemaess). `check_dgm_coverage_gaps.py`
zeigt weiterhin nur die 9 bekannten Luecken (2026-09-02 102031 + diverse
CSVLog_*-Segmente Bayern/Sachsen-Anhalt) - keines der 2 neuen Logs traegt
dazu bei. Damit sind fuer diese 2 Logs jetzt alle 14 Routine-Schritte
durchlaufen.

## Zwei neue Logs vom 07.09.2026 (automatischer Routine-Lauf)

**Logs:** `2026-09-07 082100` (49.6 Min) und `2026-09-07 123731` (36.7 Min).
**Masse (SOLO-Annahme, unbestaetigt):** 1189.3kg (082100, FLI ~90.2%->90.2%)
und 1189.0kg (123731, FLI ~90.2%->88.7%) - beide nahe volltanken.

**Kernzahlen:** 29 neue bestaetigte Kurven (9+20, jetzt 263 gesamt), 5 neue
Volllast-Segmente (kinematischer Fehler 0.46%/0.39%, unauffaellig), 0
UNMAPPED-Kanaele (73 Logs), keine wirklich neuen Kanaltypen, 0 neue Gang-6-
Segmente, keine neue DGM-Luecke. Teillast-RMSE weiterhin ~6.6pp.
Lenkwinkelmodell: n=128->156, k=0.017706->0.018064, R²=0.936->0.929 (leichter
Ruckgang, kein Alarmsprung).

**Auffaelligkeit 1 - IMU-Resonanz deutlich ausserhalb 18-23 Hz:** beide neuen
Logs zeigen nur auf EINER Achse eine Resonanz im gewohnten Fenster (082100:
Y=21.1Hz, X/Z=7.2Hz; 123731: Z=18.3Hz, X=24.5Hz, Y=6.5Hz) statt wie bisher
ueblich auf allen drei Achsen. Faellt zeitlich mit der seit 06.09. variablen
Handyhalterung zusammen (vertikale Achse jetzt Z statt Y) - moegliche
Erklaerung, aber nicht abschliessend geklärt.

**Auffaelligkeit 2 - neuer Ausrollversuch-Fund:** `2026-09-07 123731`
t=1566.9-1572.3s, v=121->111km/h (5.4s, nur 6 GPS-Punkte, keine DGM-
Abdeckung). Jetzt 13 Ausrollereignisse insgesamt (vorher 12). Gefittetes
CdA=1.116m² weicht stark vom Referenzwert (0.647m²) ab - Fenster ist kurz
und schmal, passt zum bekannten Muster "Windkorrektur/CdA-Fit fuer kurze
Ereignisse unzuverlaessig" (siehe [[mx5_coastdown_analysis]]).

**Sonstiges:** Achsenrotation (theta) beider neuen Logs im X/Y-Ebenenpaar
(274.3°/R=0.776 und 267.3°/R=0.837, wie schon bei den beiden 06.09.-Logs) -
die alte 40.8-83.1°-Spanne gilt nur fuer X/Z und ist hier nicht anwendbar.
Zero-Offset fuer `2026-09-07 123731` mit +155.9° neuer Hoechstwert (bisher
max. +147.8° bei `2026-09-02 150720`) - Korrektur greift, aber der groesste
LOO-Ausreisser im Lenkwinkelmodell stammt aus genau diesem Log (t=1355-1356s,
sehr kleiner korrigierter Winkel +4.6° bei gemessener Gierrate -14.8°/s).

## Nachtrag: Auffaelligkeit 1 vom 07.09. aufgeloest - Halterungsresonanz-Theorie revidiert (07.09.2026)

Nutzer bestaetigt: das Handy ist jetzt starr mit dem Interieur verbunden,
optisch ist kein Schwingen einer Halterung mehr zu erkennen (vorher schon
sichtbar). Damit faellt die urspruengliche Erklaerung fuer die seit
28.08. bekannte ~21-23Hz-Resonanz (siehe "Bestaetigter Befund: feste
mechanische Halterungsresonanz", oben) als reine Halterungs-Eigenresonanz
weg - die tri-axiale Signatur passte zu einer lose schwingenden Halterung,
die in alle drei Achsen einkoppelt. Ohne separates nachgiebiges
Halterungssystem ist die jetzt nur noch EINACHSIGE Resonanz (082100:
Y=21.1Hz, 123731: Z=18.3Hz) plausibler eine echte, raeumlich lokalisierte
**Fahrzeugschwingung**, die direkt ueber den Befestigungspunkt im
Interieur uebertragen wird. Einzelachsigkeit ist fuer eine reale
Struktur-Eigenmode plausibel (regt nicht alle Richtungen gleich an),
fuer eine frei schwingende Masse eher nicht. Siehe [[mx5_vibration_analysis]]
fuer Details. **Gilt ausdruecklich nur fuer genau diese am 06./07.09.
erfasste Einbaulage** (starr, Handy fest mit dem Interieur verbunden,
kein Halterungsarm) - keine allgemeine Regel fuer beliebige zukuenftige
Mounts. Aendert sich die Einbaulage wieder (neue Position, neue
Befestigungsart, wieder ein Halterungsarm), muss die Einzelachsen- vs.
tri-axial-Frage fuer diesen neuen Mount erneut geprueft werden, bevor sie
als unauffaellig gilt - nicht automatisch uebernehmen. Konsequenz fuer
kuenftige Routine-Laeufe: eine Einzelachsen-Resonanz im 18-23Hz-Fenster
ist NUR bei Fortbestehen dieser konkreten starren Einbaulage nicht mehr
automatisch als Auffaelligkeit zu melden - bei jeder erkennbaren
Aenderung der Einbaulage (z.B. andere Handyposition/-orientierung als am
06./07.09.) gilt die Vermutung nicht mehr automatisch, dann wieder
pruefen statt annehmen.

## Nachtrag: groesster LOO-Ausreisser im Lenkwinkelmodell (123731, t=1355-1356s) aufgeklaert - GPS-Tunnelartefakt (07.09.2026)

GPS-Track ±30s um den Ausreisser visualisiert (Leaflet/OSM,
`results/gps_track_123731_t1355_anomaly.html`) - der Punkt liegt exakt
an der Ausfahrt des Forsthaustunnels auf der A111 bei Tegel
(Nutzer-bestaetigt). Rohes `RotationRateZ` ist dort ruhig (+1.3 bis
+1.9°/s, passt zum kleinen korrigierten Lenkwinkel +4.6°) - die
gemeldeten -14.8°/s stammen aus der GPS-Heading-Rate-basierten
"gemessenen" Gierrate in `corner_event_analysis.py`, nicht aus dem
Gyro. Klassisches Symptom eines GPS-Fixes nach Tunnelausfahrt
(Reakquise/Multipath), keine reale Fahrzeugbewegung. Siehe
[[mx5_steering_angle]] fuer Details. Noch nicht als automatischer
Filter umgesetzt - bei weiteren Faellen (Tunnel/Unterfuehrung in
Streckennaehe + grosse GPS-vs-Gyro-Gierraten-Diskrepanz) lohnt sich
ein generischer Ausschluss-Check in `corner_event_analysis.py`.

**Umgesetzt:** Ereignis in `steering_lateral_model.py` per
`EXCLUDED_CALIBRATION_EVENTS`-Set ausgeschlossen und neu kalibriert:
n=156->155, k=0.018064->0.018053, R²=0.929->0.933, LOO-RMSE=3.90°/s.
Der bisher groesste LOO-Ausreisser ist aus der Fehlerliste verschwunden
(bestaetigt den GPS-Tunnelartefakt als Ursache statt Modellschwaeche).

## Nachtrag: Modellschwaeche des Lenkwinkelmodells behoben - saettigender Gain statt fixem k (07.09.2026)

Die bereits dokumentierte Schwaeche ("unterschaetzt Gierrate bei
schnellen Lenkbewegungen") genauer untersucht: Modell/GPS-Verhaeltnis
zeigt ueber ALLE 15 Lenkwinkel-Logs (nicht nur die neuen) einen klaren,
monotonen Trend mit dem Lenkwinkel - ~0.93 bei grossen Lenkwinkeln
(>150°, Parkmanoever) bis ~1.3-1.4 bei kleinen Lenkwinkeln (<20°,
Autobahn-Wedler). Getestet gegen Gewichtungsartefakte (Median-Ratio,
Mean-Ratio statt OLS) - der Trend bleibt in allen Varianten bestehen,
also echte Reifenkraft-Saettigung, kein Fit-Artefakt.

**Fix:** `k(Lenkwinkel) = k1 + k2*|Lenkwinkel|` (k2<0) statt fixem k, in
`steering_lateral_model.py` per 2-Parameter-Kleinste-Quadrate (weiterhin
ohne Achsenabschnitt in x) umgesetzt. Ergebnis: R²=0.933->0.950,
LOO-RMSE 3.90->3.40°/s (~13% besser, kreuzvalidiert, keine Ueberanpassung).
k1=0.023276 (Gain nahe Geradeausfahrt) faellt auf k(314°)=0.01160 bei
maximalem beobachtetem Lenkwinkel - fast Faktor 2 Spreizung. Neuer
zweigeteilter Kalibrierplot (`results/steering_lateral_calibration.png`):
links Kalibriergerade nach Lenkwinkel eingefaerbt, rechts der
empirische Gain y/x direkt gegen |Lenkwinkel| mit Saettigungskurve.
Siehe [[mx5_steering_angle]] fuer Details.

## Interaktiver Ideallinien-Editor fuer Spreewaldring: Lenkgeschwindigkeit als echte Randbedingung, Fixpunkt-Bearbeitung (07.09.2026)

Neues Werkzeug `scripts/spreewaldring_racing_line_editor.py`, generiert eine
einzelne, autarke `results/spreewaldring_racing_line_editor.html` - reines
Client-seitiges JS (kompletter Port des Fahrzeug-/Rundenzeit-Modells aus
`performance_simulation.py`/`spreewaldring_racing_line_optimal.py` nach
JavaScript), kein Server noetig, entspricht dem bisherigen Projekt-Grundsatz
"keine Backend-Abhaengigkeit fuer interaktive Tools". Ausgangslinie: bester
Snapshot aus `spreewaldring_racing_line_corners_summary.json` (11 Kurven
sequenziell lokal optimiert, ~100.7s bei mu=1.0). Startlinie wird auf die vom
Nutzer im Orthofoto markierte ECHTE Start-Ziel-Linie rotiert (`START_FINISH_
ROLL`), nicht mehr Kurve 1.

**Funktionsumfang:** Punkt auf der Linie anklicken und ziehen (Pinsel mit
Smootherstep-Falloff), Zoom/Pan, Echtzeit-Auto-Animation mit Fahrer-Dashboard
(Bremse/Gas-Balken, Lenkrad-Grafik, Gang/Drehzahl), Schaltpunkt-Liste,
v(s)/Drehzahl-Trace, Hover-Tooltip mit naechstgelegenen Fixpunkten, sowie
Einzelschritt-Buttons ("Punkt vor/zurueck") fuer die Feininspektion im
Pausenmodus.

**Kernbefund 1 - die urspruengliche Lenkgeschwindigkeits-Messung war ein
Diskretisierungsartefakt:** Nutzer forderte eine harte physikalische
Randbedingung (Lenkrad darf 240°/s nie ueberschreiten, realistische kleine
Korrekturen eher ~70°/s). Erste Messung ergab bis zu 934°/s auf der
UNVERAENDERTEN Basislinie - Ursache war die Ableitung dTheta/ds ueber
unmittelbar benachbarte Punkte (~6m Basis). Test mit progressiv breiterem
Differenzfenster auf derselben, unveraenderten Linie: w=1 -> 934°/s, w=2 ->
479°/s, w=5 -> 154°/s, w=10 -> 116°/s. Mit derselben Fensterbreite wie die
bereits bestehende Kruemmungsberechnung (`CURVATURE_WINDOW_M=15m`, also
w=round(15/3)=5 Punkte) ist die UNVERAENDERTE Basislinie bereits konform -
keine Geometrieaenderung noetig, nur die Messmethode war falsch
(`computeSteerRateDegS()`).

**Kernbefund 2 - derselbe Diskretisierungsfehler steckte in einer zweiten,
separaten Formel:** Die Lenkrad-Dashboard-Anzeige (`drawCar()`) bestimmt
Links-/Rechtseinschlag ueber unmittelbare Nachbarpunkte und wurde bei der
obigen Korrektur nicht mitgezogen. Nutzer-Report 08.09.2026: Lenkrad
durchlief bei Punkt 512/513 kurz die Nullachse, obwohl die tatsaechliche
(fensterbasierte) Lenkrate dort durchgehend glatt und einseitig blieb (0.8
bis 12°/s, kein Vorzeichenwechsel). Fix: dieselbe `CURVATURE_WINDOW_M`-
Fensterbreite auch fuer die Vorzeichenbestimmung im Dashboard verwendet.
Live in der Simulation nachgeprueft (Punkt-fuer-Punkt durch 500-520
geschaltet): Lenkrad faellt jetzt durchgehend von -32.5° auf -10.5°, kein
Nulldurchgang mehr.

**Pinsel-Falloff-Kernel:** raised-cosine ersetzt durch Smootherstep (Perlin)
- raised-cosine ist nur in der Steigung, nicht in der Kruemmung glatt am
Fensterrand, das erzeugte einen echten (nicht nur kosmetischen)
Kruemmungssprung genau am Rand des Bearbeitungsbereichs.

## Nachtrag: mehrere nahe Fixpunkte - drei Anlaeufe verworfen, vierter (geschwindigkeitsbasiert) haelt (07.09.2026, Nutzeranfrage)

Nutzer-Report: mehrere kurz hintereinander gesetzte Fixpunkte ergaben keine
fliessende Linie, sondern "klebten" an Korridorrand oder Streckenmitte in
den Luecken dazwischen, bzw. zeigten wild schwankende Kruemmungsradien
(35m -> 5000m -> 35m) trotz optisch glattem seitlichen Versatz n(s).

**Versuch 1 (verworfen) - Smootherstep-Kette:** je zwei nahe Fixpunkte
direkt per Smootherstep verbunden. Problem: Smootherstep erzwingt an JEDEM
Knoten Steigung=0 - bei 3+ verketteten Punkten entsteht eine Kette
einzelner "Beulen" mit Wendepunkt an jedem Knoten statt einer durchgehenden
Kurve.

**Versuch 2 (verworfen) - kubischer Hermite-Spline mit Catmull-Rom-
Tangenten:** Steigung an jedem Knoten = Sekante durch die Nachbarn statt 0
erzwungen - deutlich glatter (kein erzwungener Wendepunkt an jedem
Fixpunkt), aber weiterhin reine Geometrie ohne Korridor-Nebenbedingung IM
Loeser (nachtraeglicher Clip auf [LO,HI] erzeugt selbst wieder eine
Wand-Kante).

**Versuch 3 (verworfen) - Minimum-Kruemmungs-QP mit Korridor als
Box-Nebenbedingung:** Recherche zu professioneller Ideallinien-Theorie
(Kapania/Subosits/Gerdes 2019, Stanford; TUM-Minimum-Curvature-Verfahren)
ergab: schnelle Rennlinien werden ueber ein Kruemmungsprofil kappa(s)
beschrieben, Klothoiden haben ein LINEARES Kruemmungsprofil, professionelle
Loeser haben die Korridorbreite als lineare Nebenbedingung IM SELBEN
Optimierungsproblem (nicht nachtraeglich). Umsetzung: Minimierung von
Sum((n[i-1]-2n[i]+n[i+1])^2) (Standardmass fuer Kruemmung) per projiziertem
Gauss-Seidel, Korridor-Clip IN jeder Iteration. Loeste das Korridorproblem
sauber (0 Verletzungen), aber: **reine Geometrie kennt weder Geschwindigkeit
noch Kraftreserve** - Nutzer-Report zeigte einen echten "Doppelscheitel"
(Lenkwinkel kippt von +34° auf -20° und zurueck mitten in einer
durchgehenden Rechtskurve, mit Radius-Aufblaehung auf 322m) als
mathematisch "glatteste" (aber fahrerisch falsche) Loesung fuer die
gegebenen Randwerte.

**Ursache fuer den Fehlschlag, vom Nutzer als Fahrer erklaert:** ein Fahrer
plant nicht Punkt-fuer-Punkt-isoliert, sondern waehlt die Ausfahrt an jedem
Scheitelpunkt im Hinblick auf den naechsten Punkt - bleibt innen, bis die
Querkraft das Oeffnen erzwingt, und der Winkel an Punkt A wird so gewaehlt,
dass er unter Volllast den schnellstmoeglichen Radius zu Punkt B ermoeglicht.
Das ist ein GESCHWINDIGKEITS-Optimierungsproblem, kein reines
Geometrieproblem.

**Versuch 4 (haelt) - gemeinsame querkraftbasierte Relaxation statt
Geometrie:** die bereits vorhandene, querkraftgewichtete Relaxation
(`relaxOnce`/`pinnedOptimize`, `alpha ~ aLatErforderlich/(mu*g)`) implementiert
dieses Prinzip bereits von Haus aus - sie existierte nur getrennt von der
neuen Ketten-Sondermaschinerie. Umbau:
- Jeder Fixpunkt ist jetzt ein WEICHES Ziel (Feder-Analogie: pro aeusserer
  Iteration ein Stueck `SOFT_PIN_PULL=0.3` Richtung Zielwert gezogen statt
  hart erzwungen). Die bestehende "brich ab, wenn Rundenzeit schlechter
  wird"-Regel entscheidet dadurch selbst, wie weit der Zug in Richtung
  Zielwert Zeit kostet - "Punkt darf geringfuegig verfehlt werden, wenn das
  schneller ist" (Nutzervorgabe), ohne Sonderfall fuer nahe Punkte.
- ALLE aktuellen Fixpunkte werden GEMEINSAM relaxiert statt nacheinander mit
  unabhaengigen harten Pins - macht Sonderbehandlung eng benachbarter Punkte
  strukturell unnoetig (vorher: `CHAIN_GAP_M`-Kettenerkennung + automatisches
  Loeschen zu naher Punkte beim erneuten Ziehen - beides jetzt entfernt,
  Nutzer wollte explizit beliebig viele dicht stehende Punkte setzen
  koennen).
- Pro-Fixpunkt-Schalter `hard: true/false` in der Datenstruktur und UI
  (Checkbox "hart" in der Bearbeitungsliste) - hart erzwingt den Punkt exakt
  (fuer eine spaeter geplante Fahrfehler-Analyse: Realaufnahme vs.
  zeitoptimale Linie vergleichen). Bit-genau getestet.
- Bearbeitungsliste zeigt jetzt Ziel- vs. erreichten Wert, wenn sie
  abweichen (`(erreicht X.XXm, +/-Y.YYm)`) - Datengrundlage fuer besagte
  Fahrfehler-Analyse.
- `EDGE_MARGIN_M=0.10`: die Relaxation klemmt nicht mehr hart auf
  [LO,HI], sondern laesst 10cm Puffer zur Korridorgrenze (Nutzervorgabe:
  Innenlinie darf nicht durch die Streckenbegrenzung "eingebeult" werden,
  ein paar cm weiter aussen fuer eine saubere Rundung sind in Ordnung).
  Dabei einen echten Bug gefunden+behoben: die "brich ab bei
  Verschlechterung"-Sicherung (`pinnedOptimize`) konnte auf den
  ungepufferten Rohzustand (direkt aus `applyBrush()`, randscharf) zurueck-
  fallen, wenn schon der allererste Relaxationsversuch schlechter wurde -
  jetzt wird der Puffer VOR dem ersten Sicherungs-Snapshot erzwungen.

**Verifiziert am konkreten Nutzer-Testfall** (5 verkettete Fixpunkte 218-289):
Lenkwinkel-Vorzeichenwechsel bei Punkt 210 (vorher -19.8° mitten in der
Rechtskurve) verschwunden, bleibt durchgehend positiv 18-42° von Punkt 200
bis 224. Rundenzeit mit 20 realen Nutzer-Fixpunkten: 99.15s (schneller als
die reine Basislinie 100.85s, da weiche Ziele der Physik Spielraum lassen,
echte Verbesserungen zu finden statt sie zu erzwingen), 0
Korridorverletzungen, Randabstand ueberall exakt 10cm, Lenkrate 121-128°/s
(unter der 240°/s-Grenze). Basislinie kostet durch den neuen Randabstand
minimal mehr (100.72s -> 100.85s, +0.13s) - das ist der akzeptierte Preis
fuer "nicht an die Wand gepresst".

**EINSCHRAENKUNGEN:**
- `SOFT_PIN_PULL=0.3` und `EDGE_MARGIN_M=0.10` sind erste sinnvolle
  Standardwerte, nicht durchgetestet/kalibriert - bei Bedarf anpassen.
- Der "hart"-Modus pro Punkt ist gebaut und funktionsfaehig, die eigentliche
  Fahrfehler-Analyse (Realfahrt vs. Optimum systematisch vergleichen) ist
  als Anwendungsfall benannt, aber noch nicht als eigenes Feature umgesetzt.
- Lenkrad-Vorzeichenformel bleibt eine grobe Ackermann-Naeherung (Radstand
  2.31m = oeffentliche Herstellerangabe, nicht G184-vermessen) nur fuer die
  Dashboard-Anzeige, keine physikalische Grundlage fuer andere Berechnungen
  im Tool.

## Nachtrag: reales Bremsmodell uebernommen, Bang-Bang-Glaettung fuer beide Pedale, systematisch auf der ganzen Runde verifiziert (08.09.2026)

**Reales Bremsmodell statt Reifenkraftkreis-Theorie:** Nutzerfrage, ob es
schon ein datenbasiertes Bremsmodell gibt - ja,
[scripts/braking_model.py](scripts/braking_model.py)/`brake_event_analysis.py`
(229 reale Bremsvorgaenge aus BFP_PRE_MZ + OBD-Tempoabfall,
`results/braking_model_summary.json`). Auswirkung auf die Rundenzeit per
neuem Skript
[scripts/spreewaldring_braking_model_comparison.py](scripts/spreewaldring_braking_model_comparison.py)
verglichen: theoretisch (Reifenkraftkreis) 100.67s, real gemessener
Median (0.154g) +12.70s, p95 (0.309g) +5.26s, Maximum (0.477g, ABS) +2.07s.
Nutzerentscheidung: das reale Maximum uebernehmen, da in den Logs UND real
auf der Strecke tatsaechlich bis ins ABS gebremst wird - `BRAKE_CAP_G=0.4772`
ist jetzt der Standard-Default in `simulate_lap_combined_friction()` (gilt
nur fuer die Laengsverzoegerung, nicht die Kurven-Querbeschleunigung;
`brake_cap_g=None` erzwingt weiterhin das alte theoretische Verhalten fuer
Vergleiche).

**Bang-Bang-Problem 1 (Vollgas-Inseln): kurze Vollgas-Abschnitte zwischen
zwei Bremszonen.** Nutzerbeobachtung als Fahrer: bei Punktmassen-Loesern
zeitoptimal (Bang-Bang, Standardergebnis der Optimalsteuerungstheorie), aber
real destabilisierend, da ein Fahrer stattdessen mit Teillast exakt an der
Haftgrenze bleibt statt Gas 0 zu geben (Hinterachse wird sonst leicht, RWD).
Fix: `smooth_wasted_accel_brake()`/`smoothWastedAccelBrake()` erkennt
Vollgas-Inseln kuerzer als `MIN_ACCEL_HOLD_M=40m` (grobe Abschaetzung:
Committing-Zeit fuer einen Pedalwechsel, keine gemessene Groesse) und
ersetzt sie durch eine konstante Teillast-Beschleunigung, die exakt auf die
schon vom Rueckwaertspass geforderte Einfahrtsgeschwindigkeit der naechsten
Bremszone einschwenkt - inhaltlich an [[mx5_partial_load_model]]/das
Teillastmodell angelehnt (`accel_envelope()` als Vollgas-Obergrenze).

**Corner-1-Rippel: Wurzelbehebung (Option B) getestet, funktioniert NICHT,
Teillast-Glaettung (Option A) bleibt der richtige Hebel.** Nutzerauftrag:
pruefen, ob sich ein bestehender kleiner Radius-Rippel in Kurve 1
(Array-Nahtstelle des Optimierungsfensters, `window_indices` wickelt durch
Index 0/830) durch direkte Geometrie-Glaettung statt Teillast-Symptombehand-
lung beheben laesst. Drei Ansaetze getestet, alle schlechter oder
wirkungslos: (a) mehr Optimierer-Iterationen - Kurve 1 ist ein stabiles
lokales Optimum, bricht auch mit `n_outer=60` nach 2 Iterationen ab; (b)
globale Minimum-Kruemmungsvariations-Relaxation - macht die Rundenzeit
progressiv schlechter (102.7s->109.3s), da geometrieblind, ohne Griff-
/Geschwindigkeitsbezug; (c) lokal/verankerte Variante derselben Relaxation -
ebenfalls schlechter (103.3s) und erzeugt chaotischere Radiuswerte statt
sauberere. **Fazit, das auch fuer aehnliche Faelle gilt:** ein Werkzeug fuer
"Fixpunkte an ein Ziel heranfuehren" (die Editor-Relaxation) loest nicht
automatisch "geringes Restrauschen in einer bereits optimierten Linie
aufraeumen" - andere Aufgabe, anderes Werkzeug. Option A (Teillast-
Glaettung) bleibt der richtige Hebel fuer diese Symptomklasse.

**Import/Export-Funktion fuer Bearbeitungslisten** (UI in "Bearbeitete
Punkte"): `exportBtn` kopiert die aktuelle Bearbeitungsliste als JSON
("fuer Support"), `importBtn`/`importBox`/`importApplyBtn` laden eine
eingefuegte JSON-Liste ueber eine gemeinsame `validateEditsArray()`-Pruefung
(auch von `loadEditsFromStorage` genutzt). Grund: eine Nutzerbeobachtung
("Bremsung bei 492-493") liess sich zunaechst nicht reproduzieren, weil ich
die reine Basislinie testete statt des tatsaechlichen Bearbeitungsstands des
Nutzers - die Import-Funktion macht den exakten Datenaustausch fuer solche
Faelle jetzt moeglich statt auf Beschreibungen angewiesen zu sein.

**Bang-Bang-Problem 2 (Spiegelfall): kurze, isolierte Bremsinseln zwischen
zwei nicht-bremsenden Abschnitten.** Mit dem importierten 20-Punkte-Nutzer-
Datensatz gefunden: eine einzelne Vollbremsung an Punkt 492 (v: 83.2->83.2->
81.7->82.7 km/h) zwischen zwei frei rollenden Punkten. Ursache in diesem
konkreten Fall: zwei Bearbeitungen (Index 468 und 513, beide 75m Pinselradius,
nur 135m auseinander) ueberlappen sich in der gemeinsamen Relaxation und
hinterlassen genau dort eine kleine "Delle" - anders als Kurve 1 also
bearbeitungsdichte-getrieben, kein fester Streckenfehler. Fix (Spiegelbild zu
Problem 1): `smooth_short_brake_spikes()`/`smoothShortBrakeSpikes()` verlegt
den Bremsbeginn bei kurzen Bremsinseln (< `MIN_ACCEL_HOLD_M`) rueckwaerts in
den vorherigen freien Abschnitt hinein vor, bis mindestens 40m mit
konstanter, sanfterer Verzoegerung erreicht sind - die Zielgeschwindigkeit am
Ende der Insel (harte Randbedingung der naechsten Kurve) bleibt exakt
erhalten, nur der Weg dorthin wird geglaettet. Bremspedal-Anzeige zeigt jetzt
`brakeFrac` als echten Teilbrems-Prozentsatz statt immer 100%.

**Systematisch auf der GANZEN Runde verifiziert, nicht nur am Einzelbeispiel**
(explizite Nutzeranforderung: "es war wieder nur ein Beispiel"). Wichtige
Lektion dabei: das rohe Brems-Flag (`v_bwd < v_fwd`) als Inselkriterium
erzeugt viele FALSCH-POSITIVE - es flackert schon bei ganz normalem,
durchgehend glattem Kurvenradius-Verlauf (z.B. Ein-/Ausgang einer Kurve,
Scheitelpunkt-Uebergang), ohne dass ein echtes Pedal-Problem vorliegt. Die
verlaessliche Methode: echte lokale Extrema in v(s) suchen (Vorzeichenwechsel
der Steigung) und deren Bogenlaenge zum naechsten Extremum pruefen - nur DAS
ist die tatsaechliche Bang-Bang-Signatur. Ergebnis auf der Basislinie UND dem
realen 20-Punkte-Nutzerdatensatz: mehrere echte Fundstellen ueber die ganze
Strecke verteilt (u.a. bei s~250m, 1690m, eine technische Schikane bei
s~2100-2250m mit mehreren dicht aufeinanderfolgenden Scheiteln) - an jeder
greift die Glaettung bereits korrekt mit abgestuften Pedalwerten (8-96%
Bremse, 57% Gas) statt hartem Ein/Aus. Kein unbehandelter harter Spike mehr
gefunden. Punkt 492 selbst: Geschwindigkeit laeuft jetzt glatt 81.8->81.7
(Plateau in den Scheitel) statt der isolierten Bremsspitze.

**Teillast-Prozentzahl war radkraftphysikalisch falsch: 0% Nettobeschleuni-
gung wurde als 0% Gas angezeigt.** Nutzerbeobachtung: "Geschwindigkeit
sauber halten" sollte Teillast > 0% zeigen, nicht 0% - real braucht das
exakte Halten der Geschwindigkeit positive Radkraft, um Luft-/Rollwiderstand
auszugleichen. Ursache: `throttleFrac` wurde bisher als
`a_erforderlich / a_max` (Anteil der NETTO-Beschleunigung) berechnet - bei
a_erforderlich=0 ergibt das faelschlich 0%. Fix: Prozentzahl jetzt als
Anteil der RADKRAFT relativ zum Bereich [`coastAccel()` = Schubabschaltung,
`accel_envelope()` = Vollgas]: `frac = (a_erforderlich - coastAccel) /
(a_max - coastAccel)`. Zusaetzlich akzeptiert `smooth_wasted_accel_brake()`
jetzt auch leicht negative Zielbeschleunigungen bis `coastAccel()` (statt nur
>= 0) - kurze Inseln, die eigentlich sanftes Verzoegern statt Beschleunigen
brauchen, bleiben so am Gaspedal statt unbehandelt zu bleiben. Verifiziert:
alle 18 von der Glaettung erfassten Punkte in der Basislinie zeigen jetzt
echte Teillastwerte zwischen 11% und 57% statt 0%, Rundenzeit praktisch
unveraendert (103.58s -> 103.64s).

**EINSCHRAENKUNGEN:**
- `MIN_ACCEL_HOLD_M=40m` gilt fuer beide Bang-Bang-Richtungen (Gas- und
  Bremsinseln), ist weiterhin eine grobe Abschaetzung, keine gemessene
  Groesse.
- Die Import-Funktion validiert Struktur/Typen, aber nicht, ob die
  importierten Indizes zur aktuell geladenen Streckenversion passen (bei
  einer Streckenaenderung koennten Indizes auf falsche Punkte zeigen).
- Der Corner-1-Rippel selbst besteht als bekanntes, sehr kleines Restrauschen
  weiter (siehe oben) - keine der beiden Bang-Bang-Glaettungen greift dort,
  da es keine kurze Insel im definierten Sinn ist, sondern durchgehend
  eigenstaendige Kruemmung.

## Automatischer Lauf: 2 neue Logs verarbeitet (08.09.2026)

Scheduled Task, unbeaufsichtigt. Neue Logs: `2026-09-08 082050` (~36.5 Min),
`2026-09-08 165347` (~44.0 Min).

**Masse (FLI, SOLO-Annahme, unbestaetigt):** 082050=1187.5kg (FLI
~87.5%->82.8%), 165347=1185.8kg (FLI ~82.8%->77.1%). In
`LOG_MASS_OVERRIDE_KG` (`drivetrain_model_validation.py` UND
`top_speed_validation.py`) ergaenzt.

**Kernzahlen:** 30 neue bestaetigte Kurven (082050: 14, 165347: 16),
Gesamtzahl jetzt 293. UNMAPPED-Kanaele: 0. Keine neuen Kanaltypen (beide
Logs identisches 44-Kanal-Set wie zuletzt). Teillast-RMSE beider Logs
6.5%/6.5% (Gesamt-RMSE unveraendert 6.6pp). Kinematischer Fehler
Median|Fehler|=0.39%/0.42% (gut). 1 neues Volllast-Segment (nur 082050).
Kein neues Gang-6/Top-Speed-Segment. Keines der beiden Logs traegt zu einer
DGM-Luecke bei. Kein neues Ausrollereignis (weiterhin 13 insgesamt).
Lenkwinkelmodell: n=155->185 Kalibrierpunkte, k1=0.023276->0.023382,
R²=0.950->0.945, LOO-RMSE=3.40->3.56°/s (kleine, unauffaellige
Verschiebung).

**Auffaellig 1 - IMU-Resonanz `082050` bei nur 6.93 Hz auf allen 3 Achsen
(statt erwarteten 18-23 Hz):** deutlich abweichend, siehe Details unten.
`165347` dagegen unauffaellig (19.3-21.5 Hz).

**Auffaellig 2 - a_lat_peak/a_lat_mean-Verhaeltnis >2x bei je einer Kurve
pro neuem Log:** `082050` t=1276-1280s (28.7km/h, mean=0.20g/peak=0.47g,
2.35x), `165347` t=2470-2474s (28.1km/h, mean=0.24g/peak=0.59g, 2.46x) -
beide auf niedrigem Niveau, eher Rauschen als Schleudern (Praezedenzfall
siehe oben).

**Auffaellig 3 - Vollast-Verhaeltnis gemessen/Modell jetzt Median=1.01**
(bisheriger Referenzwert 0.94, +7 Prozentpunkte) ueber jetzt 127
Volllast-Segmente (vorher 126, nur 1 neues von `082050`). Der Sprung
stammt also nicht primaer von den beiden neuen Logs, sondern ist erst mit
dem einen zusaetzlichen Segment ueber die 5pp-Meldeschwelle gerutscht -
naeher betrachten/beobachten, ob sich das mit weiteren Logs bestaetigt.

**Achsenrotation:** beide neuen Logs im Achsenpaar X/Y (gleiche Halterung
wie seit 06.09.2026), theta=273.8°/273.7°, R=0.908/0.884 (beide >0.7,
vertical_axis nicht defaulted) - unauffaellig, da nicht das X/Z-Achsenpaar.



Nicht bei null anfangen, sondern auf diesem Stand aufbauen. Das Skript
`vibration_analysis.py` im Ordner ist die aktuelle, funktionsfaehige
Version inkl. Hampel-Filter — keine alte Version daraus rekonstruieren.

`scripts/spreewaldring_racing_line_editor.py` ist nach mehreren verworfenen
Zwischenversionen (siehe oben: Smootherstep-Kette, Catmull-Rom-Spline,
Minimum-Kruemmungs-QP) jetzt bei der geschwindigkeitsbasierten,
gemeinsamen Fixpunkt-Relaxation - NICHT auf einen der geometrischen
Zwischenstaende zurueckfallen, die produzieren nachweislich falsche
Doppelscheitel/Wandkanten.

Das reale Bremsmodell (`BRAKE_CAP_G`) und die Bang-Bang-Glaettung fuer beide
Pedale (`smooth_wasted_accel_brake`/`smoothWastedAccelBrake` fuer Vollgas-
Inseln, `smooth_short_brake_spikes`/`smoothShortBrakeSpikes` fuer den
Spiegelfall bei Bremsinseln) sind jetzt der Standard fuer alle
Rundenzeit-Berechnungen in beiden Skripten - nicht auf die rein
theoretische Reifenkraftkreis-Bremsung oder unbehandelte Bang-Bang-Uebergaenge
zurueckfallen.

## Nachtrag (laufend): "Natuerliches Gasmodell" (experimentell) + Radius-Einzelpunkt-Ausreisser - Zwischenstand (08.09.2026)

**"Natuerliches Gasmodell"** (Toggle "Natuerliches Gasmodell" im Editor,
`naturalThrottleMode`, Default AUS - das produktive zeitoptimale Modell
bleibt unveraendert Standard): APP% aus einer Lenkrate-Formel
(`APP_STEER_A/B`, aus EINER echten Strassenkurve kalibriert, siehe
partial_throttle_calibration.py) statt Vollgas-sobald-moeglich. Fixe in
dieser Reihenfolge gefunden+behoben:
1. Domain-Gatter noetig (`NATURAL_THROTTLE_MIN_G`, jetzt 0.9): Formel
   ausserhalb ihres Kalibrierbereichs (nahezu Geradeausfahrt) angewendet
   ergab wildes Fladdern 0%/100%.
2. Vorausschauendes Fenster (`NATURAL_THROTTLE_LOOKAHEAD_N=10`,
   `..._MAX_G=1.0`): unterhalb der Schwelle bleibt Vollgas, AUSSER die
   naechsten 10 Punkte wuerden bei gleichbleibendem Tempo schon >1g
   verlangen - verhindert lokales Gas-Wegnehmen durch Kruemmungs-
   Vorwaerts-Differenzierung ueber ein zu KURZES Fenster (jetzt
   CURVATURE_WINDOW_M-breit wie computeSteerRateDegS).
3. Motorbremskraft bei APP=0/Kupplung zu/Gang drin (`coastAccelInGear()`,
   Tabelle aus 397 realen "Schub im Gang"-Ereignissen, siehe
   engine_braking_analysis.py) - `coastAccel()` allein war fuer die
   Schaltpause gedacht (Kupplung kurz offen), nicht fuer stetiges Rollen
   im Gang.
4. ECHTER BUG in `smoothShortBrakeSpikes` gefunden+behoben: die
   Rueckwaerts-Verlaengerung einer kurzen Bremsinsel lief blind bis 40m,
   auch wenn das in eine VORANGEHENDE Beschleunigungsrampe zurueckfuehrte
   (Geschwindigkeit faellt beim Rueckwaertsgehen) - verletzte dann
   vStart>vEnd und brach die ganze Glaettung ab, obwohl die Insel selbst
   laengst machbar gewesen waere. Fix: Rueckwaertsverlaengerung bricht ab,
   sobald die Geschwindigkeit dort sinken wuerde. Betrifft BEIDE Modelle
   (die Funktion laeuft unconditional), nicht nur das natuerliche.

**Radius-Einzelpunkt-Ausreisser (NOCH NICHT GELOEST, laufende Arbeit):**
Nutzerbeobachtung (Excel-Export, Punkte 236-238: Radius 107.8->110.8->106.5,
eine einzelne Kuppe mitten in einer sonst durchgehenden Verengung).
Nutzervorgabe: NICHTS an pinnedOptimize()/relaxOnce() selbst aendern,
stattdessen ein separater Nachbearbeitungsschritt danach, der einzelne
Punkte korrigiert, wo der Lenkwinkel/Radius-Verlauf fuer genau einen
Punkt die Trendrichtung umkehrt und direkt danach wieder zurueckkehrt
(`findRadiusNotches()`/`smoothSinglePointNotches()`, eingehaengt am Ende
von `pinnedOptimize()`).

Bisher zwei Anlaeufe, beide unzureichend:
1. nLat-Werte der Nachbarn direkt gemittelt - FALSCH, weil nLat ein
   Versatz entlang einer sich drehenden Projektionsrichtung (PERP[i]) ist,
   keine echte kartesische Distanz - Mittelung dort trifft nicht den
   echten geometrischen Nachbar-Mittelpunkt.
2. Korrigiert auf `relaxOnce()` mit alpha=1 NUR am Ausreisser-Punkt (echte
   kartesische Nachbar-Mittelung), bis zu 8x wiederholt - KONVERGIERT AN
   DIESEM BEISPIEL NICHT. Ursache identifiziert: `curvatureRadius()`
   nutzt ein Fenster von ±w (~5) Punkten, nicht die unmittelbaren
   Nachbarn - radius[237] haengt von Punkt 232 und 242 ab (nicht 236/238),
   waehrend radius[236] von 231/241 und radius[238] von 233/243 abhaengen.
   Diese drei Berechnungen haben KEINEN gemeinsamen Punkt - eine
   Verschiebung von NUR Punkt 237 kann daher radius[237] veraendern, aber
   nicht garantiert "zwischen" radius[236] und radius[238] bringen, weil
   deren Werte gar nicht von Punkt 237 abhaengen. Zusaetzlich stellte sich
   heraus: in diesem Beispiel ist Punkt 232 selbst ein Bearbeitungs-
   Fixpunkt - die Delle bei 237 haengt strukturell an dessen Position als
   Fensterrand-Referenz, nicht an 237 selbst (bestaetigt: Entfernen von
   Edit 232 UND 247 zusammen behebt die Delle komplett, einzeln nur
   teilweise).

**UMGESETZT UND VERIFIZIERT (08.09.2026, Abschluss dieses Nachtrags):**
`smoothSinglePointNotches()` weitet die Korrektur jetzt auf eine
Nachbarschaft von +/-w Punkten um jeden Ausreisser aus (w = dieselbe
Fensterbreite wie curvatureRadius(), per Smootherstep-Kernel wie
applyBrush() - bewaehrtes Werkzeug wiederverwendet statt neu erfunden),
alpha-Werte ueberlappender Ausreisser werden per Max kombiniert, bis zu
8x wiederholt. Verifiziert am gemeldeten Beispiel (Punkte 234-238,
Radius 119.3->112.3->107.8->110.8->106.5): nach dem Fix durchgehend
glatt (117.1->115.4->115.8->119.5->...->119.1->...), keine Kuppe mehr.

**Zusaetzlicher Fund dabei:** ohne Mindest-Winkelschwelle flaggt der
Detektor auch auf GERADEN (Radius im drei- bis vierstelligen Meterbereich)
faelschlich Ausreisser - dort kippt die Radius-SCHAETZUNG schon bei
winzigstem Positionsrauschen relativ stark, obwohl der tatsaechliche
Lenkwinkel < 1 Grad bleibt (kein spuerbarer Sprung). Erste Schwelle
`MIN_NOTCH_STEER_DEG=0.3` eingebaut, aber NOCH NICHT fein genug - laesst
~15 solcher Geraden-Fundstellen noch durch (siehe verbleibende Liste beim
naechsten Test). Nutzer hat zugestimmt, das in einer NEUEN Session
weiterzumachen (Kontext-Grenze war bei 82% erreicht) - beim
Fortsetzen: Schwelle hochsetzen und/oder direkt gegen den absoluten
Radius filtern (z.B. nur Punkte mit Radius < ~300-500m ueberhaupt
pruefen), dann erneut auf der ganzen Strecke verifizieren.

**GELOEST (08.09.2026, Fortsetzung):** zweite Bedingung `MAX_NOTCH_RADIUS_M
= 400` in `findRadiusNotches()` ergaenzt (Punkte mit Radius > 400m werden
gar nicht erst geprueft) - direkter als die Gradschwelle allein, weil sie
strukturell trifft: eine echte Kuppe kann nur INNERHALB einer Kurve liegen,
400m liegt mit Sicherheitsabstand ueber der groessten bekannten echten
Kurve (322m Radius-Aufblaehung, siehe weiter oben in diesem Dokument).
MIN_NOTCH_STEER_DEG=0.3 bleibt als zweite, unabhaengige Bedingung bestehen.

Verifiziert am frischen Baseline-Ergebnis (830 Punkte, volle Physik-
Optimierung via `pinnedOptimize()`, Test-Zugriff auf den Vor-Glaettung-
Zustand ueber neuen `window.__editorDebug.testNotches()`-Hook): vorher
(nur Gradschwelle) 10 Fundstellen, davon 8 auf Geraden mit Radius
882m-18776m (jumpDeg 0.40-2.23deg trotz kaum spuerbarem Lenkwinkel) -
alle 8 durch die Radius-Bedingung sauber entfernt. Die 2 echten
Kurven-Ausreisser (Radius 17.6m/17.8m, jumpDeg 5.6-6.0deg, klar
groesser als das urspruengliche 236-238-Beispiel mit 0.82deg) bleiben
korrekt erkannt. Keine neuen Falschmeldungen auf Geraden, kein
verlorener echter Ausreisser - Nachtrag abgeschlossen.

## Nachtrag (09.09.2026): "Natuerliches Gasmodell" ueberholt "Zeitoptimal" -
Vorausschau-Fix, Formel-Sicherheitsnetz, Linienglaettung Kurve 3

Fortsetzung der Feinabstimmung des experimentellen natuerlichen Gasmodells
(`naturalThrottleMode`, siehe Nachtrag 08.09.2026 oben). Alle Aenderungen
in `scripts/spreewaldring_racing_line_editor.py`, verifiziert am
25-Bearbeitungen-Testdatensatz (Punkte 13/33/120/144/217/232/253/275/297/
314/354/387/432/468/513/547/562/585/613/635/681/703/714/780/807, siehe
`results/spreewaldring_simulierte_runde.xlsx`).

**1. Vorausschau-Bug (Bang-Bang-Chattern, Punkte 172-174):** Nutzerbeobachtung
im Excel-Export - Gas springt 0%/100%/0% ueber 3 aufeinanderfolgende Punkte.
Ursache: die Vorausschau-Pruefung ("wird die Kurve in den naechsten 10
Punkten zu eng?") nahm KONSTANTE Geschwindigkeit an, obwohl der Wagen durch
Luft-/Rollwiderstand + Motorbremse (`coastAccelInGear`) beim Ausrollen
spuerbar abbaut. An einer Kurve, deren Scheitel-Querbeschleunigung
hauchduenn (0.996g vs. 1.002g, nur 0.2 km/h Unterschied!) um die
1.0g-Schwelle pendelte, kippte die binaere Entscheidung von Punkt zu Punkt.
Fix: die Vorausschau simuliert das Ausrollen jetzt vor (pessimistischstes
Szenario: appFrac=0 ab hier), statt v konstant zu halten - eliminiert das
Chattern lap-weit (0 von 830 Punkten geflaggt bei einem Scan auf
>50-Prozentpunkt-Spruenge zu BEIDEN Nachbarn).

**2. Formel-Sicherheitsnetz (Punkte 194-198, 240-242, Kurve 3):**
Nutzer-Realitaetscheck (~30 reale Runden auf dieser Strecke, ohne Logs):
"zwischen 194 und 300 fahre ich mit dieser Linie alles voll, Bremspunkt fuer
Kurve 4 ist das Ende der Vollgasphase". Das Modell zeigte dort aber Teillast
(30-80%), obwohl bei Vollgas nachweislich (im echten Solver gegengerechnet)
nirgends mehr als 0.948g anlagen - weit unter der 1.0g-Grenze. Ursache: die
Teillast-Formel (`APP_STEER_A/B`, aus NUR EINER anderen echten Kurve
kalibriert, R^2=0.76) ist ein Fahrgefuehl-Proxy, kein direkter
Physik-Check, und kann konservativer sein als noetig. Fix: derselbe
Ausroll-Vorausschau-Mechanismus wie oben sucht jetzt per Bisektion die
MAXIMALE appFrac, bei der die 1g-Grenze im Vorausschaufenster nirgends
gerissen wird, und nimmt das Maximum aus Formel-Wert und diesem sicheren
Wert (`Math.max`) - kann appFrac dadurch NUR erhoehen, nie absenken, macht
also KONSTRUKTIV keine Stelle im Lap langsamer als vorher. (Erste Version
war ein harter 0/1-Schalter statt einer Bisektion - erzeugte selbst wieder
Bang-Bang-Chattern an der Kippschwelle, Fund bei Punkt 757-759, dann per
Bisektion behoben.)

**3. Linienglaettung Kurve 3:** Nutzer korrigierte 4 der 25 Bearbeitungen
(217, 232, 275 neu bewertet, 247 entfernt, 253 neu) direkt im Editor - der
Radius-Verlauf war zuvor eine wellige Zickzack-Form (mehrere kleine
Auf-und-Ab-Bewegungen zwischen 115m und 157m), danach ein glatter
Doppelbogen (ein Bogen weitet sich sauber monoton auf 293m, der zweite
schliesst sauber auf 119-121m). Allein dadurch: Zeitoptimal 101.173s ->
101.065s (-108ms).

**Gesamtergebnis natuerliches Gasmodell:** 101.328s (Ausgangspunkt dieses
Nachtrags) -> 100.846s, also **-482ms**, bei durchgehend exakt eingehaltener
1g-Grenze (verifiziert per Scan ueber alle 830 Punkte).

**Nebenfund (kein Bug, separater Befund):** beim Vergleich Zeitoptimal
vs. natuerliches Modell auf der IDENTISCHEN Linie fiel auf, dass das
natuerliche Modell in einem Abschnitt (Punkte 800-826, Ausgang einer
Haarnadel) SCHNELLER ist als Zeitoptimal, obwohl Zeitoptimal per Definition
"Vollgas sobald physikalisch moeglich" ist. Neuer Debug-Export
`getSim().gearInternal` (der TATSAECHLICH intern benutzte Gang, nicht der
fuer die Anzeige separat aus vFinal(s) rekonstruierte, siehe
`deriveGearTrace()`-Kommentar) zeigte die Ursache: waehrend der
Bremszone/dem Scheitel ist die Geschwindigkeit bei beiden Modellen
BIT-IDENTISCH (Reifen, nicht Motor, ist der limitierende Faktor - der Gang
spielt keine Rolle). Zeitoptimal war aber schon VOR der Bremszone (bei
Vollgas Richtung Haarnadel) in Gang 3 hochgeschaltet, das natuerliche
Modell blieb wegen seines fruehen Lifts in Gang 2. Sobald sich die Kurve
nach dem Scheitel wieder oeffnet und der MOTOR statt der Reifen limitiert,
liefert Gang 2 mehr Vortrieb - und BEIDE Modelle haben KEINE
Rueckschalt-Logik (nur Hochschalten, siehe `if (gear < 6){...}` in
`naturalStep()`/`forwardStepShifted()`), Zeitoptimal bleibt fuer den Rest
der Haarnadel im (hier suboptimalen) Gang 3 gefangen. Zeigt: "Zeitoptimal"
ist trotz des Namens keine echte obere Schranke, sondern eine gierige
Heuristik ohne vorausschauende Schaltstrategie - ein natuerliches Kandidat
fuer eine spaetere Rueckschalt-Logik in BEIDEN Modellen, unabhaengig von der
Gas-Modell-Arbeit oben.

**Einordnung durch den Nutzer (wichtig fuers Verstaendnis, kein
Widerspruch):** "Zeitoptimal" war von Anfang an nur eine erste Naeherung
und in der Realitaet so nicht fahrbar (kein Fahrer schafft eine perfekt
gierige Vollgas-Strategie ohne Ruecksicht auf Anschlussfaehigkeit) - es
diente bisher als das zu schlagende Referenzmodell. Mit dem Nutzer als
Fahrer (reale Streckenerfahrung als Kalibrierungsquelle) und Claude als
Dateningenieur (Modell-Diagnose/-Fixes) wurde dieses Referenzmodell jetzt
ueberholt - laut Nutzer erwartbar und kein Fehlerzeichen.

## Automatischer Lauf: 3 neue Logs verarbeitet (09.09.2026)

Scheduled Task, unbeaufsichtigt. Neue Logs: `2026-09-09 081840` (~36.4 Min),
`2026-09-09 170146` (~36.0 Min), `2026-09-09 174113` (~3.8 Min).

**Masse (FLI, SOLO-Annahme, unbestaetigt):** 081840=1183.5kg (FLI
~76.2%->70.1%), 170146=1183.8kg (FLI ~71.9%->76.2%, Rohkanal in den
letzten 10 Samples auffaellig verrauscht, Streuung 38-90%), 174113=1180.9kg
(FLI ~65.2%->65.2%, nur 3.8 Min Fahrzeit). In `LOG_MASS_OVERRIDE_KG`
(`drivetrain_model_validation.py` UND `top_speed_validation.py`) ergaenzt.

**Kernzahlen:** 27 neue bestaetigte Kurven (081840: 11, 170146: 15,
174113: 5), Gesamtzahl jetzt 324. UNMAPPED-Kanaele: 0. Keine neuen
Kanaltypen (alle drei identisches 44-Kanal-Set wie zuletzt). Teillast-RMSE
081840=6.5%/170146=8.3%/174113=5.5% (Gesamt-RMSE unveraendert 6.6pp).
Kinematischer Fehler Median|Fehler|=0.43%/0.42%/0.92% (gut, 174113 mit
n=149 kleine Stichprobe). 17 neue Volllast-Segmente (081840: 5, 170146:
12, 174113: 0), Gesamtzahl jetzt 144, Verhaeltnis gemessen/Modell weiter
Median=1.01 (siehe Auffaelligkeit unten). 6 neue Gang-6/Top-Speed-Segmente
(081840: 3, 170146: 3, 174113: 0). Keines der drei Logs traegt zu einer
DGM-Luecke bei. Kein neues Ausrollereignis (weiterhin 13 insgesamt).
Lenkwinkelmodell: n=185->216 Kalibrierpunkte, k1=0.023382->0.023179,
R²=0.945->0.948, LOO-RMSE=3.56->3.46°/s (kleine, unauffaellige
Verschiebung, kein neuer Ausreisser unter den groessten LOO-Fehlern).

**Auffaellig 1 - IMU-Resonanz bei allen drei neuen Logs uneinheitlich pro
Achse statt dem sonst ueblichen gemeinsamen 18-23 Hz-Peak auf allen 3
Achsen:** `081840` X=8.59 Hz / Y=22.36 Hz / Z=15.23 Hz, `170146` X=20.07 Hz
/ Y=20.02 Hz / Z=16.60 Hz, `174113` X=19.29 Hz / Y=13.67 Hz / Z=13.28 Hz.
Bisher zeigte die Halterungsresonanz meist alle drei Achsen im selben
18-23 Hz-Band (Ausnahme 08.09. `082050` mit 6.93 Hz auf allen 3 Achsen
einheitlich). Hier dagegen driften die Achsen unterschiedlich weit
auseinander (besonders `081840` X mit nur 8.59 Hz und `174113` Y/Z mit
13.3-13.7 Hz) - moeglicher Hinweis auf eine lockerere/andere Halterung an
diesem Tag, aber keine eindeutige Diagnose moeglich ohne weitere Logs zum
Vergleich.

**Auffaellig 2 - KORRIGIERT (09.09.2026, Nutzer-Nachfrage): war KEIN
Ausreisser-Sample, sondern ein echtes, doppelt bestaetigtes S-Manoever
mit einem echten, user-bestaetigten Leistungsuebersteuern + ESP-Fang.**
Die urspruengliche Einordnung oben (naiver Mittelwert ueber das ganze,
von `MAX_GAP_S=2.5s` zusammengefuehrte Ereignisfenster) war irrefuehrend:
Mittelwert und Vorzeichen kippen nur, weil das Fenster eine Rechts- UND
eine Linkskurve enthaelt, die sich im Mittel aufheben - Sample-fuer-Sample
(GPS-Kurs UND Gyro stimmen ueberein) sind beide Teilkurven echt.

Ort: `trunk_link`-Autobahnverbindungsrampe (Overpass-Abfrage: Ways
4941901/4941902/1160481466, `motorroad=yes`, Richtung
Oranienburg/Velten/Leegebruch, ~52.738/13.2096) - die OSM-Wegpunkte
reproduzieren unabhaengig von den Sensordaten exakt dieselbe
Rechts-dann-Links-S-Form. Drei unabhaengige Quellen (Strassennetz-
Geometrie, GPS-Kurs, Gyroskop) stimmen ueberein.

**Rechtskurve (t=2000.6-2005.8s, 101-117km/h) - vom Nutzer bestaetigt als
echtes Leistungsuebersteuern mit ESP-Eingriff, Chronologie sample-genau
gegen die Rohdaten verifiziert:**
1. t=2003.75s: `ETC_ACT` (Drosselklappe) springt auf 86.2% - zu viel Gas.
2. t=2003.69s: rohes (ungefiltertes) Gyro-a_lat (1.14g) UEBERSTEIGT das
   Lenkwinkel-Modell (1.09g, kein Schlupf angenommen) - das Heck dreht
   real mehr, als der (zu diesem Zeitpunkt schon zurueckgenommene)
   Lenkwinkel erklaert = die eigentliche Uebersteuer-Signatur (Gegenteil
   der sonst dokumentierten Untersteuer-Faelle).
3. `ETC_ACT` faellt auf 33.5% (t=2004.26s) - ESP regelt ein (Kontrollprobe:
   in einem 22.5s durchgehenden Volllast-Geradeausstueck im selben Log
   liegt `ETC_ACT` stabil bei 86.15%±0.03%, also kein Messrauschen).
4. t=2004.09s: Gyro-a_lat bricht auf 0.37g ein, waehrend das Modell (Basis:
   der noch recht offene Lenkwinkel -20.1°) 0.79g erwarten wuerde - die
   Hinterachse hat schneller wieder Grip bekommen, als der Fahrer die
   Lenkung (die er zur Korrektur der Rotation bereits aufgemacht hatte,
   -38° -> -18.8° zwischen t=2003.1-2004.0s) zurueckgenommen hat.
5. Lenkwinkel geht danach wieder zu (-18.8° -> -27.5°, t=2004.0-2004.5s) -
   Fahrer steuert zurueck auf Kurvenradius.
Dritter user-bestaetigter ESP-/Schlupf-Fall im Projekt nach dem
2.47g-A111-Ereignis und dem `145116`-Fall, siehe [[mx5_steering_angle]]
fuer die volle Herleitung inkl. Methodik-Lektionen (Mittelwert ueber ein
gap-gebruecktes Ereignis kann ein echtes Kurz-Uebersteuern verschlucken;
`ActualEnginePercentTorque` blieb hier glatt, nur `ETC_ACT` zeigte den
Eingriff; `RotationRateZ` hat nur ~4.94Hz native Rate mit ~5% exakten
Duplikat-Werten - Feinstruktur <1s beim rohen Gyro-Wert vorsichtig
behandeln).

Linkskurve (t=2005.8-2010.6s, 88-105km/h, Gegenrichtung derselben
S-Rampe) wurde nicht in derselben Tiefe untersucht - kein Grund zur
Annahme, dass sie kein echtes Kurvenfahren war (S-Form OSM-bestaetigt),
aber kein Uebersteuer-Nachweis wie rechts erhoben.

Das separate, raeumlich UNABHAENGIGE Ereignis bei t=2138.7-2145.7s
(v=25.7km/h, andere Location ~52.7468/13.189, naeher an einer
tertiary/secondary-Kreuzung laut OSM, aber nur mit ~100-130m Abstand -
Abdeckung dort lueckenhaft) bleibt unkorrigiert von dieser Analyse
unberuehrt - vermutlich ebenfalls ein echtes S-Manoever (gleiches
Vorzeichen-Kipp-Muster durch dieselbe `MAX_GAP_S`-Zusammenfuehrung), aber
nicht mit derselben Tiefe/OSM-Bestaetigung geprueft.

**Achsenrotation:** alle drei neuen Logs im Achsenpaar X/Y (gleiche
Halterung wie seit 06.09.2026), theta=274.2°/272.8°/300.3°, R=0.931/
0.821/0.925 (alle >0.7, vertical_axis nicht defaulted) - unauffaellig, da
nicht das X/Z-Achsenpaar. `174113` mit nur 6 Bremsereignissen (kurzes Log)
und theta=300.3° etwas abseits der uebrigen X/Y-Logs (267-281°), aber
R=0.925 spricht gegen einen Erkennungsfehler, eher Stichprobengroesse.

## Nachtrag (09.09.2026, Fortsetzung): Rueckschalt-Logik nachgeruestet -
1.58s/1.21s schneller, zwei echte Bugs beim Bauen gefunden

Fortsetzung des Nachtrags weiter oben (natuerliches Gasmodell). Nutzer
hinterfragte die Aussage "beide Modelle koennen nur hochschalten" anhand
der Excel-Gang-Spalte ("bei mir stimmt die Anzeige") - zu Recht: die
ANZEIGE-Gangspur (`sim.gear`, `deriveGearTrace()`) wird bewusst separat aus
dem fertigen Geschwindigkeitsverlauf rekonstruiert und zeigt schon lange
plausible Rueckschaltungen. Das eigentliche Problem sitzt eine Ebene
tiefer: die INTERNE, tatsaechlich fuer die Beschleunigungsberechnung
genutzte Gangvariable (`gearO`/neu freigelegt als `getSim().gearInternal`)
schaltet nachweislich (0 von 830 Punkten) nie zurueck - Beleg per direktem
Vergleich beider Spuren am selben Datensatz. An den 6 Stellen, wo die
Anzeige plausibel zurueckschaltet, rechnete das Modell weiterhin mit dem zu
hohen Gang (teils 2 Gaenge daneben, z.B. Anzeige Gang 2 vs. intern Gang 4
bei 94 km/h) - das kostet an der Stelle nachweislich bis zu 62% der
moeglichen Beschleunigung (`accel()` direkt nachgerechnet).

**Fix in `scripts/spreewaldring_racing_line_editor.py`** (`forwardStepShifted()`
und `naturalStep()`, beide spiegelbildlich): bidirektionale Gangwahl analog
`deriveGearTrace()` (dieselbe `GEAR_HYSTERESIS`/`REDLINE_DOWNSHIFT_MARGIN`,
nur Nachbargaenge, echte Schaltzeit aus `ATTACK_SHIFT_S` statt
instantanem Wechsel wie bei der Anzeige). Der Schalt-Zustand
(`shiftRemaining`) musste um `shiftTarget` erweitert werden, weil die
Coast-waehrend-des-Schaltens-Rekursion bisher hart `gear+1` annahm - fuer
Rueckschaltungen muss das Ziel variabel sein.

**Zwei echte Bugs beim ersten Anlauf gefunden, nicht nur die fehlende
Funktion selbst:**
1. Erste Version verglich die Kandidaten-Gaenge mit der bereits
   grip-gedeckelten Beschleunigung (`Math.min(accel(v,gear), aLongAvail)`,
   copy-paste aus der bestehenden Hochschalt-Logik). Mitten in einer Kurve
   ist `aLongAvail` aber fuer JEDEN Gang gleich klein - dadurch sehen alle
   Kandidaten gleich "schlecht" aus und es wurde nie zurueckgeschaltet,
   ausgerechnet dort wo es fuer den Kurvenausgang am meisten zaehlt (0
   Aenderung trotz Fix, per Test bestaetigt). Fix: Vergleich mit der ROHEN
   Motorbeschleunigung (wie `deriveGearTrace()` es schon immer macht) - die
   Grip-Kappung greift erst danach bei der tatsaechlich genutzten
   Beschleunigung, nicht bei der Gangwahl selbst.
2. Nach Fix 1 tauchten 7 neue "Chatter"-Ausreisser im natuerlichen
   Gasmodell auf (0%/100%/0%-Spruenge). Ursache: `appFracNaturalO[iTarget]`
   wird nur in der finalen "kein Schaltvorgang"-Verzweigung von
   `naturalStep()` gesetzt - bei einem Schaltvorgang wird diese Zeile
   uebersprungen, das Array behaelt seinen `.fill(1)`-Anfangswert (100%) an
   GENAU diesem einen Punkt, ein Phantomwert ohne jeden Bezug zur echten
   Physik. Fix: `appFracNaturalO[iTarget] = 0` explizit an beiden
   Schalt-Ausloese-Stellen setzen (Kupplung offen waehrend des
   Schaltvorgangs = keine Kraftuebertragung, physikalisch korrekt). Nach
   dem Fix liegen alle verbleibenden 0%-Einzelpunkte exakt auf einem
   Gangwechsel (verifiziert an allen 7 Fundstellen) - kein Bug mehr,
   sondern ein realistisches Detail (kurzer Kraftunterbruch beim Schalten,
   jetzt sichtbar in der Gas-Spalte).

**Ergebnis** (25-Bearbeitungen-Testdatensatz, s. `results/
spreewaldring_simulierte_runde.xlsx`): Zeitoptimal 100.771s -> **99.194s**
(-1.58s), natuerliches Gasmodell 100.547s -> **99.337s** (-1.21s). Sicherheit
gegengeprueft: 1g-Grenze weiterhin exakt eingehalten (`maxALat` = 1.0 in
beiden Modellen), Lenkgeschwindigkeit weiterhin unter der 240°/s-Grenze
(max. 95°/s). Anzeige-vs-intern-Abweichungen von 630 auf 114 gesunken, davon
90 in Bremszonen (dort ist der Gang physikalisch irrelevant, siehe oben -
kein Fix noetig) und 24 im kurzen, erwartbaren Uebergangsfenster am
Schaltpunkt selbst (Anzeige schaltet instantan, die interne Physik braucht
die echte Schaltzeit aus `ATTACK_SHIFT_S`) - keine der verbleibenden
Abweichungen zeigt noch das urspruengliche Muster (mehrere Gaenge daneben
ueber viele Punkte hinweg).

**Offen:** der Python-Port (`scripts/spreewaldring_racing_line_search.py`,
siehe vorheriger Nachtrag "wirst du schneller als ich") hat diese
Rueckschalt-Logik NICHT nachgezogen - bei einer erneuten Suche muesste der
Port zuerst wieder gegen eine frische JS-Referenzzahl validiert werden,
bevor man sich auf die Ergebnisse verlassen kann.

## Automatischer Lauf: 2 neue Logs verarbeitet (10.09.2026)

Scheduled Task, unbeaufsichtigt. Neue Logs: `2026-09-10 070750` (~31.0 Min),
`2026-09-10 165628` (~40.2 Min).

**Masse (FLI, SOLO-Annahme, unbestaetigt):** 070750=1179.3kg (FLI
~65.2%->56.1%), 165628=1178.0kg (FLI ~58.2%->55.3%, Endwerte im Rohkanal
stark verrauscht 43.8-76.2%, Median-Methode noetig). In
`LOG_MASS_OVERRIDE_KG` (`drivetrain_model_validation.py` UND
`top_speed_validation.py`) ergaenzt.

**IMU-Resonanz uneinheitlich pro Achse** (wie schon bei den drei Logs vom
09.09.): `070750` X=7.32Hz / Y=6.10Hz / Z=18.95Hz, `165628` X=6.69Hz /
Y=21.39Hz / Z=16.31Hz - beide deutlich ausserhalb des sonst ueblichen
gemeinsamen 18-23Hz-Bands auf allen Achsen, setzt das Muster vom 09.09.
fort (moegliche lockerere/wechselnde Halterung).

**Kernzahlen:** 30 neue bestaetigte Kurven (070750: 9, 165628: 21),
Gesamtzahl jetzt 354. UNMAPPED-Kanaele: 0. Keine neuen Kanaltypen (beide
identisches 44-Kanal-Set wie zuletzt). Teillast-RMSE 070750=6.5%/
165628=6.7% (Gesamt-RMSE unveraendert 6.6pp). Kinematischer Fehler
Median|Fehler|=0.39%/0.41% (gut). 9 neue Volllast-Segmente (070750: 2,
165628: 7), Gesamt-Verhaeltnis gemessen/Modell weiter Median=1.01. 2 neue
Gang-6/Top-Speed-Segmente (beide aus 070750). Keines der zwei Logs traegt
zu einer DGM-Luecke bei. Achsenrotation beide im X/Y-Achsenpaar (gleiche
Halterung wie seit 06.09.2026), theta=287.1°/277.5°, R=0.787/0.861 (beide
>0.7, vertical_axis nicht defaulted) - unauffaellig.

**Auffaellig 1 - neues Ausrollereignis (14. insgesamt, vorher 13):**
`2026-09-10 070750`, t=1215.3-1237.9s (22.6s), v=102->75 km/h,
Masse=1179.3kg. Gefittet CdA=0.636 m² / Crr=0.0213 (RMSE=0.29 km/h) -
liegt nahe am Referenzwert CdA=0.647 m² (Crr dort 0.0130, aus dem
etablierten eta-unabhaengigen Referenzmodell). Windkorrektur (12.0 km/h
aus 272°, Rueckenwind-Komponente +11.2 km/h) verschlechtert hier die
Uebereinstimmung mit der Referenz (RMSE mit Wind=3.32 km/h vs. ohne
Windkorrektur=1.33 km/h) - deckt sich mit der bekannten Einschraenkung,
dass die Windkorrektur bei kurzen Ereignissen (hier 22.6s) unzuverlaessig
ist, siehe [[mx5_coastdown_analysis]]. Kein Widerspruch zum Modell, nur ein
Hinweis, dass fuer dieses Ereignis der windkorrigierte Referenzwert nicht
das beste Vergleichsmass ist.

**Auffaellig 2 - Lenkwinkelmodell R² leicht gesunken:** n=216->246,
k1=0.023179->0.023048 (k2 nahezu unveraendert, -0.0000370), R²=0.948->0.938,
LOO-RMSE=3.46->3.77°/s - kleiner, aber spuerbarer Ruecksetzer (kein
GPS-Bug-Ausmass wie am 01.09., aber pruefwuerdig). Groesster LOO-Ausreisser:
`2026-09-10 165628` t=1563-1564s, links, v=74 km/h, Lenkwinkel nur +3.7°,
gemessene Gierrate -20.5°/s, LOO-Fehler +18.75°/s. Gegenprobe im
Kurvenkatalog (Schritt 5) zeigt fuer genau dieses 1.0s-Fenster a_lat
mean=-0.03g / peak=-0.04g - praktisch keine messbare Querbeschleunigung
trotz der behaupteten hohen Gierrate. Das ist die bekannte Signatur eines
kurzen rohen Gyro-Ausreissers (<1s, RotationRateZ hat nur ~4.94Hz native
Rate), keine echte Lenkbewegung, siehe [[mx5_steering_angle]]. 7 der
groessten LOO-Ausreisser stammen aus `165628` (u.a. auch ein echter,
plausibler Fall: t=2132-2134s, rechts, v=110km/h, a_lat mean=+0.82g/
peak=+0.89g, LOO-Fehler +14.16°/s - hier duerfte eher die Saettigung des
k(Winkel)-Modells bei hoher Querbeschleunigung die Ursache sein). Die
Konzentration mehrerer grosser Residuen in einem einzelnen, dynamischeren
Log erklaert den Grossteil der R²/LOO-Verschiebung; kein neuer
systematischer Fehler wie beim GPS-Bug erkennbar.

## Google-Drive-Download ueber rclone statt MCP-Tool (11.09.2026)

Der Google-Drive-MCP-Connector (`download_file_content`) bricht bei
Dateien >10MB ab (base64-Antwort ueber eine einzelne Tool-Antwort) - die
.dlg-Logs sind aber 45-65MB, daher bisher manueller Download noetig.
Loesung: `rclone` (lokal installiert, `~/.local/bin/rclone`, kein sudo
noetig) mit Remote "gdrive" laedt direkt per Drive-API in Chunks, keine
Groessenbeschraenkung - per Checksumme gegen bereits lokal vorhandene
Dateien verifiziert (bit-identisch).

Auth-Ansatz GEAENDERT waehrend der Einrichtung: zuerst per OAuth-Nutzer-
Token versucht (`rclone authorize "drive"`), aber die geteilte rclone-
Standard-Client-ID wird laut Warnung 2026 abgeschaltet - eigene Google-
Cloud-OAuth-Client-ID haette aber eine volle App-Verifizierung durch
Google gebraucht (Logo-Upload + Veroeffentlichung erzwingt Review,
Wochen-Wartezeit, fuer ein Ein-Personen-Skript unverhaeltnismaessig).
STATTDESSEN: Google-Cloud-**Dienstkonto** (Service Account) angelegt,
JSON-Key liegt in `/home/manuel/claude/schlüssel/` (chmod 600, nicht Teil
des Git-Repos - siehe .gitignore). Der Drive-Ordner "Loggs" wurde dem
Dienstkonto direkt als Betrachter freigegeben (kein OAuth-Consent-Flow,
kein Token-Ablauf, keine Nutzerinteraktion mehr noetig - dauerhaft stabil).
rclone-Config (`~/.config/rclone/rclone.conf`, Remote "gdrive"):
`service_account_file` zeigt auf den Key, zusaetzlich ein `root_folder_id`
gesetzt, weil ein Dienstkonto fuer es freigegebene (nicht selbst besessene)
Ordner KEINE Namenssuche im eigenen (leeren) Drive-Stamm machen kann - der
Ordnerinhalt haengt dadurch direkt am Remote-Stamm (`gdrive:`, OHNE
"Loggs" im Pfad).
Zunaechst eingebaut in die separate Aufgabe `check-drive-for-new-dlg-logs`
(SKILL.md dort aktualisiert: Schritt 1 `rclone lsf "gdrive:" --files-only`,
Schritt 4a `rclone copy "gdrive:" "data/raw" --include ...` statt
MCP-Tools). settings.local.json um die beiden rclone-Befehlsformen
ergaenzt.

NACHTRAG (11.09.2026, noch am selben Tag): beim Pruefen festgestellt,
dass `check-drive-for-new-dlg-logs` NIE aktiv geplant war (die vom
29.08. dokumentierte Einrichtung - siehe oben, "automatische
Google-Drive-Ueberwachung eingerichtet" - fehlte in der tatsaechlichen
Scheduled-Tasks-Konfiguration, vermutlich weil der offene Punkt von
damals, einmal manuell "Jetzt ausfuehren" anzustossen, nie erledigt
wurde). Auf Nutzerwunsch daher NICHT als eigene Aufgabe reaktiviert,
sondern der Drive-Download als neuer **Schritt 0** in
`process-new-mx5-logs` integriert (die taeglich 18:00 Uhr laeuft) - EINE
Aufgabe statt zwei, Schritt 1 dort profitiert direkt von den frisch
heruntergeladenen Dateien in data/raw/. Der Ordner
`.claude/scheduled-tasks/check-drive-for-new-dlg-logs/` wurde geloescht.

## Deterministische Pipeline gebaut und end-to-end verifiziert (11.09.2026)

Umgesetzt gemaess Plan `/home/manuel/.claude/plans/recursive-conjuring-minsky.md`:
`data/log_mass_overrides.json` (ersetzt die beiden inline
LOG_MASS_OVERRIDE_KG-Dicts), `build_datalake.py`/
`check_dgm_coverage_gaps.py` schreiben jetzt zusaetzlich strukturierte
JSON-Summaries, `scripts/pipeline_checks.py` (Schwellwert-Findings,
9 Selbsttests gruen) und `scripts/run_daily_pipeline.py` (Orchestrator:
Drive-Download -> neue Logs -> Masse -> alle Analysen -> Findings ->
Report unter `data/runs/<datum>/`) - alles ohne LLM-Beteiligung.
End-to-end mit einem real reprozessierten Log getestet: Masse und
Lenkwinkel-Modell (k1/R²) reproduzierten exakt die vorher bekannten,
manuell verifizierten Werte; brake/corner/coastdown/datalake-Outputs
byte-identisch zur Baseline.

NEBENBEFUND (nicht Teil dieses Umbaus, separat vermerkt): beim
Verifizieren aufgefallen, dass `drivetrain_model_validation.py` und
`partial_load_model.py` bereits VOR diesem Umbau nicht-deterministisch
waren (zwei direkt aufeinanderfolgende, unveraenderte Laeufe liefern
unterschiedliche Segment-/Punktzahlen, betrifft u.a. das ohnehin als
Sonderfall bekannte Log `2026-08-25 081538` mit kaputten Gang-Kanaelen) -
vermutlich fehlende Sortierung einer DuckDB-Abfrage. Als eigene Aufgabe
ausgelagert, nicht Teil dieser Pipeline-Aenderung.

## Automatischer Lauf: 2 neue Logs verarbeitet (2026-09-11)

- `2026-09-11 140908`, Dauer=9min, Masse=1176.3kg (FLI ~52.3%->~50.8%, automatisch berechnet (SOLO-Annahme))
- `2026-09-11 142830`, Dauer=8min, Masse=1175.6kg (FLI ~54.3%->~44.5%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-11 140908: Resonanz auf AccelerationX bei 6.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-11 140908: Resonanz auf AccelerationY bei 5.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-11 140908: Resonanz auf AccelerationZ bei 5.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-11 142830: Resonanz auf AccelerationY bei 5.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-11 142830: Resonanz auf AccelerationZ bei 16.7 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- brake_axis: 2026-09-11 142830: Konzentrationsmass R=0.69 < 0.7 bei der Achsenrotation.
- corner_event: 2026-09-11 140908 t=450-457s: a_lat_peak/mean-Verhaeltnis 3.0 > 2.0 (peak=-0.35g, mean=-0.12g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-11 140908 t=211-216s: a_lat_peak/mean-Verhaeltnis 2.2 > 2.0 (peak=+0.32g, mean=+0.14g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-11 142830 t=439-442s: a_lat_peak/mean-Verhaeltnis 2.8 > 2.0 (peak=-1.10g, mean=-0.40g) - moegliches Schleudern/Uebersteuern.
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 0.86 weicht um mehr als 0.05 vom Referenzwert 0.94 ab (n=2).

## Neuer paralleler Projektstrang: CAN-Bus-Logging + Pi-Touchdisplay (2026-09-11/12)

Separat vom OBD/GPS-basierten Fahrleistungsmodell (oben) laeuft seit 2026-09-11 ein zweiter
Strang: rohes CAN-Bus-Logging ueber einen USB-CAN-Adapter + Raspberry Pi im Auto, Ziel
hoeher aufgeloeste Rohdaten als per OBD-Fusion-Polling (u.a. fuer die geplante
Querdynamik/Kurvenmodell-Erweiterung). Eigener, ausfuehrlicher Projektstand dafuer in
**`mx5_can_bus_status.md`** (separates Dokument im Projekt-Wurzelverzeichnis, nicht Teil
dieser Datei) - dort dokumentiert:

- Hardware/Verkabelung des CAN-Adapters, Pi-Infrastruktur (KeyState-getriggertes Logging,
  Overlayroot-Absicherung gegen Stromausfall, USB-Stick als einziger persistenter Mount)
- DBC-Reverse-Engineering der ersten echten Fahrt (neue/bestaetigte Signale, siehe
  `data/can/CAN_unbekannte_signale_bericht_2026-09-11.md` und die erweiterte DBC
  `data/can/MX5ND_6thGenMazda_HSCAN_extended.dbc`)
- Touchdisplay-GUI (`scripts/status_gui.py`) mit Testmodus-Checkliste, Live-CAN-Werte-Anzeige
  und grafischen Pedal-/Lenkwinkel-/Speed-Gauges, inkl. SSH-Zugriffs-/Deployment-Referenz fuer
  den Pi und Lasttest-Ergebnissen
- Testplan fuer gezielte Verifikationsfahrten: `data/can/test_plan_2026-09-12.md`

Beruehrungspunkt zum Fahrleistungsmodell: perspektivisch sollen verifizierte CAN-Signale
(Drehzahl, Gas, Bremse, Lenkwinkel, Kupplung, Radgeschwindigkeiten) die OBD-Kanaele fuer die
Querdynamik/Kurvenmodell-Erweiterung ergaenzen oder ersetzen - noch nicht begonnen, aktuell
volle Konzentration auf CAN-Signal-Verifikation.

## steering_lateral_model.py: Trace-Plots nur noch fuer neue Logs (12.09.2026)

Nutzer bemerkte, dass der automatische Lauf taeglich ALLE
`steering_lateral_*_trace.png` (eines pro Log mit Lenkwinkel-Kanal, 24
Stueck) neu erzeugt hat, nicht nur fuer die neuen Logs - dieselbe
"laeuft ueber ALLE statt nur neue Logs"-Kategorie wie letzte Woche bei
brake/corner/coastdown, hier bei `steering_lateral_model.py` noch nicht
behoben. Die Plots werden von keinem Auswertungsschritt gelesen (rein
visuelle Kontrolle), daher unnoetiger taeglicher Aufwand.
Fix: `steering_lateral_model.py [log ...]` beschraenkt NUR die
PNG-Erzeugung auf die uebergebenen Logs (leer = wie bisher alle) - die
Kalibrierung (k/R²) UND die JSON-Kennzahlen pro Log werden weiterhin
IMMER fuer alle Logs neu berechnet, weil sich k durch jedes neue Log
leicht verschieben kann. `run_daily_pipeline.py` uebergibt jetzt
`new_logs`. Verifiziert: Einzelaufruf mit einem Log-Namen hat nur dessen
PNG neu geschrieben, die uebrigen 23 blieben mtime-unveraendert.

## Automatischer Lauf: 1 neue Logs verarbeitet (2026-09-12)

- `2026-09-12 211851`, Dauer=20min, Masse=1173.4kg (FLI ~47.7%->~38.5%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-12 211851: Resonanz auf AccelerationX bei 9.3 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-12 211851: Resonanz auf AccelerationY bei 16.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-12 211851: Resonanz auf AccelerationZ bei 16.9 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Kurvenmodell, erster Baustein: CAN-Querdynamik-Kanaele gegen OBD-Lenkwinkelmodell validiert (2026-09-13)

Auftakt der laut `mx5_can_bus_status.md` bisher "noch nicht begonnenen"
Querdynamik-/Kurvenmodell-Erweiterung. Nutzerentscheidung (Multiple-Choice):
erst die neuen CAN-Kanaele (`Steering_Wheel_Absolute_Angle`, `Lateral_Acc_Raw`,
`YawRate_Raw`, alle RCM/EPS ueber HS-CAN) gegen das bereits gut validierte
OBD-Lenkwinkelmodell (`steering_lateral_model.py`, R²=0.950/LOO=3.40°/s,
155 Kalibrierpunkte) kreuzvalidieren, bevor irgendein neues Kurvengeschwindig-
keitsmodell gebaut wird - CAN-Kurvendaten sind bisher duenn (nur 2 echte
Fahrten, keine trackfokussiert), waehrend die OBD-Kalibrierung breit
abgesichert ist.

**Methodik:** einziger Log mit gleichzeitiger CAN- UND OBD-Fusion-Aufzeichnung
(Y-Splitter-Kalibrierfahrt, selber OBD-Port, schon fuer Kupplung/Tank/
Bremsdruck genutzt, siehe `mx5_can_bus_status.md`): `candump-2026-09-12_211833`
(CAN, 20min) + `2026-09-12 211851.dlg` (OBD, dieselbe Fahrt). Neues Skript
`scripts/can_lateral_validation.py`.

**Zeitabgleich-Fund:** die `timestamp_local`-Spalte, die `build_datalake.py`s
`ingest_dlg()` aus den .dlg-Rohzeiten (TICKS_OFFSET, .NET-Ticks) erzeugt, ist
trotz des Namens tatsaechlich UTC statt lokal (Deutschland im September =
CEST = UTC+2) - der CAN-Log-Timestamp (korrekt lokal ueber die candump-
Unix-Epoche) lag dadurch ~2h vor dem (falsch benannten) dlg-Timestamp. Bisher
unsichtbar, weil alle anderen Skripte Zeiten nur INNERHALB eines Quellformats
vergleichen. Kein Fix an `build_datalake.py` (der Bug ist dort harmlos) -
stattdessen wird der exakte Zeitversatz in `can_lateral_validation.py` per
Kreuzkorrelation der beiden `VehicleSpeed`-Spuren bestimmt: **17,88s** (Meta-
daten-Schaetzwert 17,58s als Startpunkt, Kreuzkorrelation r=0,9997 bei bestem
Offset - eindeutiger, sehr scharfer Peak, hohe Vertrauenswuerdigkeit).

**Ergebnis (n=10708 Samples, 18,6min fahrend):**
- **Lenkwinkel:** `SteeringAngle_CAN` vs. `STEER_ANGL_EPS` (nullpunktkorrigiert):
  r=0,999, slope=0,977, RMSE=1,96°, gleiches Vorzeichen. Praktisch perfekte
  Uebereinstimmung - beide Sensoren (EPS-Kanal ueber OBD und SSU-Kanal ueber
  CAN) lesen denselben physikalischen Lenkwinkel, nur der CAN-Kanal ganz ohne
  die vom OBD-Kanal bekannte Nullpunkt-Offset-Problematik (siehe
  `mx5_steering_angle.md` - dort teils bis +148° Offset).
- **Querbeschleunigung:** `LateralAcc_CAN` (RCM, 0x76) vs. Lenkwinkelmodell:
  r=0,910, slope=1,045 (nach Vorzeichenkorrektur), RMSE=0,069g. Gute
  Uebereinstimmung in Groessenordnung UND Trend, sichtbare Abweichung genau an
  den scharfen Spitzen - konsistent mit der bereits dokumentierten
  Modellschwaeche bei schnellen Lenkumkehrungen (`mx5_steering_angle.md`,
  "underestimates during fast steering reversals").
- **Gierrate:** `YawRate_CAN` (RCM, 0x75) vs. Lenkwinkelmodell: r=0,950,
  slope=0,775, RMSE=2,08°/s. Der Scatterplot zeigt bei hohen Gierraten
  (>15-20°/s) eine klare Abflachung des Modells relativ zu CAN - das CAN-Gyro
  faengt schnelle Transienten ein, die das statische kinematische
  Lenkwinkelmodell per Konstruktion nicht kann (kein Phasenverzug Lenkung->
  Gierantwort). Unabhaengige Bestaetigung eines bereits bekannten Caveats mit
  einem komplett anderen Sensor.
- **CAN-interne Konsistenz** (kinematisch v*`YawRate_CAN` vs. roh
  `LateralAcc_CAN`, beide aus dem RCM, unabhaengig vom OBD-Modell): r=0,965,
  slope=1,021, RMSE=0,044g - die beiden RCM-Signale sind untereinander
  hochgradig konsistent, ein gutes Zeichen fuer die grundsaetzliche
  DBC-Skalierung beider Kanaele.

**Vorzeichen-Fund UND Fix:** `Lateral_Acc_Raw`/`YawRate_Raw` kamen beide mit
umgekehrtem Vorzeichen relativ zur restlichen Projekt-Konvention (durchgaengig
+ = Rechtskurve in `steering_lateral_model.py`/`grip_estimation.py`/
`corner_event_analysis.py`) - die DBC nutzt SAE-Konvention (+ = links), wie
bereits in `mx5_can_bus_status.md` fuer `YawRate_Raw` vermutet (dort nur
schwach per GPS bestaetigt, r=0,30). Jetzt mit n=10708 Samples und r=0,91-0,95
eindeutig bestaetigt UND direkt in `build_datalake.py`s `ingest_can()`
korrigiert (beide Kanaele werden beim Einlesen negiert, mit Verweis auf
diesen Log als Beleg im Kommentar) - Datalake neu gebaut, Validierung danach
erneut gelaufen: alle drei Vergleiche zeigen jetzt `sign=+1`.

**Einordnung:** CAN-Lenkwinkel ist der klar bessere Kanal (kein Offset-
Problem, gleiche Praezision) und sollte den OBD-Lenkwinkel fuer zukuenftige
CAN-Logs ersetzen. CAN-Querbeschleunigung/-Gierrate (RCM, direkt gemessen,
nicht wie beim OBD-Modell aus Lenkwinkel+Geschwindigkeit abgeleitet) sind
jetzt das erste Mal quantitativ (nicht nur per schwacher GPS-Korrelation)
gegen ein unabhaengiges, gut kalibriertes Modell bestaetigt - fuer ein
kuenftiges Kurvengeschwindigkeitsmodell ist das RCM die vertrauenswuerdigere
Quelle (direkt gemessene Beschleunigung statt kinematisch aus Lenkwinkel
hergeleitet), sobald genug CAN-Kurvendaten (insbesondere echte Streckenfahrten)
vorliegen. **Einschraenkung:** nur EIN Log, keine Cross-Validation ueber
mehrere Fahrten/Bedingungen - bei jedem neuen simultanen CAN+OBD-Log erneut
laufen lassen.

Outputs: `results/can_lateral_validation_summary.json`,
`results/can_lateral_validation_traces.png`,
`results/can_lateral_validation_scatter.png`.

**Naechste Schritte fuer das Kurvenmodell:** sobald mehr CAN-Logs mit echten
Kurvenfahrten vorliegen (testplan Punkt "Kurven beidseitig", siehe
`mx5_can_bus_status.md`), das jetzt validierte RCM-Signal direkt als
Kalibrierbasis fuer ein v_max(R)-Modell nutzen (Alternative zum bisherigen
Literatur-Bracket μ=1,0-1,3 in `spreewaldring_lap_simulation.py`) - die
uebrigen drei in der urspruenglichen Scope-Frage diskutierten Optionen
(empirisches μ/a_lat_max(v), durchgehendes Traction-Circle, direktes
v_max(R)-Modell) bleiben offen fuer die naechste Session.

## Kurvenmodell, Fortsetzung: Nutzer-Review deckt 2 echte Bugs auf, CAN-nativer Kurvendetektor gebaut (2026-09-13, selber Tag)

Nutzer hat die 21 Kurven aus der Y-Splitter-Fahrt (Karte oben) manuell
gegen die eigene Erinnerung geprueft - direkt 2 echte Detektor-Probleme
gefunden (dieselbe Art Feedback wie schon mehrfach bei
`corner_event_analysis.py`, siehe `mx5_steering_angle.md`):

1. **Kurven 12-15 sind fragmentiert - eine einzige Kurve, LKW voraus.**
   Der alte GPS+Gyro-Detektor teilte eine durchgehende ~25s-Kurve in 4
   Fragmente (Luecken 2,9-4s zwischen den Teilstuecken, ueber dem
   `MAX_GAP_S=2.5s`-Bridging) - plausibel durch Geschwindigkeitsschwankungen
   beim Hinterherfahren hinter einem LKW.
2. **Eine ganze Kurve fehlte komplett** (`52.74538, 13.196868`, Nutzer:
   "in westlicher Richtung auch nicht langsam"). Per CAN-RCM-Signal direkt
   nachgeprueft (unabhaengig vom alten Detektor): echte, klare Kurve in
   BEIDEN Richtungen - ostwaerts +0,33g bei ~90km/h, westwaerts **-0,54g
   bei bis zu 131km/h** - genau die Art "schneller Sweeper" Corner, die
   `corner_event_analysis.py`s GPS-Kursraten-Ansatz schon vorher als
   Schwachpunkt bekannt war (Grenzwert-Problem bei kurzen/schnellen Kurven).

**Root-Cause-Fix statt Symptom-Flicken:** anstatt die GPS/Gyro-Heuristik
weiter zu tunen, wurde ein neuer, CAN-nativer Detektor gebaut
(`scripts/can_corner_event_analysis.py`) - da `LateralAcc_CAN` jetzt
quantitativ validiert ist (siehe Eintrag oben), braucht es die ganze
GPS+Gyro-Kreuzvalidierungs-Maschinerie fuer CAN-Logs gar nicht mehr, nur
noch eine einfache Schwellwert-Erkennung (|a_lat|>0,15g) direkt auf dem
durchgehenden Signal. **Ergebnis: 34 statt 21 Kurven fuer denselben Log**
- Problem 1 UND 2 sind beide automatisch geloest (keine GPS-Fensterei mehr,
die fragmentieren oder Sweeper verpassen koennte). Neue Karte:
`results/track_corners_2026-09-12_211851_can.html`.

**Bonus-Fund waehrend der Untersuchung: `VehicleSpeed`-Dual-Column-Bug in
`ingest_can()`.** Beim Pruefen der fehlenden Kurve fiel ein 227/236-km/h-
Sprungmuster im CAN-`VehicleSpeed`-Kanal auf - erst als Datenfehler
vermutet (227 km/h erschien physikalisch nicht plausibel), dann per
Dreifach-Cross-Check (CAN `HS_PCM` 0x202, OBD-Fusion-eigener Speed-Kanal,
UND unabhaengige Handy-GPS-Geschwindigkeit) bestaetigt: **die 227-228km/h
sind real** (bias-korrigiertes Modell-Vmax liegt bei ~222-223km/h, siehe
"Vmax-Validierung" oben - ein bisher undokumentierter Vmax-naher Abschnitt
in dieser Fahrt). Das eigentliche Problem war ein anderes: die DBC definiert
das Signal `VehicleSpeed` ZWEIMAL (`BO_514 HS_PCM`, die echte, seit jeher
genutzte Geschwindigkeit, UND `BO_606 HS_IC`, die auf ganze km/h gerundete
TACHO-ANZEIGE, systematisch ~4% hoeher) - exakt dasselbe Bug-Muster wie
[[mx5_build_datalake_dual_column_bug]], nur in `ingest_can()` statt
`ingest_csv()`, bisher unentdeckt weil beide Signale beim Interpolieren
unbemerkt durcheinandergemischt wurden. Fix: `HS_IC`-Variante wird vor dem
Mapping umbenannt (`VehicleSpeed_Display` -> eigener Kanal
`DisplaySpeed_CAN`), Datalake neu gebaut, Jitter verifiziert weg.

**Noch offen (Nutzer-Feedback, nicht automatisiert):**
- Kurven 1/20/21 (alte Nummerierung) sind "zu langsam" - keine echte
  Kalibrierungs-relevante Kurve, eher Rangieren/Kriechen. Keine
  automatische Filterschwelle gebaut, da Relevanz eine Ermessensfrage ist
  (weder Speed noch g allein trennt zuverlaessig, siehe naechster Punkt).
- Kurven 9/10/18 sind "Abbiegen" (Kreuzung), keine echte Kurve - physikalisch
  nicht von einer echten Kurve unterscheidbar ohne Strassennetz-Kontext
  (OSM-Abgleich analog `steering_zero_offset.py` waere der naechste
  Schritt, wenn das gebraucht wird - noch nicht gebaut).
- CAN-native Kurvenliste hat jetzt 34 Ereignisse fuer nur EINEN Log -
  Nutzer-Review der vollstaendigen neuen Liste (inkl. der 13 neuen)
  steht noch aus.

**Update (selber Tag, direkte Antwort auf die Review):** Nutzer bestaetigte
den Rest der 34er-Liste, aber zwei weitere Praezisierungen:
- **Kurve 30 ist ein Geradeaus-Fehlalarm** (+0,20g bei ~122-126km/h, 3,2s -
  vermutlich Spurwechsel/Fahrbahnkamber). Per manueller Ausschlussliste
  `EXCLUDED_EVENTS` in `can_corner_event_analysis.py` entfernt (analog
  `EXCLUDED_CALIBRATION_EVENTS`-Muster in `steering_lateral_model.py`).
- **S-Kurven/Schikanen wurden faelschlich als EIN Ereignis mit nur einer
  Richtung erkannt** (Nutzer-Beispiele: alte Kurven 11 und 26). Root Cause:
  die Luecken-Ueberbrueckung (`MAX_GAP_S`) ignorierte bisher das Vorzeichen -
  eine Rechtskurve, die nahtlos (oder mit kurzer Luecke) in eine Linkskurve
  uebergeht, wurde zu einem Blob mit dem Vorzeichen der staerksten Teilkurve
  verschmolzen. Bestaetigt an Rohdaten: alte Kurve 11 war in Wahrheit
  rechts(7,3s,+0,42g)->links(7,4s,-0,57g)->rechts(6,5s,+0,64g)->
  links(2,0s,-0,31g), alte Kurve 26 rechts(5,3s,+0,74g)->links(4,7s,-0,81g) -
  alles klare, mehrsekuendige Teilkurven, keine Rauschartefakte.
  **Fix:** `detect_events()` bridged Luecken jetzt nur noch INNERHALB
  desselben Vorzeichens, ein Vorzeichenwechsel beendet immer das laufende
  Ereignis. **Ergebnis: 34 -> 43 Ereignisse** fuer denselben Log (9 zusaetzliche
  durch die S-Kurven-Aufspaltung, minus 1 durch den Geradeaus-Ausschluss).
  Karte aktualisiert: `results/track_corners_2026-09-12_211851_can.html`.
  Diese 43 Kurven gelten jetzt als nutzerbestaetigte Kalibrierbasis fuer den
  naechsten Schritt (v_max(R)- bzw. a_lat_max(v)-Modell).

## Erstes empirisches Kurvengeschwindigkeitsmodell (2026-09-13, selber Tag)

Neues Skript `scripts/corner_speed_model.py`: aus den 43 nutzerbestaetigten
CAN-Kurven pro Kurve v_peak (Geschwindigkeit exakt am a_lat-Spitzenwert-
Sample, dafuer `can_corner_event_analysis.py` um `speed_at_peak_kmh`
ergaenzt) und impliziten Radius R=v²/a_lat berechnet (kinematische
Definition, kein Fit - beide Groessen direkt aus dem validierten CAN-RCM-
Signal gemessen, selber Zeitpunkt).

**Ergebnis:** v_peak 7-223km/h, a_lat_peak 0,18-0,82g (max = staerkste
sicher gefahrene Kurve im Datensatz), R_implied 1-2238m. Moderater
NEGATIVER Trend Geschwindigkeit vs. Grip-Nutzung (r=-0,38) - bei hohem
Tempo wird tendenziell weniger vom verfuegbaren Grip genutzt, plausibel als
Sicherheitsmarge auf offener Strasse (keine Limit-Fahrt), nicht zwingend
ein Reifen-Effekt.

**Vergleich mit dem bestehenden Lap-Sim-Bracket (`TIRE_MU_RANGE=(1.0,1.3)`
in `spreewaldring_lap_simulation.py`): konsistent, keine Anpassung noetig.**
Alle 43 Kurven bleiben unter der unteren Grenze (0,82g max < 1,0g) - das
Bracket bleibt eine gueltige Obergrenze. **Wichtig: das ist eine
UNTERGRENZE fuer den echten Reifengrip, keine Grenzwertmessung** - normale
Landstrassen-/Autobahnauffahrt-Kurven, keine Rennstrecke, das Auto hat
diese Werte nachweislich SICHER gehalten, koennte am echten Limit mehr.
Eine echte Obergrenzen-Messung braucht eine Grenzbereichsfahrt mit
CAN-Logging (Testplan-Punkt "Kurven beidseitig"/Track-Tag, noch offen).

**Einordnung:** der bestehende Literatur-Bracket wird durch echte
Telemetrie bestaetigt statt widerlegt - fuer die Rundenzeitsimulation
besteht aktuell kein Handlungsbedarf, das Kurvenmodell-Projekt hat aber
jetzt zum ersten Mal einen empirischen, nicht nur literaturbasierten
Datenpunkt. Naechster sinnvoller Schritt: dieselbe Analyse auf mehr/andere
CAN-Logs anwenden (v.a. eine echte Grenzbereichsfahrt), um von "Untergrenze
bestaetigt Bracket" zu "echte Obergrenze gemessen" zu kommen.

Outputs: `results/corner_speed_model.png`, `results/corner_speed_model_summary.json`.

## Kurvenmodell: Referenzpunkt "am Limit gefahren" ergaenzt (2026-09-13, selber Tag)

Nutzerwunsch: dieselbe Kreuzung/S-Kurve wie CAN-Kurven 32/33 (Autobahnauffahrt
52.738/13.2096) wurde "letzte Woche" (2026-09-09, Log `170146`) deutlich
schneller/am Limit gefahren - ob auch ohne CAN (nur GPS/Gyro) vergleichbar,
sollte trotzdem gegen das Modell gelegt werden.

**Beim Nachrechnen aufgefallen: derselbe S-Kurven-Merge-Bug wie bei CAN
11/26 existiert auch im alten GPS/Gyro-Detektor** - `corner_event_summary.json`
fuehrt diesen Abschnitt als EIN Ereignis ("links", a_lat_mean=-0,09g,
irrefuehrend niedrig durch Phasenmittelung ueber Rechts+Links). Das deckt
sich mit einer bereits frueher dokumentierten Beobachtung zu genau diesem
Fall (siehe `mx5_steering_angle.md`, "phase-averaged mean can hide a
genuine oversteer window") - jetzt als generelles Strukturproblem erkannt,
nicht nur ein Einzelfall. **Nicht in `corner_event_analysis.py` gefixt**
(betrifft nur diese eine Ad-hoc-Auswertung, keine Aenderung an der Kern-Pipeline
in dieser Session) - stattdessen direkt aus den Rohkanaelen (RotationRateZ,
VehicleSpeed, kinematisch v*omega wie im Skript selbst, Yaw-Achse Z per
`imu_orientation.detect_vertical_axis()`) neu extrahiert, mit dem exakten
Peak-Sample statt Fenstermittel:
- **Rechtskurve (der dokumentierte ESP-Fall):** t=2003,69s, v=111,0km/h,
  a_lat=+1,143g, R_implied=85m.
- **Linkskurve (Ausgang derselben S-Kurve):** t=2008,74s, v=89,0km/h,
  a_lat=-1,015g, R_implied=61m.

Beide als `REFERENCE_EVENTS` in `corner_speed_model.py` ergaenzt (eigene
Marker/Farbe im Plot, deutlich als "GPS/Gyro, keine CAN-Bestaetigung"
gekennzeichnet). **Ergebnis:** beide liegen ÜBER allen 43 CAN-Kurven UND
ueber/nahe der unteren Lap-Sim-Grenze (mu=1,0) - zum ersten Mal ein echter
Datenpunkt NAHE am vermuteten Grip-Limit, nicht nur eine Untergrenze.
**Wichtiger Vorbehalt bleibt:** der Rechtskurven-Peak faellt exakt mit dem
dokumentierten ESP-Eingriff zusammen - laut `mx5_tires`-Memory kann
a_lat_peak waehrend Uebersteuern/Schleudern den nachhaltig haltbaren Grip
UEBERSCHAETZEN, dieser Wert ist also eher eine obere Range-Grenze als ein
sauberer Grip-Messwert. Der Linkskurven-Wert (kein dokumentierter
ESP-Eingriff) ist vertrauenswuerdiger als reiner "nahe am Limit"-Punkt.

Outputs aktualisiert: `results/corner_speed_model.png`,
`results/corner_speed_model_summary.json` (neues Feld
`reference_events_gps_gyro_only`).

## Kurvenmodell auf alle CAN-Logs erweitert (2026-09-14)

`corner_speed_model.py` liest jetzt ALLE `results/can_corner_event_summary_
candump-*.json` (Glob statt fest verdrahteter Einzel-Log-Pfad) -
`can_corner_event_analysis.py` laeuft inzwischen automatisch im taeglichen
Pipeline-Lauf fuer jedes CAN-Log, dadurch waren neben 211833 bereits 6
weitere Logs mit Kurvendaten vorhanden (u.a. die 3 frisch vom Pi
nachgeholten von heute). Die urspruengliche Nutzer-Review (S-Kurven-Trennung,
Geradeaus-Ausschluss) steckt in `can_corner_event_analysis.py` selbst und
gilt automatisch fuer alle Logs mit.

**Ergebnis: 220 Kurven aus 7 Fahrten** (vorher 43 aus 1 Fahrt) - max
weiterhin 0,83g (kaum veraendert gegenueber 0,82g vorher), Trend
Geschwindigkeit-vs-Grip-Nutzung schwaecht sich mit mehr Daten leicht ab
(r=-0,38 -> -0,16, "kein klarer Trend"). **Weiterhin konsistent mit dem
Lap-Sim-Bracket mu=1,0-1,3**, keine Aenderung an der Kernaussage - die
groessere Datenbasis macht die Untergrenze aber deutlich robuster (7
unabhaengige Fahrten statt 1). Der ESP-Referenzpunkt aus 170146 bleibt der
einzige Punkt oberhalb der unteren Bracket-Grenze.

Outputs aktualisiert: `results/corner_speed_model.png`,
`results/corner_speed_model_summary.json` (`source_logs`-Feld statt
`source_events`).

## Automatischer Lauf: 1 neue CAN-Logs uebernommen (2026-09-14)

- `candump-2026-09-11_200735`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Kurvenmodell-Diskussion + Kraftkreis-Check aus CAN-Daten (2026-09-14)

**Konzeptionelle Frage (Nutzer): sollte das Kurvenmodell mehrdimensional
aufgebaut werden (g-Kraefte, Kurvenradius/Lenkwinkel, Geschwindigkeit)?**
Ergebnis der Diskussion:
1. `a_lat = v^2/R` ist eine kinematische Identitaet - (a_lat, R, v) sind
   keine 3 unabhaengigen Achsen, `corner_speed_model.py` berechnet R ja
   bereits nur aus (v, a_lat). Radius als eigene Modell-Dimension bringt
   nichts Neues.
2. Lenkwinkel ist die einzige echte unabhaengige Groesse (Schraeglauf/
   Verstaerkungssaettigung, siehe `mx5_steering_angle`-Memory), aber fuer
   die REKONSTRUKTION von R nutzlos - die Streckengeometrie (OSM+Orthofoto)
   liefert R bereits genauer als jede Lenkwinkel-Rueckrechnung (siehe
   `steering_radius_estimate.py`: 19.8% Medianfehler, unvalidiert >82m).
3. **Aus Sicht der Rundenzeit-Simulation** (`spreewaldring_lap_simulation.py`)
   ist das ohnehin die falsche Frage - die Sim braucht kein besseres
   R (hat sie schon), sondern haengt an der dort bereits dokumentierten
   Einschraenkung "Kein Reifenkraftkreis" (Zeile ~59-63): Quer- und
   Laengsgrenze (Kurve/Bremse) werden unabhaengig behandelt, obwohl real
   gekoppelt. Das ist der einzige Punkt, an dem "mehrdimensional" fuer die
   Simulation tatsaechlich etwas aendern wuerde - hoehere Prioritaet als
   Ideallinie-Fahren laut Docstring selbst nicht, aber vor einem
   Lenkwinkel-Ausbau.

**Direkt umgesetzt: `scripts/can_traction_circle.py`** - Kraftkreis-Check
aus den CAN-Daten (RCM liefert `LateralAcc_CAN` UND `LongitudinalAcc_CAN`
zeitgleich vom selben Sensor, keine Rueckrechnung noetig). Datenbasis:
alle 7 CAN-Logs mit dem Kanal, 273280 Samples.

**Ergebnis:** die beobachtete Huelle ist bereits sichtbar NICHT
kreisfoermig - max -a_lon (Bremsen) = 0.74g, max a_lon (Beschleunigen)
= 0.57g, max |a_lat| (Quer) = 0.82g. Bremsen nutzt alle 4 Reifen,
Beschleunigen beim RWD-MX-5 nur die Hinterachse - eine niedrigere
Beschleunigungs- als Bremsgrenze ist physikalisch plausibel. **Wichtige
Einschraenkung: alles klar unter dem echten Reifenlimit (Alltagsfahrten,
wie schon bei `corner_speed_model.py`)** - das ist eine Formindikation/
Untergrenze, keine Grenzwertmessung. Trotzdem bereits jetzt ein Hinweis,
dass die Sim-Vereinfachung "eine gemeinsame mu-Konstante fuer Kurve und
Bremse" die Asymmetrie zwischen Bremsen und Beschleunigen verschenkt.

**Bonus-Check: Radschlupf-Kandidaten aus den 4 WheelSpeed_CAN-Kanaelen**
(Geradeausfahrt, v>20km/h, |a_lon|>0.3g, Abweichung eines Rads vom Median
der 4). 7 Kandidaten gefunden, staerkste Abweichung 4.5km/h - aber **nicht
von reinem Interpolations-/Zeitversatz-Rauschen zwischen den CAN-IDs zu
unterscheiden**: derselbe Rauschtest bei unbelasteter Geradeausfahrt zeigt
bereits bis zu 4.5km/h Abweichung ohne jede Beschleunigung. Kein
verwertbarer Befund, nur als Kandidatenliste im JSON dokumentiert.
`WheelSpeed_CAN_1-4` sind zudem nicht Achse/Seite zugeordnet (dieselbe
Einschraenkung wie bei den TPMS-Reifendrucksensoren, siehe `mx5_tpms`-
Memory) - ein Treffer sagt nur "irgendein Rad weicht ab", nicht welches.

**Naechste Schritte:** kein Handlungsbedarf an `spreewaldring_lap_simulation.py`
selbst in dieser Session (bewusst nicht umgesetzt - Datengrundlage ist noch
sub-Limit, siehe oben). Sinnvoll bei mehr/aggressiveren CAN-Logs: (1) die
Asymmetrie-Zahlen weiterverfolgen, sobald naeher am Limit gefahren wird,
(2) fuer den Radschlupf-Check den Zeitversatz zwischen den CAN-IDs (0x75/
0x76 vs. WheelSpeed-Botschaft) sauber beheben statt nur linear zu
interpolieren, bevor kleine Abweichungen als echt gewertet werden.

Outputs: `results/can_traction_circle.png`, `results/can_traction_circle_summary.json`.

## Kraftkreis-Check, Korrektur: der staerkste Radschlupf-Kandidat war ein Schaltvorgang, kein Reifenschlupf (2026-09-14, selber Tag)

**Nutzer-Nachfrage, ob der Beschleunigungsabschnitt vor dem oestlichen
Vmax-Lauf (candump-2026-09-12_211833, siehe `mx5_bidirectional_wot_validation`-
Memory) sich das genauer angeschaut wurde - war er nicht, nur pauschal ueber
alle Logs gerechnet.** Direkt nachgeholt: der staerkste Radschlupf-Kandidat
aus dem vorigen Eintrag (Rad #3, 4.5km/h Abweichung, t=709.1s) faellt exakt
mit dem globalen Maximum von `LongitudinalAcc_CAN` (0.57g) im gesamten
Datensatz zusammen - und beides faellt exakt mit einem 2.->3.-Gang-Schaltvorgang
zusammen (Kupplung `ClutchPosition_CAN_raw` springt auf 199, RPM faellt von
~7430 auf ~5590, `Gear_CAN` wechselt 2->3, alles im selben ~0.6s-Fenster).

**Rohdaten-Check bestaetigt einen echten, physikalischen Effekt, keinen
Sensor-/Interpolationsartefakt:** Raeder 1+2 (vermutlich eine Achse) steigen
im fraglichen Fenster glatt/monoton an, waehrend Raeder 3+4 (vermutlich die
andere Achse) im selben Zeitfenster synchron miteinander oszillieren (mehrere
km/h Ausschlag, mehrere Zyklen in <0.5s) - genau das Signaturmuster eines
Antriebsstrang-/Radschlupf-Schlags beim Wiedereinkuppeln unter Volllast
(APP=100% durchgehend), nicht ambientes Messrauschen (das wuerde nicht zwei
Kanaele synchron und die anderen zwei glatt lassen). **Aber:** das ist ein
Schaltvorgang-Effekt (Kupplung/Antriebsstrang-Schlag beim Wiedereinkuppeln),
kein Beleg fuer das reine Reifen-Traktionslimit bei Dauervolllast - genau
die Art Ereignis, die `spreewaldring_lap_simulation.py`s bereits dokumentierte
Vereinfachung "Schaltzeiten ignoriert" komplett uebersieht.

**Konsequenz: der bisherige max-Beschleunigungswert (0.57g) im Kraftkreis-
Plot war durch diesen Schaltvorgang verunreinigt, keine saubere Dauer-
Volllast-Messung.** Fix in `can_traction_circle.py`: neue Kupplungs-basierte
Ausschlussmaske (`CLUTCH_ACTIVE_RAW=15`, plus `SHIFT_SETTLE_S=1.0` Nachlauf,
da das Wiedereinkuppeln in der Radgeschwindigkeit noch ~0.3-0.4s nachschwingt)
entfernt Schaltfenster aus Kraftkreis-Statistik UND Radschlupf-Check, bevor
beide berechnet werden. **Ergebnis nach Fix:** max a_lon (Beschleunigen)
0.57g -> 0.51g, Verhaeltnis Bremsen/Beschleunigen 1.18x -> 1.32x (Asymmetrie
wird nach Bereinigung sogar STAERKER sichtbar, nicht schwaecher). Der
verunreinigte Radschlupf-Kandidat verschwindet aus der Liste, verbleibende
Kandidaten liegen alle im vorher etablierten Rausch-Rahmen (1.3-3.5km/h).

**Allgemeine Lehre (nicht nur dieser eine Fall):** jeder kuenftige CAN-
basierte Antriebsstrang-/Traktions-Check sollte Schaltfenster (Kupplung
betaetigt + kurzer Nachlauf) grundsaetzlich ausschliessen, bevor Extremwerte
interpretiert werden - dieselbe Art Fehler wie schon mehrfach in diesem
Projekt (ein auffaelliger Extremwert, der sich bei genauerem Hinsehen als
Artefakt eines Nebenereignisses statt des untersuchten Phaenomens entpuppt,
vgl. GPS-Tunnel-Ausreisser in `mx5_steering_angle`-Memory).

Outputs aktualisiert: `results/can_traction_circle.png`, `results/can_traction_circle_summary.json`.

## Schaltzeit-Check aus CAN-Kupplungsdaten: reale Schaltzeiten 4.5-10.7x langsamer als ATTACK_SHIFT_S (2026-09-14, selber Tag)

**Direkter Nutzer-Auftrag im Anschluss an den Schaltruck-Fund oben:** alle
anderen Kupplungsbetaetigungen im selben Log (und projektweit) auf Dauer
pruefen - erstmals echte Erfassung von "Kupplung tritt aus, bis wieder
vollstaendig eingerueckt" ueber `ClutchPosition_CAN_raw` (bisher gab es nur
die grobe 2-4Hz-OBD-Ableitung `CPP_PER_MZ` ohne sauberen Start/Ende-Zeitpunkt).

**Neues Skript `scripts/shift_time_analysis.py`:** erkennt zusammenhaengende
Kupplungs-Betaetigungsphasen (`ClutchPosition_CAN_raw > 15`, Luecken bis
0.15s ueberbrueckt) ueber alle 7 CAN-Logs, ordnet jeder Phase Gang-vorher/
-nachher aus `Gear_CAN` zu und klassifiziert: Standstill (Gang=0 beteiligt
oder Dauer >3s, 28 Faelle), Einzelgang-Hochschaltung (26), Einzelgang-
Rueckschaltung (21), Mehrfachgang-Ruckschaltung (12, vermutlich Blip-
Rueckschaltungen vor Kurven/Bremsungen), und "kein Gangwechsel" (48 Faelle -
Kupplung getreten, aber am Ende blieb derselbe Gang drin; nicht belastbar
interpretierbar, nur gezaehlt).

**Ergebnis (26 Einzelgang-Hochschaltungen, alle 5 Gangpaare abgedeckt):**
reale Kupplungs-Betaetigungsdauer 0.96-2.40s (Median je Gangpaar 1.12-1.61s)
gegen `ATTACK_SHIFT_S` (`performance_simulation.py`, 0.15-0.25s, laut
dortigem Kommentar ein Literatur-Default fuer "maximale Fahrleistung", nicht
aus diesem Auto gemessen): **4.5x (5.->6. Gang) bis 10.7x (1.->2. Gang)
langsamer.**

**Einordnung (Nutzer hatte das vorab richtig eingeschaetzt: "waren
vermutlich noch nicht attack"): bestaetigt.** Diese Werte sind KEIN Ersatz
fuer `ATTACK_SHIFT_S` - das ist explizit fuer eine Hotlap-Simulation "ans
Limit gefahren" gedacht, waehrend alle bisherigen CAN-Logs normale
Alltagsfahrten sind. Sie zeigen nur, wie weit entspanntes Kupplungspedal-
Schalten mit diesem Auto/Fahrer ueber einem theoretischen Best-Case liegt -
plausibel fuer ein Fussgekuppeltes Getriebe ohne Renn-Eile, im Gegensatz
zu den sequentiellen/paddle-Systemen, fuer die solche Zahlen oft gelten.
Passt damit ins selbe wiederkehrende Muster wie `corner_speed_model.py`
und der Kraftkreis-Check: normale Fahrt liefert eine Referenz/Untergrenze,
keine Grenzwert-/Best-Case-Messung - fuer eine echte `ATTACK_SHIFT_S`-
Kalibrierung braeuchte es Schaltvorgaenge aus einer tatsaechlichen
Renn-/Attack-Fahrt.

**Fuer die Simulation:** kein Handlungsbedarf an `ATTACK_SHIFT_S` selbst
(bleibt die richtige Annahme fuer den Hotlap-Anwendungsfall). Falls
irgendwann eine "realistische Alltagsfahrt"-Variante der Rundenzeit-
Simulation gewuenscht wird (im Unterschied zur aktuellen "theoretisches
Maximum"-Variante), waeren diese Zahlen die richtige Kalibrierbasis dafuer.

Outputs: `results/shift_time_analysis.png`, `results/shift_time_analysis_summary.json`.

**Erweiterung, selber Tag (Nutzerauftrag): Bestzeiten-Tracking je Gangpaar
UND Richtung + Einbindung in die automatische Pipeline.** `build_best_times()`
haelt jetzt fuer jedes Gangpaar BEIDE Richtungen getrennt (z.B. 2->3 UND
3->2) die je bisher schnellste gemessene Kupplungs-Betaetigung fest (Dauer,
Log, Zeitstempel, Anzahl Messungen), geschrieben nach
`results/shift_time_best.json`. Keine eigene Merge-Logik noetig: das Skript
berechnet ohnehin bei jedem Lauf ueber den kompletten Datalake-Stand neu,
alte Logs verschwinden nie daraus, also kann ein Bestwert nur dazukommen,
nie verlorengehen. Aktuelle Bestzeiten (2026-09-14): 1->2 1.22s, 2->3 0.96s,
3->4 1.02s, 4->5 1.06s, 5->6 0.98s (Hochschaltungen); 3->2 2.44s (nur 1
Messung), 4->3 1.20s, 5->4 0.98s, 6->5 0.98s (Rueckschaltungen).

**In `scripts/run_daily_pipeline.py` eingehaengt:** laeuft automatisch bei
jedem Pipeline-Durchlauf, sobald neue CAN-Logs vorliegen (`if new_can_logs:`,
direkt nach dem Datalake-Rebuild) - kuenftige Logs aktualisieren die
Bestzeiten-Datei also von selbst, kein manueller Re-Run noetig.

**Nutzerauftrag, selber Tag: neue Bestzeit soll im Pipeline-Report auftauchen.**
Analog zum bestehenden `check_new_coastdown_events`-Muster: Orchestrator
liest `results/shift_time_best.json` VOR und NACH dem `shift_time_analysis.py`-
Lauf, neuer Check `pipeline_checks.check_new_shift_records()` vergleicht
beide Staende je Gangwechsel+Richtung und meldet jede Verbesserung (oder
Erstmessung) als eigenes Finding (severity "info", da kein Problem, sondern
ein positiver Fund) - erscheint automatisch im "Auffaelligkeiten"-Abschnitt
des Reports (ℹ️-Marker), da `render_report.py` Findings generisch rendert,
keine Aenderung dort noetig.

**Nutzerauftrag, selber Tag: dasselbe fuer Kurven-Spitzenwerte (Querbeschleunigung
"am Limit").** Vorher war `can_corner_event_analysis.py` (Kurvenerkennung per
CAN-Schwellwert) ueberhaupt nicht in der Pipeline verdrahtet, nur manuell pro
Log aufrufbar - erstmal nachgeholt: alle 7 bisherigen CAN-Logs rueckwirkend
durchlaufen (Backfill, damit die Historie vollstaendig ist, bevor der
automatische Vergleich anfaengt - sonst haette der naechste Pipeline-Lauf
faelschlich "neue" Rekorde aus bereits bekannten Logs gemeldet).

**Neues Skript `scripts/corner_peak_tracker.py`:** liest ALLE
`results/can_corner_event_summary_*.json` (ein File pro CAN-Log), haelt je
Richtung (rechts/links) die staerkste je gesehene Kurve fest
(`results/corner_peak_best.json`). Bewusst NICHT auf `corner_speed_model.py`s
kuratierte 43-Kurven-Basis aufgesetzt - die ist per Nutzer-Review bestaetigt
und soll das auch bleiben, waehrend der Pipeline-Tracker automatisch/
ungeprueft ueber jeden neuen CAN-Log laufen soll. Ein neuer Rekord hier ist
deshalb ein KANDIDAT fuer eine echte Grenzbereichs-Kurve, kein verifizierter
Messwert (analog zum bestehenden `check_corner_events`-Befund/a_lat_peak-
Mean-Verhaeltnis, der genauso nur ein Hinweis fuer manuelle Durchsicht ist).

**In `run_daily_pipeline.py` eingehaengt** (gleiches Vorher/Nachher-Muster
wie bei den Schaltzeiten): `can_corner_event_analysis.py` laeuft jetzt fuer
jeden neuen CAN-Log, danach `corner_peak_tracker.py`; neuer Check
`pipeline_checks.check_new_corner_peak_record()` vergleicht die Bestwerte
vorher/nachher je Richtung und meldet jede Verbesserung als "info"-Finding
im Report. Aktueller Stand (2026-09-14, alle 7 Logs): rechts 0.81g, links
0.82g (beide aus dem Y-Splitter-Log `candump-2026-09-12_211833`).

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-09-14)

- `candump-2026-09-13_135400`
- `candump-2026-09-13_144611`
- `candump-2026-09-14_081105`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: gunzip candump-2026-09-13_135440.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-13_135440.log.gz']' returned non-zero exit status 1.
- script_error: .venv/bin/python scripts/build_datalake.py: exit code 1: 
  File "/home/manuel/claude/scripts/build_datalake.py", line 670, in main
    con = duckdb.connect(DB_PATH)
          ^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 755850) by user manuel. However, you would be able to open this database in read-only mode, e.g. by using the -readonly parameter in the CLI. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-09-13_135400: exit code 1: Kein LateralAcc_CAN fuer log_id='candump-2026-09-13_135400'

- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-09-13_144611: exit code 1: Kein LateralAcc_CAN fuer log_id='candump-2026-09-13_144611'

- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-09-14_081105: exit code 1: Kein LateralAcc_CAN fuer log_id='candump-2026-09-14_081105'


## Automatischer Lauf: 3 neue Logs verarbeitet (2026-09-14)

- `2026-09-14 081132`, Dauer=48min, Masse=1171.2kg (FLI ~38.3%->~34.4%, automatisch berechnet (SOLO-Annahme))
- `2026-09-14 163745`, Dauer=48min, Masse=1168.5kg (FLI ~34.4%->~22.1%, automatisch berechnet (SOLO-Annahme))
- `2026-09-14 173044`, Dauer=3min, Masse=1167.1kg (FLI ~23.8%->~24.4%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-14 081132: Resonanz auf AccelerationX bei 7.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-14 163745: Resonanz auf AccelerationZ bei 16.1 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-14 173044: Resonanz auf AccelerationX bei 5.7 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-14 173044: Resonanz auf AccelerationY bei 5.7 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-14 173044: Resonanz auf AccelerationZ bei 15.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-14 081132 t=236-241s: a_lat_peak/mean-Verhaeltnis 2.0 > 2.0 (peak=-0.19g, mean=-0.10g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-14 163745 t=2817-2820s: a_lat_peak/mean-Verhaeltnis 2.1 > 2.0 (peak=+0.63g, mean=+0.29g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: .venv/bin/python scripts/drivetrain_model_validation.py: Exception: Command '['.venv/bin/python', 'scripts/drivetrain_model_validation.py']' timed out after 300 seconds
- script_error: .venv/bin/python scripts/top_speed_validation.py: Exception: Command '['.venv/bin/python', 'scripts/top_speed_validation.py']' timed out after 300 seconds

## TPMS erstmals live ausgewertet (2026-09-14)

Nutzerfrage "können wir uns die Reifendruck daten anschauen?" - TPMS
(`tpms_poller.py`/`session_logger.py`) war laut `mx5_tpms.md` gebaut+deployt,
aber "noch NICHT live am Fahrzeug getestet". Check: 0x720/0x728-Frames sind
tatsaechlich zuverlaessig in den Logs seit 2026-09-11 (~192-200 pro Fahrt,
exakt Fahrtdauer/120s * 8 PIDs) - die Integration laeuft also laengst, nur
nie ausgewertet.

**Neues Skript `scripts/tpms_log_decode.py`** (parst 0x728-Antworten direkt
aus einem candump-.log, reuse von `tpms_poller.py`s PID-Formeln/
`decode_response()`). Dabei aufgefallen: die DBC (`BO_1832`) dekodiert die
TPMS-Signale bereits korrekt in die `*_decoded.csv`, aber
`build_datalake.py`s `CAN_SIGNAL_MAP` hatte sie nie aufgenommen - landeten
also nirgends im Datalake. Nachgetragen (`TirePressure_CAN_Tire1-4` bar,
`TireTemp_CAN_Tire1-4` °C), Datalake neu gebaut, Werte decken sich exakt mit
dem eigenstaendigen Skript.

**Ergebnis (2 Fahrten ausgewertet, 13.135400/14.081105):** physikalisch
sauberes Bild - Druck steigt mit Temperatur (ideales Gasgesetz, 22-40°C),
erste 2-3 Samples pro Fahrt zeigen oft noch "alte" warme Werte vom
TPMS-Sensor bevor er nach etwas Raddrehung frische, oft deutlich kaeltere
Werte sendet (erwartetes Sensorverhalten, kein Bug). **Auffaellig, dem
Nutzer noch nicht bestaetigt:** Tire4 (hinten rechts) liegt in BEIDEN
Fahrten durchgaengig ~0,15-0,2 bar ueber den anderen drei Reifen (z.B.
13.135400: Ø2,07 bar vs. Ø1,83-1,94 bar) - konsistent, kein Ausreisser.

Outputs: `results/tpms_decoded.json`, `results/tpms_candump-2026-09-13_135400.png`,
`results/tpms_candump-2026-09-14_081105.png`.

**Weiterhin offen:** Vorderachsen-Zuordnung (Tire1/Tire2) per gezieltem
Luftablass-Test.

**KORREKTUR (selber Tag, Nutzer-Richtigstellung):** zwei Fehler oben.
1. "0x720/0x728-Frames seit 2026-09-11" ist falsch - am 11.09. lief der
   CAN-Adapter noch nur als Sniffer, die TPMS-Abfrage kam vom HANDY (OBD-
   Fusion Custom-PIDs). `tpms_poller.py` wurde erst am 13.09. geschrieben,
   NACHDEM genau dieser 11.09.-Log als Beleg diente, dass TPMS auf HS-CAN
   liegt (nicht nur MS-CAN, wie ein Forenpost fälschlich behauptete).
2. **`candump-2026-09-13_135400.log`/`144611.log` sind vermutlich falsch
   datiert - echtes Datum unbekannt.** Der Pi hat keine RTC; ohne WLAN
   waehrend der Fahrt (Powerbank im Auto) bekommt die Systemuhr NIE eine
   NTP-Korrektur und bleibt fuer die GANZE Session falsch, OHNE den
   bekannten Zeitsprung zu zeigen (der nur bei einer Korrektur MITTEN im
   Log entsteht) - unsichtbar fuer den bisherigen Sprung-Scan. Bestaetigt
   per `uptime -p` auf dem Pi (`journalctl --list-boots` behauptete einen
   seit 2026-09-11 20:18 durchgehenden Boot, echte monotone Uptime war nur
   65 Minuten). `candump-2026-09-14_081105` gilt weiterhin als korrekt
   datiert (gepaartes `2026-09-14 081132.dlg` mit eigener, vom Handynetz
   synchronisierter Uhr als unabhaengiger Zeitanker) - reine CAN-only-Logs
   ohne so einen Anker sind grundsaetzlich mit Vorsicht zu behandeln.
   Details in `mx5_can_bus_logging`-Memory. Die eigentlichen Messwerte
   (Kurven, Reifendruck/-temperatur) bleiben gueltig, nur die Datums-
   zuordnung ist unsicher.

## Datums-Korrektur abgeschlossen: 135400/144611 waren echte Fahrten von heute Nachmittag (2026-09-14)

Nutzer-Hinweis: die beiden CAN-only-Logs gehoeren vermutlich zu den zwei
OBD-Logs von heute Nachmittag. Abgleich per Dauer (47,3min/3,2min vs.
48,1min/3,1min - fast exakt) UND per VehicleSpeed-Kreuzkorrelation
(**r=1,0000** bzw. **r=0,9997**, eindeutig) bestaetigt:

| CAN-Log (alter Name) | OBD-Log | wahre Startzeit | Fehler |
|---|---|---|---|
| candump-2026-09-13_135400 | 2026-09-14 163745 | **2026-09-14 16:37:11** | +1 Tag 2:43:11 |
| candump-2026-09-13_144611 | 2026-09-14 173044 | **2026-09-14 17:30:58** | +1 Tag 2:44:47 |

Fast identischer Fehler (~2:43-2:45h) in beiden Faellen - ein einziger,
konsistenter Uhrenversatz fuer die ganze Pi-Session, kein Zufall. Beide
CAN-Logs waren also, wie vom Nutzer vermutet, echte Fahrten von HEUTE
Nachmittag, keine vom 13.09.

**Korrektur durchgefuehrt:**
- Dateien umbenannt (lokal UND auf dem Pi, damit kuenftige Syncs nicht die
  alten Namen zurueckholen): `candump-2026-09-13_135400.log[.gz]` ->
  `candump-2026-09-14_163711.log[.gz]`, `candump-2026-09-13_144611.log[.gz]`
  -> `candump-2026-09-14_173057.log[.gz]` (jeweils jeweils die genaue
  Sekunde aus der Kreuzkorrelation, nicht die grobe Minute).
- `data/can_gps_pairs.json` (Log-Registrierung fuer `build_datalake.py`)
  auf die neuen Namen aktualisiert - sonst werden die Logs beim naechsten
  Build stillschweigend uebersprungen (genau das ist beim ersten
  Rebuild-Versuch passiert, erst beim zweiten Versuch aufgefallen).
- Datalake neu gebaut, `can_corner_event_analysis.py`/`tpms_log_decode.py`/
  `corner_speed_model.py` neu gelaufen - alle Werte identisch zu vorher
  (73/10 Kurven, TPMS-Werte), nur jetzt unter dem korrekten Namen/Datum.

**Damit ist auch der TPMS-Zeitstrahl klar:** `tpms_poller.py` lief zum
ersten Mal am 14.09. morgens (`081105`), dann nochmal nachmittags
(`163711`/`173057`) - nicht wie zunaechst angenommen bereits am 13.09.
Rohdateien selbst wurden nicht inhaltlich veraendert (nur umbenannt) -
konsistent mit dem Projekt-Prinzip "Rohdateien werden nie veraendert".

## Automatischer Lauf: 2 neue Logs verarbeitet (2026-09-15)

- `2026-09-15 085014`, Dauer=38min, Masse=1167.0kg (FLI ~25.8%->~21.9%, automatisch berechnet (SOLO-Annahme))
- `2026-09-15 170941`, Dauer=37min, Masse=1164.8kg (FLI ~20.3%->~14.5%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-15 085014: Resonanz auf AccelerationX bei 8.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-15 085014: Resonanz auf AccelerationZ bei 11.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-15 170941 t=1958-1961s: a_lat_peak/mean-Verhaeltnis 2.2 > 2.0 (peak=+0.55g, mean=+0.25g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-15 170941 t=312-317s: a_lat_peak/mean-Verhaeltnis 2.1 > 2.0 (peak=+0.41g, mean=+0.20g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-15 170941 t=267-271s: a_lat_peak/mean-Verhaeltnis 2.5 > 2.0 (peak=+0.26g, mean=+0.10g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 3 -> 4 (upshift): 0.98s (vorher 1.02s), candump-2026-09-14_163711 @ t=792.9s.
- shift_record: Neue Bestzeit 4 -> 5 (upshift): 0.96s (vorher 1.06s), candump-2026-09-14_163711 @ t=2552.7s.
- shift_record: Neue Bestzeit 3 -> 2 (downshift): 1.76s (vorher 2.44s), candump-2026-09-15_084853 @ t=1671.3s.
- corner_peak: Neuer Spitzenwert Querbeschleunigung (links): 0.83g (vorher 0.82g), candump-2026-09-14_081105 @ t=2160.0s, v=36km/h - unverifizierter Kandidat, manuell pruefen.
- script_error: gunzip candump-2026-09-13_135440.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-13_135440.log.gz']' returned non-zero exit status 1.
- script_error: .venv/bin/python scripts/can_log_parser.py data/can/candump-2026-09-15_092732.log: exit code 1: Traceback (most recent call last):
  File "/home/manuel/claude/scripts/can_log_parser.py", line 144, in <module>
    raw = parse_candump(log_path)
          ^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/manuel/claude/scripts/can_log_parser.py", line 64, in parse_candump
    can_id_str, data_str = rest.strip().split("#", 1)
    ^^^^^^^^^^^^^^^^^^^^
ValueError: not enough values to unpack (expected 2, got 1)

- script_error: .venv/bin/python scripts/build_datalake.py: Exception: Command '['.venv/bin/python', 'scripts/build_datalake.py']' timed out after 300 seconds
- script_error: .venv/bin/python scripts/drivetrain_model_validation.py: Exception: Command '['.venv/bin/python', 'scripts/drivetrain_model_validation.py']' timed out after 300 seconds
- script_error: .venv/bin/python scripts/top_speed_validation.py: Exception: Command '['.venv/bin/python', 'scripts/top_speed_validation.py']' timed out after 300 seconds

## Nachtrag: das gescheiterte Log nachgeholt (candump-2026-09-15_171047, 2026-09-15)

Das im automatischen Lauf oben abgestuerzte Log
(`candump-2026-09-15_092732.log`) war die **Nachmittagsfahrt vom 15.09.** und
ist jetzt vollstaendig verarbeitet. Zwei unabhaengige Fehler steckten drin:

**1. Abgeschnittene letzte Zeile (Ursache des Pipeline-Absturzes).** Die Datei
endet mitten im Frame (`(1789459376.467328) can0 076`, kein `#`, kein
Zeilenumbruch) und hatte als einzige kein `.gz`-Geschwister. Grund: der Pi
verlor am Fahrtende hart den Strom (`uptime -s` auf dem Pi = 17:49:26, also
3 Minuten nach dem letzten Frame - Neustart erst zu Hause). `candump` wurde
dabei getoetet, bevor es die Zeile fertig schreiben und `session_logger.py`
gzippen konnte. `parse_candump()` in `scripts/can_log_parser.py` ueberspringt
defekte Zeilen jetzt statt abzubrechen und meldet die Anzahl (Test:
`scripts/test_can_log_parser.py`). 1 Zeile uebersprungen, 5.567.710 Frames
verarbeitet, 104/105 IDs per DBC abgedeckt.

**2. Dritter Pi-Uhr-ohne-NTP-Fall.** Die Frame-Zeitstempel lagen **7h43m15s
zu frueh** (Log lief scheinbar 09:27:32-10:02:56). Belegt per
VehicleSpeed-Kreuzkorrelation gegen das Handy-Log `2026-09-15 170941.dlg`:
**r=0,99994** bei Lag +27795s (2125 gemeinsame Sekunden). Gegenprobe: das
Morgen-Log `candump-2026-09-15_084853` passt mit Lag **-0,4s** (r=0,99996) auf
`2026-09-15 085014.dlg`, dessen Uhr war also korrekt. Der Pi startete die
Nachmittags-Session mit einer Uhr, die ziemlich genau dort weiterlief, wo die
Morgen-Session endete (09:27:32 vs. Morgen-Ende 09:28:09) - die typische
Signatur einer wiederhergestellten statt synchronisierten Uhr.
Wahre Fahrtzeit: **17:10:47-17:46:11**. Datei lokal und auf dem Pi umbenannt,
`data/can_gps_pairs.json` nachgezogen.

**Dabei aufgefallen: das Umbenennen allein reichte nie.** `log_start_epoch()`
in `build_datalake.py` las die Startzeit aus dem ersten Frame - die beiden am
14.09. korrigierten Logs standen deshalb bis heute mit dem **falschen
13.09.-Zeitstempel** im Datalake (`timestamp_local`), obwohl die Dateien laengst
richtig hiessen. Gefixt: weichen Dateiname und Frame-Zeitstempel um >60s
voneinander ab, gewinnt der Dateiname (er traegt im Projekt die per
Kreuzkorrelation ermittelte Wahrheit). Greift genau bei den drei bekannten
Faellen (163711, 173057, 171047), alle uebrigen Logs bleiben unveraendert.

**Nebenbefund:** `tpms_log_decode.py` war seit der Oeltemperatur-Erweiterung
kaputt (`PIDS`-Eintraege haben jetzt 3 statt 2 Felder) - gefixt.

### Was in der Fahrt drinsteckt
- **Oeltemperatur zum ersten Mal ueber eine ganze Fahrt** (180 Samples, der
  10s-Poller lief erstmals live): **31,3 -> 102,5 °C**. Das Kuehlwasser steht
  nach ~12 Minuten bei 89 °C und bleibt dort, das Oel zieht erst danach
  weiter hoch und liegt am Ende **~12 K ueber dem Kuehlwasser** - genau das
  erwartete Bild. Der Kanal ist damit produktiv nutzbar.
- **Staerkste je per CAN gemessene Kurven des Projekts**, beide in dieser
  Fahrt: **+1,09g rechts** (t=1876,7s, 120 km/h, 3. Gang) und **-1,00g links**
  (t=1916,1s). Der Rechts-Peak ist kein Sensor-Ausreisser: die unabhaengige
  Rechnung `a_lat = v·ω` aus VehicleSpeed und Gierrate liefert im selben
  Moment **0,98g** (r=0,96 ueber das Kurvenfenster), das 0,25s-Mittel um den
  Peak 0,92g vs. 0,95g. Ueber 0,9g blieb es ~0,48s.
- Damit gibt es **erstmals einen CAN-bestaetigten Punkt an der unteren Kante
  des Lap-Sim-Brackets** (mu=1,0-1,3) - bisher lag dort nur der GPS/Gyro-
  Referenzpunkt aus 170146. `corner_speed_model.py` warnt jetzt entsprechend.
- Neue Schaltbestzeit 3->2 (downshift): 1,60s (vorher 1,76s).
- vmax in dieser Fahrt 194,6 km/h; TPMS unauffaellig, Hinterachse (Tire3/4)
  wie gewohnt ueber der Vorderachse.

### Pipeline-Timeouts angehoben (Nachtrag)

Die drei `script_error`-Timeouts oben hatten eine gemeinsame, banale Ursache:
`run_script()` in `run_daily_pipeline.py` hat einen Default von 600s, aber
ausgerechnet die fuenf langsamsten Schritte setzten ihn per `timeout=300`
**herunter**. Gemessen (2026-09-15, nach dem Neubau):

| Skript | Laufzeit |
|---|---|
| `drivetrain_model_validation.py` | 425 s |
| `top_speed_validation.py` | 422 s |
| `build_datalake.py` | ~380 s |
| `coastdown_analysis.py` | 59 s |
| `steering_zero_offset.py` | 19 s |

Die drei grossen liegen also alle ueber dem gesetzten Limit - und wachsen mit
jedem neuen Log weiter, 600s waeren in wenigen Wochen wieder zu knapp gewesen.
Die fuenf `timeout=300`-Overrides sind jetzt raus, der Default steht auf
**1800s**. Das hier ist ein naechtlicher Batchlauf; ein zu knappes Limit kostet
mehr als ein zu weites.

**Der eigentliche Schaden war nicht der fehlende Datalake-Bau**, sondern dass
`run_script()` den Fehler nur sammelt und weitermacht: jeder nachfolgende
Schritt rechnete danach still auf dem Datalake vom Vortag weiter. Die Kurven-,
Schalt- und Modellergebnisse des automatischen Laufs oben waren dadurch
unbemerkt veraltet. Alle datalake-abhaengigen Skripte wurden deshalb nach dem
Neubau von Hand nachgezogen (`partial_load_model`, `drivetrain_model_validation`,
`top_speed_validation`, `coastdown_analysis`, `check_steering_channel`,
`steering_zero_offset`, `steering_lateral_model`, `shift_time_analysis`,
`can_corner_event_analysis`, `corner_peak_tracker`, `corner_speed_model`,
`check_dgm_coverage_gaps`) - die oben genannten Kurven-/Schaltbefunde stammen
bereits aus diesen frischen Laeufen.

**Nicht angefasst:** dass ein gescheiterter `build_datalake.py` die
nachfolgenden Schritte nicht stoppt. Mit dem neuen Timeout ist der konkrete
Ausloeser weg, die Bauart bleibt aber anfaellig.

## Automatischer Lauf: 3 neue Logs verarbeitet (2026-09-16)

- `2026-09-16 081925`, Dauer=7min, Masse=1163.8kg (FLI ~14.5%->~14.5%, automatisch berechnet (SOLO-Annahme))
- `2026-09-16 083226`, Dauer=37min, Masse=1189.3kg (FLI ~90.2%->~90.2%, automatisch berechnet (SOLO-Annahme))
- `2026-09-16 160352`, Dauer=44min, Masse=1188.0kg (FLI ~90.2%->~82.8%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-16 081925: Resonanz auf AccelerationX bei 8.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 081925: Resonanz auf AccelerationY bei 6.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 081925: Resonanz auf AccelerationZ bei 16.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 083226: Resonanz auf AccelerationX bei 7.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 083226: Resonanz auf AccelerationY bei 7.1 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 083226: Resonanz auf AccelerationZ bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 160352: Resonanz auf AccelerationX bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-16 160352: Resonanz auf AccelerationY bei 5.7 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-16 083226 t=998-1003s: a_lat_peak/mean-Verhaeltnis 2.0 > 2.0 (peak=-0.56g, mean=-0.28g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 6 -> 5 (downshift): 0.48s (vorher 0.98s), candump-2026-09-16_083214 @ t=907.8s.
- shift_record: Neue Bestzeit 4 -> 3 (downshift): 1.12s (vorher 1.20s), candump-2026-09-16_083214 @ t=1135.7s.
- shift_record: Neue Bestzeit 3 -> 2 (downshift): 1.40s (vorher 1.60s), candump-2026-09-16_083214 @ t=1006.8s.
- script_error: gunzip candump-2026-09-13_135440.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-13_135440.log.gz']' returned non-zero exit status 1.
- script_error: gunzip candump-2026-09-16_090826.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-16_090826.log.gz']' returned non-zero exit status 1.

## Automatischer Lauf: 5 neue Logs verarbeitet (2026-09-17)

- `2026-09-17 081442`, Dauer=31min, Masse=1184.8kg (FLI ~77.7%->~76.2%, automatisch berechnet (SOLO-Annahme))
- `2026-09-17 121947`, Dauer=37min, Masse=1183.6kg (FLI ~76.2%->~70.7%, automatisch berechnet (SOLO-Annahme))
- `2026-09-17 144620`, Dauer=18min, Masse=1180.9kg (FLI ~71.9%->~58.8%, automatisch berechnet (SOLO-Annahme))
- `2026-09-17 171117`, Dauer=16min, Masse=1179.0kg (FLI ~60.9%->~58.6%, automatisch berechnet (SOLO-Annahme))
- `2026-09-17 173053`, Dauer=14min, Masse=1178.4kg (FLI ~58.4%->~57.2%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-17 081442: Resonanz auf AccelerationX bei 7.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 081442: Resonanz auf AccelerationZ bei 7.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 121947: Resonanz auf AccelerationZ bei 15.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 144620: Resonanz auf AccelerationY bei 6.3 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 144620: Resonanz auf AccelerationZ bei 15.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 171117: Resonanz auf AccelerationX bei 24.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 171117: Resonanz auf AccelerationY bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 171117: Resonanz auf AccelerationZ bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 173053: Resonanz auf AccelerationX bei 24.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 173053: Resonanz auf AccelerationY bei 14.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-17 173053: Resonanz auf AccelerationZ bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-17 081442 t=1740-1747s: a_lat_peak/mean-Verhaeltnis 2.6 > 2.0 (peak=-0.13g, mean=-0.05g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-17 171117 t=574-581s: a_lat_peak/mean-Verhaeltnis 4.4 > 2.0 (peak=-0.32g, mean=-0.07g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 3 -> 4 (upshift): 0.94s (vorher 0.98s), candump-2026-09-17_084511 @ t=1050.9s.
- script_error: gunzip candump-2026-09-13_135440.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-13_135440.log.gz']' returned non-zero exit status 1.
- script_error: gunzip candump-2026-09-16_090826.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-16_090826.log.gz']' returned non-zero exit status 1.
- script_error: gunzip candump-2026-09-17_125935.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-17_125935.log.gz']' returned non-zero exit status 1.

## Nachtrag: die drei taeglich gemeldeten gunzip-Fehler aufgeklaert - zwei CAN-Logs verloren die Pipeline stillschweigend, jetzt gerettet (2026-09-18, selber Tag)

Auf Nutzerwunsch ueberprueft, welche Logs noch nicht in die Modelle eingeflossen
sind: die OBD-Seite (`.dlg`) war komplett aktuell (Drive-Abgleich bestaetigt,
nichts fehlt lokal), aber die drei `script_error`-Zeilen unten liefen seit
Tagen jeden Lauf erneut auf denselben Fehler.

### Ursache: gleiche Pi-Stromverlust-Korruption wie bei candump-2026-09-15_171047, nur auf Byte-Ebene statt Zeilenebene
Per SSH direkt auf dem Pi geprueft (`/home/pi/canlogs/`) - die Quelle selbst ist
kaputt, kein Uebertragungsfehler:
- `candump-2026-09-13_135440.log.gz`: **0 Byte**, sowohl auf dem Pi als auch
  lokal. Kein Frame drin, nichts zu retten.
- `candump-2026-09-16_090826.log.gz` und `candump-2026-09-17_125935.log.gz`:
  beide auf dem Pi bei exakt **8.388.608 Byte (8 MiB)** abgeschnitten - ein
  hartes Stromverlust-Muster, wie das schon fuer den 15.09.-Fall dokumentierte
  (`can-logger.service` gzippt beim naechsten Boot, nicht beim Stop; bricht der
  Pi waehrend des Schreibens ab, bleibt der Rest des Streams weg). Der
  fsync-Fix von heute Morgen (`fc42822`) verhindert das fuer zukuenftige Logs,
  aendert aber nichts an diesen drei bereits vorhandenen.

`gzip -dk` bricht bei so einer Datei mit "unexpected end of file" ab und
schreibt dabei **ueberhaupt keine Ausgabedatei** - `run_daily_pipeline.py`
sammelte den Fehler nur in `errors` und ueberging den Log komplett, jeden Tag
erneut (da lokal nie ein `.log` entstand, wurde beim naechsten Lauf immer
wieder neu versucht und scheiterte wieder). `gzip -dc` (Streaming auf stdout)
liefert dagegen alle Bytes bis zum Bruchpunkt zurueck:

| Log | wiederhergestellt | Verlust |
|---|---|---|
| 090826 | 41.514.065 / ~41.5 MB | letzte(r) Frame(s), Rest intakt |
| 125935 | 41.805.258 / ~41.8 MB | letzte(r) Frame(s), Rest intakt |

Fuer 125935 lag lokal bereits eine manuell erzeugte
`_PARTIAL_RECOVERED.log` (byteidentisch mit dem jetzigen Ergebnis) - vermutlich
aus einem frueheren Ad-hoc-Versuch, der nie in die Pipeline eingebaut wurde.
Durch die kanonisch benannte Datei ersetzt.

### Fix: `gunzip_or_recover()` in `run_daily_pipeline.py`
Neue Funktion mit Fallback auf `gzip -dc`, greift automatisch beim naechsten
Auftreten desselben Musters (0-Byte-Ergebnis bleibt weiterhin ein echter
Fehler, jede Teilrettung wird als Warnung im Report sichtbar statt still zu
verschwinden). `parse_candump()` toleriert die dadurch abgeschnittene letzte
Zeile bereits seit dem 15.09.-Fix. Selbsttest: `test_run_daily_pipeline.py`
(3 Faelle: sauberes Archiv, truncated mit Teilrettung, leer/unrettbar).

### Modelle neu gerechnet
`build_datalake.py`, `can_corner_event_analysis.py` (beide Logs),
`corner_peak_tracker.py`, `corner_speed_model.py`, `shift_time_analysis.py`
erneut gelaufen:
- 090826: 11 neue Kurvenereignisse (a_lat_peak bis 0.58g)
- 125935: 14 neue Kurvenereignisse (a_lat_peak bis 0.72g, bis 147 km/h)
- Kurvenmodell-Datenbasis: **220 -> 791 Kurven aus 24 CAN-Logs** (Wachstum
  stammt ueberwiegend aus den taeglichen Laeufen seit dem 14.09., nicht allein
  aus diesen zwei Logs). Kein neuer Grip-Rekord durch die beiden geretteten
  Logs - bestehendes Maximum bleibt 1.09g (candump-2026-09-15_171047).
- Schaltzeiten: keine neuen Bestzeiten durch die zwei Logs, Verteilung
  unveraendert (3->4/4->5/5->6 weiterhin 4.7-7.6x langsamer als
  ATTACK_SHIFT_S bei entspannter Strassenfahrt).

`candump-2026-09-13_135440` bleibt als einziger echter Datenverlust dokumentiert
(0 Byte an der Quelle) und wird beim naechsten automatischen Lauf weiterhin als
Fehler gemeldet - das ist korrekt, es gibt nichts zu reparieren.

## Automatischer Lauf: 6 neue Logs verarbeitet (2026-09-18)

- `2026-09-18 090449`, Dauer=31min, Masse=1178.0kg (FLI ~60.9%->~52.3%, automatisch berechnet (SOLO-Annahme))
- `2026-09-18 144153`, Dauer=47min, Masse=1176.5kg (FLI ~54.3%->~50.0%, automatisch berechnet (SOLO-Annahme))
- `2026-09-18 155245`, Dauer=17min, Masse=1175.6kg (FLI ~50.0%->~48.8%, automatisch berechnet (SOLO-Annahme))
- `2026-09-18 161157`, Dauer=12min, Masse=1174.3kg (FLI ~48.2%->~43.2%, automatisch berechnet (SOLO-Annahme))
- `2026-09-18 164955`, Dauer=22min, Masse=1173.0kg (FLI ~45.3%->~38.3%, automatisch berechnet (SOLO-Annahme))
- `2026-09-18 172154`, Dauer=8min, Masse=1171.9kg (FLI ~38.7%->~38.3%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-18 090449: Resonanz auf AccelerationX bei 6.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 090449: Resonanz auf AccelerationY bei 6.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 144153: Resonanz auf AccelerationZ bei 17.1 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 155245: Resonanz auf AccelerationX bei 12.1 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 155245: Resonanz auf AccelerationY bei 8.4 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 155245: Resonanz auf AccelerationZ bei 14.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 161157: Resonanz auf AccelerationX bei 23.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 161157: Resonanz auf AccelerationZ bei 16.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 164955: Resonanz auf AccelerationX bei 24.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 164955: Resonanz auf AccelerationY bei 23.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 164955: Resonanz auf AccelerationZ bei 15.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 172154: Resonanz auf AccelerationX bei 24.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 172154: Resonanz auf AccelerationY bei 6.4 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-18 172154: Resonanz auf AccelerationZ bei 15.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-18 090449 t=1748-1751s: a_lat_peak/mean-Verhaeltnis 2.1 > 2.0 (peak=-0.29g, mean=-0.14g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-18 144153 t=2719-2724s: a_lat_peak/mean-Verhaeltnis 2.1 > 2.0 (peak=+0.21g, mean=+0.10g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-18 155245 t=617-627s: a_lat_peak/mean-Verhaeltnis 12.1 > 2.0 (peak=+0.60g, mean=-0.05g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-18 155245 t=221-229s: a_lat_peak/mean-Verhaeltnis 2.2 > 2.0 (peak=+0.38g, mean=+0.17g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-18 161157 t=480-486s: a_lat_peak/mean-Verhaeltnis 2.2 > 2.0 (peak=+0.39g, mean=+0.18g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: gunzip candump-2026-09-13_135440.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-13_135440.log.gz']' returned non-zero exit status 1.
- script_error: gunzip candump-2026-09-16_090826.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-16_090826.log.gz']' returned non-zero exit status 1.
- script_error: gunzip candump-2026-09-17_125935.log.gz: Command '['gzip', '-dk', '-f', 'data/can/candump-2026-09-17_125935.log.gz']' returned non-zero exit status 1.

## Zugkraftunterbrechung statt Kupplungszeit: neues Schaltmodell, Achsen-Zeitversatz und ein selbst ertapptes Kupplungsschleifen (2026-09-18)

Ausgangsfrage des Fahrers: misst `shift_time_analysis.py` noch die Zeit
"Vortriebsverlust bis Vortrieb wieder da", die frueher Grundlage fuer
`ATTACK_SHIFT_S` war? Antwort: nein - `ATTACK_SHIFT_S` selbst ist per
Definition genau das (`coast_accel()` in `performance_simulation.py`:
"keine Antriebskraft" waehrend der Schaltpause), aber das CAN-Schaltzeit-
modell misst nur die Kupplungspedal-Betaetigungsdauer (`ClutchPosition_
CAN_raw` ueber Schwelle bis wieder drunter) - ein Proxy, kein direktes Mass
fuer den tatsaechlichen Vortriebsverlust.

### Manuelle Stichprobe bestaetigt die Vermutung robust
4 Faelle (verschiedene Gangpaare, verschiedene Logs, alle mit APP>10% vor
dem Schalten), Radgeschwindigkeit geglaettet (0.2s-Fenster) und deren
Nulldurchgang als echte Zugkraftluecke genommen: durchgehend nur ca. 1/3
bis 3/5 der Kupplungszeit (Faktor 1.7x-3.5x). Nebenbefund: Gaspedal geht
beim Schalten praktisch immer auf 0%, in 2 von 4 Faellen sogar schon VOR
dem messbaren Kupplungstritt (vorausschauendes Lupfen); Gas wird wieder
aufgenommen, sobald der Antrieb wieder greift - nicht erst wenn die
Kupplung ganz oben ist (Kupplung "schleift" danach noch 0.5-0.7s nach, ohne
Wirkung auf den Vortrieb). Zusatzcheck: in allen 249 gemessenen Hoch-
schaltungen wurde die Kupplung nie nur teilweise getreten (Minimum 88%,
Median 99.5% Vollausschlag) - die Technik "flacher Kupplungstritt fuer
schnelles Schalten" kommt in den bisherigen Alltagsfahrten schlicht nicht vor.

### Neues Skript: shift_traction_gap_analysis.py
Baut auf den von `shift_time_analysis.py` erkannten Ereignissen auf (kein
zweiter Ort fuer "was ist ein Schaltvorgang"). Methodik nach zwei Korrektur-
runden (Detailpruefung einzelner Faelle mit dem Nutzer):
1. **Erste Version**: alle 4 Raeder gemittelt, feste Schwelle (Beschleunigung
   <=0.1 km/h/s). Ergebnis ueber alle 249 Hochschaltungen: Median-Verhaeltnis
   Kupplung/Luecke von 8.1x (1->2) bis 1.4x (4->5), 7 Faelle ganz ohne
   erkannte Luecke.
2. **Nutzer-Review am Einzelfall** (3->4, `candump-2026-09-17_084511`
   @ t=1050.9s) deckte zwei echte Schwaechen auf:
   - Die feste Schwelle erfasste nur die Kernzone nahe Null, nicht die
     "Rampe runter/rauf" drumherum, in der die Beschleunigung schon deutlich
     unter Vorschalt-Niveau liegt - unterschaetzte die Luecke an diesem Fall
     um Faktor ~2 (0.10s statt visuell erkennbarer ~0.25-0.30s).
   - Die 4 Raeder dippen NICHT synchron: Vorderachse (Raeder 1+2) minimal
     ~0.10s NACH der Hinterachse (Raeder 3+4) - plausibel fuer einen
     Hecktriebler (angetriebene Achse spuert den Drehmomentabriss direkt,
     die Vorderachse nur zeitversetzt ueber die Fahrzeugverzoegerung als
     Ganzes). Radspezifischer Zusatzbefund: Rad 3 (HL) zeigte im
     Kupplungs-Greifpunkt-Fenster eine verdoppelte Streuung gegenueber
     seiner eigenen Ruhe-Baseline und gegenueber den anderen 3 Raedern im
     selben Fenster (0.144->0.294, durchgehend negativ = langsamer, kein
     klassisches Wheelspin-Muster) - vermutlich kurzzeitig reduzierter Grip
     an dieser Ecke beim Wiedereinkuppeln. Einfluss auf die Luecken-
     erkennung selbst aber vernachlaessigbar (mit/ohne Rad 3 identisches
     Ergebnis, 0.10s) - die Mittelung ueber 4 Raeder daempft einzelne
     Ausreisser stark.
3. **Zweite Version** (aktuell aktiv): nur Hinterachse (angetriebene Raeder,
   `WheelSpeed_CAN_3`+`4`) statt aller 4 - direkteres, weniger durch
   Vorderachsen-Verzoegerung "verwaschenes" Signal. Schwelle relativ zur
   Vorschalt-Beschleunigung (Median im Fenster vor dem Kupplungstritt,
   Faktor 0.35, mit 0.1 km/h/s als Untergrenze fuer den Fall einer kleinen/
   negativen Vorschalt-Beschleunigung).

Ergebnis ueber alle 249 Hochschaltungen mit Version 2:

| Gangpaar | n | Kupplung (Median) | Zugkraftluecke (Median) | Verhaeltnis |
|---|---|---|---|---|
| 1->2 | 64 | 1.61s | 0.45s | 3.6x |
| 2->3 | 93 | 1.40s | 0.55s | 2.6x |
| 3->4 | 63 | 1.30s | 0.80s | 1.6x |
| 4->5 | 20 | 1.37s | 1.40s | 0.98x |
| 5->6 | 9 | 1.18s | 0.60s | 2.0x |

Alle 249 Faelle liefern jetzt eine Luecke (vorher 7 ohne), keine 0.00s-
"Geister-Luecken" mehr. Details/Ranglisten: `results/shift_traction_gap_
summary.json`, Streudiagramm `results/shift_traction_gap_analysis.png`.
Neues Plot-Werkzeug `scripts/shift_detail_plots.py` (Speed/RPM/Kupplung je
Ereignis, optional `--wheels`/`--show-wheels` fuer Raddrehzahlen,
`--show-app` fuer Gaspedal, `--per-gear`/`--gear` fuer gezielte Einzelfaelle)
fuer die visuelle Detailpruefung einzelner Faelle.

### Nebenfund beim schnellsten 5->6-Fall: selbst ertapptes Kupplungsschleifen
Beim Durchsehen der 5 schnellsten Faelle je Gangpaar fiel `candump-2026-09-12
_211833` (5->6 @ t=1048.0s) auf: Kupplungszeit 2.40s bei nur 0.40s echter
Zugkraftluecke - Verhaeltnis 6.0x, das hoechste der ganzen Liste. Rohe
Kupplungsspur zeigt drei Phasen: schneller Tritt (1047.99-1048.33s, 0.34s,
0->198), schnelles Anfangslueften (1048.33-1048.53s, 198->65), dann
**haengt das Pedal ~1.7s lang bei raw~17-22 fest** (nur ~10% Restweg) bevor
es endgueltig auf 0 faellt. RPM/APP/Radgeschwindigkeiten zeigen: der
Schaltvorgang war mechanisch laengst fertig (RPM-Minimum bei ~1048.6s, APP
schon bei ~1048.5s wieder auf ~50%) - die Kupplung wurde nur nicht
konsequent zu Ende gelassen.

Fahrer-Kontext (Nutzer-Bestaetigung): ein Vollgas-Run wurde wegen einer
Verkehrssituation (vermutlich ausscherendes Fahrzeug) bei knapp unter
4000 RPM abgebrochen - RPM-Daten bestaetigen exakt 3941 RPM bei t=1048.10s,
praktisch der Moment des Kupplungstritts. Hastiger Schaltvorgang in den 6.
Gang, Kupplung dabei nicht vollstaendig geschlossen - vom Fahrer selbst als
echter Fahrfehler eingeordnet (Kupplung schleift laenger bei Drehzahl-
differenz, erhoehter Verschleiss).

### Neues Skript: clutch_ride_detection.py ("Kupplungsschleifen")
Stichprobe ueber alle 313 Gangwechsel-Ereignisse (upshift+downshift) zeigt:
das war kein Einzelfall. Methodik: pro Ereignis der Zeitpunkt, ab dem die
Kupplung nach ihrem Maximum erstmals unter `RIDE_ZONE_RAW=30` faellt ("fast
oben, kurz vor dem Loslassen") - die Restdauer bis zum tatsaechlichen
Ereignisende ist die "Schleifzeit". Klare Luecke in der Verteilung: 97% der
Faelle liegen unter 0.58s, 6 Ausreisser bei 1.16-1.78s (Schwelle bei 0.8s
dazwischen gesetzt):

| Schleifzeit | Gangpaar | Log |
|---|---|---|
| 1.78s | 6->5 | candump-2026-09-18_090404 @ 1031.8s |
| 1.68s | 3->4 | candump-2026-09-16_083214 @ 1139.8s |
| 1.64s | 5->6 | candump-2026-09-12_211833 @ 1048.0s (der oben beschriebene Fall) |
| 1.48s | 2->3 | candump-2026-09-14_081105 @ 2193.5s |
| 1.34s | 4->5 | candump-2026-09-17_081218 @ 249.0s |
| 1.16s | 2->3 | candump-2026-09-18_093544 @ 309.8s |

Details: `results/clutch_ride_summary.json`. Die anderen 5 Faelle sind noch
nicht einzeln gegengeprueft (Fahrerkontext/RPM-Situation unbekannt) - erste
Kandidaten fuer eine naehere Betrachtung, falls das Muster weiter verfolgt
wird (z.B. Frage: haeufen sich diese Faelle bei hoher Ausgangsdrehzahl wie
im 5->6-Fall, oder auch bei entspannter Fahrt?).

### Beide neuen Skripte in die taegliche Pipeline uebernommen
`run_daily_pipeline.py` ruft `shift_traction_gap_analysis.py` und
`clutch_ride_detection.py` jetzt direkt nach `shift_time_analysis.py` auf
(gleiche Bedingung `if new_can_logs`, da beide von dessen Output abhaengen) -
laufen ab sofort automatisch bei jedem Tageslauf mit neuen CAN-Logs mit,
kein manueller Aufruf mehr noetig. Noch nicht angebunden: eigene
Schwellwert-Befunde in `pipeline_checks.py` (z.B. neue Kupplungsschleif-
Faelle im Tagesreport melden) - bisher nur stille Datenerzeugung, kein
aktiver Alarm.

Selbsttests: `scripts/test_shift_traction_gap_analysis.py` (3 Faelle:
sauberes Signal, klare Luecke, kein Signal) und `scripts/test_clutch_ride_
detection.py` (3 Faelle: normales zuegiges Loslassen, haengende Kupplung,
keine Daten) - beide gruen.

## Automatischer Lauf: 2 neue Logs verarbeitet (2026-09-19)

- `2026-09-19 142929`, Dauer=8min, Masse=1171.2kg (FLI ~41.4%->~31.4%, automatisch berechnet (SOLO-Annahme))
- `2026-09-19 150438`, Dauer=7min, Masse=1171.8kg (FLI ~38.3%->~38.1%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-19 142929: Resonanz auf AccelerationX bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-19 142929: Resonanz auf AccelerationY bei 6.4 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-19 142929: Resonanz auf AccelerationZ bei 12.7 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-19 150438: Resonanz auf AccelerationX bei 5.4 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-19 150438: Resonanz auf AccelerationY bei 5.4 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-19 150438: Resonanz auf AccelerationZ bei 18.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-19 142929 t=333-342s: a_lat_peak/mean-Verhaeltnis 6.5 > 2.0 (peak=-0.62g, mean=-0.09g) - moegliches Schleudern/Uebersteuern.
- corner_event: 2026-09-19 142929 t=449-456s: a_lat_peak/mean-Verhaeltnis 4.9 > 2.0 (peak=-0.55g, mean=-0.11g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- corner_peak: Neuer Spitzenwert Querbeschleunigung (links): 1.14g (vorher 1.00g), candump-2026-09-18_170350 @ t=343.1s, v=42km/h - unverifizierter Kandidat, manuell pruefen.
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file

## Automatischer Lauf: 2 neue Logs verarbeitet (2026-09-20)

- `2026-09-19 163857`, Dauer=17min, Masse=1171.5kg (FLI ~36.3%->~38.1%, automatisch berechnet (SOLO-Annahme))
- `2026-09-19 233619`, Dauer=15min, Masse=1168.0kg (FLI ~30.1%->~23.8%, automatisch berechnet (SOLO-Annahme))

Auffaelligkeiten:
- vibration: 2026-09-19 233619: Resonanz auf AccelerationX bei 7.2 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- corner_event: 2026-09-19 233619 t=777-779s: a_lat_peak/mean-Verhaeltnis 2.4 > 2.0 (peak=-0.02g, mean=-0.01g) - moegliches Schleudern/Uebersteuern.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file

## Automatischer Lauf: 4 neue Logs verarbeitet (2026-09-26)

- `2026-09-26 121414`, Dauer=3min, Masse=1168.1kg (FLI ~28.9%->~25.4%, kein CAN-Log gefunden (SOLO-Annahme))
- `2026-09-26 130327`, Dauer=24min, Masse=1164.9kg (FLI ~20.3%->~14.6%, kein CAN-Log gefunden (SOLO-Annahme))
- `2026-09-26 135743`, Dauer=22min, Masse=1164.9kg (FLI ~20.3%->~14.6%, kein CAN-Log gefunden (SOLO-Annahme))
- `2026-09-26 142514`, Dauer=109min

Auffaelligkeiten:
- vibration: 2026-09-26 121414: Resonanz auf AccelerationX bei 25.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-26 121414: Resonanz auf AccelerationY bei 6.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-26 130327: Resonanz auf AccelerationZ bei 15.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-26 135743: Resonanz auf AccelerationY bei 13.6 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-26 135743: Resonanz auf AccelerationZ bei 14.8 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-26 142514: Resonanz auf AccelerationY bei 5.3 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-26 142514: Resonanz auf AccelerationZ bei 16.5 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- corner_peak: Neuer Spitzenwert Querbeschleunigung (links): 1.15g (vorher 1.14g), candump-2026-09-20_002313 @ t=168.6s, v=42km/h - unverifizierter Kandidat, manuell pruefen.
- corner_peak: Neuer Spitzenwert Querbeschleunigung (rechts): 1.12g (vorher 1.09g), candump-2026-09-20_020042 @ t=1041.8s, v=47km/h - unverifizierter Kandidat, manuell pruefen.
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file
- script_error: candump-2026-09-19_235203.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:17 auf gespeicherte 2026-09-19 23:51:49 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-19_235409.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:17 auf gespeicherte 2026-09-19 23:51:49 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-20_002313.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:01 auf gespeicherte 2026-09-20 00:22:49 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-20_004532.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:02 auf gespeicherte 2026-09-20 00:45:13 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-20_010853.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:02 auf gespeicherte 2026-09-20 00:45:13 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-20_020042.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:00 auf gespeicherte 2026-09-20 01:58:47 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: .venv/bin/python scripts/corner_event_analysis.py 2026-09-26 121414 2026-09-26 130327 2026-09-26 135743 2026-09-26 142514: exit code 1: 253, in analyze_log
    v_ms = np.interp(t_common, speed_sub["t"].values, speed_sub["value"].values) / 3.6
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/manuel/claude/.venv/lib/python3.12/site-packages/numpy/lib/_function_base_impl.py", line 1686, in interp
    return interp_func(x, xp, fp, left, right)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
TypeError: Cannot cast array data from dtype('O') to dtype('float64') according to the rule 'safe'


## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-09-26)

- `candump-2026-09-20_023215`
- `candump-2026-09-20_031203`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file
- script_error: candump-2026-09-20_023215.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:54:00 auf gespeicherte 2026-09-20 02:31:42 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: gunzip data/can/candump-2026-09-20_031203.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-20_031203.log.gz: No such file or directory
- script_error: .venv/bin/python scripts/build_datalake.py: exit code 1: ()
  File "/home/manuel/claude/scripts/build_datalake.py", line 979, in main
    run_build(force_full=args.full)
  File "/home/manuel/claude/scripts/build_datalake.py", line 898, in run_build
    con = duckdb.connect(DB_PATH)
          ^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/shift_time_analysis.py: exit code 1: /manuel/claude/scripts/shift_time_analysis.py", line 230, in <module>
    main()
  File "/home/manuel/claude/scripts/shift_time_analysis.py", line 139, in main
    con = duckdb.connect(DB_PATH, read_only=True)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/shift_traction_gap_analysis.py: exit code 1: cripts/shift_traction_gap_analysis.py", line 246, in <module>
    main()
  File "/home/manuel/claude/scripts/shift_traction_gap_analysis.py", line 160, in main
    con = duckdb.connect(DB_PATH, read_only=True)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/clutch_ride_detection.py: exit code 1: nuel/claude/scripts/clutch_ride_detection.py", line 105, in <module>
    main()
  File "/home/manuel/claude/scripts/clutch_ride_detection.py", line 68, in main
    con = duckdb.connect(DB_PATH, read_only=True)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/can_traction_circle.py: exit code 1: /manuel/claude/scripts/can_traction_circle.py", line 263, in <module>
    main()
  File "/home/manuel/claude/scripts/can_traction_circle.py", line 155, in main
    con = duckdb.connect(DB_PATH, read_only=True)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-09-20_023215: exit code 1: de/scripts/can_corner_event_analysis.py", line 157, in <module>
    main()
  File "/home/manuel/claude/scripts/can_corner_event_analysis.py", line 130, in main
    con = duckdb.connect(DB_PATH, read_only=True)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency

- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-09-20_031203: exit code 1: de/scripts/can_corner_event_analysis.py", line 157, in <module>
    main()
  File "/home/manuel/claude/scripts/can_corner_event_analysis.py", line 130, in main
    con = duckdb.connect(DB_PATH, read_only=True)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
_duckdb.IOException: IO Error: Could not set lock on file "/home/manuel/claude/data/datalake.duckdb": Conflicting lock is held in /usr/bin/python3.12 (PID 2915619) by user manuel. See also https://duckdb.org/docs/stable/connect/concurrency


## build_datalake.py: Laufzeitoptimierung (2026-09-26)

Anlass: voller Bau zuletzt ~380 s (Messung 15.09., seither mehr Logs), und
`SCHEMA_VERSION` wurde vom 20. bis 26.09. siebenmal erhoeht (1 -> 8) - jedes Mal
wegen einer reinen CAN-Aenderung, aber jedes Mal mit Re-Ingest ALLER Logs inkl.
aller .dlg/CSVs. Die Laufzeit steckt fast nur in der Konvertierung pro Zeile
(pandas-Objektstrings <-> DuckDB), nicht in der Datenbank selbst.

Umgesetzt (alles in `scripts/build_datalake.py`, keine Schema-Aenderung):

1. **`SCHEMA_VERSIONS` pro Quellformat** (`dlg`/`csv`/`can`, CAN+GPS zaehlt als
   `can`). Alle starten bei "8", die Umstellung selbst loest also keinen
   Re-Ingest aus. Ab jetzt nur das Format hochzaehlen, dessen Pfad sich
   geaendert hat - eine CAN-Mapping-Aenderung liest nur noch CAN-Logs neu ein.
2. **INSERT** ueber `_insert_measurements()`: log_id/source_file/source_format
   als SQL-Parameter, channel/channel_original/unit als Ganzzahl-Code +
   Nachschlagetabelle, per JOIN in DuckDB aufgeloest. Synthetisch je 5 Mio
   Messwerte: 9,3 s -> 2,6 s (mit installiertem pyarrow 20,4 s -> ~2,4 s).
   **Fallstrick gefunden:** ein Hash-JOIN gibt die Zeilen bei paralleler
   Ausfuehrung in beliebiger Reihenfolge aus (nachgemessen: schon ab 300k Zeilen
   bei 8 Threads). Etliche Leser-Skripte fragen Zeitreihen OHNE `ORDER BY` ab
   und verlassen sich auf die Einfuege-Reihenfolge - daher `ORDER BY` auf die
   Zeilennummer (kostet ~0,2 s je 5 Mio), per Test abgesichert.
3. **`ingest_dlg()`** ohne JOIN/ORDER BY in SQLite: Metadaten als Dict,
   Kanalnamen als Categorical, Sortierung per stabilem argsort. 3 Mio Zeilen:
   7,6 s -> 3,8 s.
4. **CAN-Pfad**: `_decoded.csv` mit `usecols` + Categoricals (4,6 -> 2,2 s je
   5 Mio Zeilen), `_derive_gear_status()` vektorisiert (2,3 s -> 0,08 s je
   Fahrstunde), Kanal/Einheit per Dict statt Lambda, Sentinel-Filter in einem
   Durchgang.
5. **Zeitmessung**: jede Zeile "lade (...)" bekommt `N Messwerte | lesen Xs |
   schreiben Ys`, am Ende Summen je Format, zusaetzlich `runtime_s` und
   `ingest_timing` in `results/datalake_build_summary.json`.
6. **`--verify`**: liest alle als unveraendert geltenden Logs neu ein (DB
   read-only, nur TEMP-Tabelle) und vergleicht pro (Log, Kanal) die komplette
   Zeitreihe in Einfuege-Reihenfolge mit der DB, plus den logs-Eintrag. Dient
   als Nachweis nach Ingest-Aenderungen und findet vergessene
   SCHEMA_VERSIONS-Erhoehungen. Exit-Code 1 bei Abweichung.

Nachweis alt = neu (synthetischer Bestand mit allen Pfaden: 2 dlg mit
unsortierten Zeiten/Gleichstaenden/fehlenden Metadaten/NULL-Werten, 2 CSVs mit
Doppelspalten, bar/ft, ungemappter Spalte, ohne StartTime; 3 CAN-Logs mit
HS_IC-Tachospeed, Enum-Strings, Sentinels, 555,35-Radspeed, Kraftstoffzaehler,
Gangframes, GPX, leerer Session; alter Code = Git-Stand vor der Aenderung):
- 3,2 Mio bzw. 9,3 Mio Messwerte, 148 Kanal-Zeitreihen: **0 Abweichungen**,
  auch die kanaluebergreifende Gesamt-Reihenfolge je Log ist identisch,
  logs-Tabelle identisch; mit und ohne pyarrow.
- neuer `--verify` auf der vom alten Code gebauten DB: alle identisch; neuer
  inkrementeller Lauf darauf liest nichts neu ein (ausser der leeren Session,
  die nie einen logs-Eintrag bekommt, siehe Kommentar in `_build_can_target()`).
- voller Bau synthetisch: 23,9 s -> 7,8 s (mit pyarrow) bzw. 45,5 s -> 20,3 s
  (ohne pyarrow, 3-fache Menge). Echte Zahlen stehen ab dem naechsten Lauf in
  der Ausgabe/Summary.

**TODO auf dem echten Datalake:** einmal `python scripts/build_datalake.py
--verify` laufen lassen (dauert wie ein --full-Lauf, schreibt nichts). Erwartet:
alle identisch.

Offen/bewusst nicht gemacht:
- Im CAN-Pfad bleiben die teuersten Schritte die String->Zahl-Umwandlung der
  gemischten `value`-Spalte (~40 % der CAN-Lesezeit) und `to_timedelta` (~15 %).
  Letzteres liesse sich beschleunigen, aber nicht garantiert bitgleich zu den
  bestehenden Zeitstempeln - daher nicht angefasst.
- Innerhalb eines Logs nach (channel, t) sortiert einfuegen (Lesezugriff je
  Kanal ~2,6x schneller) - erst nach Pruefung der Leser ohne ORDER BY, die
  mehrere Kanaele auf einmal lesen.
- DuckDBs `sqlite`-Extension fuer .dlg (ganz ohne pandas) - hier nicht
  testbar (Extension-Download gesperrt).

### Nachtrag 2026-09-27: --verify auf dem echten Datalake, pandas-Absturz behoben

- Erster `--verify`-Lauf lokal (pandas 3.0.5) brach bei
  `candump-2026-09-19_163755` mit `IndexError` in `pd.read_csv` ab: pandas-Bug,
  wenn `usecols` mit einer DtypeWarning zusammenfaellt (gemischte `value`-Spalte,
  tritt erst bei grossen CSVs mit mehreren Lese-Chunks auf - die synthetischen
  Testdaten waren zu klein). Ein normaler Bau waere an derselben Stelle
  abgebrochen. Fix in `ingest_can()`: ohne `usecols` lesen, `can_id` danach
  verwerfen - damit auch exakt dieselbe chunkweise Typinferenz wie der alte Code.
- `test_can_ingest` erwartete noch den AmbientTemp-Sentinel -6,3; der Branch war
  vor 56ac523 (Sentinel 0,0) abgezweigt, Merge ohne Konflikt. Test auf 0,0
  angepasst, 12/12 Tests gruen.
- Zweiter Lauf: **151 identisch, 0 abweichend**, 1 nicht geprueft
  (`candump-2026-09-11_201521`, 30 Byte, leere Session - wie erwartet).
  TODO von oben damit erledigt.

## Automatischer Lauf: 6 neue CAN-Logs uebernommen (2026-09-27)

- `candump-2026-09-27_112539`
- `candump-2026-09-27_113615`
- `candump-2026-09-27_114812`
- `candump-2026-09-27_125452`
- `candump-2026-09-27_144352`
- `candump-2026-09-27_150720`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 5 -> 4 (downshift): 0.98s (vorher 0.98s), candump-2026-09-27_125452 @ t=5029.6s.
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file
- script_error: candump-2026-09-27_144352.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:53:31 auf gespeicherte 2026-09-27 14:41:35 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden. Automatische Korrektur: kein eindeutiger dlg-Treffer.
- script_error: candump-2026-09-27_150720.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:53:31 auf gespeicherte 2026-09-27 14:41:35 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden. Automatische Korrektur: kein eindeutiger dlg-Treffer.

## Automatischer Lauf: 1 neue Logs verarbeitet (2026-09-27)

- `2026-09-27 112512`, Dauer=23min

Auffaelligkeiten:
- vibration: 2026-09-27 112512: Resonanz auf AccelerationX bei 16.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-27 112512: Resonanz auf AccelerationY bei 16.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- vibration: 2026-09-27 112512: Resonanz auf AccelerationZ bei 16.0 Hz, ausserhalb des erwarteten Bereichs 18-23 Hz.
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file

## CAN-IMU statt Handy-IMU? Rate, Bandbreite, Schwingungsspitze = Raddrehfrequenz (2026-09-28)

Frage (Nutzer): Brauchen wir die Handy-IMU noch, oder reicht CAN?

- **Rate:** `0x075` (Lateral_Acc_Raw, YawRate_Raw) und `0x076` (Longitudinal_Acc_Raw) kommen mit
  **100 Hz** (dt median 10,0 ms, p99 10,3 ms), `0x078/0x079` (ABS) mit 50 Hz; Wert ändert sich in
  93-98 % der Frames (kein bloßes Wiederholen). Log `candump-2026-09-27_163940`.
  Die Handy-IMU wird für die Schwingungsanalyse auf **50 Hz** resampelt (Nyquist 25 Hz) → CAN ist
  hier sogar breitbandiger.
- **Kein starkes internes Tiefpassfilter:** Lateral_Acc hat 23 % der Leistung >0,2 Hz im Band
  20-25 Hz, PSD(21-23 Hz) liegt ~225x über 40-50 Hz. YawRate ist deutlich glatter (94 % <2 Hz).
- **Direktvergleich mit Handy** (`2026-09-27 112512.dlg` vs. `candump-2026-09-27_113615`, 683 s
  Überlappung): Handy X/Y/Z und CAN Lateral/Longitudinal haben alle dieselbe Hauptspitze **16,0 Hz**,
  Nebenspitzen 17,5/17,7 und 20,1/20,9 Hz ebenfalls deckungsgleich.
- **Die Spitze ist die Raddrehfrequenz (1. Ordnung), keine Struktur-Eigenmode:** 629 Fenster
  konstanter Fahrt (>40 km/h, 3 Logs vom 27.09.): Peak / (VehicleSpeed·0,971 / (2π·0,290 m)) =
  **0,999** (IQR 0,993-1,006), r=0,957; 50 km/h → 7,8 Hz, 110 km/h → 16,0 Hz, 130 km/h → 18,6 Hz.
  Nebenbei unabhängige Bestätigung von `SPEED_TRUE_FACTOR=0,971` + r_dyn 0,290 m zusammen.
  Konsequenz: der "Resonanz"-Befund der Handy-Pipeline (festes Band 18-23 Hz, 16 Hz als
  "außerhalb" gemeldet) misst geschwindigkeitsabhängig eine Rad-Unwucht/Ungleichförmigkeit;
  die Werte 18-21 Hz früherer Logs sind wahrscheinlich dieselbe Ordnung bei ~120-145 km/h
  (nicht nachgeprüft).
- **Was CAN nicht hat:** keine Vertikalbeschleunigung, kein Wank/Nick. GPS gibt es am Pi nicht.
- Offen: ein Einzel-Aussetzer von 1,6 s in `0x075/0x076` im 163940-Log (nicht untersucht).

## Automatischer Lauf: 6 neue CAN-Logs uebernommen (2026-09-28)

- `candump-2026-09-28_100752`
- `candump-2026-09-28_102235`
- `candump-2026-09-28_103753`
- `candump-2026-09-28_105353`
- `candump-2026-09-28_151742`
- `candump-2026-09-28_153504`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: gunzip data/can/candump-2026-09-13_135440.log.gz: leer/nicht rekonstruierbar (0 Bytes): gzip: data/can/candump-2026-09-13_135440.log.gz: unexpected end of file
- script_error: candump-2026-09-28_151742.log: Uhr beim Start NICHT per NTP bestaetigt (rtc): kein NTP, Uhr stimmt mit RTC ueberein (2026-09-28 15:17:37) Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-28_153504.log: Uhr beim Start NICHT per NTP bestaetigt (rtc): kein NTP, Uhr stimmt mit RTC ueberein (2026-09-28 15:35:02) Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden.
- script_error: candump-2026-09-28_100752.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:53:44 auf gespeicherte 2026-09-27 16:42:06 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden. Automatische Korrektur: kein eindeutiger dlg-Treffer.
- script_error: candump-2026-09-28_102235.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:53:44 auf gespeicherte 2026-09-27 16:42:06 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden. Automatische Korrektur: kein eindeutiger dlg-Treffer.
- script_error: candump-2026-09-28_103753.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:53:44 auf gespeicherte 2026-09-27 16:42:06 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden. Automatische Korrektur: kein eindeutiger dlg-Treffer.
- script_error: candump-2026-09-28_105353.log: Uhr beim Start NICHT per NTP bestaetigt (korrigiert): Uhr von 2026-09-13 13:53:44 auf gespeicherte 2026-09-27 16:42:06 vorgestellt (kein NTP). ACHTUNG: der Anker stammt vom Ende der letzten Fahrt - die wahre Zeit liegt um die Standzeit spaeter. Absolute Datierung nur mit externem Anker (Handy-.dlg oder GPS) verlaesslich. Zeitstempel dieses Logs pruefen/gegen ein dlg synchronisieren, bevor sie als Fakt behandelt werden. Automatische Korrektur: kein eindeutiger dlg-Treffer.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-09-29)

- `candump-2026-09-29_162615`
- `candump-2026-09-29_164522`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-09-30)

- `candump-2026-09-30_153606`
- `candump-2026-09-30_155641`
- `candump-2026-09-30_163027`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-10-01)

- `candump-2026-10-01_135820`
- `candump-2026-10-01_142300`

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 3 -> 2 (downshift): 1.34s (vorher 1.40s), candump-2026-10-01_135820 @ t=278.4s.

## 0–175-km/h-Pull vom 01.10.2026 (`candump-2026-10-01_142300`, t≈181–204 s)

Auswertung auf 50 Hz aus den CAN-Radgeschwindigkeiten. Wahre Geschwindigkeit = Mittel
der Vorderräder × 0,976 (GPS-Abgleich in diesem Log; VS/Vorderrad = 1,006, passt zum
dokumentierten VS/GPS-Faktor 0,971). t0 = erste Vorderradbewegung. Masse **1251,8 kg**
(1073 + 86 Fahrer + 75 Beifahrer laut 0x340 Sitz+Gurt + 23,9 l ≈ 17,8 kg Kraftstoff).
Strecke laut DGM eben (±0,3 m) bis t≈201 s, danach ~3 % Steigung.

| Marke (wahr) | 0–50 | 0–100 | 0–150 | 0–170 | 80–120 | 100–150 |
|---|---|---|---|---|---|---|
| Zeit [s] | 2,80 | 7,62 | 15,60 | 20,58 | 4,92 | 7,98 |

Vmax des Pulls 173,6 km/h wahr (VS 178,5, GPS 175,0, Tacho 185) nach 21,9 s / 693 m.

- **Radzuordnung bestätigt:** beim Launch drehen `WheelSpeed_CAN_3/4` auf ~35 km/h,
  `_1/_2` stehen fast → 1/2 = vorn, 3/4 = hinten.
- **Launch:** Kupplung bei ~4400 min⁻¹, Hinterräder +35 km/h Überdrehung, TCS-Anforderung
  (0x211) und DSC-Lampe blinkt, Drehzahl fällt auf 1640 min⁻¹. Trotzdem kaum Zeitverlust:
  0–50 in 2,80 s vs. 2,71 s bei konstant 5,1 m/s².
- **Gang 1 widerlegt den Traktionsdeckel:** gemessen 5,13 m/s² (≈ 6,6 kN Radkraft) gegen
  `TRACTION_MAX_FORCE_N` = 4450 N (Modell 3,39 m/s²). Der Deckel ist nur aus Gang 2–6
  gefittet und gilt für Gang 1 mit den NS-R2 nicht. Stationärer Schlupf Gang 1 ≈ 3 %
  (scheinbare Übersetzung 5,256 statt 5,087), Gang 2 1 %, Gang 3/4 < 0,5 %.
- **Gemessen/Modell (raw, 1252 kg):** Gang 2 0,89 (traktionsbegrenzt 1,04), Gang 3 0,92,
  Gang 4 0,88 (bis t=201,5 s, eben). Gang 4 liegt am unteren Rand der bekannten
  5–10 %-Optimismus des Modells; Wind unbekannt (nur eine Richtung).
- **Schalten:** jedes Mal auf dem Begrenzer (~7450 min⁻¹): Gang 1 0,16 s, Gang 2 **0,40 s**
  mit fast null Beschleunigung vor dem Kuppeln. Zugkraftlücken 0,28 / ~0,25 / 0,26 s
  (1→2 / 2→3 / 3→4) gegen ATTACK 0,15 / 0,15 / 0,17 s. Nach 1→2 nochmals +25 km/h
  Hinterrad-Überdrehung mit TCS-Eingriff. Geschätzter Fahrerverlust zusammen ≈ 0,8 s.
- **Bremsung danach:** ab 203,4 s, bis 75 bar, ax_CAN min −1,02 g, ABS aktiv ab 204,5 s,
  `HighDecel_CAN` ab 203,9 s, `EmergencyStopSignal_CAN` (Warnblinker) ab 204,9 s.

### Nachtrag 01.10.2026: Gang-1-Traktionsdeckel angepasst

Der Befund oben (Gang 1 weit über dem 4450-N-Deckel) mit allen CAN-Logs gegengeprüft.
Gesucht: APP > 95 %, Gang 1, Kupplung zu, keine Bremse, v > 18 km/h, ≥ 0,5 s.
Beschleunigung aus den Vorderrädern, Masse pro Log (Tank aus `FuelTank_CAN_raw`, Beifahrer
aus 0x340). Radkraft = m·a + Luft + Rollwiderstand:

| Log | t [s] | v [km/h] | m [kg] | a [m/s²] | F [N] |
|---|---|---|---|---|---|
| candump-2026-09-18_093544 | 572,8 | 18–46 | 1178 | 4,12 | 5033 |
| candump-2026-09-26_135855 | 54,4 | 30–55 | 1242 | 4,15 | 5360 |
| candump-2026-09-26_135855 | 508,8 | 18–38 | 1242 | 5,09 | 6504 |
| candump-2026-09-26_135855 | 819,7 | 18–55 | 1242 | 4,32 | 5562 |
| candump-2026-09-26_142216 | 1020,5 | 38–55 | 1266 | 5,08 | 6660 |
| candump-2026-10-01_142300 | 49,4 | 44–55 | 1250 | 4,72 | 6131 |
| candump-2026-10-01_142300 | 95,4 | 37–49 | 1250 | 4,46 | 5792 |
| candump-2026-10-01_142300 | 182,4 | 23–55 | 1250 | 5,11 | 6592 |

Median ~5950 N, alle über 4450 N. Der Motor könnte hier 8,4–9,3 kN liefern, die Grenze
ist also Traktion bzw. Momentenmanagement der ECU. Neuer Wert
`TRACTION_MAX_FORCE_GEAR1_N = 5950` in `performance_simulation.py`; `accel()` nimmt ihn in
Gang 1, sobald ein `f_max` gesetzt ist. Damit greift er auch in `spreewaldring_lap_simulation.py`
und `spreewaldring_racing_line_optimal.py`. In `spreewaldring_racing_line_search.py` und im
JS des Editors (`spreewaldring_racing_line_editor.py`) ist er nachgezogen; ältere exportierte
Parameterdateien ohne den Schlüssel fallen auf 4450 N zurück. Median statt Bestwert gewählt,
weil auch die 4450 N als RMSE-Fit über typische Segmente entstanden sind.

Wirkung:
- `performance_simulation.py` traktionsbegrenzt: Schaltung 1→2 bei 57,9 statt 26,8 km/h
  (vorher ein Artefakt des zu niedrigen Deckels), 0–100 7,08 statt 8,16 s, 0–200 26,23 statt
  27,31 s. Raw und bias-korrigiert bleiben unverändert.
- `spreewaldring_lap_simulation.py`: μ=1,0 110,52 → 107,42 s; μ=1,3 99,54 → 96,59 s;
  μ=1,0 mit Kraftkreis 114,01 → 111,37 s; μ=1,3 mit Kraftkreis 102,21 → 99,70 s;
  gemessener Kraftkreis 108,18 → 105,76 s.
- `test_spreewaldring_lap_simulation.py` läuft weiter durch (OK).

Offen: Gang 2 lag am 01.10. auch über dem Deckel (gemessen/traktionsbegrenzt 1,04), das
reicht aber noch nicht für einen eigenen Wert.

### Nachtrag 01.10.2026: Vergleich mit dem 0–100-Pull vom 26.09. (`candump-2026-09-26_142216`, t≈1019 s)

Gleiche Methode (Vorderräder × 0,976, t0 = erste Vorderradbewegung). Beide mit Beifahrer.

| | 0–30 | 0–50 | 0–60 | 0–80 | 0–100 | 0–120 | Masse |
|---|---|---|---|---|---|---|---|
| 26.09. | 1,42 s | 2,48 s | 3,26 s | 4,94 s | **6,98 s** | 9,56 s | 1266 kg |
| 01.10. | 1,68 s | 2,80 s | 3,66 s | 5,24 s | 7,62 s | 10,16 s | 1254 kg |

- Das Auto war an beiden Tagen gleich stark: Gang 1 5,09 / 5,11 m/s², Gang 2 3,34 / 3,38 m/s²
  (je ~4590 N, also auch Gang 2 beide Male leicht über 4450 N).
- **Der Unterschied ist Fahrtechnik.** Launch am 26.09.: Drehzahl bei ~6300 min⁻¹ gehalten,
  Kupplung ~1,7 s schleifend (roh 70–90) bis 38 km/h, fast kein Radschlupf, Spitze 0,69 g.
  Erst beim vollen Einkuppeln kurz +17 km/h Hinterrad-Überdrehung und TCS. Am 01.10. dagegen
  Kupplung bei ~4500 min⁻¹ schnell eingekuppelt, +35 km/h Überdrehung, Drehzahl auf 1625 min⁻¹.
  Das kostet bis 30 km/h 0,26 s. Dazu kommen am 01.10. 0,5 s auf dem Begrenzer; am 26.09. kaum.
  Schaltlücken waren an beiden Tagen ~0,30 s.
- **Folge für den Gang-1-Deckel:** Mit 5950 N und realer Masse (1266 kg) liefert
  `performance_simulation.py` 0–50 in 3,22 s und 0–100 in 7,93 s (wahre km/h). Das ist
  0,7 bzw. 1,0 s langsamer als der Pull vom 26.09. Bis 30 km/h hat die schleifende Kupplung
  im Mittel ~7,6 kN übertragen. Der Median-Deckel beschreibt also Fahrten wie heute, nicht
  den besten Launch. Mit 6650 N (Bestwert der Segmente) werden es 2,96 / 7,62 s. Die
  Startphase mit schleifender Kupplung lässt sich mit einer konstanten Obergrenze ohnehin nicht abbilden.

### Nachtrag 01.10.2026: Gang-1-Deckel auf 6650 N (Nutzerentscheid)

Statt des Medians (5950 N) jetzt der Bestwert der acht Segmente: `TRACTION_MAX_FORCE_GEAR1_N = 6650`.
Begründung: Die Simulation bildet maximale Fahrleistung ab, so wie die ATTACK-Schaltzeiten.
Mit dem Median lag sie ~1 s hinter dem 26.09. Die in den Abschnitten oben genannten
5950-N-Werte sind damit überholt.

- `performance_simulation.py` traktionsbegrenzt: 0–100 6,79 s, 0–200 25,94 s (Schaltung 1→2 bei
  57,9 km/h). Mit realer Masse 1266 kg in wahren km/h: 0–50 2,96 s, 0–100 7,62 s gegen
  2,48 / 6,98 s am 26.09. Die Lücke ist die schleifende Kupplung beim Start.
- `spreewaldring_lap_simulation.py` (vorher mit 4450 N → jetzt): μ=1,0 110,52 → 106,29 s;
  μ=1,3 99,54 → 95,54 s; μ=1,0 Kraftkreis 114,01 → 110,45 s; μ=1,3 Kraftkreis
  102,21 → 98,81 s; gemessener Kraftkreis 108,18 → 104,96 s. Test OK.

### Nachtrag 01.10.2026: Moment im 2. Gang → fehlende Drehträgheit statt Traktionsgrenze

Methode: Volllast-Samples aller CAN-Logs. Bedingungen: APP > 95 %, Gang aus Drehzahl/Hinterrad
(±3 %), Kupplung zu, keine Bremse, kein TCS, 2500–7350 min⁻¹, Abschnitte ≥ 0,6 s, die ersten
0,3 s verworfen. Beschleunigung aus den Vorderrädern (VS-Skala, wie das Modell kalibriert ist),
Masse pro Log. Datenbasis in Sekunden: Gang 1 2,8 s (2 Logs), Gang 2 67 s (16 Logs),
Gang 3 220 s (21), Gang 4 161 s (17), Gang 5 214 s (15).

**Gang 2 einzeln:** Das aus der Beschleunigung zurückgerechnete Motormoment (η = 0,93) folgt der
Form der Volllastkurve. Es liegt über die ganze Drehzahl konstant bei 0,88–0,93 der Kurve
(2500: 168 Nm, 4500: 189 Nm, 7000: 159 Nm). Die Radkraft liegt bei 4260–5050 N, also
überwiegend **über** dem 4450-N-Deckel. Der Schlupf ist konstant ~1,5 %. Eine harte
Kraftgrenze würde eine flache Radkraft zeigen, eine Momentkurve gerade nicht. Gang 2 ist also
nicht traktionsbegrenzt.

**Über alle Gänge** wächst das Defizit gemessen/Modell mit der Gesamtübersetzung:
Gang 1 0,72 · 2 0,895 · 3 0,945 · 4 0,96 · 5 1,00. Genau so wirkt Drehträgheit von
Motor, Kupplung und Getriebe-Eingang, deren Ersatzmasse mit (i_g·i_f/r)² wächst. Das Modell
(`drivetrain_model_validation.py`, `performance_simulation.py`) hat **keinen** Trägheitsterm.
Der Schlupf wächst etwa linear mit der Radkraft (0,8 % → 3 %) und zeigt ebenfalls keine Sättigung.

**Fit** von a = (F_Modell − F_Luft − F_Roll) / (m + J_e·(i_g·i_f/r)²) an Gang 2–5, ein Parameter,
jeder Gang gleich gewichtet: **J_e = 0,143 kg·m²** (Motor + Kupplung + Getriebe-Eingang,
plausible Größenordnung). Mit zusätzlichem freiem Rad-Term ergibt sich J_e = 0,186
(Bootstrap über Logs, 90 %: 0,15–0,21) bei unphysikalisch negativer Radmasse (−30 kg). Ein
zusätzlicher freier Kraftfaktor ist nicht identifizierbar (kollinear). Danach gemessen/Modell:

| Gang | 1 (nicht im Fit) | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| ohne Trägheit | 0,72 | 0,895 | 0,945 | 0,96 | 1,00 |
| mit J_e = 0,143 | **0,92** | 0,98 | 0,99 | 0,99 | 1,02 |

Gang 1 war nicht im Fit, wird aber trotzdem fast getroffen. Der Rest von ~8 % ist dort
die echte Traktions-/TCS-Grenze. Der 4450-N-Deckel und der frühere Bias-Faktor 0,92 sind damit
größtenteils eine Fehlzuschreibung derselben fehlenden Trägheit. Das passt auch zum Muster im
Docstring von `performance_simulation.py` (Verhältnis steigt von Gang 2 nach Gang 6).

Vorschau (nur Trägheit, kein Deckel; 1266 kg, wahre km/h): 0–50 3,10 s, 0–100 7,59 s,
**50–100 4,49 s** gegen real 4,50 s am 26.09. Die verbleibende Lücke ist allein der Launch
(schleifende Kupplung, Simulation startet bei ~0 min⁻¹).

**Status:** Befund, Modell noch NICHT umgestellt. Vorschlag: Deckel durch J_e ersetzen,
in Gang 1 zusätzlich eine Traktionsgrenze; Nutzerentscheid offen.

### Nachtrag 01.10.2026: Modell auf Drehträgheit umgebaut (Nutzerentscheid)

Umsetzung:
- `drivetrain_model_validation.py`: `ENGINE_INERTIA_KGM2 = 0.143` und `effective_mass(m, gear)`
  = m + J_e·(i_g·i_f/r)². Verwendet in `model_accel()` und im Pfad mit Steigungs-/Windkorrektur.
- `performance_simulation.py`: `accel()` teilt durch die effektive Masse. `f_max` begrenzt jetzt
  die **Reifenkraft** (m·a + Widerstände, ohne Motorträgheit). `TRACTION_MAX_FORCE_N = 6650`
  ersetzt 4450 N und den Sonderfall `TRACTION_MAX_FORCE_GEAR1_N`; der Wert greift praktisch nur
  in Gang 1. Szenario „bias-korrigiert“ entfällt. `EMPIRICAL_BIAS_FACTOR` bleibt nur für
  `top_speed_validation.py` stehen.
- `partial_load_model.py`: `force_to_accel()` mit effektiver Masse.
- `spreewaldring_racing_line_search.py` und JS in `spreewaldring_racing_line_editor.py`: gleiche
  Formel. Neuer Parameter `ENGINE_INERTIA_KGM2`; ältere Exporte ohne den Schlüssel rechnen mit 0.
- Neu: `scripts/test_performance_simulation.py` (Trägheit wächst mit der Übersetzung,
  Traktionsgrenze greift nur in Gang 1). Läuft OK, `test_spreewaldring_lap_simulation.py` OK.
- Nicht angefasst: `precise_vmax_validation_2026_09_12.py` (datiertes Einmal-Skript, Gang 6,
  Trägheit dort ~1 %).

**Validierung über alle 172 Volllast-Segmente** (`drivetrain_model_validation.py`, Handy- und
CAN-Logs, OBD-Geschwindigkeit, also eine andere Datenbasis als der Fit), gemessen/Modell:

| Gang | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|
| vorher flach | 0,89 | 0,93 | 0,97 | 0,98 | 1,12 |
| **nachher flach** | **0,98** | **0,97** | **0,99** | **1,00** | 1,13 |
| vorher steigungs-/windkorrigiert | 0,89 | 0,94 | 0,96 | 0,97 | 1,09 |
| **nachher korrigiert** | **0,98** | **0,99** | **0,99** | **0,98** | 1,10 |

Der Gesamtmedian liegt bei 1,02 (vorher 1,00); das kommt allein vom 6. Gang (68 von 172
Segmenten), dort liegt die Messung über dem Modell. Das ist ein eigener offener Punkt, die
Trägheit macht dort nur ~1 % aus.

**Teillast-Validierung** (`partial_load_model.py`, 3979 Segmente, Handy-Logs): Mit dem direkt
gemessenen Motormoment-Kanal sinkt der RMSE von 0,214 auf 0,207 m/s² (Bias −0,010 → −0,004,
Korrelation 0,80 → 0,82). Mit dem Kennfeld sinkt er von 0,362 auf 0,339 m/s². Das ist eine
unabhängige Bestätigung, denn dieser Kanal misst das Moment direkt statt es aus der Volllastkurve
anzunehmen.

**Simulation** (1181 kg, VS-Skala): raw 0–100 6,82 s / 0–200 26,54 s; traktionsbegrenzt 6,91 s /
26,63 s. Mit realer Masse in wahren km/h, 50–100: 4,49 s gerechnet gegen 4,50 s am 26.09.

**Rundenzeiten** `spreewaldring_lap_simulation.py` (vorher 4450 N ohne Trägheit → jetzt):
μ=1,0 110,52 → 107,21 s; μ=1,3 99,54 → 96,41 s; μ=1,0 Kraftkreis 114,01 → 111,21 s;
μ=1,3 Kraftkreis 102,21 → 99,54 s; gemessener Kraftkreis 108,18 → 105,62 s.

## Reifenwechsel 01.10.2026: Nankang NS-R2 ausgemustert, Hankook-Winterreifen montiert

**Nutzerangabe 01.10.2026:** Heute sind wir zum letzten Mal mit den **Nankang NS-R2 205/40 R17** gefahren.
Alle vier Reifen haben **Risse an der inneren Flanke**. Montiert sind jetzt **Hankook-Winterreifen 195/50 R16**.
**Nachtrag gleicher Tag (Nutzerangabe):** **Hankook Winter i\*cept RS3 W462, 195/50 R16 88H, DOT 1024**
(KW 10/2024, gut 2,5 Jahre alt). Der Satz ist **an der Verschleißgrenze** und muss erneuert werden, ist also nur
eine Übergangslösung. **Alle vier Räder haben TPMS-Sensoren.** Noch offen: Felgen (Gewicht) und Luftdruck.
Tragfähigkeit 88 = 560 kg pro Reifen, Geschwindigkeitsindex **H = 210 km/h**. In den Logs stehen Vmax-Plateaus bis
236 km/h (08.08.) und ein Pull bis 175 km/h (heute). Mit diesem Satz liegt das über der Freigabe. Für Winterreifen mit niedrigerem
Index verlangt §36 StVZO einen Hinweisaufkleber im Sichtfeld. Für die Auswertung heißt das: Vmax-/Pull-Logs über 210 km/h
sind mit diesen Reifen nicht zu erwarten, und Kurvendaten spiegeln einen abgefahrenen Winterreifen wider (wenig Profil),
nicht einen Winterreifen allgemein.

- **Letzter Log auf NS-R2:** `candump-2026-10-01_142300` (Ende ≈ 14:29:37). Davor am selben Tag `candump-2026-10-01_135820`.
  Ab dem nächsten Log fährt das Auto auf den neuen Reifen. Analysen über mehrere Fahrten hinweg (Kurven-Bestwerte
  `corner_peak_best`, Schalt-Bestzeiten, Coastdown, Traktionsgrenze 6650 N, Teillast-/Volllastfits) mischen sonst beide
  Reifensätze. Neue Logs also nach Reifensatz trennen oder getrennt auswerten.
- **Geometrie:** 195/50 R16 → Flanke 97,5 mm, Radius 0,3007 m statt 0,2979 m (**+0,94 %**). Gleiche Felge bei
  geringerer Breite bedeutet auch leicht anderes Rad-Trägheitsmoment und andere Radmasse (Felgen unbekannt).
- **Was gleich bleibt:** `VehicleSpeed` rechnet das Steuergerät aus der Raddrehzahl mit fest eingestelltem Umfang.
  Drehzahl/`VehicleSpeed` pro Gang (Ganginferenz, r_dyn = 0,2985 m im ECU-Rahmen) bleibt damit unverändert.
- **Erwartung, an den nächsten Logs zu prüfen:** Das Mehranzeigen von `VehicleSpeed` gegenüber GPS (bisher +2,9 %,
  GPS/VS = 0,971) sollte auf etwa **+1,9 %** sinken (GPS/VS ≈ 0,980). Winterreifen wachsen bei Tempo und tragen anders
  ab, also nur als Größenordnung zu verstehen.
- **Grip:** Die μ-Bandbreite 1,0–1,3 (Literatur Semi-Slick, `TIRE_MU_RANGE` in `spreewaldring_lap_simulation.py`/
  `spreewaldring_track.py`) gilt nicht für Winterreifen. Erwartbar sind deutlich niedrigere Querbeschleunigungen
  (trocken grob 0,8–0,95 g, ohne eigene Messung) und ein höherer Rollwiderstand (Crr). Die Rundenzeit-Simulation und die
  Kurvenmodelle sind an den NS-R2 kalibriert. Nichts davon ist angepasst, die Zahlen bleiben als NS-R2-Stand gültig.
- **TPMS:** Die Winterräder haben eigene Sensoren (Nutzerangabe). Prüfen, ob `TirePressure_CAN_Tire1-4` weiter Werte liefert
  und die Zuordnung FL/FR/RL/RR noch stimmt.
- **Zweck des Satzes (Nutzerangabe):** Diese Reifen sind nur dafür da, durch den Winter zu kommen. Mit ihnen werden
  **keine Bestzeiten** gerechnet: keine Rundenzeit-/Ideallinien-Simulation, keine Grip-/μ-Kalibrierung. Die
  automatischen Bestwert-Tracker der Pipeline (Kurven-Peaks, Schaltzeiten) laufen unverändert weiter. Winterreifen-Logs
  werden die NS-R2-Kurvenwerte kaum übertreffen. Schaltzeiten hängen vom Fahrer ab, nicht vom Reifen.

## Pipeline-Absturz 02.10.2026: Masse jetzt aus CAN statt aus der Handy-.dlg

**Was passiert ist:** Der Tageslauf am 02.10. brach in `compute_mass()` ab (`no such table:
PidDataEntry`). In `data/raw/` lag eine leere `candump-2026-10-01_142300.dlg` (0 Byte). Sie entstand
am 01.10. um 20:13 bei der Pull-Analyse: Claude rief `compute_mass('candump-2026-10-01_142300')` von
Hand auf, um die Masse einer CAN-Fahrt zu bekommen. Die Funktion las aber nur den FLI-Kanal einer
Handy-`.dlg`, und `sqlite3.connect()` legt eine fehlende Datei stillschweigend leer an. Der nächste Lauf
hielt die leere Datei für ein neues Handy-Log. Weil der Lauf abbrach, wären die drei frisch geladenen
CAN-Logs vom 02.10. nie ausgewertet worden. Sie sind von Hand nachgeholt.

**Der eigentliche Fehler:** Die Masse hing noch an der `.dlg`, obwohl das Handy FuelLevel% seit dem
26.09. nicht mehr abfragt und der Tankstand aus CAN `Fuel_Tank` (0x09E) kommt. Seit dem 27.09. bekam
keine Fahrt mehr automatisch eine Masse: Die `.dlg` vom 27.09. ohne FLI ergab `None`, und reine
CAN-Fahrten liefen gar nicht durch den Masse-Schritt.

**Änderungen:**
- `compute_mass()` rechnet nur noch mit CAN-Daten: Tank aus dem Median von `FuelTank_CAN_raw` im
  Datalake (ohne die 0-Initwerte, der Geber schwappt um ±3 roh), Liter = 3,0 + 1,10 · roh, dazu der
  Beifahrer anteilig nach 0x340. Der Schritt läuft für neue CAN-Logs nach `build_datalake`. Der
  FLI-/.dlg-Pfad und `_find_matching_can_log()` sind entfernt.
- Masse für 22 CAN-Fahrten vom 27.09. bis 02.10. nachgetragen, z. B. `candump-2026-10-01_142300`
  1247,1 kg (Tank ~22,1 l, Beifahrer 95 %). Die Handrechnung bei der Pull-Analyse kam mit roh 19 auf
  ~1252 kg.
- Alle Skripte öffnen `.dlg` nur noch lesend (`mode=ro`). Ein falscher Pfad gibt einen Fehler, statt
  eine leere Datei anzulegen.
- Die Pipeline wertet leere `.dlg` nicht als neues Log. Ein Fehler beim Masse-Schritt landet als
  `script_error` im Report, statt den Lauf abzubrechen.
- Neue CAN-Logs werden bis zum fertigen Report in `data/pending_can_logs.json` vorgemerkt. Nach einem
  Absturz holt der nächste Lauf sie automatisch nach.

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-10-02)

- `candump-2026-10-02_151343`, Masse=1212.5kg (Tank ~19.3 l (CAN Fuel_Tank Median 14.8 roh), Beifahrer 52% der Fahrt (0x340))
- `candump-2026-10-02_161029`, Masse=1246.9kg (Tank ~17.3 l (CAN Fuel_Tank Median 13.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-02_171213`, Masse=1248.2kg (Tank ~19.1 l (CAN Fuel_Tank Median 14.6 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.02 weicht um mehr als 0.05 vom Referenzwert 0.94 ab (n=9).

## CAN als führende Quelle in der Pipeline (2026-10-02)

**Anlass (Nutzer):** CAN-Logs sollen die führenden Größen liefern, sie sind präziser als die
`.dlg`. Bestandsaufnahme: Fast alle Modellprüfungen liefen nur bei neuer `.dlg` und fragten feste
OBD-Kanalnamen ab (`TM_GEST`, `CPP_PER_MZ`, `BFP_PRE_MZ`, `STEER_ANGL_EPS`, `Lager`). Seit dem 27.09.
kommt keine `.dlg` mehr, also blieben alle CAN-Fahrten ungeprüft. Beispiel: Der Pull 0–175 vom 01.10.
ergab in der Volllastprüfung 0 Segmente.

**Kanalauflösung `scripts/datalake_channels.py`:** Eine zentrale `load_channel()` ersetzt die Kopien in
`drivetrain_model_validation` (von dort importieren `top_speed_validation`/`partial_load_model`),
`coastdown_analysis` und `steering_*`. Zuerst kommt der CAN-Kanal in OBD-Einheit, dann der OBD-Kanal.
Die Umrechnungen sind an 26 Fahrten mit Handy und Pi gleichzeitig geprüft (1-Hz-Mediane):

| Angefragt | CAN-Quelle | Paarvergleich |
|---|---|---|
| `TM_GEST` | `MT_Gear_Status` | gleiche Codierung, 86 % exakt gleich (Rest sind Schaltmomente), r=0,947 |
| `CPP_PER_MZ` (%) | 0,5 · `ClutchPosition_CAN_raw` | Paarfit 0,48·roh+1,0, r=0,959 (exakte Skala 0,5 laut 29.09.) |
| `BFP_PRE_MZ` (kPa) | 100 · `BrakePressure_CAN` (bar) | Paarfit 97·bar+10, r=0,979 |
| `STEER_ANGL_EPS` | `SteeringAngle_CAN` | Paarfit 0,96, r=0,890 (1-s-Versatz; am 13.09. r=0,999) |
| `Lager` | aus Breite/Länge berechnet | – |

`VehicleSpeed` ist identisch (r=1,000, Steigung 0,9995). `APP`/`EngineRPM` haben in beiden Quellen
denselben Namen und dieselbe Skala. **Ohne CAN-Gegenstück:** `ETC_ACT` (Grad) – `ThrottlePosition_CAN`
ist eine andere Größe in %, und keine Fahrt hat beide. `AFR_MZ` ist gemessenes Lambda,
`LambdaCommanded_CAN` der Sollwert (r=0,74). Deshalb bleibt das Teillastkennfeld (ETC × Drehzahl)
Handy-basiert, und `ActualEnginePercentTorque` aus CAN kommt bewusst noch nicht in den Datalake: Ohne
ETC hätte er keinen Nutzer.

**Doppelzählung:** Liefen Handy und Pi gleichzeitig, steht die Fahrt zweimal im Datalake. `load_channel`
verwirft deshalb bei dlg-Logs Samples in Zeiten, die ein CAN-Log abdeckt, aber nur, wenn das CAN-Log
denselben Kanal selbst hat. Kanäle ohne CAN-Gegenstück bleiben also erhalten. Probe: Alle 25 dlg, die
ein CAN-Log als GPS-Quelle nutzt, werden als abgedeckt erkannt (meist 94–100 %), was die UTC-Deutung
von dlg-`start_time_local` bestätigt. Ein kleiner Kanal-Cache je Prozess (32 Einträge) senkte die
Laufzeit der Volllastprüfung von 26 auf 17 min: `segment_grade()` lud GPS je Segment neu, jede
Abfrage ein Vollscan über 250 Mio. Zeilen.

**Ergebnisse nach Neuberechnung:**
- **Volllast/Antrieb:** 373 statt 172 Segmente (216 CAN, 157 Handy, 15 doppelte entfallen).
  Gemessen/Modell CAN 0,99, Handy 1,02. Je Gang deckungsgleich: 3: 0,97/0,97, 4: 0,99/0,99,
  5: 0,99/1,01, 6: 1,10/1,13 (Gang 6 nahe Vmax wie bekannt unsicher), 1: 0,75 (Traktion, 8 Segmente,
  nur CAN). Der Referenzwert in `pipeline_checks` war noch 0,94 aus der Zeit des Bias-Faktors und
  meldete jede Fahrt als Abweichung (so auch im Lauf oben). Jetzt 1,00.
- **Gang 6/Vmax:** 130 statt 104 Segmente (28 CAN). RMSE bias-korr. CAN 0,198 vs. Handy 0,182 m/s².
- **Ausrollen:** In allen CAN-Fahrten gibt es keine Neutral-Ausrollphase mit losgelassener Kupplung
  (insgesamt 10 s, längster Abschnitt 0,9 s). „Neutral“ tritt dort fast nur beim Schalten mit
  getretener Kupplung auf. Die 14 Ereignisse bleiben unverändert.
- **Lenkmodell, neu kalibriert:** Kalibrierpunkte jetzt CAN-Kurven (`can_corner_event_analysis`,
  ≥ 11 km/h), Referenz-Gierrate direkt `YawRate_CAN`. Rangierkurven < 11 km/h mit Volleinschlag
  verfälschten den ersten Fit: Rückwärts kehrt sich das Vorzeichen der Gierrate um, `VehicleSpeed`
  hat kein Vorzeichen.

  | Basis | n | k1 | k2 | R² | LOO-RMSE |
  |---|---:|---:|---:|---:|---:|
  | Handy (bisher) | 315 | 0,02355 | −4,1e−5 | 0,941 | 3,40 °/s |
  | Handy allein, heute | 263 | 0,02347 | −4,0e−5 | 0,941 | 3,70 °/s |
  | **CAN allein (neu)** | **1570** | **0,020555** | **+2,72e−5** | **0,990** | **1,20 °/s** |

  Der Gain **steigt** mit dem Lenkwinkel (tan des Radeinschlags). Der „sättigende Gain“ vom 07.09.
  war ein Artefakt der Handy-Referenz (1-Hz-GPS-Kurs + verrauschtes Gyro unterschätzen enge, langsame
  Kurven). Gemischt würden sich beide Quellen widersprechen, deshalb sind Handy-Kurven nur noch
  Rückfall (< 50 CAN-Punkte). `data/steering_model_reference.json` ist auf den neuen Stand gesetzt,
  die Konstanten in `spreewaldring_racing_line_editor.py` und `spreewaldring_natural_throttle_check.py`
  sind nachgezogen.
- **Bremsereignisse aus CAN (`can_brake_event_analysis.py`, neu):** > 3 bar, Tempoabfall ≥ 3 km/h.
  1028 Bremsungen aus 61 Fahrten (`09-11_200735` hat keine Bremsdaten). Die Verzögerung aus
  `LongitudinalAcc_CAN` gegen die aus dem Tempoabfall: r=0,964, Verhältnis 0,99. Mittlere Verzögerung
  p50/p95 0,15/0,29 g, ABS-Bremsungen 0,69–0,79 g (15.09. 171047 t=1962 s, 26.09. 120235
  t=811/821 s, 01.10. 142300 t=203 s aus 176 km/h). **Offen:** `BRAKE_CAP_G=0,4772` der
  Rundenzeit-Simulation stammt aus Handy/OBD-Daten und liegt deutlich darunter. Nicht automatisch
  übernommen (Reifenwechsel 01.10.).
- **Schwingungen aus CAN (`can_vibration_analysis.py`, neu):** ordnungsbezogen nach dem Befund vom
  28.09., Raddrehfrequenz = VehicleSpeed/(2π·0,2985 m). Das ist unabhängig vom Reifensatz, weil
  VehicleSpeed mit festem Umfang gerechnet wird. 4-s-Fenster bei konstanter Fahrt, Spitze 4–30 Hz,
  Amplitude der 1. Radordnung in mg je Tempoband. Neue Winterreifen 02.10. (151343): Längs-Spitze
  liegt auf der Radordnung (Median 1,00), 6–8 mg bei 100–200 km/h. Hinweis: Die letzte NS-R2-Fahrt
  (01.10. 142300, Flankenrisse) zeigt die Spitze bei der doppelten Raddrehfrequenz (Median 2,0 quer
  und längs), aber nur 20 Fenster bei 40–70 km/h.
- **Report:** Kernzahlen erscheinen jetzt auch für reine CAN-Läufe (Kurven, Bremsungen, Radordnung,
  Volllast, Lenkmodell). Behoben: Das Volllastverhältnis im Report schnitt die Log-ID mit `[:-4]`
  ab, obwohl das Feld keine `.dlg`-Endung hat. Neue Logs fanden dadurch nie ihre Zahlen.

**Ende-zu-Ende geprüft:** Die drei CAN-Logs vom 02.10. waren nach dem Absturz ohne Report geblieben.
Ich habe sie über `data/pending_can_logs.json` erneut eingereiht und die Pipeline regulär laufen
lassen: Exitcode 0, Report vollständig, die Vormerkung danach gelöscht.
**Laufzeit 43 min** (Volllast 17, Vmax ~11, Rest Datalake/Lenkung/Ausrollen). Das ist der neue
Normalfall für jeden Lauf mit CAN-Logs, weil Volllast- und Vmax-Prüfung immer alle 173 Logs neu
rechnen. Möglicher nächster Schritt: Ergebnisse je Log nach Fingerabdruck cachen.

## Drosselklappe/Moment aus CAN, Bremsdeckel NS-R2, Pipeline inkrementell (2026-10-02)

**Drosselklappe aus CAN (Nutzerhinweis: 100 % auf 86° und 0 % auf den kleinsten Winkel skalieren).**
Mit den Endpunkten geschlossen (TP-Minimum 9,80 % ↔ ETC-Minimum 0,18°) und offen (je p99,9:
91,87 % ↔ 86,63°) ergibt sich **ETC [°] = 1,0534 · (TP [%] − 9,80) + 0,18**. Gegenprobe ohne gemeinsame
Fahrt über das Gaspedal: Mediane je Bin (APP 5 %, Drehzahl 500/min), ETC aus Handy-Logs, TP aus CAN-Logs.
Ergebnis über 125 Bins: ETC = 1,022 · TP − 10,2, r=0,97. Im Mittelbereich: Endpunktformel 12,5°/21,6°,
gemessen 12,6°/22,8°. Die Formel steht in `datalake_channels.SOURCES["ETC_ACT"]`.

**Moment aus CAN.** Der Broadcast 0x167 `ActualEnginePercentTorque` (50 Hz, am 15.09. gegen PID 0x62 mit
R² 0,96 bestätigt) kommt jetzt als `ActualEnginePercentTorque_CAN` in den Datalake (CAN-Schema 10, einmal
alle CAN-Logs neu eingelesen, 12 min). Paarvergleich mit dem Handy-Moment: r=0,918 bei 1-s-Medianen.
**Teillastkennfeld** (`partial_load_model.py`) jetzt aus Handy- und CAN-Fahrten: 71 Logs, 153.485 Punkte,
312 Bins. Je Log höchstens 2 Punkte/s, sonst dominierten 50-Hz-CAN-Fahrten allein über die Abtastrate.
Kreuzvalidierung je Log: CAN 7,3 Prozentpunkte (31 Logs), Handy 6,7 (40 Logs), Bias +1,0/+0,9. Das bestätigt
die TP→ETC-Umrechnung. Physikalische Validierung: 5656 statt 3979 Segmente, Korrelation 0,65 statt 0,61,
RMSE 0,312 statt 0,339 m/s².

**Bremsdeckel auf NS-R2 (Nutzerentscheid: die performanteren Semis, Winterreifen bleiben vermutlich
dahinter zurück).** `BRAKE_CAP_G` 0,4772 → **0,762 g**. Das ist die härteste ABS-Bremsung ≥ 1,5 s der
NS-R2-Fahrten (15.09. 171047, t=1962 s, 112→57 km/h, Tempoabfall 0,762 g, IMU 0,79 g). Das formale Maximum
0,802 g ist ein 0,78-s-Ereignis bei 45 km/h, als Dauerwert für Bremszonen zu kurz.
`spreewaldring_braking_model_comparison.py` liest jetzt die CAN-Bremsereignisse (NS-R2 bis
`candump-2026-10-01_142300`). Rundenzeit bei μ=1,0: theoretisch 102,73 s, mit 0,762 g 103,00 s (+0,27 s);
p50 0,146 g +11,08 s, p95 0,292 g +3,83 s. Mit 0,477 g waren es ~+2 s.

**Pipeline inkrementell (Nutzer: neue Logs sollen die Modelle verbessern/validieren, nicht jedes Mal alle
neu gerechnet werden).** Gemessen hatten volle Neuberechnungen in Volllast (17 min), Vmax (10), Teillast
(8), Traktionskreis (4), Lenk-Nullpunkt (3), Lenkmodell (2,5) und Schalt-/Kupplungsskripten (1,5).
`scripts/per_log_cache.py` speichert das Ergebnis je Log unter `data/cache/<schritt>/<log>.pkl`. Ein Log wird
nur neu gerechnet, wenn sich eines davon ändert:
- das Log selbst (Fingerabdruck + Schema-Version),
- die Code-Dateien, von denen es abhängt,
- die CAN-Abdeckung (bei Handy-Logs),
- log-spezifische Eingaben: Masse, Kurvenliste, Lenk-Nullpunkt, die Kachel-Inventur der Höhendaten
  (neue Kachel → neu rechnen), beim Lenkmodell k auf 3 signifikante Stellen.

Die Zusammenfassung über alle Logs bleibt global und ist billig. Der Traktionskreis setzt sich exakt aus
Teilergebnissen je Log zusammen (Maxima, Hüllen-Maximum je Winkel-Bin, Summe der 2D-Histogramme). Der Plot ist
deshalb jetzt eine Dichtekarte statt Millionen Einzelpunkte. Höhenmodell und OSM-Geometrie werden nur noch
geladen, wenn ein Log neu gerechnet werden muss.

Zeiten (alle Modellschritte zusammen): kalt ~47 min (einmalig gefüllt), warm 72 s, mit einem wirklich neuen
48-min-Log 82 s. Kalt- und Warmlauf liefern identische Ergebnisse; es entfallen nur Hinweis-Ausgaben, die
während der Berechnung gedruckt werden. Ganzer Pipeline-Lauf für die drei Logs vom 02.10.: **2 min statt
43 min**, die falsche Volllast-Warnung ist weg (Referenz 1,00). Ausrollanalyse und die CAN-Einzelauswertungen
(Kurven/Bremsen/Schwingung) liefen schon nur für neue Logs. Der Datalake-Aufbau war bereits inkrementell.
**Einschränkung:** Gescheiterte Windabfragen hält schon der bestehende Wind-Cache dauerhaft als „kein Wind“
fest (`fetch_wind_day`). Der Ergebnis-Cache übernimmt das, verschlimmert es aber nicht. Komplett neu rechnen:
`data/cache/` löschen.

## Lenk-Nullpunkt nur noch für Handy-Logs (2026-10-02)

Nutzerfrage: Brauchen CAN-Logs den Lenk-Nullpunkt noch? Nein. `steering_zero_offset.py` (Methode:
OSM-Geradeausfahrt) ergab über 38 CAN-Fahrten einen Offset von Median 0,00°, p90 |0,50°|, max 0,70°. Das ist
Methodenrauschen. Auf dem Handy-Kanal `STEER_ANGL_EPS` lagen die Offsets bei Median 4,1° und bis 156°.
`logs_with_steering()` im Offset-Skript nimmt deshalb nur noch Handy-Logs, und die Pipeline ruft das Skript nur
bei neuer `.dlg` auf. CAN-Fahrten laufen im Lenkmodell mit Offset 0. Neukalibrierung unverändert: k1 0,020554
(vorher 0,020555), k2 2,72e−5, R² 0,990, LOO 1,20°/s, 1570 Punkte. Spart je Lauf den OSM-Abgleich, und
CAN-Fahrten hängen nicht mehr an der OSM-Straßengeometrie.

## Automatischer Lauf: 10 neue CAN-Logs uebernommen (2026-10-10)

- `candump-2026-10-04_092939`, Masse=1205.1kg (Tank ~13.6 l (CAN Fuel_Tank Median 9.6 roh), Beifahrer 48% der Fahrt (0x340))
- `candump-2026-10-04_110018`, Masse=1190.9kg (Tank ~42.8 l (CAN Fuel_Tank Median 36.2 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-04_115505`, Masse=1265.9kg (Tank ~42.8 l (CAN Fuel_Tank Median 36.2 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-04_125513`, Masse=1260.8kg (Tank ~36.0 l (CAN Fuel_Tank Median 30.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-04_142137`, Masse=1253.4kg (Tank ~26.1 l (CAN Fuel_Tank Median 21.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-04_160116`, Masse=1176.1kg (Tank ~23.0 l (CAN Fuel_Tank Median 18.2 roh), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-10-10_104315`, Masse=1249.7kg (Tank ~21.0 l (CAN Fuel_Tank Median 16.4 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-10_110130`, Masse=1265.1kg (Tank ~41.7 l (CAN Fuel_Tank Median 35.2 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-10_121411`, Masse=1258.4kg (Tank ~32.7 l (CAN Fuel_Tank Median 27.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-10_133226`, Masse=1250.7kg (Tank ~22.4 l (CAN Fuel_Tank Median 17.6 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.09 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=81).
- dgm_gap: candump-2026-10-04_142137 t=1768-1774s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_121411 t=1796-1801s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_121411 t=2345-2360s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_121411 t=2384-2396s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_121411 t=3528-3541s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=29-42s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=3216-3224s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=3236-3242s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=3332-3340s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=3641-3651s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=3760-3771s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=3865-3875s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-10_133226 t=4077-4083s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- shift_record: Neue Bestzeit 2 -> 3 (upshift): 0.64s (vorher 0.96s), candump-2026-10-10_133226 @ t=4376.5s.
- shift_record: Neue Bestzeit 4 -> 5 (upshift): 0.94s (vorher 0.96s), candump-2026-10-10_133226 @ t=617.4s.
- shift_record: Neue Bestzeit 5 -> 6 (upshift): 0.28s (vorher 0.98s), candump-2026-10-10_133226 @ t=2791.6s.
- shift_record: Neue Bestzeit 5 -> 4 (downshift): 0.30s (vorher 0.98s), candump-2026-10-04_092939 @ t=2536.9s.
- shift_record: Neue Bestzeit 2 -> 1 (downshift): 2.90s (erste Messung), candump-2026-10-10_121411 @ t=2756.9s.

## Erste Winterreifen-Fahrten: Prüfung der Erwartungen vom Reifenwechsel (2026-10-10)

Ausgewertet sind die Fahrten vom 02., 04. und 10.10. auf Hankook W462 195/50 R16.

- **VehicleSpeed gegen GPS:** GPS/VS liegt bei 0,972–0,975 (04.10., 5 Logs mit GPS). Auf NS-R2 waren es
  0,967–0,974 (Median ~0,971). Erwartet war ~0,980 (+0,94 % geometrischer Radius). Die Überlesung sinkt also nur
  um ~0,3 Prozentpunkte. Plausible Erklärung: Der Satz ist an der Verschleißgrenze, und ~4 mm weniger Profil
  kosten etwa 1,3 % Radius. Damit ist der Abrollradius praktisch so groß wie beim NS-R2, der 2,9-%-Rahmen gilt
  weiter. Die Fahrten vom 10.10. haben kein GPS (keine GPX).
- **TPMS:** Die Sensoren der Winterräder liefern über `TirePressure_CAN_Tire1-4` (heiß 2,17–2,31 bar, 30–40 °C).
  Auffällig: Jetzt hat Tire3 den höchsten Druck und die höchste Temperatur, auf NS-R2 war es Tire4. Ob die
  Zuordnung FL/FR/RL/RR für die neuen Sensoren noch stimmt, ist ungeprüft (Fahrzeugtest nötig).
- **Volllast-Warnung `drivetrain_ratio` 1,09:** Die Abweichung kommt aus dem Gangmix. 42 der 81 Segmente sind
  Gang 6 (Winter 1,14, NS-R2 1,11, nahe Vmax ohnehin unsicher). Gang 2–5 auf Winterreifen: 0,99/1,00/1,01/1,02.
  Das Modell ist damit nicht verschoben.
- **Bremsung 0,81 g (`133226`, t=1308 s, aus 173 km/h):** Das ist nur die Spitze. Mittel 0,33 g, aus dem
  Geschwindigkeitsabbau 0,34 g, ohne ABS, 47 bar. Kein Gripwert.
- **`unmapped_channels`:** Die Meldung ist seit Wochen wortgleich (110238 Werte, alte Handy-Spalten). Sie kommt
  nicht aus den neuen Logs.
- Die Schaltrekorde 5→6/5→4 sind Artefakte von CAN-Datenlücken, siehe `logs/can-bus-status.md`
  „Datenlücken im candump seit 02.10.2026“.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-10-15)

- `candump-2026-10-15_084956`, Masse=1170.2kg (Tank ~15.1 l (CAN Fuel_Tank Median 11.0 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-15_093151`, Masse=1171.1kg (Tank ~16.2 l (CAN Fuel_Tank Median 12.0 roh), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 0.95 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=1).
- shift_record: Neue Bestzeit 3 -> 4 (upshift): 0.16s (vorher 0.94s), candump-2026-10-15_093151 @ t=0.0s.

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-10-16)

- `candump-2026-10-16_181006`, Masse=1244.1kg (Tank ~13.6 l (CAN Fuel_Tank Median 9.6 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-16_183204`, Masse=1169.8kg (Tank ~14.4 l (CAN Fuel_Tank Median 10.4 roh), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-10-16_183252`, Masse=1243.4kg (Tank ~12.7 l (CAN Fuel_Tank Median 8.8 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.11 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=8).

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-10-26)

- `candump-2026-10-26_080634`, Masse=1166.3kg (Tank ~9.8 l (CAN Fuel_Tank Median 6.2 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-26_151415`, Masse=1166.0kg (Tank ~9.4 l (CAN Fuel_Tank Median 5.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-26_153332`, Masse=1190.9kg (Tank ~42.8 l (CAN Fuel_Tank Median 36.2 roh), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.06 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=9).
- dgm_gap: candump-2026-10-26_080634 t=534-544s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-10-26_080634 t=581-588s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- shift_record: Neue Bestzeit 4 -> 3 (downshift): 1.10s (vorher 1.12s), candump-2026-10-26_153332 @ t=301.6s.

## Automatischer Lauf: 9 neue CAN-Logs uebernommen (2026-10-29)

- `candump-2026-10-27_075726`, Masse=1189.1kg (Tank ~40.4 l (CAN Fuel_Tank Median 34.0 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-27_151224`, Masse=1199.9kg (Tank ~38.6 l (CAN Fuel_Tank Median 32.4 roh), Beifahrer 16% der Fahrt (0x340))
- `candump-2026-10-27_162055`, Masse=1186.3kg (Tank ~36.7 l (CAN Fuel_Tank Median 30.6 roh), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-10-27_163404`, Masse=1260.7kg (Tank ~35.8 l (CAN Fuel_Tank Median 29.8 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-27_165433`, Masse=1260.7kg (Tank ~35.8 l (CAN Fuel_Tank Median 29.8 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-28_074010`, Masse=1184.0kg (Tank ~33.6 l (CAN Fuel_Tank Median 27.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-28_162846`, Masse=1183.4kg (Tank ~32.7 l (CAN Fuel_Tank Median 27.0 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-29_082704`, Masse=1180.9kg (Tank ~29.4 l (CAN Fuel_Tank Median 24.0 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-10-29_103615`, Masse=1182.4kg (Tank ~31.4 l (CAN Fuel_Tank Median 25.8 roh), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 2 -> 3 (upshift): 0.88s (vorher 0.96s), candump-2026-10-27_075726 @ t=1320.1s.
- shift_record: Neue Bestzeit 5 -> 4 (downshift): 0.86s (vorher 0.98s), candump-2026-10-27_075726 @ t=1440.5s.
- script_error: .venv/bin/python scripts/drivetrain_model_validation.py: exit code 1: le = load_thueringen_tile(e_km, n_km)
  File "/home/manuel/claude/scripts/elevation_model.py", line 512, in load_thueringen_tile
    with zipfile.ZipFile(zpath) as zf:
         ~~~~~~~~~~~~~~~^^^^^^^
  File "/usr/lib/python3.14/zipfile/__init__.py", line 1471, in __init__
    self._RealGetContents()
    ~~~~~~~~~~~~~~~~~~~~~^^
  File "/usr/lib/python3.14/zipfile/__init__.py", line 1538, in _RealGetContents
    raise BadZipFile("File is not a zip file")
zipfile.BadZipFile: File is not a zip file

- script_error: .venv/bin/python scripts/top_speed_validation.py: exit code 1: le = load_thueringen_tile(e_km, n_km)
  File "/home/manuel/claude/scripts/elevation_model.py", line 512, in load_thueringen_tile
    with zipfile.ZipFile(zpath) as zf:
         ~~~~~~~~~~~~~~~^^^^^^^
  File "/usr/lib/python3.14/zipfile/__init__.py", line 1471, in __init__
    self._RealGetContents()
    ~~~~~~~~~~~~~~~~~~~~~^^
  File "/usr/lib/python3.14/zipfile/__init__.py", line 1538, in _RealGetContents
    raise BadZipFile("File is not a zip file")
zipfile.BadZipFile: File is not a zip file


## Fix: Thueringen-DGM-Kacheln als HTML gecacht (2026-10-29)

Ursache der beiden `script_error` oben (`drivetrain_model_validation.py`,
`top_speed_validation.py`, `BadZipFile`): das Geoportal Thueringen antwortet
auf fehlende Kacheln mit einer 404-Seite und waehrend Wartung mit einer
"Serviceinformation"-Seite ("Dienst ... noch nicht verfuegbar"), beide mit
HTTP 200. `_download_if_missing()` speicherte diese HTML-Seiten als `.zip`.
Betroffen: `707_5669`, `799_5842` (heute 18:5x, Wartungsseite) sowie die
alten `679_5521`/`679_5522` (30.08., 404-Seite, bisher nie gelesen).

Fix in `scripts/elevation_model.py`: HTML-Antworten (erstes Byte `<`) gelten
als Download-Fehler (-> Kachel `None`, also Luecke statt Absturz), bereits so
gecachte Dateien werden beim naechsten Zugriff verworfen und neu versucht.
Die 4 kaputten Dateien sind entfernt. Beide Skripte laufen wieder (Exit 0).

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-10-30)

- `candump-2026-10-30_162447`, Masse=1254.9kg (Tank ~28.1 l (CAN Fuel_Tank Median 22.8 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-30_164517`, Masse=1254.1kg (Tank ~27.0 l (CAN Fuel_Tank Median 21.8 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-30_173217`, Masse=1254.8kg (Tank ~27.9 l (CAN Fuel_Tank Median 22.6 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.06 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=8).
- dgm_gap: candump-2026-10-30_162447 t=545-559s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).

## Pipeline-Laufzeit: Datalake-Abfragen lasen immer die ganze Tabelle (2026-10-30)

Anlass: der Lauf vom 30.10. (3 neue CAN-Logs) brauchte ~67 min. Zeitlinie aus den
Datei-Zeitstempeln: CAN-Dekodierung 4 min, build_datalake 1,5 min, Masse 38 s,
Schalt-/Kurven-/Bremsskripte 2,5 min - und **58 min** fuer partial_load_model (27),
drivetrain_model_validation (18,5) und top_speed_validation (12). Die drei rechneten
alle 204 Logs neu, weil Commit 5b82746 (29.10.) `elevation_model.py` geaendert hatte,
das in MODEL_CACHE_DEPS steht - der Ergebnis-Cache je Log (per_log_cache.py) verfaellt
bei jeder Aenderung an einer dieser Dateien komplett. Das ist so gewollt; das eigentliche
Problem war, wie teuer ein Log zu rechnen ist.

**Ursache 1 - jede Kanalabfrage ein Vollscan:** `WHERE log_id = ? AND channel = ?`
dauerte 0,9 s Wandzeit / 6,9 s CPU (alle 8 Kerne), auch bei 0 Treffern. DuckDB fuehrt
Min/Max je Zeilenblock fuer Text nur ueber die ersten 8 Zeichen - "candump-" ist bei
allen CAN-Logs gleich, "2026-09-" bei allen Handy-Logs eines Monats. Kein Block liess
sich ueberspringen, jede Abfrage las alle 395 Mio. Zeilen. (Der Kanal-Cache in
datalake_channels.py vom 02.10. hatte nur das Symptom gedaempft.)
Fix: neue Spalte `measurements.log_key BIGINT` = 56-bit-SHA-256 der log_id
(`datalake_channels.log_key()`). Die Zeilen eines Logs liegen zusammenhaengend (geprueft:
alle 204 Logs), Integer-Min/Max greifen voll -> `WHERE log_key = ? AND log_id = ?`
(log_id bleibt als Kollisionsschutz). Abfrage 0,9 s -> 0,03 s.
Umgestellt: `datalake_channels._query/_can_has`, die eigenen Abfragen in
shift_time_analysis, shift_traction_gap_analysis, clutch_ride_detection,
can_traction_circle, can_corner_event_analysis und run_daily_pipeline.compute_mass.
build_datalake schreibt log_key beim Einfuegen; `_migrate_log_key()` ruestet einen
Altbestand einmalig per CTAS in eine neue Datei nach (Reihenfolge bleibt, kein JOIN) -
heute ausgefuehrt: 2:15 min, 395 098 973 Zeilen vorher/nachher, Inhalt+Reihenfolge
stichprobenartig zeilengleich, Datei 6,05 -> 5,96 GB. Andere Skripte mit eigenem
`WHERE log_id = ?` (ausserhalb der Pipeline) funktionieren unveraendert, nur langsam.

**Ursache 2 - Bruecken-Puffer gegen alle 93k Segmente:** `is_near_bridge_latlon` (Vmax-/
Volllast-Steigung) und `ElevationModel._bridge_mask` rechneten jeden Trackpunkt gegen
jedes Segment des ganzen Trip-Brueckencaches (75 134 Wege) als eigene numpy-Operation,
~5 s je Segment. Fix: Bounding-Box-Vorfilter (`_segments_near`), nur Segmente im Puffer
der Punkte-BBox werden gerechnet - Ergebnis beweisbar gleich, gegen Brute-Force auf
echten Brueckendaten geprueft (identisch inkl. 29 Treffer).

**Messung (Vollneurechnung aller 204 Logs, wie im Lauf vom 30.10.):**

| Skript | vorher | nach log_key | + Brueckenfilter |
|---|---|---|---|
| partial_load_model | 27 min | 2,2 min | 2,2 min (327 s CPU) |
| drivetrain_model_validation | 18,5 min | 12,1 min | 9,2 min (2342 s CPU) |
| top_speed_validation | 12 min | 7,6 min | 4,0 min (942 s CPU) |
| steering_lateral_model (3 Logs) | ~30 s | 34 s | 8 s |

Summe der drei grossen: 58 -> ~15 min. **Ergebnisse identisch** zu den results/*.json
des Laufs vom 30.10. (rekursiver Vergleich aller Felder, bitgleich) - einzige
Ausnahme steering_lateral_model_summary.json/log_summaries (k, R2, LOO, Kalibrierpunkte
gleich): dort standen Cache-Werte vom 02.10., gerechnet mit einem minimal anderen k
(k geht nur auf 3 Stellen gerundet in den Cache-Schluessel). Gegenprobe: alter
Abfragecode auf dem alten Datalake mit aktuellem k liefert exakt die neuen Werte.

Offene Kandidaten (nicht umgesetzt):
- Rest von drivetrain/top_speed: ~70 % ist LAZ-Entpacken der ALS-Rohpunktwolken
  (2,3 s je Kachel, in jedem Prozess neu; RAW_POINT_CACHE_SIZE=8). Ideen: beide
  Skripte teilen sich die Kacheln (gemeinsamer Prozess / groesserer Cache), oder die
  praezise Steigung je Segment direkt cachen.
- Fehlende DGM-Kacheln werden bei jedem Lauf erneut per HTTP angefragt (20 Logs:
  134 Verbindungen, ~9 s) - Negativ-Cache wuerde die Wiederholung nach Wartungsseiten
  (Fix 29.10.) beruehren, daher offen.
- CAN-Dekodierung `can_log_parser.decode()`: cantools Frame fuer Frame, ~80 s/Log
  auf einem Kern; vektorisiert je Botschaft (numpy) deutlich schneller, aber
  Umbau mit Risiko (Vorzeichen/Endianness/Enum-Texte).
- `compute_mass` parst jedes neue Rohlog nur fuer 0x340 noch einmal (~13 s/Log),
  obwohl `PassengerSeatOccupied_CAN` im Datalake liegt.
- Cache-Invalidierung ist grob (jede Aenderung an einer der 6 MODEL_CACHE_DEPS ->
  alles neu); mit ~15 min statt 58 min fuer eine Vollneurechnung weniger dringend.

Backup des Datalake vor der Migration: `data/datalake.duckdb.bak-2026-10-30` (6 GB,
kann geloescht werden, sobald der naechste Pipeline-Lauf sauber durch ist).

### Nachtrag 31.10.: offene Kandidaten bewertet, CAN-Dekodierung vektorisiert

Bewertet nach Kosten im **normalen** Lauf (Cache voll, nur neue Logs): drivetrain/
top_speed brauchen mit vollem Cache je 2,4 s fuer alle 204 Logs - der Cache verfiel seit
02.10. genau einmal (5b82746). Wiederkehrend teuer ist je neuem CAN-Log die Kette
Dekodieren -> CSV schreiben -> CSV in build_datalake lesen.

Umgesetzt: `can_log_parser.decode()` liest die Bits je CAN-ID fuer alle Frames auf einmal per
numpy (Intel: little-endian-Wort, Motorola: big-endian-Wort, Startbit = MSB in Saegezahn-
Zaehlung), Skalierung/Enum-Namen je eindeutigem Rohwert ueber cantools' eigene
`conversion.raw_to_scaled` - Werte und Typen damit exakt wie vorher. Frames < 8 Byte per
numpy-Scatter aufgefuellt, message/signal als Categorical. Die 2 Multiplex-Botschaften
(0x40A, 0x728) laufen weiter Frame fuer Frame. Messung (CSV jeweils **bytegleich** zur
alten Version):

| Log | Frames | decode alt | decode neu |
|---|---|---|---|
| candump-2026-10-30_173217 | 1,1 Mio | 5,9 s | 1,7 s |
| candump-2026-09-27_125452 | 18,6 Mio | 130 s | 57 s (davon 19 s OBD-Teil, unveraendert) |

Test `test_vectorized_decode_matches_cantools` (test_can_log_parser.py): je DBC-Botschaft
40 Zufallsframes, 20 % verkuerzt, gegen cantools Frame fuer Frame - Wert, Typ, Enum-Name,
Reihenfolge identisch.

Bewusst nicht umgesetzt:
- CSV-Schreiben (`to_csv`) ist jetzt der groesste Posten je Log (8,5 s bei 1,1 Mio Frames,
  150-170 s bei 18,6 Mio), dazu das Lesen in build_datalake. Abhilfe waere ein anderes
  Format (z.B. Parquet mit numerischer value-Spalte + Enum-Spalte) - aendert aber die
  _decoded.csv-Schnittstelle, die auch fuers Reverse Engineering gelesen wird. Offen,
  Nutzerentscheid.
- LAZ-Entpacken und HTTP-Versuche fuer fehlende Kacheln: fallen nur bei Vollneurechnung
  ins Gewicht (seit 02.10. einmal), je neuem Log wenige Sekunden.
- compute_mass liest das Rohlog fuer 0x340 noch einmal: 1,7 s bei 1,1 Mio Frames - lohnt
  den Umbau nicht (die teure Datalake-Abfrage darin ist seit log_key schnell).

### Nachtrag 31.10. (2): _decoded.csv -> _decoded.parquet (Nutzerentscheid)

`can_log_parser.py` schreibt neue Logs als `<log>_decoded.parquet` (via DuckDB, zstd; kein
pyarrow noetig). Die gemischte value-Spalte ist getrennt: `value` (float64, NaN bei
benannten Enum-Werten) + `value_text` (Enum-Name). `read_decoded(log_path, signals)` liest
Parquet bzw. als Fallback die alte CSV; build_datalake nimmt Parquet, wenn vorhanden, sonst
CSV - die ~100 Altlogs behalten CSV und Fingerabdruck (kein Re-Ingest).
build_datalake liest aus Parquet nur die gemappten Signale (+ MT_Gear_Position/Select)
und setzt value/value_text wieder zur gemischten Spalte wie aus der CSV zusammen, der Rest
des Ingest ist unveraendert.

Falle gefunden: `WHERE signal IN (<lange Liste>)` macht DuckDB zum Join, der parallel
UNGEORDNET liefert (5/5 Laeufe im Test) - read_decoded sortiert deshalb ausdruecklich nach
`file_row_number`. Test `test_parquet_roundtrip_keeps_order`.

Vergleich ingest_can CSV vs. Parquet an 2 echten Logs (0,98 Mio / 16,9 Mio Zeilen): Kanaele,
Einheiten, Reihenfolge identisch; Zahlen bis 9,6e-13 relativ, Zeitstempel bis 2 ns
verschieden - die CSV hatte Floats beim Schreiben auf 15 signifikante Stellen gekuerzt
(0.00962495803833 statt 0.009624958038330078), Parquet ist exakt.

| | CSV | Parquet |
|---|---|---|
| candump-2026-10-30_162447 komplett (parse+decode+schreiben) | 87 s (Lauf 30.10.) | 12 s |
| Dateigroesse 162447 / 173217 / 09-27_125452 | 369 / 146 / 2514 MB | 17,5 / 7 / 114 MB |
| ingest_can 173217 / 09-27_125452 | 3,3 / 51 s | 2,0 / 37 s |

Offen: Altlogs nach Parquet umwandeln wuerde ~44 GB Platte freigeben (data/can 68 GB, Platte
90 % voll), loest aber einen Re-Ingest aller CAN-Logs und eine Neurechnung der Modell-Caches aus.

### Nachtrag 31.10. (3): Altlogs nach Parquet umgestellt, CSV geloescht (Nutzerauftrag)

Alle 100 CAN-Logs mit Rohlog neu dekodiert (can_log_parser.py, 3 parallel, 11,7 min) statt
die CSV umzuwandeln - Parquet hat damit exakte Werte nach aktueller DBC. build_datalake las
dadurch alle CAN-Logs neu ein (Fingerabdruck: Parquet statt CSV), 16,6 min.

Vergleich Datalake gegen Backup vom 30.10. je (Log, Kanal) - Anzahl, Summe, Min, Max,
Summe t: 204 Logs / 395 098 973 Messwerte vorher wie nachher; 9363 von 9364 Paaren bis
1e-9 relativ gleich. Einzige Abweichung: FuelRate_CAN in candump-2026-09-17_084511, Summe
3e-6 relativ (Anzahl/Min/Max gleich) - abgeleiteter Kanal (Zeitableitung des
Kraftstoffzaehlers), reagiert auf die jetzt ungerundeten Zeitstempel.

Danach 100 `_decoded.csv` geloescht: data/can 68 -> 24 GB, Platte 91 % -> 86 % (129 GB frei).
Behalten: `candump-2026-09-20_023215_decoded.csv` und `_031203_decoded.csv` - ohne Rohlog,
nicht im Datalake, nicht reproduzierbar.

Modell-Caches neu gerechnet (CAN-Logs haben neuen Fingerabdruck): partial_load 99 s,
drivetrain 318 s, top_speed 87 s, Rest < 1 min. Ergebnisse gegen den Stand davor:
- clutch_ride, drivetrain, partial_load, shift_time(_best), shift_traction_gap, top_speed,
  dgm_coverage_gaps: nur Rundungsabweichungen (max 7e-9 relativ).
- can_traction_circle: ein Radschlupf-Kandidat (candump-2026-09-18_170350, Bremsen) anders
  gewaehlt - das neue Ereignis liegt mit a_lon = -0,30000000000000004 g genau auf der
  Schwelle -0,3 g.
- steering_lateral_model: k [0,020295, 2,66499e-5] -> [0,020299, 2,66665e-5], R2 0,98657 ->
  0,98657, LOO-RMSE 1,4234 -> 1,4237 deg/s. 426 CAN-Kalibrierpunkte mit Gierraten-Mittel
  median 0,0026 / max 0,14 deg/s anders: Grenzeffekt - die Kurvenfenster aus den
  gespeicherten results/can_corner_event_summary_*.json tragen noch die alten, auf 15
  Stellen gerundeten Zeitstempel; 36 von 40 geprueften Punkten verlieren 1-2 Samples genau
  auf der Fenstergrenze. Wuerde verschwinden, wenn man can_corner_event_analysis.py fuer die
  Altlogs neu laufen laesst (nicht gemacht, Wirkung vernachlaessigbar).

Datalake-Backup `data/datalake.duckdb.bak-2026-10-30` bleibt bis zum naechsten
automatischen Lauf liegen.

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-10-31)

- `candump-2026-10-31_114834`, Masse=1213.2kg (Tank ~24.1 l (CAN Fuel_Tank Median 19.2 roh), Beifahrer 48% der Fahrt (0x340))
- `candump-2026-10-31_140015`, Masse=1250.5kg (Tank ~22.1 l (CAN Fuel_Tank Median 17.4 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-10-31_142557`, Masse=1250.5kg (Tank ~22.1 l (CAN Fuel_Tank Median 17.4 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.08 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=14).

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-11-02)

- `candump-2026-11-02_080547`, Masse=1173.2kg (Tank ~19.1 l (CAN Fuel_Tank Median 14.6 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-02_162600`, Masse=1187.2kg (Tank ~17.3 l (CAN Fuel_Tank Median 13.0 roh), Beifahrer 20% der Fahrt (0x340))
- `candump-2026-11-02_173538`, Masse=1245.4kg (Tank ~15.3 l (CAN Fuel_Tank Median 11.2 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.07 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=27).
- shift_record: Neue Bestzeit 4 -> 3 (downshift): 1.10s (vorher 1.10s), candump-2026-11-02_162600 @ t=2700.1s.

## Automatischer Lauf: 8 neue CAN-Logs uebernommen (2026-11-04)

- `candump-2026-11-03_080944`, Masse=1168.4kg (Tank ~12.7 l (CAN Fuel_Tank Median 8.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-03_165312`, Masse=1167.3kg (Tank ~11.1 l (CAN Fuel_Tank Median 7.4 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-03_174347`, Masse=1166.6kg (Tank ~10.3 l (CAN Fuel_Tank Median 6.6 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-04_075453`, Masse=1166.0kg (Tank ~9.4 l (CAN Fuel_Tank Median 5.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-04_080151`, Masse=1190.9kg (Tank ~42.8 l (CAN Fuel_Tank Median 36.2 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-04_152230`, Masse=1190.9kg (Tank ~42.8 l (CAN Fuel_Tank Median 36.2 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-04_162344`, Masse=1188.4kg (Tank ~39.5 l (CAN Fuel_Tank Median 33.2 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-04_163818`, Masse=1265.9kg (Tank ~42.8 l (CAN Fuel_Tank Median 36.2 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.13 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=18).
- shift_record: Neue Bestzeit 4 -> 3 (downshift): 1.06s (vorher 1.10s), candump-2026-11-03_080944 @ t=1839.0s.

## Automatischer Lauf: 7 neue CAN-Logs uebernommen (2026-11-06)

- `candump-2026-11-05_080335`, Masse=1189.1kg (Tank ~40.4 l (CAN Fuel_Tank Median 34.0 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-05_082051`, Masse=1187.6kg (Tank ~38.4 l (CAN Fuel_Tank Median 32.2 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-05_163224`, Masse=1187.0kg (Tank ~37.5 l (CAN Fuel_Tank Median 31.4 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-05_171842`, Masse=1260.0kg (Tank ~34.9 l (CAN Fuel_Tank Median 29.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-05_173353`, Masse=1261.3kg (Tank ~36.7 l (CAN Fuel_Tank Median 30.6 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-06_145524`, Masse=1259.2kg (Tank ~33.8 l (CAN Fuel_Tank Median 28.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-06_150333`, Masse=1228.8kg (Tank ~36.7 l (CAN Fuel_Tank Median 30.6 roh), Beifahrer 57% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.10 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=11).
- corner_peak: Neuer Spitzenwert Querbeschleunigung (rechts): 1.15g (vorher 1.12g), candump-2026-11-05_173353 @ t=82.5s, v=41km/h - unverifizierter Kandidat, manuell pruefen.

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-11-07)

- `candump-2026-11-07_110336`, Masse=1258.4kg (Tank ~32.7 l (CAN Fuel_Tank Median 27.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-07_120740`, Masse=1257.5kg (Tank ~31.6 l (CAN Fuel_Tank Median 26.0 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-07_125728`, Masse=1256.9kg (Tank ~30.7 l (CAN Fuel_Tank Median 25.2 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs 1.07 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=17).


## Volllast-Warnung 1,07 im Herbst: kalte Luft, nicht die Reifen (2026-11-07)

Anlass: `drivetrain_ratio` im Tagesbericht, gemessen/Modell 1,07 (n=17), am 06.11. 1,10. Frage: Liegt das an den Winterreifen? Antwort: überwiegend nicht.
Das Modell rechnet mit festem Momentkennfeld, die Luftdichte steckt nur im Luftwiderstand (`RHO_KG_M3 = 1.18`). Der Saugmotor macht in kalter Luft aber mehr Moment.

Auswertung: alle 459 CAN-Volllastabschnitte aus `drivetrain_model_validation_summary.json`, davon Gänge 2–5 und mindestens 2 s (259). Gang 1 ist traktionsbegrenzt, Gang 6 ein eigener offener
Punkt. Größe: aus der Beschleunigung zurückgerechnetes Moment durch Kennfeldmoment, Luftwiderstand mit Dichte aus `BarometricPressure_CAN` und Außentemperatur. Dichte für den Motor aus Baro und `IntakeAirTemperature`.
Vertrauensbereiche: Bootstrap über Logs.

| Reifen | Abschnitte / Logs | Moment gemessen/Kennfeld | Dichte | Ansaugluft |
|---|---|---|---|---|
| NS-R2 | 128 / 32 | 0,989 | 1,188 | 25 °C |
| Winter | 131 / 35 | 1,037 | 1,231 | 16 °C |

**Gleiche Reifen, nur Temperatur (der klarste Befund):** Winterreifen bei mindestens 20 °C Ansaugluft 0,992 (n=43, Dichte 1,193), also wie die NS-R2. Unter 10 °C 1,091 (n=12, Dichte 1,265).
Das sind +10 % bei +6,1 % Dichte, ohne Reifenwechsel. Auch Oktober 1,028 gegen November 1,058 auf demselben Satz. Dichte-Exponent innerhalb der Winterreifen 0,91 (0,59 bis 1,23).
Bei den NS-R2 ist der Exponent wegen des engen Temperaturbereichs nicht bestimmbar (0,01, −1,28 bis 0,95).

**Gleiche Dichte, verschiedene Reifen:**

| Dichte | n NS-R2 / Winter | NS-R2 | Winter |
|---|---|---|---|
| 1,10–1,17 | 9 / 9 | 0,966 | 0,941 |
| 1,17–1,19 | 63 / 12 | 0,984 | 0,984 |
| 1,19–1,21 | 42 / 21 | 0,996 | 1,008 |
| 1,21–1,23 | 13 / 22 | 0,993 | 1,020 |
| 1,23–1,25 | 1 / 38 | (1,015) | 1,050 |
| 1,25–1,33 | 0 / 29 | – | 1,070 |

Gewichtet bleiben +0,6 %. Mit der Beschleunigung aus `LongitudinalAcc_CAN` statt aus dem Tempo sind es +3,6 %, die Regression über alles ergibt +3,8 % (1,3 bis 7,0). Ein Reifen- oder Jahreszeit-Rest von 1–4 % ist also möglich, aber klein und nicht sauber vom Rest zu trennen.

**Warum der Reifenumfang es nicht ist:** `VehicleSpeed` hängt am Rad, das Verhältnis ginge mit r² (kleinerer Radius = höher). Für +4 % müsste r um 2 % kleiner sein. CAN/GPS zeigt aber fast keine Änderung (NS-R2 1,030,
Winter 1,0286), und nominell ist der Reifen sogar 0,9 % größer. Dass die 2,9 % nicht auf die erwarteten rund 2 % gefallen sind, könnte am abgefahrenen Satz liegen (nicht gemessen). Andere Reifeneffekte: Für +4 % wären rund 50 kg
Ersatzmasse nötig, leichtere Räder liefern nur einen Bruchteil. Mehr Rollwiderstand wirkte in die Gegenrichtung.

**ECU bestätigt die Motorseite:** `ActualEnginePercentTorque_CAN` steigt mit der Dichte von im Mittel 83,4 % auf 91,2 % und ist bei gleicher Dichte für beide Reifensätze fast gleich (83,3/83,5, 84,7/86,0, 88,5/88,6). Das Steuergerät weiß nichts von den Reifen.
`KnockRetard_CAN` zeigt keinen Unterschied (Mittel −0,16 / −0,15).

**Die Warnung vom 07.11. zerlegt:** Gang 2 1,03, Gang 3 1,06, Gang 4 1,06, Gang 5 1,14 (n=3), Gang 6 1,24 (n=2, kurz). Dichte 1,26 bei rund 9 °C, also +6 % gegen den September. Die Warnung meldet demnach kein Problem am Auto, sondern die
fehlende Dichte im Modell, und sie wird im Winter dauerhaft anschlagen. Gegen den Referenzwert 1,0 sind die Gänge 2–5 erst bei rund 25 °C Ansaugluft ausgerichtet.

**Nebenbefund Masse:** Für Logs vor dem 02.10. ohne Eintrag in `log_mass_overrides.json` gilt die Standardmasse 1180,7 kg, auch mit belegtem Sitz und Gurt (59 Abschnitte, 16 Logs, Verhältnis 0,90 statt 1,02–1,03 bei richtiger Masse).
Das drückt den NS-R2-Vergleichswert. Oben mit pauschal +70 kg bereinigt (0,978 auf 0,989). Nicht rückwirkend in der Datei korrigiert. Ob das den Fit der Drehträgheit vom 01.10. beeinflusst hat, ist nicht geprüft.

**Grenzen:** Ansaugluft misst auch Motorraumwärme, Dichte hier ohne Luftfeuchte. Abschnitte je Log wenige, Reifenwechsel und Herbst fallen zeitlich zusammen. Nichts am Modell geändert.
Vorschlag: Moment im Modell mit (ρ/1,19)^k skalieren, k rund 0,9, und die Prüfung darauf beziehen. Entscheidung des Nutzers offen.

## Luftdichte im Momentmodell, Massen nachgetragen (2026-11-07)

Entscheidung des Nutzers auf den Vorschlag oben: einbauen. Umgesetzt in `drivetrain_model_validation.py`: `torque_nm(rpm, rho)` skaliert das Kennfeld mit (ρ/1,20)^1,0, `_build_wot_segments()` rechnet je Abschnitt die Dichte aus `IntakeAirTemperature` und `BarometricPressure_CAN` (Median im Abschnitt, sonst ±60 s, OBD-Logs ohne Barometer mit 101,3 kPa).
Der Wert steht als `rho_air_kg_m3` im Ergebnis. Die Prüfung `drivetrain_ratio` nutzt `a_model_ms2` und folgt damit automatisch. Ohne `rho` liefert `torque_nm()` das unveränderte Kennfeld.

**Massen zuerst:** 40 CAN-Logs ohne Eintrag per `update_mass_overrides()` in `log_mass_overrides.json` nachgetragen (Tank aus `FuelTank_CAN_raw`, Beifahrer aus 0x340), 121 Abschnitte betroffen, 16 Logs mit Beifahrer. Vorhandene 130 Einträge unverändert. `candump-2026-09-11_200735` hat keinen Tankwert, 10 Logs aus der Zeit vor dem CAN-Logging behalten 1180,7 kg (Datei ist nicht im Repo, Kopie des alten Stands nur im Scratchpad).

**Fit mit den neuen Massen** (CAN, Gänge 2–5, mindestens 2 s, 256 Abschnitte, Bootstrap über Logs):

| Teilmenge | Exponent k | Bereich |
|---|---|---|
| Winterreifen | 0,99 | 0,56 bis 1,36 |
| NS-R2 | 0,90 | −0,01 bis 2,16 |
| alle, mit Reifenterm | 0,97 | 0,58 bis 1,33 |

**Abweichung vom Vorschlag:** k = 1,0 statt 0,9 und Referenz 1,20 statt 1,19. Die 0,9 stammten noch aus den falschen Massen. k = 1 passt zu den Daten und zur Physik (Moment folgt der Luftmasse), bei 1,20 trifft das Kennfeld die Messung im Median (0,998). Ein Reifenterm bleibt in der Regression bei +3,2 % (0,6 bis 6,4).

**Wirkung, Winterreifen, Gänge 2–5, mindestens 2 s:**

| Dichte | n | vorher | nachher |
|---|---|---|---|
| 1,10–1,17 | 9 | 0,937 | 0,990 |
| 1,17–1,19 | 12 | 0,980 | 1,000 |
| 1,19–1,21 | 21 | 1,007 | 1,008 |
| 1,21–1,23 | 22 | 1,018 | 0,998 |
| 1,23–1,25 | 38 | 1,048 | 1,002 |
| 1,25–1,33 | 29 | 1,066 | 1,004 |

Der Dichtegang ist damit weg. Vergleich der Reifensätze im selben Filter: NS-R2 0,987 (n=128), Winter 1,003 (n=131). Warnung vom 07.11.: 1,066 auf 1,026, kein Befund mehr. Streuung über alle 616 Abschnitte (MAD) 0,081 auf 0,068, darin steckt auch die Massenkorrektur.

**Die Warnung kann trotzdem noch anschlagen, wegen Gang 6.** Über die 16 Fahrtage seit dem Reifenwechsel lagen vorher 12 außerhalb der Toleranz, jetzt 7. Nur Gänge 2–5 wäre es 1 (15.10., 0,915 bei n=1), bei mindestens 5 Abschnitten keiner von 12. Gang 6 liegt auf beiden Reifen bei rund 1,14 und macht an manchen Tagen über die Hälfte der Abschnitte aus (10.10.: 1,13 alle Gänge, 1,03 Gänge 2–5). Das ist der bekannte offene Punkt, keine Dichtefrage. Prüfung bewusst noch nicht auf Gänge 2–5 begrenzt, das entscheidet der Nutzer.

**Bewusst nicht geändert:**
- Luftwiderstand bleibt bei `RHO_KG_M3 = 1,18`. Die Ansaugdichte dort würde `a_model` in den Gängen 2–5 im Median nur um 0,19 % ändern, und CdA ist an 1,18 gekoppelt.
- Simulationen und Rundenzeit rechnen weiter bei Referenzluft, ebenso `top_speed_validation.py` (Gang 6/Vmax über `accel()`).
- Teillastmodell: Prozent × Kennfeld ohne Dichte, das ECU-Moment enthält sie schon (Befund oben).
- `J_e = 0,143`: Mit neuen Massen und Dichte liegen die Gänge 2–5 bei 0,963 / 0,992 / 1,002 / 1,019. J_e = 0,25 würde sie angleichen (1,026 / 1,024 / 1,023 / 1,033), hebt aber alles um gut 2 %, und die Streuung bleibt gleich (0,041). Das reicht nicht für eine Änderung, der Fit vom 01.10. lief zudem über die Vorderrad-Beschleunigung statt über das Tempo.

**Grenzen:** Der Exponent ist weit offen, kalte Abschnitte sind wenige, Ansaugluft misst auch Motorraumwärme, Luftfeuchte fehlt. Vor der nächsten Pipeline ändern sich die Abhängigkeiten in `MODEL_CACHE_DEPS` und einige Massen, der nächste Lauf rechnet die Modellskripte also einmal vollständig neu (zuletzt rund 40 min). Bisher neu gerechnet ist nur die Volllastprüfung.

**Nachtrag, gleicher Tag:** Der Nutzer hat entschieden: `drivetrain_ratio` prüft nur noch die Gänge 2–5 (`DRIVETRAIN_RATIO_GEARS`). Die Zeile im Tagesbericht nutzt dieselbe Funktion `drivetrain_ratios()`, damit Warnung und Bericht denselben Median zeigen. Der Bericht-Median ist dadurch nicht mehr direkt mit früheren Berichten vergleichbar, die alle Gänge enthielten. Gang 6 fällt damit aus der Überwachung, sein Verhältnis von rund 1,14 steht weiter in der Gesamtstatistik von `drivetrain_model_validation.py`.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-11-07)

- `candump-2026-11-07_151339`, Masse=1255.4kg (Tank ~28.7 l (CAN Fuel_Tank Median 23.4 roh), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-07_153314`, Masse=1256.9kg (Tank ~30.7 l (CAN Fuel_Tank Median 25.2 roh), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Masse aus der gemessenen Benzinmenge, Pipeline zeigt ihren Schritt (2026-11-07)

Nutzerwunsch: dieselbe Tankberechnung wie im Dash, und sichtbar machen, wo die Pipeline gerade steht.

**Masse:** `compute_mass()` nimmt den Tank jetzt aus dem Tankbuch (`canlogs/fuel_ledger.jsonl`, geschrieben vom `FuelEstimator`, also 45 l nach dem Volltanken minus Kraftstoffzähler 0x420): Mittel aus Start- und Endstand des Logs. Die Pipeline holt das Tankbuch bei jedem Lauf nach `data/can/fuel_ledger.jsonl`. Ohne Eintrag (Log per Uhrkorrektur umbenannt, Backend lief nicht) rechnet sie wie bisher aus dem Median von `FuelTank_CAN_raw`; die Notiz am Log nennt die Quelle.

Vergleich an den 118 CAN-Logs mit Geber-Masse: Tankbuch minus Geber im Median +0,7 l, Spanne −4,5 bis +4,9 l, also höchstens rund 3,7 kg. Beispiele: `candump-2026-10-26_080634` 1166,3 → 1170,0 kg, `candump-2026-11-07_151339` 1255,4 → 1256,9 kg.

Gilt nur für neue Logs. Die vorhandenen Einträge in `data/log_mass_overrides.json` sind unverändert, weil neue Massen die Ergebnis-Caches dieser Logs ungültig machen und die Modellskripte sie neu rechnen.

**Fortschritt:** `run_daily_pipeline.py` druckt `[HH:MM:SS] Schritt n/12: …` und darunter jedes Unterskript und jede Datei vom Pi, sofort geschrieben (auch bei Umleitung in eine Datei).

**Nachtrag, vorhandene Logs umgestellt (Nutzerentscheid 07.11.):** Bei allen 118 CAN-Logs in `data/log_mass_overrides.json` wurde der Tankanteil auf das Tankbuch umgestellt, der Beifahreranteil blieb. Masse im Median +0,5 kg, Spanne −3,3 bis +3,6 kg. Die 54 Einträge der Handy-Logs (FLI) sind unverändert. Sicherung: `data/log_mass_overrides.backup-2026-11-07-geber.json`.

Volllastprüfung und Vmax-Prüfung neu gerechnet (616 bzw. 150 Segmente, Anzahl gleich). Gemessen/Modell (korrigiert) in den Gängen 2–5 im Median 0,9969 → 0,9962, je Gang höchstens 0,0004 Unterschied. Die Massenumstellung ändert also keine Modellaussage. Die Ausrollauswertung ist nicht betroffen, ihre 14 Ereignisse stammen alle aus Handy-Logs.

## Automatischer Lauf: 1 neue CAN-Logs uebernommen (2026-11-07)

- `candump-2026-11-07_153314`, Masse=1256.8kg (Tank ~30.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Fahrsimulation: Machbarkeitsprobe (2026-11-07)

Nutzerwunsch: Konzept für eine möglichst echte Simulation einer Fahrt. Konzept in `docs/plans/fahrsimulation-konzept.md`. Die Zahlen unten stammen aus einer Wegwerf-Probe, die Skripte liegen nicht im Repo, nichts am Modell oder an den Parametern wurde geändert.

**Methode:** 94 CAN-Logs ab 300 s mit allen Pflichtkanälen, 10-Hz-Raster, abwechselnd nach Log 47 Lern-/47 Prüflogs (nicht tagesrein). Masse aus `log_mass_overrides.json`. Kupplung zu = `ClutchPosition` < 2 %, Moment = `ActualEnginePercentTorque_CAN`/100 · `torque_nm(rpm)`, Beschleunigung per Savitzky-Golay über 2 s.

**Tempo im freien Lauf** (gemessenes Moment, Gang, Kupplung und Bremsdruck als Eingabe, Median über Prüflogs):

| | 10 s p50/p90 | 30 s p50/p90 | 60 s p50/p90 | ganze Fahrt RMSE, Weg |
|---|---:|---:|---:|---:|
| Basis (Bremse linear 152 N/bar) | 3,2 / 12,4 km/h | 6,8 / 21,7 | 8,9 / 27,4 | 17,9 km/h, −6,2 % |
| Restmoment-Tabelle und Bremskennlinie gelernt | 1,7 / 9,5 | 4,5 / 15,0 | 6,8 / 18,2 | 13,8 km/h, −9,4 % |

Ursache ist die Kondition, nicht ein einzelner Fehler: 2 N·m im 4. Gang = 0,024 m/s² = 5 km/h nach 60 s. Beschleunigungsfehler in der Antriebsphase: Mittel −0,027, Streuung 0,188 m/s² (n = 1,12 Mio.). Ein Lauf mit und ohne DGM-Steigung (nur lokale Kacheln, ohne Berlin-WMS) unterschied sich im Median kaum, das ist wegen der teils fehlenden Abdeckung und der dominierenden anderen Fehler kein Befund zur Steigung. Folge fürs Konzept: Fahrer im geschlossenen Kreis statt offenes Abspielen.

**Restmoment als Motormoment-Äquivalent** (gemessen − Modell, Median, ohne Steigung und Wind): gemeldetes Moment −5…5 N·m: −20,5; 5…20: −10,1; 20…40: −4,6; 40…80: +1,3; 80…120: +3,9; 120…160: +12,2; über 160: +29,6. Je Gang 1–6: −13,3 / −10,9 / −11,9 / −9,5 / −7,1 / +0,1. Noch nicht zerlegt in Reibung, Skalierung des Kanals und Fahrwiderstand. Diagnosewert, keine Parameteränderung.

**Bremskennlinie** (Lernhälfte, Bremskraft über Fahrwiderstand und Motor hinaus, Median je Druckklasse): 1 bar 384 N, 2 bar 472, 3 bar 547, 4 bar 708, 6 bar 913, 8 bar 1246, 12 bar 1784, 17 bar 2481, 23 bar 3344. Gerade 152 N/bar: R² 0,65 und RMSE 642 N auf der Prüfhälfte. Offen, wie viel vom Sockel unter 5 bar Motorbremse bei getretener Kupplung oder Bremsbeginn ist.

**Weitere Teilmodelle:**

- Drehzahl aus Tempo und Gang: Median +1 min⁻¹, p90 12 min⁻¹ (Gang 1: 83, Gang 6: 8), n = 1,14 Mio.
- Gierrate aus dem Lenkmodell (k1, k2 aus dem Status): r = 0,984, RMSE 0,78 °/s, n = 1,32 Mio. Die Konstanten stammen aus denselben CAN-Fahrten, LOO laut Status 1,20 °/s.
- Koppelnavigation gegen GPS, wahre Strecke mit Faktor 0,971: mit Lenkmodell 30 s p50 36 m, p90 214 m; 60 s p50 104 m, p90 719 m (Median 1335 m Weg). Mit `YawRate_CAN` 30 s 13/40 m; 60 s 27/89 m. Die Position muss also aus der Route kommen.
- Verbrauch `FuelRate_CAN` = 2,087e-4·rpm + 5,744e-6·T·rpm − 0,140 g/s (ohne Schub): R² 0,87, RMSE 0,46 g/s, nur im Fit. Aus MAF allein R² 0,77.
- Kühlwasser, ein Knoten, 10-s-Mittel, Fit unter 82 °C: dT/dt = 0,277·Fuel + 0,0006·ΔT − 0,00012·ΔT·v (R² 0,62); der ΔT-Term ohne v hat das falsche Vorzeichen, der Fit ist also nur ein Prüfwert für die Größenordnung. Freier Lauf auf 27 Kaltstart-Fahrten der Prüfhälfte: RMSE Median 3,7 °C, p90 7,8 °C.
- Gang als häufigster Gang je 5-km/h-Klasse: 81,8 % Treffer, mit APP 82,8 %, mehr als ein Gang daneben 6,8 %.

**Streckenwiederholung** (46 Logs mit GPS, 1665 km, Zellen rund 100 m, richtungsgemischt): 35 % der Kilometer in Zellen mit ≥ 3 Fahrten, 28 % ≥ 5, 23 % ≥ 10 (283 Zellen), 4 % ≥ 20. Tempostreuung zwischen Fahrten je Zelle (≥ 10 Fahrten): Median 15,6 km/h, p90 26,6 km/h. Durch die gemischten Richtungen eher zu hoch.

**CAN:** `candump-2026-11-07_151339` hat 103 IDs, alle im DBC (151 Botschaften, 242 Signale), 649 072 Frames in 223 s. Pipeline-Sync und Dash-Liste greifen nach `candump-*`, synthetische Logs brauchen also einen eigenen Präfix und Ordner.

## Spreewaldring: Höhendaten nachgeladen (2026-11-07)

Nutzerfrage, warum dort Höhendaten fehlen. Es gab keinen sachlichen Grund: Am 30.08. lieferte `als_33409-5761.zip` einen 404 („nicht weiter verfolgt“). Die am 06.09. gefundene Quelle DGM-XYZ wurde für diese Stelle nie ausprobiert, weil dort keine Fahrt lag. Der Satz „keine Höhendaten“ blieb seither im Status stehen.

Geprüft 07.11.: ALS weiterhin 404, `dgm_33409-5761.zip` vorhanden (3,8 MB, Stand LGB 16.09.2025). Nach `höhendaten/` geladen, nur diese Kachel gebaut (`build_tile_from_xyz`, `data/elevation/tiles/409_5761.npz`, 1000×1000 Punkte, 100 % Abdeckung). Kein `--rebuild`: Der Brücken-Cache ist unverändert, und die Kachel liegt innerhalb seiner bisherigen Bbox (die Kachel E426/N5743 reicht schon weiter nach Süden).

Entlang der Mittellinie aus `spreewaldring_lap_simulation.load_track()` (829 Punkte, 2489,9 m): alle Punkte in der Kachel, keine Lücken, keine Brücke interpoliert. Höhe 53,54–54,97 m, Spanne 1,42 m, Runde schließt auf 2 cm (54,09/54,11 m).

| Glättung | \|Steigung\| p50 | \|Steigung\| p95 | max / min | Höhenmeter je Runde |
|---:|---:|---:|---:|---:|
| 10 m | 0,31 % | 0,92 % | +2,43 / −1,31 % | 4,7 m |
| 30 m | 0,32 % | 0,65 % | +2,03 / −0,96 % | 4,0 m |
| 50 m | 0,31 % | 0,62 % | +1,66 / −0,75 % | 3,8 m |
| 100 m | 0,25 % | 0,58 % | +0,97 / −0,64 % | 3,3 m |

Einordnung: 0,65 % Steigung sind 0,064 m/s², die Runde ist netto eben. Die Rundenzeit-Simulation bekommt deshalb vorerst keinen Steigungsterm, die Wirkung auf die Rundenzeit ist aber nicht gerechnet. Die Höhen sind nicht gegen GPS geprüft, weil keine eigene Fahrt dort vorliegt.

Nebenbefund, nicht weiter verfolgt: `load_track()` liefert 2489,9 m, der Status nennt für die verfeinerte Mittellinie 2529,5 m.

## Spreewaldring: Streckenmodell aus Orthofoto und DGM (2026-11-07)

Nutzerauftrag: PhotoCraft aktualisieren, damit das Orthofoto auswerten, Streckengrenzen möglichst präzise bestimmen, daraus mit den Höhen ein möglichst genaues Streckenmodell bauen. Skript `scripts/spreewaldring_track_model.py`, Test `scripts/test_spreewaldring_track_model.py`.

**PhotoCraft-Update nicht erledigt:** Installiert bleibt 0.18.0 (stable 0.20.1, im App-Dialog 0.21.0). `snap refresh` scheiterte erst an 11 laufenden `photocraft-cli`-Brücken, teils aus anderen Sitzungen, die nicht beendet wurden. Danach lief `snap refresh --ignore-running` zweimal in den sudo-Timeout. Karten und Modell stammen also aus 0.18.0.

**Karten in PhotoCraft** aus `ortho_crop.png` (Kachel `dop_33409-5761`, Spalte ab 2700, Zeile ab 300, 2300×2700 px), jeweils auf einer Dokumentkopie:

- Linienkarte: `image.adjustments.blackWhite` (alle Farben 33), `filter.other.highPass` Radius 6, `image.adjustments.levels` inBlack 128, inWhite 178.
- Asphaltkarte: `select.colorRange` mit 30 Stichproben entlang der alten Mittellinie, Fuzziness 22; Auswahl weiß auf Schwarz gefüllt.

Beide liegen unter `data/orthophoto/spreewaldring_crop_{linemap,asphalt}.png`. Dokument mit Overlay: `~/Bilder/PhotoCraft/spreewaldring/spreewaldring_streckenmodell.pcraft`. In der Automation ist `file.placeEmbedded` gesperrt, das Overlay kam per Kopieren und `edit.pasteSpecial.pasteInPlace`. Der Schreibpfad von `doc_export` ist relativ zum Schreib-Root.

**Verfahren:** Die Vorarbeit klassifizierte jeden Querschnitt einzeln und glättete danach. Querprofile zeigen aber eine klare weiße Linie, Helligkeit rund 196 gegen Asphalt 147, außen Gras mit Sättigung über 20 %. Deshalb wird die Linie selbst verfolgt: Score aus Linienkamm und Stufe Asphalt innen/kein Asphalt außen, Viterbi je Rand über die ganze Runde (höchstens 0,5 m seitlich je Meter), danach Sub-Pixel-Schwerpunkt, Mittellinie als geschlossener Spline, Querschnitte im 1-m-Raster. Höhe je Querschnitt (Mitte, links, rechts) aus der neuen DGM-Kachel, längs mit σ = 5 m geglättet. Boxengasse zusätzlich: Hinter der ersten Asphaltlücke von mindestens 1 m wird bestraft, sonst nimmt die Spur die Randlinie der Hauptstrecke hinter der Barriere.

**Ergebnis:**

| Segment | Länge | Breite Linienmitte, Median (p5–p95) | Linie gesehen links/rechts |
|---|---:|---:|---:|
| Hauptschleife | 2494,7 m (3D 2494,8) | 8,88 m (8,71–9,10) | 98 / 97 % |
| Verbindung A | 57,1 m | 8,95 m (8,73–9,82) | 60 / 100 % |
| Verbindung C | 84,9 m | 8,89 m (7,89–9,00) | 61 / 96 % |
| Boxengasse | 389,3 m | 4,78 m (1,71–6,39) | 73 / 84 % |

Bei der Hauptschleife ohne Linie sind es vor allem die Einmündungen (s ≈ 0, 950, 1650, 2400, 2455), dort überbrückt die Spur glatt. Boxengasse: Norden und Mitte visuell passend, vor den Zelten ziehen Personen und Fahrzeuge den Rand nach innen, die kleinen Breiten sind keine echten Engstellen. Linienbreite im mittleren Querprofil: links 0,55 m, rechts 0,50 m, einschließlich Bildunschärfe. Außenkante zu Außenkante rund 9,4 m, die Betreiberangabe 10 m bleibt offen (ob dort Bankett mitzählt, ist unbekannt).

**Prüfungen:**

- Bekannte Gerade (s = 2261–2396 m), Streuung um die Ausgleichsgerade: Mitte 0,057 m (alt 0,143), links 0,053 m (alt 0,269), rechts 0,107 m (alt 0,610). Maximalabweichung rechts 0,54 m gegen alt 1,14 m.
- Nur Linienkamm gegen nur Asphaltstufe, zwei Merkmale aus demselben Bild: Median +0,01 / −0,03 m, Streuung um den Median p50 0,01 / 0,02 m, p95 0,54 / 0,19 m.
- Kreisfit getrennt je Rand an 23 Radiusminima: Der Unterschied Innen-/Außenradius trifft in den meisten Kurven die Breite (8,1–9,6 m bei 8,7–9,1 m), Ausnahmen liegen an Einmündungen und in schwachen Kurven (z. B. s = 5: 3,3 m). Mittel beider Randradien ≈ Mittellinienradius.
- DGM und Foto unabhängig: Querneigung in engen Kurven nach innen (Linkskurve −2,03 %, Rechtskurve +2,54 %, Korrelation mit der Krümmung −0,65), auf Geraden |2,3 %|.
- Synthetischer Ring: Selbsttest trifft bekannte Ränder auf 0,1 m, auch über eine 8-m-Lücke in der Linie.

Abstand neue zu alter Mittellinie: p50 0,98 m, p95 1,71 m, max 3,51 m. Höhe 53,58–54,90 m, 4,1 Höhenmeter je Runde, Steigung |p50| 0,31 %, |p95| 0,68 %.

**Radien und Rundenzeit:** Die alten Radien waren oft zu klein, weil die Mittellinie wackelte (s = 330 m: 34,2 statt 24,1 m; s = 373 m: 62,6 statt 41,2 m). Engste Kurve fast gleich (11,7 gegen 11,5 m). 22 Scheitel unter 100 m stehen als `apexes` im JSON. `find_corners()` fasst auf der glatten Linie ganze Kurvenfolgen zusammen, deshalb ist deren Kurvenzahl (9 gegen 12) nicht vergleichbar. Gleiche Physik (`simulate_lap`, ohne Steigung und Querneigung): μ=1,0 107,21 → 102,85 s, μ=1,3 96,41 → 92,44 s. Die Rundenzeit-Simulation selbst ist **nicht** umgestellt.

Nebenbefund erledigt: 2529,5 m im Status war der Stand vor der Glättung vom 30.08., seither 2489,9 m. Status korrigiert.

**Offen:** Keine eigene Fahrt dort, also keine Prüfung gegen die Realität. Das Foto zeigt die Sommer-Aufnahme, Änderungen an der Strecke seither sind nicht ausgeschlossen. Querneigung ist in der Simulation nicht berücksichtigt. Boxengasse vor den Zelten bräuchte Handarbeit.

**Nachtrag (07.11.2026), PhotoCraft-Update erledigt:** Der Nutzer hat `sudo snap refresh --ignore-running photocraft` selbst ausgeführt, installiert ist jetzt 0.20.1 (Revision 31). Beide Karten mit denselben Schritten neu erzeugt: pixelgleich zu 0.18.0 (Unterschied überall 0). Das Modell bleibt damit unverändert, Abstand aller Punkte 0,000 m. Die Einschränkung „Karten und Modell stammen aus 0.18.0“ oben ist damit gegenstandslos.

### Nachtrag: Nutzerskizze eingearbeitet (2026-11-07)

Nutzer-Review in PhotoCraft (eigene Ebene, mit Maus gezeichnet, ausdrücklich nur als Hinweis): Blau Boxengasse, rot Hauptstrecke an der Boxenausfahrt. Sachinfo vom Nutzer: Strecke und Boxengasse trennt die rot/weiße Boxenmauer, ihr Schatten fällt auf die Fahrbahn der Boxengasse; vor dem Zelt ist die skizzierte Linie die Fahrbahnmarkierung. Skizze: `data/track/spreewaldring_skizze_nutzer_2026-11-07.png`.

Alle drei Hinweise trafen echte Fehler: Mein Rand lag an der Ostkante des Schattens statt am Mauerfuß (Querprofil: Mauer 210–220, Schatten 60–90 über rund 1,6 m, Fahrbahn um 150). Vor dem Zelt zogen Personen und Fahrzeuge den Rand von der Markierung (um 190, Zelt 250) weg. An der Boxenausfahrt lief der rechte Rand zu weit innen.

**Änderungen in `spreewaldring_track_model.py`:**

- Skizze als Korridor (`hint_targets()`): Sollversatz je Station, zwischen den Strichen linear, Abzug 0,5·(Abstand/1 m)². Die Kante kommt weiter aus dem Bild, ohne Bildmerkmal folgt die Spur der Skizze. Betroffene Stationen sind markiert (`left_hinted`, `right_hinted`).
- Neues Merkmal Mauer → Schatten (`wall_step()`, nur Boxengasse rechts) aus einer dritten PhotoCraft-Karte `spreewaldring_crop_gray.png` (`image.adjustments.blackWhite`, alle Farben 33). Schatten zählt als Fahrbahn.
- Eigener Fehler behoben: Die Asphaltlücken-Sperre begann direkt am Lückenanfang, also an der Mauer. Sie beginnt jetzt 1 m dahinter, sonst sprang der Rand am Südende auf die Schattenkante.

**Ergebnis**, Abstand Skizze zur nächsten Kante (die Mausungenauigkeit steckt mit drin):

| | vorher p50 / p95 | nachher p50 / p95 |
|---|---:|---:|
| Boxengasse (1059 Pixel) | 1,96 / 3,69 m | 0,19 / 0,54 m |
| Boxenausfahrt (60 Pixel) | 0,58 / 2,86 m | 0,18 / 0,53 m |

Boxengasse 390,4 m. Breite je Abschnitt: Mauer 8,2–8,3 m (Station 160–240), Zelt 7,2–7,6 m (240–360), Haarnadel rund 4,9–5,8 m. Die Breite von 4,8 m Median aus dem ersten Lauf war also falsch. Hauptschleife: 2494,7 m, Breite im Skizzenbereich 8,99–10,18 m (Median 9,57 m). Die Linien selbst bleiben außerhalb der Skizzenzone fast gleich (Median 2 mm), die Mittellinie um rund 6 mm, weil der Spline neu angepasst wird. Das verschiebt auf Radiusplateaus einzelne Scheitel um bis zu rund 30 m bei gleichem Radius (s = 967 → 937 m, 23,7 → 23,6 m), an den Prüfwerten ändert sich kaum etwas (Gerade links 0,055 m, rechts 0,106 m). Rundenzeit mit gleicher Physik: μ=1,0 102,81 s, μ=1,3 92,38 s.

Überbrückt bleibt: An der Mauer wurde das Ende an den Schraffuren nicht eigens geprüft. Dort läuft der Rand entlang der Schraffur.

### Nachtrag: Rundenzeit-Simulation auf das Streckenmodell umgestellt (2026-11-07)

Nutzerentscheid. `spreewaldring_lap_simulation.load_track()` liest jetzt die Hauptschleife aus `results/spreewaldring_track_model.json`, in 1-m- statt 3-m-Schritten. `find_corner_min_speeds()` rechnete fest mit 3 m, das Zusammenfassen der Kurven wäre bei 1 m falsch geworden. Die Schrittweite kommt jetzt aus `s`, die Aufrufer mit 3-m-Linien verhalten sich unverändert (Test ergänzt).

| Szenario | alte Linie (2489,9 m) | Modell (2494,7 m) | Differenz |
|---|---:|---:|---:|
| μ=1,0 | 107,21 s | 102,81 s | −4,40 s |
| μ=1,3 | 96,41 s | 92,38 s | −4,04 s |
| μ=1,0, Kraftkreis | 111,21 s | 105,61 s | −5,61 s |
| μ=1,3, Kraftkreis | 99,54 s | 94,44 s | −5,11 s |
| gemessener Kraftkreis | 105,62 s | 100,47 s | −5,15 s |

Topspeed μ=1,0 von 177 auf 185 km/h. Das Raster spielt keine Rolle: neue Geometrie in 3-m-Schritten 102,82 s (μ=1,0) und 92,38 s (μ=1,3). Der Gewinn kommt also von den größeren Radien. Die Physik ist unverändert, Steigung und Querneigung gehen nicht ein. Die Kurvenzahl in der Zusammenfassung (12 → 9) ist nicht vergleichbar, siehe oben; die einzelnen Scheitel stehen als `apexes` im Modell. `results/spreewaldring_lap_simulation_summary.json` ist überschrieben.

Noch auf alter Geometrie: `spreewaldring_racing_line*.py` samt Editor, `spreewaldring_track_surface.py`. Die Skripte `spreewaldring_racing_line.py`, `_corner.py` und `_optimal.py` lesen aus der neuen Zusammenfassung die Mittellinienzeit als Vergleich. Laufen sie neu, vergleichen sie also Linien auf den alten Rändern mit einer Mittellinienzeit auf der neuen Geometrie, die Differenzen wären dann nicht aussagekräftig.

### Nachtrag: Ideallinien und Editor auf das Streckenmodell umgestellt (2026-11-07)

Nutzerentscheid. `spreewaldring_racing_line.load_corridor()` ist die gemeinsame Quelle und liest jetzt das Modell, im 3-m-Raster dieser Skripte; als Rand gilt die Außenkante der weißen Linie, die Linie gehört zur Fahrbahn. Kurven-Nachoptimierung: Fenster je Scheitel (`apexes`, 21 Scheitel) statt `corners_refined`. Halbbreite 10 m nach Test (μ=1,3: 10 m 93,33 s, 20 m 93,72 s, 40 m 93,59 s, 80 m 94,37 s; die 9 zusammengefassten `corners` 95,93 s). Editor: Start-Ziel als Koordinate statt Index 779 (jetzt Index 780 von 832), Kurvennummern wie bisher mit Marke und Radius aus dem Modell, Randglättung (27 m) entfallen, sie war nur gegen das Rauschen der alten Ränder da. Falsche Fußzeile (F_max=4450 N) korrigiert.

Die vorhandenen Ergebnisse stammten von August/September, also älterer Physik. Für einen fairen Vergleich zuerst die alte Geometrie mit heutiger Physik durchgerechnet:

| Linie | μ | alte Geometrie | Modell |
|---|---:|---:|---:|
| Krümmungsminimierung | 1,0 | 96,93 s | 97,31 s |
| Krümmungsminimierung | 1,3 | 87,54 s | 87,81 s |
| Alternierend | 1,0 | 92,72 s | 92,48 s |
| Alternierend | 1,3 | 83,53 s | 83,43 s |
| Kurven nacheinander | 1,0 | 93,45 s | 94,03 s |
| Kurven nacheinander | 1,3 | 84,26 s | 84,64 s |
| Editor-Ausgangslinie (mit Bremsgrenze, Schaltzeiten) | 1,0 | 99,51 s | 100,40 s |

Die Mittellinie gewann 4,4 s, die Ideallinien bleiben innerhalb von ±0,6 s (Editor +0,9 s). Plausible Lesart: Eine Ideallinie glättet das Wackeln ohnehin weg. Der Korridor für den Fahrzeugmittelpunkt ist im Median fast gleich (7,73 → 7,66 m), aber das Maximum fällt von 14,36 m auf 8,93 m, das Minimum steigt von 5,85 auf 7,24 m. Die Einmündungen zählen also nicht mehr als Aufweitung. Die Trennung einzelner Ursachen ist nicht gerechnet. Bremsvergleich auf der neuen Bestlinie: Theorie 102,64 s, mit 0,762 g 103,17 s (+0,53 s, vorher +0,27 s).

Editor im Browser geprüft: lädt ohne Konsolenfehler, 832 Punkte, Länge 2410 m; Ziehen speichert die Bearbeitung und rechnet neu, Zurücksetzen stellt die 100,40 s wieder her. `STORAGE_KEY` auf v3: Bearbeitungen hängen am Punktindex, unter v2 gespeicherte gehören zur alten Geometrie und werden nicht übernommen. Der alte Editor liegt als `results/spreewaldring_racing_line_editor_altgeometrie_2026-11-07.html` und liest weiter v2.

`spreewaldring_racing_line_search.py` lasse ich liegen: Referenz und 25 Testbearbeitungen gehören zur alten Geometrie, die Portprüfung scheiterte schon vor der Umstellung (99,92 gegen 101,06 s), der Python-Port hat auch die Rückschaltlogik nicht. Veraltet bleiben außerdem `spreewaldring_racing_line_animation.html` (kein Erzeuger-Skript mehr, der Editor nimmt daraus nur Orthofoto und Kurvennummern), `spreewaldring_racing_line_editor_natural_throttle.html` und `spreewaldring_simulierte_runde.xlsx`.

## Streckensimulation mit den Modellen aus den Logs, Editor rechnet in Python (2026-11-07)

Nutzerauftrag: Die Simulation auf der Strecke soll die aus den Logs berechneten Modelle nutzen. Im Lauf der Arbeit zweiter Auftrag: Trennung von Editor und Python-Simulation beenden, der Editor rechnet auf dem Python-Skript.

**Fahrzeugmodell (`scripts/mx5_vehicle_model.py`, `results/mx5_vehicle_model.json`).** Antrieb, Trägheit, Fahrwiderstände und Traktionsgrenze kamen schon aus den Logs. Neu, je Reifensatz (112 CAN-Logs ab 60 s, NS-R2 1131 km, Winter 1718 km):

| Größe | NS-R2 | Winter | Herkunft |
|---|---:|---:|---|
| quer | 0,819 g | 0,807 g | `LateralAcc_CAN`, 0,3 s geglättet, 1 s gehalten (15.09. bei 115 km/h; 31.10. bei 77 km/h) |
| bremsen | 0,740 g | 0,650 g | NS-R2: `BRAKE_CAP_G` 0,762 im wahren Rahmen, ABS. Winter: 1,5 s gehalten aus dem Tempoabfall, 0,0 s ABS, also Untergrenze |
| Reifengrenze Antrieb | 0,574 g | 0,574 g | `TRACTION_MAX_FORCE_N`. Die Beschleunigungs-Hülle (0,53 g) ist bis auf Gang 1 Motorkraft |
| wahres Tempo / `VehicleSpeed` | 0,971 | 0,972 | GPS, Status Punkt 9 |

Zum Vergleich gehalten: 0,5 s / 1 s / 2 s / 3 s quer aus dem Sensor NS-R2 0,83/0,82/0,75/0,70, Winter 0,85/0,81/0,76/0,71. Die früher genannten 1,15 g und 1,09 g sind kurze Spitzen. Gierrate·v liegt in Rutschern höher (Winter 1 s: 0,92 gegen Sensor 0,81), deshalb gilt der Sensor. Die Bremswerte 0,808 g (01.10., 1,5 s, ABS) passen nicht zur Regel „Mittel des Ereignisses“ hinter `BRAKE_CAP_G`; nicht geändert, das war ein Nutzerentscheid.

Ellipse quer/längs: 0,03 % (NS-R2) und 0,02 % (Winter) der 0,5-s-Punkte liegen außerhalb. TCS-Eingriffe liegen bei beiden Sätzen am Rand (Ellipsenwert p50 0,6, p90 1,03), n = 94 und 113. Die Grenze im Antrieb ist damit plausibel. Alle Logs sind Alltagsfahrten, quer ist das keine Grenzmessung, der Telefon-Fall mit ESP lag bei 1,0–1,1 g.

Zugkraftlücke je Gangpaar: p10 der Schaltungen unter Last (obere Hälfte Vorschalt-Beschleunigung): 1-2 0,30 s, 2-3 0,30 s, 3-4 0,45 s, 4-5 0,60 s, 5-6 0,40 s (n = 102/168/119/40/10). Rückschaltungen sind nicht gemessen, sie bekommen dieselbe Lücke. Mediane unter Last 0,40/0,50/0,90/1,50/0,95 s.

Wahres Tempo: Modelle rechnen in `VehicleSpeed`, die Strecke in Metern. `accel_true()` rechnet v und a um, die Modellparameter bleiben, der offene Neufit (Punkt 9) ist damit nicht erledigt. Probe am Pull 26.09. (1266 kg, 50–100 km/h wahr): mit Umrechnung 4,43 s, ohne 4,20 s, real 4,50 s.

**Wirkung auf der alternierend optimierten Linie, gleiche Linie, schrittweise:**

| Schritt | Runde | Differenz |
|---|---:|---:|
| Literatur μ=1,0, ATTACK, Bremse 0,762 g | 98,36 s | |
| + wahres Tempo | 98,83 s | +0,47 s |
| + gemessene Schaltlücken | 99,29 s | +0,46 s |
| + Quergrenze Winter 0,81 g | 106,89 s | +7,60 s |
| + Antriebsgrenze auf der Ellipse 0,57 g | 107,87 s | +0,98 s |
| + Bremsellipse Winter 0,65 g | 109,19 s | +1,32 s |

NS-R2 komplett 108,23 s; mit Quer-μ 1,0 oder 1,3 und sonst Log-Modell 101,01 s und 92,95 s. Die Quergrenze ist also die größte Unbekannte. Schaltungen: ATTACK 108,56 s, Median unter Last 109,60 s. Steigung und Querneigung gehen weiter nicht ein. Python-Skripte: Die alternierende Linie wird jetzt für Winter optimiert. Mittellinie mit Einfach-Löser ohne Schaltungen: Winter 118,28 s, NS-R2 116,82 s. Das Skript läuft nicht in der Tagespipeline, die Werte ändern sich also nur bewusst.

**Editor rechnet in Python.** `spreewaldring_racing_line_editor.py` ist jetzt ein lokaler Dienst (`http.server`, nur 127.0.0.1, Port 8732, Start per Skript oder launch.json `racing-line-editor`). Der Browser zeichnet und bedient nur noch, rund 1000 Zeilen JS-Physik sind weg (Datei 2887 → gut 2000 Zeilen). `simulate_lap_full()` in `spreewaldring_racing_line_optimal.py` ist die einzige Rundensimulation, einschließlich Teillast-Glättung, natürlichem Gasmodell und Gangverlauf; Pinsel, Fixpunkte, Optimierung und Lenkrate liegen im Editor-Skript. `results/spreewaldring_racing_line_editor.html` wird nicht mehr erzeugt und ist gelöscht, die Altgeometrie-Kopie läuft weiter eigenständig. Bearbeitungen liegen weiter im Browser unter demselben Schlüssel, aber der Ursprung ist jetzt `127.0.0.1:8732`: bisher dort gespeicherte Stände zieht er nicht mit. Beim Fahrzeugwechsel optimiert der Dienst die Linie neu; das Delta des natürlichen Gasmodells bezieht sich jetzt auf die Ausgangslinie im selben Modus.

Beweis der Gleichheit: Vor dem Umbau Referenzwerte aus dem JS-Editor aufgezeichnet (Rundenzeit, Summen von Tempo, Vorwärts-Tempo, Gang, internem Gang, Drehzahl, Teillast-, Brems- und Natürlich-Anteil, Bogenlänge, Lenkrate) für Winter, natürliches Gasmodell, NS-R2, Literatur und einen Stand mit drei Fixpunkten (zwei weich, einer hart). Alle Felder stimmen im Python-Kern überein. Zwischendurch vor dem Umbau: Rundenzeit JS und Python auf dem Punkt vor der Glättung identisch (108,72046883057224 s). Danach zwei Fehler behoben: Die Korrektur der Bremsinsel vom 08.09. fehlte im Python-Port (daher 0,7–0,9 s Unterschied). Eine Bremsinsel über die Rotationsnaht lief über das Array hinaus, im alten JS wäre das eine Endlosschleife gewesen, auf der Strecke trat das nicht auf, ein neuer Test hat es gefunden.

Beabsichtigte Abweichung: natürliches Gasmodell, Winter 112,18 → 111,61 s. Im ersten Einbau verglich die Vorausschau das Verhältnis zum Grip mit `lat_g` statt mit 1.

Im Browser geprüft (localhost:8732): Laden Winter 111,10 s, NS-R2 109,76 s, Literatur 100,19 s, natürlich 111,61 s; Mausziehen legt Fixpunkt an (+0,41 s), Rückgängig und Zurücksetzen stellen 111,10 s wieder her; Wiedergabe mit stehendem Start läuft; ungültige Anfragen ergeben 400; bei gestopptem Dienst Meldung im Editor. Antwortzeit Ziehen 129 ms, Optimierung 406 ms (lokal, rund 100 kB je Antwort).

Offen: Editor-Ausgangslinie (Kurven nacheinander, 111,10 s) ist langsamer als die alternierende Linie (109,19 s), der Start bleibt vorerst wie bisher. `spreewaldring_racing_line_search.py` hat einen eigenen Physik-Port, liest die entfallene HTML und läuft nicht mehr (scheiterte schon vorher an der Portprüfung).

### Nachtrag: Editor startet von der alternierenden Linie, Befund Gangwahl (2026-11-07)

Nutzerentscheid. Der Editor nimmt die beste Iteration aus `spreewaldring_racing_line_optimal_summary.json` statt der Kurven-nacheinander-Linie; nur die Iteration hat dieselben Punkte wie der Korridor. Ausgangslinie nach der Bereinigung: Winter 109,68 s (vorher 111,10 s), NS-R2 108,45 s, Literatur 98,90 s, natürliches Gasmodell Winter 110,05 s. Die neu gerasterte Endlinie lag bei 109,19 s; die 0,5 s Unterschied sind nicht zerlegt (10-cm-Randabstand, Lenkraten-Bereinigung und Raster kommen infrage). Im Browser geprüft: lädt ohne Konsolenfehler, Linie im Korridor, höchste Lenkrate 114 Grad/s.

Zwei Beobachtungen auf dieser Linie, nicht geändert:

- Haarnadel: Radius 9,3 m bei s = 1746 m, die Mittellinie hat dort 11,8 m. Die Linie läuft nah am Innenrand (130 von 832 Punkten am 10-cm-Randabstand) und wechselt auf rund 30 m von außen nach innen. Das Punktmassenmodell kennt keine Übergänge, es bevorzugt so eine V-Linie. Ein Fahrer würde das vermutlich runder fahren.
- Gangwahl: `derive_gear_trace` und der Vorwärtspass wählen den Gang nur nach Momentanbeschleunigung (15 % Hysterese) und berücksichtigen die Zugkraftlücke nicht. Mit den niedrigeren Kurventempi aus den Log-Modellen ergibt das 253 m je Runde in Gang 1 und 31 interne Schaltungen, etwa 2→1 bei 169 m und 1→2 bei 182 m. Test mit gesperrtem Gang 1: **109,23 s statt 109,68 s bei 16 Schaltungen**, die Schaltungen kosten also mehr als sie bringen. In den Logs ist Gang 1 mit geschlossener Kupplung über 25 km/h sehr selten (zügige Kurven über 0,5 g bei 25–40 km/h: Gang 2 61 %, Gang 3 34 %, Gang 1 5 %; über 0,7 g nur 6 Samples, alle Gang 1). Das ist Alltagsfahrt, keine Grenzfahrt. Vorschlag: Schaltkosten in die Gangwahl.

### Nachtrag: Gangplan für die ganze Runde (2026-11-07)

Nutzerentscheid. Erst per Vorausrechnung je Schaltung (120 m, Bleiben gegen Schalten mit Lücke) gebaut: 16 Schaltungen, 109,36 s, aber kurzsichtig. In der Kehre ging es in der Bremszone gratis in Gang 1, direkt nach dem Scheitel kostete die Rückkehr die Lücke; ohne Gang 1 war es mit 109,23 s schneller. Deshalb verworfen.

**`plan_gears()`** bestimmt den Plan für die ganze Runde: je Punkt und Gang die beste Ankunftszeit, Bleiben und Wechsel sind Übergänge (dynamische Programmierung, je Punkt und Gang nur die schnellste Ankunft, also eine Näherung). Mit Lücke kostet ein Wechsel zusätzlich 0,01 s, kostenlos 0,001 s, damit nichts ohne Nutzen schaltet. Verzögert das Auto ohnehin (Tempogrenze fällt), ist Schalten kostenlos. Der Plan überschreitet die Redline nicht. Die Tempogrenze kommt aus Kurven und Bremsen allein, nicht aus dem Vorlauf: Sonst pendelte der Plan (2/3/4 Durchläufe 109,12/109,34/109,12 s), jetzt sind sie identisch, und ±5 cm Linienänderung bewegen die Zeit typisch um 11 ms, höchstens 73 ms. Die Beschleunigung im Plan kommt aus einer Tabelle je Tempo-Rahmen (0,25 m/s), die eigentliche Fahrt rechnet exakt.

Der Vorwärtspass folgt jetzt dem echten Tempo (auf die Tempogrenze begrenzt) statt in Bremszonen einem Phantomtempo. Die Anzeige zeigt den gerechneten Gang, `derive_gear_trace` ist entfallen; die Spur beginnt am langsamsten Punkt mit freiem Gang, deshalb gibt es an der Naht keinen Sprung. Das frühere Bremspunkt-Kriterium der Anzeige (Rückwärts unter Vorwärts) bleibt gültig. In Bremszonen schaltet der Plan spät, das kostet nichts, sieht in der Drehzahlkurve aber tiefer aus, als ein Fahrer es zeigen würde (etwa 3→2 erst bei 31 km/h).

Vorher/nachher, Editor-Ausgangslinie Winter: 109,68 → **109,36 s**, 31 → **12 Schaltungen**, Gang 1 253 → **0 m**, maximale Drehzahl 7596 → 7500 U/min. Alternierende Linie neu optimiert: Winter 109,19 → 108,61 s, NS-R2 108,23 → 107,82 s. Editor: NS-R2 108,22 s, Literatur 99,14 s (auf der für Winter gebauten Ausgangslinie etwas langsamer als vorher mit 98,90 s, bei 19 Schaltungen), natürliches Gasmodell Winter 109,81 s. Eine Runde rechnet rund 120 ms, natürlich rund 300 ms, Ziehen im Browser 117 ms. Geprüft im Browser: Laden, Fahrzeugwechsel, Gasmodell, Ziehen und Zurücksetzen ohne Fehler.

Zerlegung neu auf der alternierenden Linie (gleiche Schrittfolge wie oben): Literatur 98,37 s, wahres Tempo +0,44 s, Schaltlücken +0,27 s, Quergrenze +7,68 s, Antriebsgrenze +0,71 s, Bremse +1,14 s, zusammen 108,61 s. NS-R2 107,82 s, mit Quer-μ 1,0 und 1,3 sonst Log-Modell 100,65 und 92,39 s. Schaltlücken ATTACK 108,43 s, Median unter Last 108,80 s: Mit dem Plan macht die Schaltzeit nur noch rund 0,4 s aus.

Offen: Ausgangslinie im Editor 109,36 s gegen 108,61 s für die neu gerasterte Linie (Randabstand, Lenkraten-Bereinigung, Raster; nicht zerlegt). Keine Prüfung gegen eine echte Runde, das Fahrermodell ist ein Bestfall mit zügigen, aber in den Logs belegten Schaltlücken.

### Korrektur: NS-R2-Quergrenze 0,911 g, Winterreifen raus aus der Streckensimulation (2026-11-07)

Nutzerhinweis: Die NS-R2-Werte in den Logs waren die Haftabrissgrenze, und die lag deutlich über 0,82 g. Zutreffend: Das Kriterium „1 s gehalten“ misst Dauerlast. Am Abriss bricht die Querbeschleunigung zusammen, sie lässt sich nicht eine Sekunde halten.

Nachgeprüft:

- Die stärksten NS-R2-Kurven laut Kurvenauswertung (bis 1,15 g) sind einzelne 100-Hz-Werte. Kurvenauswertung und `corner_peak_best.json` führen dabei noch die alten Namen der am 26.09. umbenannten Logs (`candump-2026-09-20_002313` = `…26_130440`, `004532` = `…26_135855`, `010853` = `…26_142216`, `020042` = `…26_154000`), für die neuen Namen fehlt die Kurvenauswertung. Nicht behoben.
- Rohsignal je Ereignis ab 0,9 g Spitze (15 Kurven): über 0,2 s gemittelt 0,67–0,94 g, über 0,5 s 0,60–0,91 g. Höchster Wert 15.09. (`171047`, t = 1880 s, 117 km/h): 0,94 / 0,91 / 0,89 g für 0,2/0,5/1 s, Gierrate·v 0,98 g, kein Eingriff, Gierrate passt zum Lenkwinkel (Haften). 01.10. t = 94,6 s: Leistungsübersteuern (Gierrate 19 Grad/s über dem Lenkmodell, APP 90 %, DSC und TCS aktiv) bei 0,87 g (0,2 s). Weitere TCS-/DSC-Ereignisse am Kurvenausgang unter Gas bei 0,82–0,92 g (0,2 s): kombinierte Grenze der Hinterachse.
- Handy-Logs: Die Gyro-Werte widersprechen dem GPS-Kurs (A111 27.08.: Gyro im Mittel 0,85 g über 7 s, früher 1,21 g über 4 s; GPS-Kursrate·v 0,54 g. 26.08. `154244`: Gyro 1,02 g, GPS 0,62 g). Der Halter-Fehler ist bekannt, die Handy-Werte gehen deshalb nicht ein. Der ESP-Fall 09.09. (`170146`, 1,14/1,02 g) stammt ebenfalls aus dem Handy-Gyro.

**Neu:** Quergrenze = höchstes 0,5-s-Mittel des CAN-Sensors über alle NS-R2-Logs: **0,911 g** (bisher 0,819 g). Ellipse: 0,027 % der Punkte außerhalb, TCS-Eingriffe Ellipsenwert p50 0,52, p90 0,95. Bremsen bleibt `BRAKE_CAP_G` im wahren Rahmen (0,740 g); das Plateau 0,81 g über 1,5 s am 01.10. (ABS) passt nicht zur Regel „Mittel des Ereignisses“, unverändert gelassen.

**Fehler von mir, behoben:** Ich hatte „Winter“ zum Standard-Fahrzeugmodell gemacht und Winter-Rundenzeiten gerechnet, entgegen der Nutzerregel vom 01.10. (keine Rundenzeit-, Ideallinien- oder Grip-Rechnungen mit den Winterreifen, im Logbuch und im Reifen-Memory). `mx5_vehicle_model.py` rechnet nur noch NS-R2, Editor und Skripte bieten Winter nicht mehr an. Die Winter-Zahlen der Abschnitte oben sind ungültig. Die Schaltlücken kommen weiter aus allen Logs (fahrerabhängig, so in der Regel vorgesehen).

**Ergebnis NS-R2:** alternierende Linie 103,71 s (Winter-Stand vorher 108,61 s, NS-R2 mit 0,82 g 107,82 s), Kurven nacheinander 104,85 s, Mittellinie (Einfach-Löser) 112,24 s, Editor-Ausgangslinie 104,39 s (Literatur 99,11 s), 11 Schaltungen, höchstens 7484 U/min, Querbeschleunigung höchstens 0,911 g. Zerlegung: Literatur μ=1,0 98,34 s; wahres Tempo +0,47, Schaltlücken +0,29, Quergrenze +3,37, Antrieb +0,56, Bremse +0,69 s. Empfindlichkeit Quer-μ 1,0 / 1,1 / 1,3 (Rest aus Logs): 100,62 / 97,48 / 92,42 s.

### Drehzahl-Limiter in der Rundensimulation, Gangplan mit Pareto-Front (2026-11-08)

Nutzerwunsch: die beobachtete Begrenzung über ~7000/min mitsimulieren. Messung und Werte: `logs/can-bus-status.md`,
„Limiter-Schwellen über alle Logs“. Umsetzung: `limiter_factor(rpm, gear)` in `spreewaldring_lap_simulation.py`
als `bias` auf die Antriebskraft in `accel_true()`, daran hängen Gangplan, Vorwärtsschritt, stehender Start und der
einfache Löser. `performance_simulation.py` und die validierten Fahrleistungsmodelle bleiben unverändert.

**Dabei gefunden, Gangplan:** `plan_gears()` behielt je Punkt und Gang nur die früheste Ankunft. Mit dem Limiter blieb
die Simulation auf der Geraden im 3. Gang bei 137 km/h hängen (7322/min, ~24 % Moment, 130 m lang, 103,87 s): Im 4.
Gang kam immer die gerade erst geschaltete Variante knapp am frühesten an, die früher geschaltete und schon
schnellere fiel raus. Jetzt bleibt je Punkt und Gang die Pareto-Front aus Zeit und Tempo. Laufzeit 0,08 → 0,18 s.
Ohne Limiter ergibt der neue Plan dieselben 103,71 s wie vorher.

**Dabei gefunden, einfacher Löser:** `accel_envelope()` (Mittellinie, `simulate_lap`) nahm das Maximum über alle Gänge
ohne Redline-Ausschluss. `torque_nm()` läuft über 7500/min flach weiter: Gang 1 lieferte bei 120 km/h (16 000/min)
4,5 m/s² statt nichts. Der Limiter-Faktor schneidet das ab. Mittellinie gemessen NS-R2 112,24 → 114,75 s, die alten
Mittellinien-Zeiten waren zu schnell.

**Ergebnis NS-R2:** alternierende Linie 103,71 → 103,76 s (3→4 jetzt bei 6379/min in einem Knick statt bei 7436/min,
2→3 bei 7340-7417/min, im 2. Gang höchstens 7477/min wie in den echten Zügen), Kurven nacheinander 104,85 → 104,88 s,
Referenzlinie natürliches Gas 105,13 → 105,16 s, Editor-Ausgangslinie 104,39 → 104,35 s (Literatur 99,11 → 99,16 s).
Der Limiter kostet auf dieser Strecke also kaum Zeit, weil er nur die Schaltpunkte nach vorn schiebt.

### Motorlast, Drosselklappe und Gaspedal aus dem simulierten Tempoverlauf (2026-11-08)

Nutzerfrage: Rechnet die Simulation ohne Motorlast, warum nutzen wir das Teillastkennfeld nicht? Die Rundensimulation
sucht die schnellste Runde: Gas ist dort Folge des Tempoverlaufs, keine Eingabe. Das Kennfeld (Drosselklappe →
Moment) gehört deshalb rückwärts hinein; für die Rundenzeit selbst braucht es das nicht.

**Umsetzung (`spreewaldring_lap_simulation.py`, `throttle_trace()`/`engine_controls()`):**
- Nötige Radkraft je Punkt = umgekehrtes `accel()`: Masse mit Motor-Drehträgheit × Beschleunigung aus v(s) + Luft +
  Rollen, im `VehicleSpeed`-Rahmen. Geteilt durch die Volllast-Radkraft = Anteil am Volllastmoment.
- Motorlast in der 0x167-Skala = Anteil × Kennfeld bei voller Drosselklappe (je Drehzahl 78-93 %, so liest 0x167 bei
  Vollgas). Drosselklappe = Kennfeld rückwärts, als TP-% wie im Dash. Pedal aus Drosselklappe × Drehzahl.
- Vollgas, wo die Simulation so stark beschleunigt wie der Motor kann (`accel_true`, mit Limiter und
  Traktionsgrenze): Pedal 100. Im Limiter fällt die Last, die Klappe schließt (TP < 90), das Pedal bleibt bei 100,
  wie im Auto, und der Dash-Schaltblitz blinkt blau. Schub und Bremsen: 0 (0x167 liest dort leicht negativ).
- Tabellen rechnet `mx5_vehicle_model.py` in `results/mx5_vehicle_model.json` (`throttle`): Kennfeld aus
  `partial_load_model.py` (LOO 6,8 pp, 124 Logs) und Pedal als Median je (Drosselklappe, Drehzahl) aus 51 CAN-Fahrten,
  Pedal ≥ 2 % und ruhig. Beide werden über der Drosselklappe monoton gemacht (dünne Bins, Nearest-Neighbor-Ränder:
  bei 7000/min und wenig Klappe stand sonst Pedal 100).
- **Verworfen:** Kennfeld direkt über dem Pedal (`partial_load_model.load_fit_points(x_channel="APP")`, neu):
  LOO 12,2 pp statt 6,8, und bei Pedal 0 und 4000-5000/min 43-62 % Moment. Das ist der Tempomat (Pedal 0, Klappe
  offen), den der Datalake nicht als Kanal hat.
- Pedal × Drosselklappe streut bei 50-80 % Pedal stark (IQR bis 45°, wenig Daten). Das Pedal ist deshalb eine
  Anzeige, keine Messgröße.

**Ergebnis alternierende Linie NS-R2:** 46 % der Punkte Vollgas, 35 % Pedal 0, 19 % Teilgas (Kurvenausgänge, wo die
Grip-Ellipse begrenzt: z. B. 58 km/h im 2., Pedal 20 %, Last 49 %). Rechenzeit 10 ms je Runde. Editor (Anzeige,
Export, stehender Start) und Dash zeigen jetzt dieses Pedal; Motorlast und Drosselklappe gehen mit ans Dash
(`can_backend.py` `EDITOR_FEED_KEYS`). Die Rundenzeiten ändern sich nicht.

### Kupplung in der Simulation (2026-11-08)

Nutzerwunsch: die Kupplung mitsimulieren. Die Rundenzeit rechnet schon mit der Zugkraftlücke je Schaltung (p10 unter
Last, `shift_gaps`); das Pedal selbst fehlte. Jetzt: gemessene Pedalverläufe aus den CAN-Logs (`CPP_PER_MZ` = 0x130 roh
× 0,5), Median je Art, in `mx5_vehicle_model.py` (`clutch_profiles()`, JSON-Abschnitt `clutch`).

| Art | Grundlage | Verlauf (Median) |
|---|---|---|
| Hochschalten | 114 zügige Schaltungen unter Last (unteres Viertel der Lücke), an Lückenbeginn/-ende ausgerichtet | 0,15 s vor der Lücke runter, bei Beginn 66 %, nach 0,1 s ~95 %; bei Lückenende 56 %, dann 38/28/20/13 % in 0,1-s-Schritten, nach ~0,6 s oben |
| Zurückschalten, ein Gang (> 30 km/h) | 251 | in 0,2 s auf 99 %, dann ~0,6 s bei 45-50 % (Zwischengas), nach ~1,5 s oben |
| Mehrere Gänge zugleich | 318 | ~0,4 s länger voll, sonst wie oben, nach ~2 s oben |
| Anfahren | 118 Alltagsanfahrten | ab ~56 % ausschleifen, Kupplung zu bei 17 km/h (2300/min) |

Die Kupplung schleift beim Hochschalten nach der Zugkraftlücke noch ~0,6 s und überträgt dabei schon Moment, deshalb
ist die Kupplungsphase (Median 0,49 s, unter Last oft > 1 s) länger als die Lücke (0,30-0,60 s).

**In der Simulation:** `simulate_lap_full()` gibt `shift_events` aus (Beginn, Lücke, von, nach, aus dem Gangplan der
letzten Vorwärtsfahrt). `clutch_trace()` legt die Verläufe im 0,05-s-Raster darauf: mit Lücke der Hochschalt-Verlauf
um die Lücke, ohne Lücke (Wechsel beim Bremsen, auch die seltenen kostenlosen Hochschaltungen dort) der
Zurückschalt-Verlauf, über den Rundenanfang hinweg. Der stehende Start im Editor nimmt den Anfahr-Verlauf (bis
17 km/h) und die Schaltungen des Sprints. Vor dem ersten Play steht die Kupplung auf 100 % (Auto steht eingelegt).
Alternierende Linie: 9 Schaltungen je Runde, Kupplung ~11 % der Zeit getreten. Nur Anzeige (Editor-Balken, Dash
über `Clutch_Pedal_Position_raw`, färbt dort die Ganganzeige); die Rundenzeit rechnet weiter nur mit der Lücke.
Grenzen: Alltagsfahrten, kein Rennstrecken-Schalten; das Anfahren ist für einen Vollgasstart nur eine Näherung.

### Umsetzen und enge Kehren: Prüfung gegen die Logs (2026-11-08)

Nutzerfrage: Wie bringen wir dem Modell das Umsetzen der Karosserie bei (offener Punkt „enge V-Linie in Kehren“)?
Anlass: Die Nutzerlinie (Editor-Edits, 102,94 s statt 104,35 s) gewinnt in 16 von 20 Abschnitten 0,02-0,24 s, also
keine einzelne Modelllücke; eine direkte Rundenzeit-Optimierung soll folgen.

**Umsetzen (NS-R2-CAN-Logs, 0,5-s-Mittel, über 30 km/h):** Querruck höchstens 1,8-2,7 g/s je Fahrt, p99,9 0,72 g/s;
Gierbeschleunigung (`YawRate_CAN`) höchstens 108 °/s², p99,9 38 °/s². Die Simulation verlangt auf beiden Linien
höchstens 2,2 g/s (Ausgangslinie) bzw. 2,1 g/s und 60 °/s², am meisten in der Kehre um Index 595 (R 17 m, 40 km/h)
und bei Index 659. Eine Umsetz-Grenze in Höhe des Gezeigten griffe also kaum; mit Alltagsniveau (p99,9) an ~2 % der Runde.

**Grip gegen Radius** (R = v/Gierrate, Querbeschl. 0,5-s-Mittel): höchstens 0,76 g (R < 12 m), 0,81-0,82 g (12-25 m),
0,75-0,82 g (25-75 m), 0,89-0,90 g (75-160 m). Oberhalb 0,7 g gibt es in engen Kurven nur wenige Fahrten (2-7 je
Bereich): Alltagsfahrten, die Werte sind Gezeigtes, keine Grenze. **Grenzanzeiger Lenkmodell** (Gierrate gemessen /
aus Lenkwinkel und Tempo vorhergesagt): bei R < 25 m 0,92-1,04 bis 0,8 g, das Auto folgt dem Lenkrad, die
Vorderachse schiebt nicht. Bei großen Radien fällt das Verhältnis mit der Querbeschleunigung (0,64-0,75); das ist
das normale Untersteuern bei Tempo, das das kinematische Lenkmodell nicht enthält, kein Grenzzeichen.
Die zwei stärksten Fälle in engen Kurven (0,81/0,82 g) sind Leistungsübersteuern mit TCS/DSC (Verhältnis 1,34/2,69):
01.10. `142300` t = 94,75 s (1. Gang, TCS ab Ellipsenwert ~1,0, also wie im Modell), 26.09. `154000` t = 1043,35 s
(2. Gang, APP ~50 %, TCS schon ab Ellipsenwert 0,5-0,7).

**Folgerung:** Kein Beleg für weniger Quergrip in engen Kurven und keine Umsetz-Forderung über dem Gezeigten. Die
V-Linie ist mit den Daten weder widerlegt noch bestätigt; eine radiusabhängige Grip-Grenze wäre geraten. Klären
würden es nur Daten am Limit in engen Kurven (Strecke oder abgesperrte Fläche). Für die geplante
Rundenzeit-Optimierung bleibt das Modell, mit Querruck ≤ 2,7 g/s und Gierbeschleunigung ≤ 108 °/s² als Leitplanke
(das Gezeigte), damit sie keine Übergänge erfindet, die das Auto nie gefahren ist.

### Ideallinie direkt auf die Rundenzeit optimiert (2026-11-08)

Nutzerwunsch: eine schnellere Linie als die eigene Editor-Linie (Edits-Liste vom 08.11., lokal
`data/track/spreewaldring_nutzerlinie_2026-11-08.json`, 102,94 s; Editor-Ausgangslinie 104,35 s). Streckenrand laut
Nutzer wie bisher (weiße Linie, keine Curbs; später, falls Curbs ins Modell kommen: zwei Räder drauf).

Neues Skript `scripts/spreewaldring_lap_time_optimizer.py`: Linie = Startlinie + periodischer kubischer Spline durch
Querversätze an 208 Stützpunkten (alle 4 Punkte, ~12 m). Koordinatenabstieg mit Schritten 0,4/0,2/0,1/0,05 m, je
Stützpunkt +/−, nur Verbesserungen > 0,1 ms bleiben. Grenzen: Korridor mit 0,10 m Puffer, Lenkrate ≤ 240 °/s,
Querruck ≤ 2,7 g/s und Gierbeschleunigung ≤ 108 °/s² (0,5-s-Mittel, höchste Werte der NS-R2-Fahrten, siehe
„Umsetzen und enge Kehren“). 0,17 s je Rundenrechnung, 6453 Rechnungen, 18 min.

**Ergebnis:** 102,94 → 101,28 s (−1,66 s), im Editor nachgerechnet 101,32 s. Die 0,04 s Unterschied: der Optimierer
erzeugt 10 statt 4 Einzelpunkt-Knicke im Radius, die der Editor (`smooth_single_point_notches`) glättet; ehrlich
sind 101,32 s. Der letzte Durchgang brachte noch 0,012 s, ausgereizt ist es nicht.
- Gewinn über fast alle Abschnitte, am meisten um die enge Kehre (Index 582-707: −0,62 s). Dort fährt die neue
  Linie mit höherem Mindesttempo (35,1 statt 32,9 km/h), also runder, nicht eckiger. Größter Versatz zur
  Nutzerlinie 1,6 m.
- Grenzen: Querruck 2,59 g/s (nahe der Leitplanke), Gierbeschl. 66 °/s², Lenkrate 113 °/s. Lenkweg kleiner
  (2289 statt 2435 Grad), Lenkumkehrungen ähnlich (108 statt 100).
- Leichte Welle zwischen Index 655 und 675 im Linienbild, passt zu den Radius-Knicken.

**Editor-Import:** Fixpunkte nur an den Stützpunkten taugen nicht (der Editor glättet dazwischen anders: bis 0,84 m,
103,13 statt 102,94 s an der unveränderten Startlinie). Harte Fixpunkte an allen 832 Punkten geben exakt dieselbe
Linie (Abweichung 0), eine Neuberechnung dauert dann ~6 s. Datei:
`results/spreewaldring_lap_time_optimizer_editor_import.json`. Weiter bearbeiten lässt sie sich so kaum (alle
Punkte hart). Bleibt offen: Knick-Grenze in den Optimierer, kleinere Schritte, anderer Startpunkt (Ausgangslinie)
gegen lokale Optima.

### Optimierte Linie ist die Editor-Ausgangslinie (2026-11-08)

Nutzerwunsch: die optimierte Linie beim Start laden. `load_editor_data()` nimmt `n_lat` aus
`results/spreewaldring_lap_time_optimizer.json`, wenn die Datei da ist und zur Punktzahl des Streckenmodells passt,
sonst wie bisher die beste Iteration der alternierenden Linie. Die einmalige Bereinigung (`pinned_optimize` ohne
Fixpunkte) glättet die Radius-Knicke: NS-R2 101,32 s (bisher 104,35 s), Literatur 96,01 s (bisher 99,16 s), höchstens
0,16 m Abweichung zur Optimierer-Linie. Im Browser gespeicherte Bearbeitungen setzen jetzt auf der neuen Linie auf.

### Passt die Beschleunigung der Simulation zu den Logs? (2026-11-08)

Nutzerfrage. Geprüft wird, was die Rundensimulation rechnet: `accel()` mit Limiter-Faktor und Traktionsgrenze,
Referenzmasse 1181 kg, Referenzluft 1,20 kg/m³, Schaltlücken p10 unter Last.

**Je Gang** (459 CAN-Vollgasabschnitte aus `drivetrain_model_validation_summary.json`, Stand 07.11.; Messung auf
flache Straße, Windstille, Referenzluft und -masse umgerechnet über die Modell-Differenzen je Abschnitt):

| Gang | n | gemessen/Simulation roh | bereinigt (p25-p75) |
|---|---:|---:|---|
| 1 | 10 | 0,73 | 0,80 (0,76-0,95) |
| 2 | 53 | 0,93 | 0,98 (0,93-1,01) |
| 3 | 102 | 0,97 | 0,99 (0,96-1,03) |
| 4 | 67 | 0,99 | 1,00 (0,98-1,05) |
| 5 | 73 | 1,02 | 1,04 |
| 6 | 154 | 1,12 | 1,16 |

NS-R2 und Winter getrennt gleich (Gang 2-4 0,97-1,01). Nach Drehzahl (Gang 2-4, bereinigt): 1,05 (2000-3000),
1,00 (3000-5000), 0,99 (5000-6000), 0,98 (6000-6800). Roh ist die Simulation im 2. Gang ~7 % zu schnell, das sind
Steigung, Wind, Beifahrer und Luftdichte der echten Fahrten, nicht das Modell.

**Durchzüge mit Schaltungen** (wahre km/h, APP ≥ 95 % außer Schaltdellen < 1,2 s, keine Bremse; Simulation mit
Luftdichte des Tages, Masse der Fahrt und dem echten Startgang, Steigung nicht bereinigt):
50-100 n=11 real 4,52 s / Sim 4,70 s (0,95); 80-130 n=13 5,80 / 6,14 s (0,99); 100-150 n=7 8,02 / 8,18 s (0,95).
Mit der Median-Schaltlücke statt p10 wäre die Simulation noch 0,2-0,5 s langsamer. Die Durchzüge mit einer
Schaltung sind ~4 % schneller als die ohne, das deutet auf eine etwas kleinere wirksame Lücke bei harten Zügen
(n klein, Steigung offen). Lässt man die Simulation selbst den Gang wählen, startet sie bei 50 km/h im 1. und
schaltet zweimal (4,84 s); auf der Runde kommt der 1. Gang nicht vor.

**Fazit:** In den Gängen der Runde (2-4) liegt die Simulation innerhalb von 2 %, über ganze Durchzüge ist sie 1-5 %
vorsichtig. Gang 1 ist ~20 % zu optimistisch (Traktion/TCS, betrifft nur den stehenden Start im Editor), Gang 5/6
zu pessimistisch (offener Punkt, auf der Runde nicht genutzt). Referenzluft und Referenzmasse gehören zur Rundenzeit
dazu: an einem kalten Tag ohne Beifahrer wäre das Auto einige Prozent schneller.


## Oschersleben: Streckenmodell, Simulation und Streckenwahl im Editor (2026-11-08)

Nutzerauftrag: weitere Strecke simulieren, Motorsport Arena Oschersleben. Danach: im Editor zwischen den Strecken umschalten. Nutzerentscheid: A-Kurs (S-Kurve nach Start/Ziel, Betreiber 3,667 km) reicht, die 90-Grad-Variante (3,696 km) wird nicht gebaut. Skripte `scripts/oschersleben_track_model.py`, `scripts/oschersleben_lap_simulation.py`, Test `scripts/test_oschersleben_track_model.py`.

**Quellen:** OSM (acht `raceway`-Wege bilden die Runde, jeder Anschluss ist ein gemeinsamer Knoten, keine angenommene Schließung, 3672,4 m). Orthofoto DOP20 per WMS und DGM1 per WCS vom LVermGeo Sachsen-Anhalt (dl-de/by-2-0), EPSG:25832 statt 25833, weil die Strecke in Zone 32 liegt (Maßstabsfehler 0,01 % statt 0,04 %). Die WCS-Antwort ist multipart, das TIFF wird herausgeschnitten.

**Verfahren:** `build_segment()` aus `spreewaldring_track_model.py` unverändert. Linienkarte mit dem PhotoCraft-Rezept direkt in numpy (Graustufen, Hochpass σ = 6, Tonwerte 128–178), Asphaltkarte über Sättigung < 0,13. Nur die Hauptschleife, keine Boxengasse.

**Ergebnis:** Länge 3669,1 m (3D 3669,4; Betreiber 3667), Breite Median 11,07 m (p5 10,63, p95 12,93; Betreiber 11–13, Start-Ziel-Gerade rund 12,7), Randlinie gesehen 99 / 98 %, im Uhrzeigersinn (Betreiber: rechts). Getrennt nach Kurvenrichtung (R < 100–200 m, gleiches Ergebnis) **14 Kurven, 7 links und 7 rechts, wie der Betreiber**. OSM-Knoten liegen p95 1,6 m neben der Mittellinie. Ränder am Foto kontrolliert, auch an der S-Kurve: Die bis zu 17,8 m Breite bei s ≈ 730–790 m sind die echte Aufweitung der weißen Linien an der Einmündung der Variante. Start-Ziel-Linie ist der Schachbrettstreifen bei s = 251 m. Höhe 81,2–88,1 m, 18 m bergauf je Runde, Steigung |p50| 0,95 %, |p95| 1,96 %, Querneigung |p50| 2,5 %.

**Rundenzeit** (gleiche Physik `simulate_lap_full()`, NS-R2 aus den Logs, 0,91 g quer, 0,74 g Bremse):

| Linie | Zeit |
|---|---:|
| Mittellinie | 133,76 s |
| Alternierend (beste Iteration 5), Editor-Bereinigung | 120,69 s |
| Alternierend, Literatur μ = 1,0 | 114,24 s |
| Alternierend, Literatur μ = 1,3 | 104,76 s |

Spitze 174 km/h, langsamster Punkt 61 km/h. Fremde Runden zur Einordnung, Layout und Reifen meist unbekannt: MX-5 NC 2.0 Serie 2:04,9 (FastestLaps), NC 1:44,8 und NB 1:50,0 (LapMeta), iRacing MX-5 Cup etwa 1:38–1:39. Das Log-Modell liegt nah am Serienauto, weil die Grenzen aus Alltagsfahrten stammen. Keine eigene Fahrt dort, also keine Prüfung gegen die Realität.

Steigung und Querneigung sind nicht in der Physik. Grobe Abschätzung für die Steigung (nur Beschleunigungsphasen neu integriert, durch das Bremsprofil begrenzt): unter 0,1 s, weil sich bergauf und bergab ausgleichen. Das ist keine Rechnung mit Steigung im Modell.

**Editor:** `TRACKS` im Editor, Auswahlfeld „Strecke“ in der Kopfzeile, je Strecke eine Seite (`/?track=oschersleben`), eigene Bearbeitungsliste im Browser (Spreewaldring-Schlüssel unverändert), Strecke lädt erst beim ersten Aufruf. API-Anfragen tragen `track`. Kurvennummern für Oschersleben sind die eigene Zählung in Fahrtrichtung ab Start/Ziel (`corners_by_direction()`), nicht zwingend die offizielle Nummerierung. Geprüft im Browser: Spreewaldring weiter 101,32 s (832 Punkte), Oschersleben 120,74 s (1224 Punkte), Bearbeitung mit hartem Fixpunkt rechnet, unbekannte Strecke wird abgelehnt.

**Nachtrag (08.11.2026), Linie direkt auf die Rundenzeit:** `oschersleben_lap_simulation.py --optimize` (Koordinatenabstieg aus `spreewaldring_lap_time_optimizer.py`, Start alternierende Linie, Spline alle 12 m, 9532 Rechnungen, 48 min): **120,69 → 118,92 s**, Spitze 174,2 km/h, langsamster Punkt 61,0 km/h. Grenzen eingehalten: Lenkgeschwindigkeit 43 °/s, Querruck 2,70 g/s (Grenze 2,7), Gierbeschleunigung 57 °/s². Der Gewinn von 1,5 % ist kleiner als am Spreewaldring (2,9 %). Der Querruck liegt am Anschlag, die Leitplanke begrenzt die Linie also mit.

Im Editor startet die Strecke mit 119,23 s, unbearbeitet angezeigt 119,26 s. Ursache gemessen: `smooth_single_point_notches()` in `pinned_optimize()` glättet 24 Radius-Ausreißer der Spline-Linie (bis 0,38 m seitlich) und kostet 0,31 s; Reihenfolge der Punkte und Klemmung ändern nichts (118,924 s). Am Spreewaldring beträgt derselbe Effekt nur rund 0,04 s. Nicht geändert.

**Nachtrag (08.11.2026), Nutzerlinie Oschersleben:** Bearbeitungsliste des Nutzers aus dem Editor (33 weiche Fixpunkte, Pinsel 75 m, `data/track/oschersleben_nutzerlinie_2026-11-08.json`) ergibt über `recompute_from_edits()` **117,95 s**, also 0,98 s schneller als die direkt optimierte Linie (118,92 s) und 1,28 s schneller als die Editor-Ausgangslinie (119,23 s). Grenzen eingehalten: Lenkgeschwindigkeit 41,6 °/s, Querruck 2,69 g/s (Grenze 2,7), Gierbeschleunigung 53 °/s². Die Linie nutzt die Breite stärker (329 von 1224 Punkten höchstens 0,15 m am Korridorrand, optimiert 89), ist 10 m länger (3596 gegen 3586 m) und liegt bis 6,0 m neben der optimierten. Der Gewinn verteilt sich auf fast alle Abschnitte, nur einer ist 0,07 s langsamer. Der Koordinatenabstieg (Start alternierende Linie, Schritte bis 0,4 m je Stützpunkt) ist dort also in einem lokalen Optimum hängen geblieben, wie schon am Spreewaldring, wo die Nutzerlinie den Ausgang ebenfalls schlug.

## Echte Ideallinie: zeitoptimales Optimalsteuerungsproblem, Oschersleben (2026-11-08)

Nutzerauftrag: recherchieren, wie eine echte Ideallinie berechnet wird, und sie für Oschersleben rechnen; alles an der Linienberechnung darf sich ändern, die Mazda-Modelle nicht. Skript `scripts/racing_line_ocp.py`, Test `scripts/test_racing_line_ocp.py`, neue Abhängigkeit CasADi 3.8.2 (mit IPOPT) in der `.venv`.

**Recherche:** Stand der Technik ist das Minimum-Lap-Time-Problem mit freier Bahn: Linie und Tempo sind ein gemeinsames Optimalsteuerungsproblem mit der Rundenzeit als Ziel, direkt transkribiert und mit einem NLP-Löser gelöst (Veneri/Massaro 2019 quasistationär mit freier Bahn; Christ/Heilmeier TUM, `global_racetrajectory_optimization`, CasADi und IPOPT). Minimalkrümmung ist nur eine Näherung: arXiv 2511.13522 nennt rund 4 % Verlust gegen Minimalzeit. Fahrpraxis als Gegenprobe: später Scheitel vor langen Geraden, Kompromisslinie in Kurvenfolgen.

**Fund, der alle bisherigen Linien betrifft:** `simulate_lap_full()` sieht die Krümmung nur über Punkte ±15 m (Menger). Der erste NLP-Lauf nutzte das aus: 113,09 s mit Knicken, die das Fenster nicht sieht (rechnerisch 16 g im 3-m-Fenster). In schwächerer Form steckt das in den bisherigen Linien, die Editor-Ausgangslinie hatte es schon vor der Nutzerbearbeitung:

| Linie | Simulation (15 m) | feines Fenster (6 m) | a_lat im 9-m-Fenster |
|---|---:|---:|---:|
| Koordinatenabstieg | 118,92 s | 126,22 s | 1,38 g |
| Editor-Ausgang | 119,23 s | 125,70 s | 1,35 g |
| Nutzerlinie | 117,95 s | 130,96 s | 1,40 g |
| **Optimalsteuerung** | **113,27 s** | **113,37 s** | 0,93 g |

Die alten 15-m-Zeiten waren also zu günstig. Die Rangfolge zwischen Nutzerlinie und Koordinatenabstieg ist im feinen Fenster gedreht, aber beide Linien tragen Knicke, das feine Fenster bestraft sie hart.

**Formulierung:** Je Punkt (3-m-Raster) Querversatz n, Tempo v, Beschleunigen, Bremsen. Punktkoordinaten kartesisch, damit dieselbe Krümmung wie im Simulator gilt. Grip-Ellipse des Vehicle auf der Krümmung in voller Rasterauflösung und auf der 15-m-Fenster-Krümmung, an beiden Abschnittsenden. Antrieb als Volllast-Hüllkurve über die Gänge aus `accel_true`. Korridor wie bisher (Außenkante weiße Linie, 0,10 m Abstand). Querruck im 0,5-s-Mittel als Grenze, Punktpaare aus der vorigen Lösung, äußere Iterationen. Kleine Strafe auf die Krümmungsänderung für stetige Krümmung. Schaltlücken kennt das NLP nicht, deshalb wird nur mit der unveränderten Simulation bewertet.

**Prüfungen:**

- Analytisch (Test): Kreisring, die Lösung fährt innen am Grip-Limit.
- Eigene Rechnung unabhängig vom Simulator (Spline, analytische Krümmung, Vor-/Rückwärtspass, ohne Schaltlücken): 113,42 s.
- Querbeschleunigung 0,91–0,94 g in Fenstern von 3 bis 24 m, kleinster Radius 34,9 m, keine Knicke.
- Fünf Startlinien (Mittellinie 133,8 s, Koordinatenabstieg, Nutzerlinie, zwei Zufallsstarts mit rund 170 s) enden in derselben Linie, höchstens 0,24 m Abweichung, 113,36–113,38 s.
- Raster 1,5 m statt 3 m: höchstens 0,14 m Abweichung.
- Grenzen: Querruck 2,44 g/s (Grenze 2,7), Gierbeschleunigung 44 °/s² (108), Lenkgeschwindigkeit 41 °/s (240). Spitze 174,8 km/h, langsamster Punkt 64,3 km/h, Länge 3611 m, 9 Schaltungen, nur Gänge 2–4.
- Jede Kurve berührt die Innenseite bis auf den Korridorabstand. Scheitel im letzten Drittel vor langen Geraden: K3 bei 73 % der Kurve (312 m Gerade danach), K14 bei 59 % (678 m); schnelle Kurven um die Mitte. K2 und K7 sind lange Kurven (rund 200 m) mit frühem ersten Berühren, nicht einzeln untersucht.

**Einschränkungen:** Das NLP findet ein lokales Optimum, die Starts sprechen für dasselbe, beweisen aber kein globales. Das Fahrzeug bleibt quasistationär (0,911 g, Log-Untergrenze, keine Lastverschiebung). Keine eigene Fahrt dort. Der Editor rechnet weiter mit dem 15-m-Fenster und kann beim Bearbeiten wieder Knicke zulassen.

**Editor:** Oschersleben startet jetzt mit dieser Linie (Editor-Ausgang 113,27 s, die Ausreißer-Glättung ändert sie nicht), neuer Speicherschlüssel `..._edits_v2`, die alte Liste bleibt im Browser unter v1 und in `data/track/oschersleben_nutzerlinie_2026-11-08.json`.

**Nachtrag (08.11.2026), Rundensimulation auf feine Krümmung umgestellt (Nutzerentscheid):** `simulate_lap_full()` rechnet jetzt mit ±6 m (`LAP_CURVATURE_WINDOW_M`) statt ±15 m, das Fahrzeugmodell ist unverändert. `CURVATURE_WINDOW_M` bleibt für Lenkrate, Kurvenvorzeichen und Streckenkarten. Auch Editor, Koordinatenabstieg und alternierende Optimierung rechnen dadurch mit ±6 m, die Grenze des Knick-Problems ist also an der gemeinsamen Stelle behoben. `racing_line_ocp.py` nutzt dasselbe Fenster.

| Linie | vorher (±15 m) | jetzt (±6 m) |
|---|---:|---:|
| Oschersleben, Ideallinie neu gerechnet | 113,27 s | **113,40 s** |
| Oschersleben, Mittellinie | 133,76 s | 137,01 s |
| Oschersleben, Nutzerlinie (neu durch die Editor-Rechnung) | 117,95 s | 123,60 s |
| Spreewaldring, Editor-Ausgang | 101,32 s | **109,71 s** |
| Spreewaldring, Nutzerlinie | 102,94 s | 110,18 s |
| Spreewaldring, Mittellinie | 114,75 s | 117,30 s |

Die neue Oschersleben-Ideallinie ist wieder von drei Startlinien aus praktisch gleich (113,40–113,41 s), Querruck 2,69 g/s, im 3-m-Fenster 0,95 g. Am Spreewaldring ist die Ausgangslinie nicht neu berechnet: 109,71 s ist die alte, geknickte Linie unter ehrlicher Krümmung (3-m-Fenster 1,64 g), nicht die erreichbare Zeit. Alle Rundenzeiten vor diesem Eintrag gelten für das ±15-m-Fenster.

**Nachtrag (08.11.2026), Ideallinie Spreewaldring:** `racing_line_ocp.py --track spreewaldring` (±6 m Krümmung, NS-R2) ergibt **101,36 s** in `simulate_lap_full()`. Mittellinie, alte Editor-Ausgangslinie und Nutzerlinie enden gleich (101,358 s), zwei Zufallsstarts (178 und 177 s) laufen in dieselbe Linie (höchstens 0,24 m Abweichung, je nach Querruck-Iteration 101,28 s). Vergleich unter ±6 m: Editor-Ausgang vorher 109,71 s, Nutzerlinie 110,18 s, Mittellinie 117,30 s. Dass die 101,36 s fast den alten 101,32 s gleichen, ist Zufall, jene galten fürs ±15-m-Fenster und eine Linie mit Knicken.

Prüfungen: eigene Spline-Rechnung (analytische Krümmung, ohne Schaltlücken) 101,99 s, 0,6 s über der Simulation, weil das ±6-m-Fenster in den engen Kehren die Krümmung etwas unterschätzt; Scheiteltempo dort 0,2–0,6 km/h niedriger. Querbeschleunigung 0,97 g im 3-m-Fenster, 0,91 g ab 6 m, kleinster Radius 12,2 m. Raster 1,5 m: höchstens 0,30 m Abweichung. Querruck 2,42 g/s, Gierbeschleunigung 71 °/s² (108), Lenkgeschwindigkeit 108 °/s (240). Spitze 154 km/h, langsamster Punkt 38 km/h, 7 Schaltungen, Gänge 2–4. Das NLP-Ziel (102,57 s) enthält die Strafe auf die Krümmungsänderung, die in den Kehren stärker wirkt.

Editor: Spreewaldring startet mit dieser Linie (Editor-Ausgang 101,36 s), neuer Speicherschlüssel `..._edits_v4_ideallinie`. Die alte Liste bleibt im Browser unter v3, frühere Nutzerlinie in `data/track/spreewaldring_nutzerlinie_2026-11-08.json`.

## Oschersleben: Boxengasse im Streckenmodell (2026-11-08)

Nutzerauftrag mit Skizze auf dem Editor-Bild (rot Fastlane, grün Arbeitsbereich vor den Boxen, gelb Zu-/Ausfahrt), Hinweis: Turm und Boxengebäude werfen Schatten auf die Boxengasse. Ablauf in `scripts/oschersleben_track_model.py` (`build_pit()`), neue Segmente im Modell-JSON, die Hauptschleife ist unverändert (Abweichung 0,0 m), Ideallinie und Rundenzeiten gelten weiter.

**Skizze aufs Orthofoto:** Bild per Mehrskalen-Korrelation auf das DOP gelegt (Maßstab 1,096 DOP-Pixel je Bildpixel, Korrelation 0,94). Querprofil in der Mitte, quer zur roten Linie: sonniger Asphalt am Mauerfuß bis +1,6 m, Schatten ab −0,5 m, gestrichelte Markierung bei −2,75 m (nur im 92-%-Quantil längs erkennbar), dunklerer Streifen −3,5 bis −7,5 m, Gebäudefront bei −10,8 m.

**Nutzerentscheide (nachgefragt):** Rot und Grün sind ungefähre Mitten; die Grenze Fastlane/Arbeitsbereich ist die gestrichelte Markierung. Die gelben Pfeile sind Anbindungen ans Fahrerlager (Ost um den Turm in die Boxengasse, West aus der Boxengasse ins Fahrerlager).

**Verfahren:** Einfahrt und Ausfahrt mit `build_segment()` aus Bild und OSM-Weg 89254337. Vor den Boxen keine verfolgbare Linie wegen des Schattens: Mauerfuß (hell → Asphalt) und Gebäudefront (dunkel → hell) je als Gerade gefittet, Ausreißer werden verworfen. Die Einfahrt beginnt an der weißen Querlinie vor Kurve 14, davor ist sie noch Strecke (ein erster Versuch ab dem OSM-Abzweig lief 30 m übers Kiesbett). Die Fahrerlager-Anbindungen sind nur Mittellinien, dort ist die Fläche offen.

| Segment | Länge | Breite Median |
|---|---:|---:|
| `pit_entry` | 491,8 m | 4,70 m |
| `pit_fastlane` | 267,0 m | 4,05 m |
| `pit_work_area` | 249,0 m | 8,83 m |
| `pit_exit` | 310,1 m | 6,21 m |
| `paddock_east` | 24,0 m | nur Mittellinie |
| `paddock_west` | 19,9 m | nur Mittellinie |

Einfahrt + Fastlane + Ausfahrt 1068,9 m; der OSM-Weg ab dem Abzweig hat 1098 m, die Differenz sind die 30 m bis zur Querlinie. Mauerfuß und Gebäudefront passen zu 88 / 86 % der Stationen, die Markierung liegt 4,05 m neben dem Mauerfuß (das Querprofil allein ergab etwa 4,3 m). Die Ausfahrt ist am Zusammenschluss bis 9,3 m breit (p95), dort gibt es keine Trennlinie zur Strecke.

**Nicht gemacht:** Keine Boxenstopp- oder Boxengassen-Zeit, keine Anzeige im Editor, Geschwindigkeitsbegrenzung nicht modelliert.

**Nachtrag (08.11.2026), Boxengasse im Editor:** Oschersleben zeichnet die Boxengasse als reine Anzeige unter die Strecke (`pit_segments` in `TRACKS`, `load_pit_segments()`): Einfahrt, Fastlane und Ausfahrt blau, Arbeitsbereich orange, Fahrerlager-Anbindungen gestrichelt, dazu ein Legendeneintrag. Die Rundensimulation fährt sie nicht. Spreewaldring bleibt ohne Anzeige, dessen Modell-Segmente sind nicht eingetragen. Geprüft im Browser: Oschersleben 113,40 s, Spreewaldring 101,36 s, keine Konsolenfehler.

**Nachtrag (08.11.2026), Boxenstart in der Wiedergabe:** Nutzerskizze: bis zur gelben Linie höchstens 80 km/h, in der Box Mittellinie in moderatem Tempo, orange Linie als Anschluss an die Ideallinie. Die Skizze liegt per Korrelation (0,90) auf dem Orthofoto, die gelbe Linie trifft die weiße Querlinie am Westende der Boxen. `pit_out_path()` (Modell) und `pit_start_trace()` (Editor) ersetzen in Oschersleben den stehenden Start, Spreewaldring bleibt beim alten Start. Reine Anzeige wie dieser, die Rundenzeit bleibt 113,40 s.

Start vor der mittleren Box (Station 138 des Arbeitsbereichs), weich auf 30 m auf die Fastlane-Mitte, dann Mittellinie der Ausfahrt und ab der Kehre die orange Linie. Geschätzte Alltagswerte, nicht aus den Logs: 1,2 m/s² Beschleunigung, 2,0 m/s² Querbeschleunigung, Hochschalten bei 2800 U/min (`PIT_*` im Editor). Hinter der gelben Linie einmal Zurückschalten (höchstens 4500 U/min), dann Vollgas bis zur Grip-Grenze, Bremsen vor der Kehre und vor dem Anschluss. Übergabe in die Runde, sobald das Rundentempo erreicht ist.

Ergebnis: rund 33,5 s Dauer, an der gelben Linie 59,6 km/h (das Limit von 80 wird bei dieser Beschleunigung nicht erreicht), Pedal in der Box p50 22 %, höchstens 36 %. Danach bis 105 km/h, Kehre in der Mitte der Ausfahrt mit R ≈ 8 m (Tempo dort über die Grip-Grenze, rund 31 km/h), Übergabe bei 67 km/h ohne Tempo-Sprung. Der erste Skizzenpunkt der orangen Linie lag innen in der Kehre und wird nicht benutzt. Editor-Prüfung über `__editorDebug.tickStandingStart`, weil der verdeckte Browser-Bereich keine Animationsbilder rechnet.

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-11-10)

- `candump-2026-11-09_081622`, Masse=1181.0kg (Tank ~29.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-09_145703`, Masse=1179.4kg (Tank ~27.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-10_082104`, Masse=1177.7kg (Tank ~25.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-10_154836`, Masse=1175.9kg (Tank ~22.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 5 -> 6 (upshift): 0.96s (vorher 0.98s), candump-2026-11-10_154836 @ t=2174.9s.

## Schwingung: Hankook-Winter vs. NS-R2 (2026-11-10)

Vergleich aller `results/can_vibration_summary_candump-*.json` nach Reifensatz (01.10. ausgelassen, Wechseltag). Je Log der Median-mg-Wert der 1. Radordnung, dann Median über Logs [IQR].

| | NS-R2 205/40 R17 (57 Logs, 11.–30.09.) | Hankook 195/50 R16 (63 Logs, 02.10.–10.11.) |
|---|---|---|
| längs 40–70 km/h | 2,4 mg [2,1–2,9] | 2,2 mg [1,8–2,5] |
| längs 70–100 | 4,0 [2,9–7,4] | 2,3 [2,0–3,2] |
| längs 100–130 | 9,1 [8,4–11,3] | 4,5 [4,1–5,2] |
| längs 130–200 | 17,1 [15,6–18,2] | 8,0 [7,1–9,6] |
| quer 40–70 | 8,1 [7,2–9,1] | 3,7 [3,2–4,1] |
| quer 70–100 | 7,5 [6,6–8,3] | 3,3 [2,9–4,5] |
| quer 100–130 | 8,9 [7,9–11,6] | 4,6 [4,0–5,9] |
| quer 130–200 | 23,0 [17,2–38,5] | 11,1 [9,8–13,6] |
| Spitze auf Radordnung (längs/quer) | 44 % / 45 % | 38 % / 37 % |

Befund: Radordnungs-Schwingung mit den Hankook ab 70 km/h etwa halbiert, quer in allen Bändern; IQRs überlappen nicht. Sprung genau am Wechsel (100–130 km/h längs je 10-Tage-Block: 9,9 / 8,6 → 4,1 / 3,3 / 4,3 / 5,1 / 5,1 mg), danach stabil, kein Trend innerhalb der NS-R2-Zeit. Ursache nicht trennbar: Reifen (Flankenrisse, Niederquerschnitt) und Felge/Auswuchtung wechselten gleichzeitig, außerdem Jahreszeit/Strecken. Leichter Anstieg Nov. (5,1 vs. 4,1 mg) nur beobachten.

## Automatischer Lauf: 8 neue CAN-Logs uebernommen (2026-11-14)

- `candump-2026-11-11_081018`, Masse=1174.0kg (Tank ~20.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-11_090224`, Masse=1172.6kg (Tank ~18.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-11_152522`, Masse=1171.6kg (Tank ~17.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-12_080923`, Masse=1170.0kg (Tank ~14.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-12_154819`, Masse=1168.4kg (Tank ~12.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-14_104203`, Masse=1242.5kg (Tank ~11.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-14_105221`, Masse=1267.5kg (Tank ~45.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-14_112550`, Masse=1267.4kg (Tank ~44.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- dgm_gap: candump-2026-11-11_081018 t=734-745s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- shift_record: Neue Bestzeit 5 -> 6 (upshift): 0.86s (vorher 0.96s), candump-2026-11-12_154819 @ t=1791.5s.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-11-16)

- `candump-2026-11-16_081121`, Masse=1191.5kg (Tank ~43.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-16_161509`, Masse=1208.5kg (Tank ~41.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 25% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 0.94 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=3).

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-11-17)

- `candump-2026-11-17_082456`, Masse=1188.2kg (Tank ~39.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-17_164257`, Masse=1186.5kg (Tank ~37.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 4 -> 5 (upshift): 0.90s (vorher 0.94s), candump-2026-11-17_164257 @ t=3096.1s.

## Automatischer Lauf: 1 neue CAN-Logs uebernommen (2026-11-18)

- `candump-2026-11-18_155537`, Masse=1184.6kg (Tank ~34.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 1.14 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=1).

## Automatischer Lauf: 7 neue CAN-Logs uebernommen (2026-11-22)

- `candump-2026-11-21_112203`, Masse=1258.7kg (Tank ~33.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-21_120535`, Masse=1253.9kg (Tank ~26.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-21_121227`
- `candump-2026-11-21_121732`, Masse=1249.8kg (Tank ~21.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-21_144702`, Masse=1253.7kg (Tank ~26.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-21_150439`, Masse=1177.7kg (Tank ~25.1 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-11-21_190853`, Masse=1251.8kg (Tank ~23.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-11-21_121227: exit code 1: Kein LateralAcc_CAN fuer log_id='candump-2026-11-21_121227'

- script_error: .venv/bin/python scripts/can_brake_event_analysis.py candump-2026-11-21_121227: exit code 1: Bremsdruck/Speed/Laengsbeschleunigung fehlt fuer log_id='candump-2026-11-21_121227'

- script_error: .venv/bin/python scripts/can_vibration_analysis.py candump-2026-11-21_121227: exit code 1: LateralAcc_CAN fehlt fuer log_id='candump-2026-11-21_121227'

- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-11-21_150439: exit code 1: Kein LateralAcc_CAN fuer log_id='candump-2026-11-21_150439'

- script_error: .venv/bin/python scripts/can_brake_event_analysis.py candump-2026-11-21_150439: exit code 1: Bremsdruck/Speed/Laengsbeschleunigung fehlt fuer log_id='candump-2026-11-21_150439'

- script_error: .venv/bin/python scripts/can_vibration_analysis.py candump-2026-11-21_150439: exit code 1: LateralAcc_CAN fehlt fuer log_id='candump-2026-11-21_150439'


## Pipeline: Leer- und Zubehör-Logs überspringen (2026-11-22)

Die 6 `script_error` vom Lauf heute früh kamen nur von zwei Nicht-Fahrten:
- `candump-2026-11-21_121227`: Zündung auf Zubehör, Motor aus, ~4 min im Stand. Nur 32 IDs
  (~400 Frames/s statt ~2900), keine Antwort auf 0x7E0/0x720 (PCM aus), kein 0x340, Handy-GPS
  ≤ 0,5 kn. Es fehlen alle Motor-/ABS-/Lenkungs-IDs.
- `candump-2026-11-21_150439`: 0 Byte, ifstats/clockstate auch leer, 18 s nach Ende von
  `144702`. Der Pi war nach kurzem Zündungs-Ein sofort wieder stromlos (vgl. USV-Plan).

`run_daily_pipeline.py` prüft jetzt nach dem Datalake-Bau je neuem CAN-Log, ob die dekodierte
Datei `Lateral_Acc_Raw` enthält (`_is_drive_log()`). Ohne das Signal bleibt das Log im
Datalake, aber Masse (Schritt 7) und alle Auswertungen ab Schritt 8 überspringen es. Im Report
steht statt `script_error` ein Info-Befund `can_log_no_drive`. Ein im Stand laufender Motor zählt
weiter als Fahrt-Log (das Signal ist dann da, die Analysen liefern 0 Ereignisse). Den
Masse-Eintrag für 150439 (1177,7 kg, reine Tankbuch-/SOLO-Annahme) habe ich aus
`data/log_mass_overrides.json` entfernt.

## Reifenwechsel 20.11.2026: neue Falken-Winterreifen statt Hankook

**Nutzerangabe 22.11.2026:** Am Freitag, 20.11., wurden neue **Falken EUROWINTER HS02 195/50 R16 88V**
aufgezogen. Sie ersetzen die abgefahrenen Hankook W462 (Übergangssatz seit 01.10.).

- **Logs:** letzter Log auf Hankook ist `candump-2026-11-18_155537`. Am 19./20.11. gibt es keine CAN-Logs.
  Erster Log auf Falken ist `candump-2026-11-21_112203`. Für Auswertungen über mehrere Fahrten sind das drei Reifensätze:
  NS-R2 bis 01.10., Hankook 02.10.–18.11., Falken ab 21.11.
- **Abrollumfang:** Die Größe ist gleich (geometrischer Radius neu 0,3007 m wie bisher), aber jetzt mit vollem Profil statt
  Verschleißgrenze. Der Umfang ist damit wieder minimal größer (Nutzerangabe). Größenordnung: Radius etwa 2–5 mm mehr,
  also +0,7 bis +1,7 %. Die Profiltiefen (alt und neu) sind nicht gemessen.
- **Erwartung, an den nächsten Logs zu prüfen:** Bei mehr Radius dreht das Rad pro km weniger oft. `VehicleSpeed` sollte
  gegenüber GPS also etwas weniger zu hoch anzeigen als die bisherigen +2,9 %. Drehzahl/`VehicleSpeed` je Gang bleibt gleich,
  weil das Steuergerät mit festem Umfang rechnet.
- **Index:** V = 240 km/h statt H = 210 km/h. Tragfähigkeit 88 wie bisher.
- **TPMS:** Prüfen, ob weiter alle vier `TirePressure_CAN_Tire1-4` kommen. Sind die Sensoren umgezogen oder neu?
  Bei neuen Sensoren auch die Radzuordnung prüfen.
- **Grip/Bestzeiten:** Das sind weiterhin Winterreifen. Die Regel „keine Bestzeit-/Grip-Rechnungen mit Winterreifen“
  gilt vorerst weiter. Neu ist nur, dass das Profil voll ist statt abgefahren. Die Hankook-Kennwerte (Schwingung,
  Kurven) gelten nicht automatisch für die Falken.

### Nachtrag 22.11.: Falken im Vergleich Tacho/GPS (`VehicleSpeed` gegen Handy-GPS per Bluetooth)

Methode: je Sekunde GPS/`VehicleSpeed`, nur bei mehr als 40 km/h, bei Δv < 1,5 km/h/s und mit sich änderndem GPS-Wert (gegen
eingefrorene Fixe). Ausgewertet ist der Median je Log. Zum Vergleich dient nur die Zeit ab 07.11., weil ab da die GPS-Quelle
dieselbe ist (Handy per Bluetooth).

| | Hankook (07.–18.11., 20 Logs) | Falken (21.11., 2 Logs mit genug Daten) |
|---|---|---|
| GPS/VS je Log (lange Logs) | 0,9712–0,9740 | 0,9708 (`144702`), 0,9718 (`190853`) |
| 40–70 km/h | 0,9707 | 0,9661 |
| 70–100 km/h | 0,9715 | 0,9674 |
| 100–130 km/h | 0,9731 | 0,9714 |
| > 130 km/h | 0,9750 | 0,9717 |
| Druck Tire1 (Median) | 2,00 bar | 2,25 bar |
| Außentemperatur (Median) | 6,3 °C | 5,8 °C |

**Befund:** Das frische Profil ist **nicht** zu sehen. In jedem Tempoband liegt GPS/VS mit den Falken 0,2–0,5 % **niedriger**.
Der wirksame Abrollumfang ist also eher etwas kleiner, und der Tacho liest ~3,0 % statt ~2,8 % zu hoch. Der höhere Druck
müsste den Radius eher vergrößern, erklärt es also nicht. Wahrscheinlicher: Der wirksame Rollradius hängt vor allem am
Stahlgürtel und kaum an der Profiltiefe, weil weiche, tiefe Winterprofilblöcke im Latsch einfedern. Dazu kommen
Durchmessertoleranzen zwischen Herstellern. Das passt auch zum 10.10.: Schon damals sank die Überlesung mit den Hankook
kaum. Die Erklärung „abgefahren = 1,3 % kleiner“ war damit vermutlich falsch.
**Grenzen:** ein Fahrtag, ~1100 s brauchbare Sekunden, neue Reifen fahren sich in den ersten 100–200 km noch ein.
An den nächsten Fahrten wiederholen. Modell und 2,9-%-Rahmen bleiben unverändert.

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-11-22)

- `candump-2026-11-22_140014`, Masse=1247.2kg (Tank ~17.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-22_175159`, Masse=1242.9kg (Tank ~11.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-22_183708`, Masse=1266.5kg (Tank ~43.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- dgm_gap: candump-2026-11-22_140014 t=1285-1294s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-11-22_140014 t=1719-1734s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-11-22_140014 t=1760-1766s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-11-22_140014 t=2125-2131s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).

## Pipeline: frisch gepackte CAN-Logs wurden übersehen (2026-11-22)

Der geplante Lauf um 19:13 meldete „Keine neuen Logs gefunden.“, obwohl drei Fahrten von heute auf dem Pi
lagen. Ursache: Der Pi bootete zu Hause um ~18:59, der Pack-Timer (`OnBootSec=10min`) packte die drei
Rohlogs um 19:09/19:10, und `sync_can_logs_from_pi()` holt nur Dateien mit `-mmin +5`. Die Rohdateien
gab es nicht mehr, die `.log.gz` waren noch zu frisch. Ein zweiter Lauf um 19:17 holte alle drei.
**Fix:** Die 5-Minuten-Sperre gilt nur noch für rohe `candump-*.log` (candump könnte noch schreiben) und
für `ifstats`. `.log.gz` wird immer geholt, denn `pack_logs()` benennt erst nach fsync + `gzip -t`
atomar um, eine `.log.gz` ohne `.tmp` ist also fertig. Den find-Ausdruck habe ich gegen den Pi und an
Testdateien geprüft (frische `.gz` wird geholt, frische Rohdatei und `.gz.tmp` nicht).
**Restfall:** Läuft die Pipeline innerhalb von 5 Minuten nach Fahrtende, bevor gepackt ist, bleibt
die Rohdatei bis zum nächsten Lauf liegen.

## Tacho/GPS mit den Falken, zweiter Fahrtag (2026-11-22)

Gleiche Methode wie im Nachtrag vom 22.11. (GPS/`VehicleSpeed` je GPS-Fix, VS über ±0,5 s gemittelt, > 40 km/h,
|Δv| < 1,5 km/h/s, GPS-Wert ändert sich), jetzt zusätzlich die drei Logs von heute. Die Methode reproduziert die
Werte vom 21.11. auf ±0,07 % (0,9704/0,9712 statt 0,9708/0,9718).

| | Hankook 07.–18.11. (19 Logs) | Falken 21.11. (2 Logs) | Falken 22.11. (3 Logs) |
|---|---|---|---|
| Sekunden | 14 918 | 1 145 | 3 612 |
| GPS/VS gesamt | 0,9724 | 0,9707 | **0,9728** |
| 40–70 km/h | 0,9707 | 0,9668 | 0,9707 |
| 70–100 km/h | 0,9714 | 0,9676 | 0,9702 |
| 100–130 km/h | 0,9733 | 0,9702 | 0,9726 |
| > 130 km/h | 0,9750 | 0,9716 | 0,9743 |
| je Log | 0,9710–0,9740 (lange Logs) | 0,9704 / 0,9712 | 0,9741 / 0,9708 / 0,9717 |
| Druck Tire1 / Außentemp. | 1,99 bar / 6,0 °C | 2,27 bar / 6,1 °C | 2,29 bar / 5,0 °C |

**Befund:** Mit dreimal so vielen Sekunden wie am 21.11. liegen die Falken **im Rahmen der Hankook**: gesamt
0,9728 gegen 0,9724, je Band höchstens 0,12 % Abstand, je Log in derselben Streuung. Der Tacho liest also weiter ~2,8 %
zu hoch (1/0,9726). Die 0,2–0,5 % niedrigeren Werte vom 21.11. waren ein Effekt der kleinen Stichprobe (vor allem
`190853` mit 0,965 unter 100 km/h), kein Reifeneffekt. Die Deutung „wirksamer Radius kleiner, Tacho ~3,0 %“ aus dem
Nachtrag ist damit überholt. Einen Unterschied zwischen abgefahrenem und neuem Profil zeigt die Messung nicht, also
auch keinen größeren Abrollumfang. Modell und 2,9-%-Rahmen bleiben unverändert.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-11-23)

- `candump-2026-11-22_195529`, Masse=1190.4kg (Tank ~42.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-23_141117`, Masse=1187.4kg (Tank ~38.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: .venv/bin/python scripts/can_log_parser.py data/can/candump-2026-11-23_081407.log: exit code 1: ne 1053, in convert_object_array
    arrays = [convert(arr) for arr in content]
              ~~~~~~~^^^^^
  File "/home/manuel/claude/.venv/lib/python3.14/site-packages/pandas/core/internals/construction.py", line 1004, in convert
    arr = lib.maybe_convert_objects(
        arr,
        try_float=coerce_float,
        convert_to_nullable_dtype=to_nullable,
    )
  File "pandas/_libs/lib.pyx", line 2682, in pandas._libs.lib.maybe_convert_objects
OverflowError: int too large to convert to float


## Automatischer Lauf: 1 neue CAN-Logs uebernommen (2026-11-23)

- `candump-2026-11-23_081407`, Masse=1189.3kg (Tank ~40.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 0.95 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=3).
- shift_record: Neue Bestzeit 2 -> 1 (downshift): 2.44s (vorher 2.90s), candump-2026-11-23_081407 @ t=1250.9s.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-11-24)

- `candump-2026-11-24_082325`, Masse=1185.6kg (Tank ~35.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-24_163639`, Masse=1183.7kg (Tank ~33.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Ampelstart mit Gripverlust beim Schalten 1→2 (Fahrt 2026-11-24 morgens)

Nutzer meldete einen Ampelstart mit Gripverlust „im 2. Gang, letztes Drittel der Fahrt“. Log
`candump-2026-11-24_082325`, t ≈ 2262–2268 s (≈ 09:01 Uhr). Einziger Vollgas-Start der Fahrt (alle Anfahrten:
Radgeschwindigkeits-Spread sonst ≤ 1,7 km/h, kein TCS). Bedingungen: 2 °C Außentemperatur, Reifen HR 15 °C/2,17 bar,
Falken HS02 seit 20.11. (vier Tage alt).

Ablauf (WheelSpeed 1/2 = vorne, 3/4 = hinten; Gierrate +rechts, Lenkwinkel +links):
- **1. Gang:** Gas ab 2262,4 s, ab 2265 s 100 %, bis in den Begrenzer (7469 U/min bei 56 km/h); Hinterrad-Schlupf
  bis 13 %, `TCS_RequestActive` ab 2265,45 s, aber kein Eingriff-Bit.
- **Schalten:** Kupplung 2266,17–2266,47 s getreten (~0,3 s), Gas schon ab 2266,38 s wieder 100 %, Kupplung in
  ~0,1 s ganz losgelassen bei ~7000 U/min. Im 2. Gang passen 57 km/h zu ~4400 U/min, der Motor drehte ~6300.
- **Gripverlust:** Hinterräder springen in 0,05 s von 57 auf 85–92 km/h, Schlupf bis **52 %**, über 10 % von
  2266,55 bis 2267,00 s (0,45 s). Heck kommt nach rechts: Gierrate bis −14,4 °/s (links), Lenkung erst 12° links,
  dann Gegenlenken bis 44,5° rechts; das Heck pendelt zurück (+11 °/s bei 2267,13 s), ab 2267,3 s ruhig.
  Querbeschleunigung bleibt um 0, grob integrierter Schwimmwinkel ≈ 3°: kurzer Ausbrecher, kein Dreher.
- **DSC/TCS:** `TCS_Active` (0x211 Bit 40) 2266,90–2267,05 s, DSC-Leuchte Wert 3 von 2266,75 bis 2268,45 s (in der
  ganzen Fahrt sonst nur Lampentest), Momentanforderung bis zum Gaswegnehmen bei 2268,6 s: Drosselklappe nur
  31–43 % bei 100 % Pedal. Beschleunigung im 2. Gang dabei höchstens 0,62 g.

Deutung: kein Haftungsproblem „im 2. Gang“ an sich, sondern Kupplungsschuss beim Hochschalten mit vollem Gas und
hoher Drehzahl. Die Drehzahl-Differenz (~1900 U/min) wird über die Hinterräder abgebaut. Kalte Luft und neue,
noch nicht eingefahrene Winterreifen machen das wahrscheinlicher, belegt ist das an einem Ereignis nicht.
Die TCS reagiert ~0,1 s nach Schlupfbeginn mit Anforderung, das Eingriff-Bit erst nach ~0,35 s, als das Heck
schon kam; Gegenlenken war also Fahrerarbeit.

## Automatischer Lauf: 8 neue CAN-Logs uebernommen (2026-11-26)

- `candump-2026-11-25_080625`, Masse=1181.8kg (Tank ~30.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-25_140441`, Masse=1180.3kg (Tank ~28.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-25_144806`, Masse=1179.9kg (Tank ~28.0 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-11-25_145228`, Masse=1179.9kg (Tank ~28.0 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-11-25_150042`, Masse=1179.8kg (Tank ~28.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-25_151456`, Masse=1254.2kg (Tank ~27.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-25_155252`, Masse=1253.6kg (Tank ~26.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-26_075954`, Masse=1176.8kg (Tank ~23.9 l (kein Tankbuch-Eintrag, CAN Fuel_Tank Median 19.0 roh), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 4 -> 5 (upshift): 0.62s (vorher 0.90s), candump-2026-11-25_140441 @ t=1481.0s.

## Automatischer Lauf: 6 neue CAN-Logs uebernommen (2026-11-27)

- `candump-2026-11-26_172045`, Masse=1175.8kg (Tank ~22.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-27_072029`, Masse=1174.1kg (Tank ~20.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-27_152421`, Masse=1172.4kg (Tank ~18.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-27_162628`, Masse=1246.0kg (Tank ~16.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-27_164821`, Masse=1244.9kg (Tank ~14.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-27_172326`, Masse=1244.3kg (Tank ~13.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-01 Taktabweichung +248.8 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-03 Taktabweichung +246.3 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-07 Taktabweichung +241.2 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-08 Taktabweichung +221.1 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-16 Taktabweichung -26.4 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-19 Taktabweichung -31.2 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-21 Taktabweichung -33.0 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_162628: H-A1-22 Taktabweichung -35.2 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-27_164821: H-A1-07 Taktabweichung -81.7 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Automatischer Lauf: 5 neue CAN-Logs uebernommen (2026-11-28)

- `candump-2026-11-28_120307`, Masse=1244.2kg (Tank ~13.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-28_120849`, Masse=1246.8kg (Tank ~17.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-28_124031`, Masse=1170.0kg (Tank ~14.7 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-11-28_222117`, Masse=1244.8kg (Tank ~14.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-28_223258`, Masse=1266.0kg (Tank ~42.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 0.94 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=12).
- dgm_gap: candump-2026-11-28_120849 t=557-561s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-11-28_120849 t=566-575s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-11-28_120849 t=609-615s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).

## Automatischer Lauf: 5 neue CAN-Logs uebernommen (2026-11-30)

- `candump-2026-11-30_080808`, Masse=1188.5kg (Tank ~39.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-11-30_143248`, Masse=1209.0kg (Tank ~37.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 30% der Fahrt (0x340))
- `candump-2026-11-30_155654`, Masse=1260.6kg (Tank ~35.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-30_161047`, Masse=1260.5kg (Tank ~35.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-11-30_162650`, Masse=1260.2kg (Tank ~35.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-11-30_161047: H-A1-15 Taktabweichung -25.2 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-30_161047: H-A1-16 Taktabweichung -30.0 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-30_161047: H-A1-19 Taktabweichung -36.8 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-30_161047: H-A1-21 Taktabweichung -46.3 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-30_161047: H-A1-22 Taktabweichung -48.2 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-30_162650: H-A1-15 Taktabweichung -27.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-11-30_162650: H-A1-16 Taktabweichung -26.6 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Grip Circle je Reifensatz: NS-R2, Hankook, Falken (2026-11-30)

**Auftrag (Nutzer 30.11.):** drei Grip Circles (g-g-Diagramme, hier gleichbedeutend mit Kraftkreis), getrennt je
Reifensatz und überlagert. Neues Skript `scripts/grip_circle_by_tire.py` (nutzt `can_traction_circle.load_log`,
parallel über `memguard.bounded_map`, gestartet mit `run_capped.sh`). Reifengrenzen: NS-R2 bis
`candump-2026-10-01_142300`, Hankook bis `candump-2026-11-18_155537`, Falken ab `candump-2026-11-21_112203`.

**Methode:** `LateralAcc_CAN`/`LongitudinalAcc_CAN`, 0,5-s-Mittel (wie die 0,5-s-Spitze im Fahrzeugmodell), Schalten
(Kupplung + 1 s) und v < 20 km/h raus. Hülle je 15°-Sektor als 99,5-%-Perzentil (gepunktet: Maximum; liegt wegen der
Glättung fast deckungsgleich). Für Quer/Bremsen/Beschleunigen gilt jeweils der größere der beiden Sektoren an der Achse.
ABS/TCS-Proben (`ABS_Active_CAN`, `TCS_Active_CAN`) eigens markiert.

| Reifen | Logs | Fahrzeit | Außen (Median) | quer − | quer + | Bremsen | Beschl. | ABS/TCS-Proben (Median r) |
|---|---|---|---|---|---|---|---|---|
| Nankang NS-R2 | 52 | 12,3 h | 20,5 °C | 0,79 | 0,89 | 0,95 | 0,53 | 662 (0,73 g) |
| Hankook RS3 (abgefahren) | 74 | 22,6 h | 9,5 °C | 0,77 | 0,80 | 0,75 | 0,55 | 384 (0,63 g) |
| Falken HS02 | 34 | 8,2 h | 3,1 °C | 0,61 | 0,70 | 0,76 | 0,45 | 194 (0,37 g) |

**Einordnung:**
- Alle Sektoren haben genug Proben; die Hülle zeigt trotzdem vor allem, wie hart gefahren wurde. Belegte Grenzen
  gibt es nur dort, wo ABS/TCS eingreifen: beim NS-R2 ABS-Bremsungen bei ~0,9 g (damit liegt die Bremsgrenze über
  `BRAKE_CAP_G` 0,762 g, der aus Bremsereignissen stammt; nicht nachgeprüft, welcher Wert ins Modell gehört), dazu
  TCS beim Herausbeschleunigen. Beim Falken greift TCS schon bei r ≈ 0,37 g ein: Glätte/Nässe bei ~3 °C, kein Maß für
  den Reifen bei trockener Fahrbahn.
- Temperatur, Nässe und Fahrweise unterscheiden sich je Satz; die Tabelle ist kein reiner Reifenvergleich. Die
  Falken-Basis ist mit 8,2 h und nur Kälte noch dünn.
- Quer +/− unterscheiden sich bei allen drei Sätzen (+ größer). Welche Richtung + ist, ist hier nicht nachgeprüft;
  Ursache (Straßenführung, Rechts-/Linkskurven-Mix, Sensorversatz) offen.
- Fahrzeugmodell/Rundensimulation bleiben unverändert (Regel: keine Grip-Rechnungen auf Winterreifen ohne Nutzerentscheid).

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-01)

- `candump-2026-12-01_081719`, Masse=1184.2kg (Tank ~33.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-01_143246`, Masse=1206.2kg (Tank ~31.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 32% der Fahrt (0x340))
- `candump-2026-12-01_164836`, Masse=1256.1kg (Tank ~29.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-01_171802`, Masse=1255.9kg (Tank ~29.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-12-01_164836: H-A1-07 Taktabweichung +176.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-01_164836: H-A1-21 Taktabweichung -26.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-02)

- `candump-2026-12-02_074006`, Masse=1197.5kg (Tank ~27.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 24% der Fahrt (0x340))
- `candump-2026-12-02_145918`, Masse=1177.3kg (Tank ~24.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-02_161500`, Masse=1251.2kg (Tank ~23.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-02_162743`, Masse=1251.2kg (Tank ~23.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 4 -> 3 (downshift): 0.98s (vorher 1.06s), candump-2026-12-02_145918 @ t=1388.9s.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-12-03)

- `candump-2026-12-03_081511`, Masse=1175.3kg (Tank ~21.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-03_170407`, Masse=1173.5kg (Tank ~19.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: .venv/bin/python scripts/drivetrain_model_validation.py: Exception: Command '['.venv/bin/python', 'scripts/drivetrain_model_validation.py']' timed out after 1800 seconds

## Pipeline: Hoehenkachel-Cacheschluessel je Log (2026-12-03)

Im Tageslauf 03.12. lief `drivetrain_model_validation.py` in den 1800-s-Timeout. Ursache: zwei neue Zips in
`höhendaten/` (als_33376-5844, als_33377-5844, 02.12. 21:01). Der Cache-Schluessel (`per_log_cache.dir_inventory`)
enthielt die Dateiliste ALLER Hoehenkacheln, jede neue Kachel machte also alle ~293 Logs ungueltig (Volllast ~6,3 s/Log
= ~31 min; `top_speed_validation.py` aus demselben Grund alle 295 neu, ~7,5 min). Die Neuberechnung war fachlich nur fuer
Fahrten nahe der neuen Kacheln noetig (Steigung liest auch die rohen ALS-Zips, `_precise_grade_from_raw_points`).
Von Hand nachgelaufen (108 s, Cache 295/295).

Fix: `per_log_cache.tile_inventory_for_log(con, log_id, dirs)` ersetzt `dir_inventory`. Schluessel = nur die
Kachel-Dateien, deren km-Zelle (UTM32 und UTM33, je +-1 km) die GPS-Spur des Logs beruehrt; Dateinamen ohne
Kachelschema zaehlen immer (vorsichtig). Die Zellen je Log sind selbst gecacht (`data/cache/log_tile_cells`). Einmalige
Vollneuberechnung beider Skripte am 03.12. abends von Hand angestossen, damit der naechste Tageslauf nur Treffer hat.
Offen: die beiden neuen Zips sind noch nicht zu `.npz` verarbeitet (`python scripts/elevation_model.py`), das
betrifft dann nur noch die Logs in ihrer Naehe.

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-04)

- `candump-2026-12-04_112810`, Masse=1246.6kg (Tank ~16.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-04_132929`, Masse=1243.6kg (Tank ~14.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 98% der Fahrt (0x340))
- `candump-2026-12-04_155113`, Masse=1207.7kg (Tank ~11.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 53% der Fahrt (0x340))
- `candump-2026-12-04_163725`, Masse=1166.7kg (Tank ~10.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-12-05)

- `candump-2026-12-05_114353`, Masse=1241.6kg (Tank ~10.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-05_121243`, Masse=1241.5kg (Tank ~10.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-12-06)

- `candump-2026-12-06_142622`, Masse=1166.0kg (Tank ~9.4 l (kein Tankbuch-Eintrag, CAN Fuel_Tank Median 5.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-06_143537`, Masse=1170.6kg (Tank ~15.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-06_145455`, Masse=1244.5kg (Tank ~14.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-04 Taktabweichung +221.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-08 Taktabweichung -129.4 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-10 Taktabweichung +227.7 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-11 Taktabweichung +225.0 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-12 Taktabweichung +220.1 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-13 Taktabweichung +219.4 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-14 Taktabweichung +217.1 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-15 Taktabweichung +221.3 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-16 Taktabweichung +224.1 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-17 Taktabweichung +215.3 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-18 Taktabweichung +214.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-19 Taktabweichung +220.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-21 Taktabweichung +214.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-06_142622: H-A1-22 Taktabweichung +215.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-12-07)

- `candump-2026-12-07_081733`, Masse=1168.2kg (Tank ~12.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-07_085110`, Masse=1192.4kg (Tank ~44.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-07_150117`, Masse=1191.4kg (Tank ~43.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-08)

- `candump-2026-12-08_082627`, Masse=1189.6kg (Tank ~41.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-08_142822`, Masse=1207.9kg (Tank ~38.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 27% der Fahrt (0x340))
- `candump-2026-12-08_161218`, Masse=1261.2kg (Tank ~36.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-08_162647`, Masse=1261.1kg (Tank ~36.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- shift_record: Neue Bestzeit 1 -> 2 (upshift): 0.94s (vorher 0.96s), candump-2026-12-08_142822 @ t=3182.3s.
- shift_record: Neue Bestzeit 2 -> 3 (upshift): 0.88s (vorher 0.88s), candump-2026-12-08_082627 @ t=1815.9s.

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-12-09)

- `candump-2026-12-09_145503`, Masse=1185.5kg (Tank ~35.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-09_151659`, Masse=1259.5kg (Tank ~34.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-12-10)

- `candump-2026-12-10_081852`, Masse=1183.2kg (Tank ~32.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-10_162849`, Masse=1181.4kg (Tank ~30.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-10_172454`, Masse=1180.5kg (Tank ~28.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-12-11)

- `candump-2026-12-11_140559`, Masse=1255.4kg (Tank ~28.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-11_142610`, Masse=1254.8kg (Tank ~27.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 0.94 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=4).

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-12)

- `candump-2026-12-11_190907`, Masse=1179.1kg (Tank ~27.0 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-12-11_190948`, Masse=1179.1kg (Tank ~27.0 l (kein Tankbuch-Eintrag, CAN Fuel_Tank Median 21.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-12_132056`, Masse=1254.1kg (Tank ~26.9 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-12_140129`, Masse=1253.8kg (Tank ~26.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 0.91 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=3).
- can_log_no_drive: candump-2026-12-11_190825: keine Fahrdynamik-Frames (leer oder Zuendung Zubehoer), nur in den Datalake uebernommen, Auswertungen uebersprungen.

## Automatischer Lauf: 5 neue CAN-Logs uebernommen (2026-12-14)

- `candump-2026-12-14_073923`, Masse=1178.6kg (Tank ~26.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-14_150104`, Masse=1176.6kg (Tank ~23.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-14_161715`, Masse=1249.8kg (Tank ~21.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-14_165514`, Masse=1249.5kg (Tank ~20.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-14_171448`, Masse=1174.1kg (Tank ~20.3 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-12-14_165514: H-A1-14 Taktabweichung -28.2 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-14_165514: H-A1-15 Taktabweichung -27.3 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)
- pcm_sender_deviation: candump-2026-12-14_165514: H-A1-16 Taktabweichung -28.9 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-12-15)

- `candump-2026-12-15_075558`, Masse=1174.1kg (Tank ~20.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-15_155613`, Masse=1172.4kg (Tank ~18.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 10 neue CAN-Logs uebernommen (2026-12-16)

- `candump-2026-12-16_080919`, Masse=1170.6kg (Tank ~15.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-16_103729`, Masse=1168.9kg (Tank ~13.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-16_112232`, Masse=1192.5kg (Tank ~45.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-16_133458`, Masse=1192.4kg (Tank ~44.9 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-12-16_135923`, Masse=1192.4kg (Tank ~44.8 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-12-16_140103`, Masse=1192.4kg (Tank ~44.8 l (Tankbuch, Mittel Start/Ende), ohne 0x340-Belegungsdaten (SOLO-Annahme))
- `candump-2026-12-16_171141`, Masse=1192.4kg (Tank ~44.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-16_171946`, Masse=1192.3kg (Tank ~44.7 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-16_174030`, Masse=1192.2kg (Tank ~44.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-16_174723`, Masse=1191.9kg (Tank ~44.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 2 neue CAN-Logs uebernommen (2026-12-17)

- `candump-2026-12-17_080704`, Masse=1191.9kg (Tank ~44.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-17_162418`, Masse=1189.6kg (Tank ~41.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-18)

- `candump-2026-12-18_141713`, Masse=1222.4kg (Tank ~38.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 47% der Fahrt (0x340))
- `candump-2026-12-18_145551`, Masse=1262.3kg (Tank ~38.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-18_153755`, Masse=1261.7kg (Tank ~37.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-18_155653`, Masse=1261.4kg (Tank ~36.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Automatischer Lauf: 4 neue CAN-Logs uebernommen (2026-12-21)

- `candump-2026-12-19_173640`, Masse=1261.4kg (Tank ~36.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-19_181417`, Masse=1261.1kg (Tank ~36.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-21_080844`, Masse=1184.8kg (Tank ~34.7 l (kein Tankbuch-Eintrag, CAN Fuel_Tank Median 28.8 roh), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-21_150241`, Masse=1183.2kg (Tank ~32.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].

## Bremsung A111-Auffahrt, 21.12.2026 (candump-2026-12-21_150241, t ≈ 1019,6 s)

Auf Nachfrage des Nutzers untersucht. Ort per GPS-NMEA (Pi), vom Nutzer per Kartenskizze bestätigt: vom Saatwinkler Damm (aus Osten) durch die
Auffahrschleife bei 52,547 N / 13,301 E (t 990–1010 s), dann über die Hinckeldeybrücke auf die A111 Richtung Norden. Fahrer allein, 1183 kg, Falken HS02 (Winter), Kühlmittel warm.
Scratch `brake1019.csv`. Geschwindigkeiten CAN, GPS-bereinigt ÷ 1,029 in Klammern.

| t (s) | Ablauf |
|---|---|
| 1016,0–1018,1 | Vollgas im 3. Gang, 80 → 102 km/h (≈ 99), 0,28–0,30 g, bis 5220 1/min |
| 1018,1 | Gas schlagartig weg (100 → 0 % in < 0,2 s), 1,45 s Schub mit ~0,10 g |
| 1019,58 | Bremse an bei 96,5 km/h (94): Druck 0 → 46 bar in 0,18 s, kurzes Plateau, dann bis 73–74 bar bei 1020,4 |
| 1019,92 | `HighDecel_maybe` an (bei −0,63 g) |
| 1020,36–1020,52 | Spitze −0,84/−0,85 g (Sensor); aus der Geschwindigkeit 0,77 g (1020,2–1020,6) |
| 1020,49–1020,65 | **ABS 0,16 s, ein Regelzyklus**: Rad 2 Schlupf bis 9,5 %, Rad 1 bis 7 %, Räder 3/4 < 1 % (Rad 1/2 vermutlich vorn, Zuordnung nicht belegt) |
| 1020,52–1021,78 | Notbremssignal (Warnblinker-Schnelltakt, 0x09A Bit 61) |
| 1020,58–1020,9 | Fahrer nimmt Druck zurück 74 → 33 bar, gleichzeitig Kupplung ganz getreten |
| 1021,1–1027,6 | sanft weiter mit 6–8 bar, 0,12–0,17 g, auf 32 km/h (31); dann rollend im Verkehr ~30–37 km/h |

Weg ab Bremsbeginn bis 63 km/h: 33 m in 1,4 s (Mittel 0,62 g); bis 32 km/h: 120 m. Lenkwinkel 3–5°, Querbeschleunigung
≈ 0, kein Gieren: gerade und stabil. TSR wechselte bei 1020,4 s von 50 auf 60, BSM ohne Warnung. Ein Auslöser ist im Log nicht
zu sehen (kein Radar/Abstand im CAN), Gas weg schlagartig aus Vollgas + harter Bremsbeginn sprechen für eine Reaktion auf
stockenden Verkehr vorn.

**Einordnung:** Auf den neuen Winterreifen (seit 20.11.) setzt ABS bei ~0,77 g (Geschwindigkeit) bzw. 0,84 g (Sensor) an
einem Rad ein: erster harter ABS-Datenpunkt für die Falken HS02. Liegt über BRAKE_CAP_G 0,762 (NS-R2) nur nach dem
Sensorwert; nach Geschwindigkeit etwa gleichauf. Ein Punkt, keine Modelländerung.

**Notbremssignal, 5. Episode** (frühere 15.09. ×3, 26.09. ×1): alle bei v ≥ 76 km/h und ≤ −0,79 g, vier von fünf mit ABS
(15.09. 1881,9 s ohne ABS bei 128 km/h, −0,79 g). Passt zu einer Bedingung "hohe Geschwindigkeit + starke Verzögerung",
Schwellen weiter offen.

### Nachtrag 21.12.: Hat der Notbremsassistent gebremst? (Nutzerfrage)

Nutzer: Verkehr vorn kam ins Stocken, die Lage wirkte nicht eng; Frage, ob das Auto selbst gebremst hat. Befund: **kein
Hinweis auf einen Kamera-Eingriff, alle Spuren zeigen einen Pedaltritt.**

- Bremspedalschalter (PCM, `BrakeSwitch_PCM`) 1019,556 s, Hauptzylinderdruck ab 1019,59 s (+34 ms), Bremslicht 1019,58 s;
  Unterdruck im Bremskraftverstärker wird verbraucht (`VS1`/`BBP` 18 → 26). Druckaufbau 666 bar/s, 46 bar nach 0,2 s: im
  Bereich eigener harter Tritte (Schalter → Druck 24–122 ms, bis 912 bar/s, 23.11. 081407; 02.12. 145918 ebenfalls 666 bar/s).
- Suche nach seltenen Bits (Scratch `rarebits.py`, alle IDs, Fenster 1016–1024 s gegen den Rest des Logs): nur 0x211 Bit 42/43
  (ABS, HighDecel), 0x09A Bit 61 (Notbremssignal), 0x4DA (PCM) und **eine Kamerabotschaft: 0x245 Byte5 Bit42 bei 1017,15–1017,20 s**,
  zeitgleich mit einem Sprung der Spurlage (`LaneOffset_Line1` −175 → +214 bei 1017,0 s) = Linienübergabe beim Einfädeln, kein
  Bremsbezug.
- Kamera-IDs 0x21C, 0x21D, 0x244, 0x440, 0x485 (SBS/SCBS „on“), 0x488 im Fenster 1010–1030 s unverändert; 0x242/0x243/0x246/0x25D
  zählen nur durch. 0x35F Byte5 (opendbc `FORWARD_COLLISION`) war 1016,2–1020,2 s gesetzt, ist aber über alle Logs häufig, in
  derselben Fahrt 392 s auf der Autobahn ohne Bremsung und endet an Tempolimit-Wechseln → Verkehrszeichen-Zustand, keine Warnung
  (Scratch `fcw_scan.sh`, 247 Logs).
- Kein Radar am Bus (opendbc-Radar-IDs 0x361–0x366, 0x499 fehlen), nur die Frontkamera.

Grenzen: Eine Druckverstärkung durch den DSC-Bremsassistenten nach schnellem Pedaltritt wäre am Hauptzylinderdruck nicht zu
sehen; ausgelöst hätte sie in dem Fall der Fahrer. Eine Kamera-Notbremsung ohne Pedal ist ausgeschlossen (Schalter vor Druck,
Verstärker-Unterdruck verbraucht). Eine reine Warnung (Ton/Anzeige) der Kamera ist im CAN bisher nicht identifiziert, also
nicht sicher auszuschließen.

### Nachtrag 21.12.: Mehr Bremswirkung bei „Gefahr voraus“? (Nutzerfrage)

Nutzer-Eindruck: bei erkannter Gefahr baut der Mazda bei gleichem Pedaldruck mehr Bremsdruck auf, auch in anderen
Situationen. Prüfgedanke: `BrakePressure` ist der Hauptzylinderdruck, der folgt dem Fuß über den Unterdruck-Verstärker.
Baut das DSC zusätzlich Druck in den Radbremsen auf (Bremsassistent, Vorbefüllung), steigt die **Verzögerung je bar
Hauptzylinderdruck**. Pedalkraft/-weg selbst haben wir nicht.

Daten (Scratch `brake_gain.py`, `bg_an.py`, `bg_ev.py`): 222 CAN-Logs, Bremsproben 10 Hz mit p > 5 bar, Verzögerung aus
der mittleren Raddrehzahl (÷ 1,029, 0,5 s geglättet), normiert auf 1230 kg; Kamerazustand 0x35F Byte5 Bit0 („Fahrzeug voraus“,
Deutung Nutzer, siehe `status/can-open-fields.md`).

- **Stationär** (Druck ruhig |dp/dt| < 30 bar/s, ohne ABS, |a_y| < 0,15 g, kein Gas, 29 225 Proben/209 Logs): Grundkurve je
  Reifensatz a = k·p + … mit k = 0,0120 (NS-R2), 0,0129 (Hankook), 0,0122 g/bar (Falken), Rest-SD 0,033–0,037 g. Mit/ohne Bit0
  in gleichen Druck-/Tempo-/Kupplungsklassen: −12 … +17 %, Vorzeichen wechselt, kein Muster.
- **Harte Bremsungen** (p_max ≥ 30 bar, v > 40 km/h, Bewertung im Abschnitt p ≥ 25 bar ohne ABS, Verhältnis gemessen/Grundkurve,
  156 Ereignisse): ungeteilt mit Bit0 Median 1,011 gegen 0,956 (reifenzentriert p = 0,02), **aber nur Tempo-Effekt**: Bit0 ist fast
  nur über ~80 km/h gesetzt. Bei v0 80–140 km/h: 0,981 (n 27) gegen 1,022 (n 31), p = 0,40; mit p_max ≥ 40 bar p = 0,63. Seltene
  Byte5-Werte (34/38/5C/7C/8C/94/98…, 9 Ereignisse, darunter die Test-Vollbremsung vom 15.09. auf leerer Straße) Median 1,006 gegen
  0,964, unauffällig.
- Die A111-Bremsung 21.12. 150241 (1019,6 s) liegt bei 1,017 (Rest −0,08 g, ABS-Abschnitt ausgenommen): normal.

**Ergebnis:** In den Daten kein Beleg für mehr Bremswirkung je bar, wenn die Kamera ein Fahrzeug voraus meldet. Nicht
prüfbar bleibt eine geänderte Verstärkerkennlinie (mehr Hauptzylinderdruck bei gleicher Pedalkraft); dafür fehlt ein Pedalkraft-
oder Pedalweg-Signal. Bei einem Unterdruck-Verstärker ohne Elektronik ist das aber unwahrscheinlich.

## Automatischer Lauf: 8 neue CAN-Logs uebernommen (2026-12-22)

- `candump-2026-12-22_075630`, Masse=1257.1kg (Tank ~31.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_120006`, Masse=1254.9kg (Tank ~28.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_124426`, Masse=1252.7kg (Tank ~25.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_125630`, Masse=1252.7kg (Tank ~25.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_140050`, Masse=1252.3kg (Tank ~24.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_142241`, Masse=1251.3kg (Tank ~23.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_181243`, Masse=1250.0kg (Tank ~21.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-22_185633`, Masse=1249.6kg (Tank ~21.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-12-22_142241: H-A1-07 Taktabweichung +127.3 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Automatischer Lauf: 3 neue CAN-Logs uebernommen (2026-12-24)

- `candump-2026-12-23_123926`, Masse=1249.3kg (Tank ~20.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-23_131011`, Masse=1249.0kg (Tank ~20.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-23_132619`, Masse=1248.6kg (Tank ~19.6 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- pcm_sender_deviation: candump-2026-12-23_131011: H-A1-22 Taktabweichung +26.4 ppm (Einzellog, Rauschen bis ~20 ppm bei 10-Hz-Botschaften normal)

## Automatischer Lauf: 5 neue CAN-Logs uebernommen (2026-12-27)

- `candump-2026-12-27_112453`, Masse=1248.4kg (Tank ~19.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-27_113553`, Masse=1267.5kg (Tank ~45.0 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-27_133140`, Masse=1260.4kg (Tank ~35.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-27_145316`, Masse=1249.9kg (Tank ~21.4 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2026-12-27_162254`, Masse=1247.5kg (Tank ~18.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- dgm_gap: candump-2026-12-27_113553 t=5737-5750s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_113553 t=5764-5782s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_133140 t=411-431s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_133140 t=594-600s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_145316 t=2243-2271s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_145316 t=2311-2324s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_145316 t=3545-3554s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_145316 t=3635-3644s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_145316 t=4546-4560s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_162254 t=627-638s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_162254 t=948-954s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- dgm_gap: candump-2026-12-27_162254 t=1170-1183s: Segment ohne Steigungskorrektur (fehlende Hoehendaten-Kachel).
- shift_record: Neue Bestzeit 2 -> 3 (upshift): 0.82s (vorher 0.88s), candump-2026-12-27_113553 @ t=5721.9s.

## Automatischer Lauf: 1 neue CAN-Logs uebernommen (2026-12-30)

- `candump-2026-12-30_113419`, Masse=1169.5kg (Tank ~14.2 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- script_error: .venv/bin/python scripts/build_datalake.py: Exception: Command '['.venv/bin/python', 'scripts/build_datalake.py']' timed out after 1800 seconds
- script_error: .venv/bin/python scripts/can_corner_event_analysis.py candump-2026-12-30_113419: exit code 1: Kein LateralAcc_CAN fuer log_id='candump-2026-12-30_113419'

- script_error: .venv/bin/python scripts/can_brake_event_analysis.py candump-2026-12-30_113419: exit code 1: Bremsdruck/Speed/Laengsbeschleunigung fehlt fuer log_id='candump-2026-12-30_113419'

- script_error: .venv/bin/python scripts/can_vibration_analysis.py candump-2026-12-30_113419: exit code 1: LateralAcc_CAN fehlt fuer log_id='candump-2026-12-30_113419'


## Automatischer Lauf: 5 neue CAN-Logs uebernommen (2027-01-01)

- `candump-2026-12-30_191237`, Masse=1168.9kg (Tank ~13.3 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-30_192056`, Masse=1192.4kg (Tank ~44.8 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2026-12-30_200141`, Masse=1192.2kg (Tank ~44.5 l (Tankbuch, Mittel Start/Ende), Beifahrer 0% der Fahrt (0x340))
- `candump-2027-01-01_161659`, Masse=1266.8kg (Tank ~44.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))
- `candump-2027-01-01_163934`, Masse=1266.1kg (Tank ~43.1 l (Tankbuch, Mittel Start/Ende), Beifahrer 100% der Fahrt (0x340))

Auffaelligkeiten:
- unmapped_channels: 110238 nicht zugeordnete Messwerte insgesamt, unbekannte Original-Spalten: ['Actual (AFR)', 'Brake Fluid Line Hydraulic Pressure (Raw Value) (bar)', 'Engine Revolutions Per Minute (RPM)', 'Unterstützter tatsächlicher Gangstatus des Getriebes', 'Vehicle Speed (km/h)'].
- drivetrain_ratio: Median-Verhaeltnis gemessen/Modell der neuen Logs (Gaenge 2-5) 0.94 weicht um mehr als 0.05 vom Referenzwert 1.0 ab (n=4).
