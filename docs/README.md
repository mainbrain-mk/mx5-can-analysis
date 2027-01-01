# Doku-Übersicht: wo steht was

Diese Doku hat zwei Ebenen:

- **`status/`** — kurze, thematisch sortierte "aktueller Stand"-Dokumente. Bei
  jeder relevanten Änderung **in-place aktualisiert** (kein Datums-Snapshot).
  Erster Anlaufpunkt für "was wissen wir schon zu X".
- **`logs/`** — die vollständigen chronologischen Arbeitsprotokolle (Lab
  Notebook). Append-only, nichts wird nachträglich umgeschrieben. Enthalten
  die Herleitungen, Messwerte und verworfenen Hypothesen hinter jedem Stand.

Faustregel: **erst den Status lesen, bei Bedarf per Link/Suchbegriff ins Log
springen.** Umgekehrt beim Schreiben: neue Erkenntnisse gehen chronologisch
ans passende Log, und wenn sich dadurch der Ist-Stand ändert, wird der
zugehörige Status zusätzlich in-place nachgezogen.

## Themen-Landkarte

| Thema | Status (aktuell) | Logbuch (Verlauf/Herleitung) | Wichtigste Skripte |
|---|---|---|---|
| Fahrleistungsmodell (Antrieb, Traktion, Schaltzeiten, Fahrwiderstände) + IMU/Schwingung | [`status/performance-model.md`](status/performance-model.md) *(Stand 30.08./07.09.2026)* | [`logs/projekt-stand.md`](logs/projekt-stand.md) | `performance_simulation.py`, `drivetrain_model_validation.py`, `coastdown_analysis.py`, `partial_load_model.py`, `partial_throttle_calibration.py`, `top_speed_validation.py`, `can_vibration_analysis.py`, `vibration_analysis.py` (Handy), `imu_orientation.py` |
| Strecke, Höhendaten, Racing-Line, Rundenzeit-Simulation (Spreewaldring, seit 08.11.2026 auch Oschersleben) | [`status/vehicle-dynamics-track.md`](status/vehicle-dynamics-track.md) *(Stand 18.09.2026)* | [`logs/projekt-stand.md`](logs/projekt-stand.md) (Abschnitte ab "Höhendaten", "Spreewaldring…") | `elevation_model.py`, `check_dgm_coverage_gaps.py`, `spreewaldring_track.py`, `spreewaldring_track_surface.py`, `spreewaldring_racing_line*.py`, `spreewaldring_lap_simulation.py`, `spreewaldring_track_model.py` (Streckenmodell, 07.11.2026), `mx5_vehicle_model.py` (Fahrzeugmodell aus den Logs), `spreewaldring_racing_line_editor.py` (Editor als Python-Dienst), `spreewaldring_lap_time_optimizer.py` (Linie direkt auf Rundenzeit), `oschersleben_track_model.py`, `oschersleben_lap_simulation.py`, `racing_line_ocp.py` (zeitoptimale Ideallinie, IPOPT), `render_report.py` |
| Lenkwinkel, Kurvenradius, Quergrip, Kraftkreis, Bremsmodell, Schaltzeiten/Zugkraftunterbrechung, Tankstand | [`status/vehicle-dynamics-track.md`](status/vehicle-dynamics-track.md) *(Stand 18.09.2026)* | [`logs/projekt-stand.md`](logs/projekt-stand.md) (Abschnitte ab "Lenkwinkel-Kanal", "Quergrip…") | `steering_lateral_model.py`, `steering_offset_drift.py`, `steering_zero_offset.py`, `steering_radius_estimate.py`, `calibrate_axes.py`, `grip_estimation.py`, `corner_speed_model.py`, `corner_event_analysis.py`, `braking_model.py`, `can_brake_event_analysis.py`, `brake_event_analysis.py` (Handy), `engine_braking_analysis.py`, `clutch_ride_detection.py`, `shift_traction_gap_analysis.py`, `shift_time_analysis.py` |
| CAN-Bus-Logging: Hardware/Pi-Infrastruktur, DBC-Pflege, Signal-Reverse-Engineering, TPMS, Renncockpit-GUI | [`status/can-bus.md`](status/can-bus.md) *(Stand 2026-09-30; Methodik/Werkzeuge: Skill `mx5-can-reverse-engineering`)* | [`logs/can-bus-status.md`](logs/can-bus-status.md) | `can_log_parser.py`, `can_byte_search.py`, `can_bitsearch.py`, `can_sweep_consolidate.py`, `can_obd_scale_recheck.py`, `can_field_families.py`, `can_re_toolkit.py`, `can_field_segmentation.py`, `can_opendbc_crosscheck.py`, `obd_from_can.py`, `uds_did_sweep.py`, `tpms_poller.py`, `status_gui.py`, `dash_gui.py`, `dash2_gui.py` (Dash 2, skalierbar), `session_logger.py`, `can_backend.py`, `can_cruise_flag_check.py`, `ecu_limiter_events.py` (Soft-Limiter je Gang) |
| CAN-Deep-Search-Projekt (referenzfreie Signalsuche in leeren Botschaften) | — (ist selbst ein Plan-Doc) | [`plans/can-deep-search-plan.md`](plans/can-deep-search-plan.md), verlinkt aus `logs/can-bus-status.md` | `can_field_segmentation.py`, `can_opendbc_crosscheck.py`, `can_event_bit_diff.py`, `can_find_native_counterpart.py`, `uds_did_sweep.py` |
| CAN-Offline-Ausbeute (mehr aus vorhandenen Logs, ohne neue Fahrten) + Katalog offener Werte mit Fahrzeugtests | [`status/can-open-fields.md`](status/can-open-fields.md) *(Stand 2026-09-26)* | [`plans/can-offline-ausbeute-plan.md`](plans/can-offline-ausbeute-plan.md), `logs/can-bus-status.md` ("Offline-Ausbeute…") | `can_offline_lab.py`, `can_rare_bits.py`, `can_natural_events.py`, `can_anchor_sweep.py`, `can_field_inspect.py`, `can_open_fields.py` |
| CAN: Vertikal/Wanken/Nicken suchen (Handy-IMU als Anker, LWR-Höhensensor) | — (ist selbst ein Plan-Doc, Stand 2026-09-28) | [`plans/can-vertikal-wank-nick-plan.md`](plans/can-vertikal-wank-nick-plan.md) | `can_anchor_sweep.py`, `can_bitsearch.py`, `can_event_bit_diff.py`, `imu_orientation.py` |
| CAN: PCM-Bits vollständig zuordnen (Absender-Fingerabdruck, Prüfsummen, PCM-DIDs als Anker) | — (ist selbst ein Plan-Doc, Stand 2026-11-22) | [`plans/pcm-bits-plan.md`](plans/pcm-bits-plan.md), `logs/can-bus-status.md` („PCM-Bits …“) | `can_open_fields.py`, `uds_did_sweep.py`, `can_anchor_sweep.py`, `can_bitsearch.py`, `can_event_bit_diff.py` |
| Handy-GPS per Bluetooth auf dem Pi (NMEA über SPP, Dash-Feld GPS) | — (ist selbst ein Plan-Doc, Stand 2026-11-06) | [`plans/gps-bluetooth-plan.md`](plans/gps-bluetooth-plan.md), `logs/can-bus-status.md` ("Handy-GPS per Bluetooth…") | `gps_logger.py` (auch `read_fixes()`), `dash_gui.py` (`gps_status()`), `pi-config/gps-logger.service`, `build_datalake.py` (`ingest_nmea()`), `run_daily_pipeline.py` (`sync_gps_logs_from_pi()`) |
| Fahrsimulation (möglichst echte Fahrt aus den vorhandenen Daten, Konzept, noch nicht gebaut) | — (ist selbst ein Plan-Doc, Stand 2026-11-07) | [`plans/fahrsimulation-konzept.md`](plans/fahrsimulation-konzept.md), `logs/projekt-stand.md` („Fahrsimulation: Machbarkeitsprobe“) | noch keine |
| Pi-Hardware-Reproduzierbarkeit (Partitionierung, overlayroot, systemd-Units) | [`../scripts/pi-config/SETUP.md`](../scripts/pi-config/SETUP.md) | Details/Begründungen im Fließtext von `logs/can-bus-status.md` | `session_logger.py`, `status_gui.py` |
| Dash-Plugins bauen und deployen (für den 10"-Pi `dash.local`, seit 31.12.2026 nicht mehr Teil des Projekts; eigene Repos, universelle Vorlage: Vertrag, Skalierung, Deploy) | [`dash-plugin-anleitung.md`](dash-plugin-anleitung.md) *(Stand 2026-11-30, für einen neuen Chat im Plugin-Repo)* | — | `dash2_gui.py` (`load_plugins`, `UI.s`, `BUTTON`/`wants_screen`) |
| Pi-Laufzeitstatus (was läuft *gerade* auf dem Auto-Pi `ras5`, Deploy-Abgleich lokal↔Pi, Packen der Logs) | [`status/pi-runtime-state.md`](status/pi-runtime-state.md) *(Stand 2026-12-31)* | `logs/can-bus-status.md` (Altstände bis 28.09. dort ausgelagert, Abschnitt 10.10.) | `can_backend.py`, `dash_gui.py`, `session_logger.py` (auch `--pack`), `tpms_poller.py`, `pi-config/respawn.sh`, `pi-config/canlogs-pack.*` |
| Fremde DBC-Quellen (Lizenz/Herkunft/Übernahmeregeln) | [`../data/can/external/README.md`](../data/can/external/README.md) | — | `can_opendbc_crosscheck.py` |
| Datenpipeline / Datalake-Aufbau (seit 02.10.2026: CAN ist führende Quelle, Kanalauflösung zentral in `datalake_channels.py`; Modellskripte rechnen nur neue/geänderte Logs, `per_log_cache.py`; seit 30.10.2026 Log-Abfragen über die Spalte `measurements.log_key`, sonst Vollscan) | *(kein eigenes Status-Doc; Quellenregel in [`status/performance-model.md`](status/performance-model.md) „Datenquellen“)* | `logs/projekt-stand.md` + `logs/can-bus-status.md` | `build_datalake.py`, `datalake_channels.py`, `per_log_cache.py`, `run_daily_pipeline.py`, `pipeline_checks.py`, `render_report.py`, `dlg_database.py` |

## Konventionen für neue Einträge

- Neue, datierte Erkenntnisse: unten ans passende `logs/*.md` anhängen, wie
  bisher (Überschrift mit Datum, chronologisch).
- Ändert sich dadurch der Ist-Stand zu einem Thema: den zugehörigen
  `status/*.md` unmittelbar mit aktualisieren (nicht erst bei der nächsten
  großen Aufräumaktion) — kurzer Verweis auf den neuen Log-Abschnitt genügt,
  keine Duplizierung der Herleitung.
- Neues Thema, das noch keinen Platz hat: Zeile in der Themen-Landkarte oben
  ergänzen, auch wenn das Status-Doc erstmal fehlt.
