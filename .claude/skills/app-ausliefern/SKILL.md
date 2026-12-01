---
name: app-ausliefern
description: Use when a change to the Geschenke iPhone app (ios/**) is finished on a work branch and should reach Luka's iPhone - compile check on the branch, merge to main, TestFlight upload (SideStore release as fallback).
---

# App ausliefern (Geschenke-App)

Es gibt kein lokales Swift und keinen Mac. Die CI ist der Compiler. Auf Lukas iPhone kommt
eine Version **immer über TestFlight** (Luka, 01.12.2026: „mach das bitte immer automatisch
auf TestFlight“). Den Upload startet man per Hand (`testflight.yml`, nur `workflow_dispatch`),
direkt nach dem Merge, ohne nachzufragen. Nebenbei legt jeder Build auf main noch das
SideStore-Release `app-<run_number>` im privaten Repo `geschenke-releases` an (Reserve).

## Ablauf

1. **Arbeitszweig, nie direkt main.** Erst committen, dann `git push -u origin <zweig>`.
2. **Kern-Tests:** Bei Änderungen unter `ios/GeschenkeCore/**` läuft „iOS-Kern testen“ von
   selbst. Abwarten mit `gh run watch <id> --exit-status`.
3. **App auf dem Zweig bauen.** Der Push aus Schritt 1 startet „iOS-App bauen“ von selbst,
   wenn er `ios/**` oder `rechtliches/**` berührt (öffentliches Repo, Mac-Minuten gratis).
   Ein Release entsteht nur auf main. Sonst per Hand:
   `gh workflow run ios-build.yml --ref <zweig> -f runner=macos-15`.
   ```bash
   gh run list --branch <zweig> --workflow ios-build.yml --limit 1   # Run-ID
   gh run watch <id> --exit-status
   gh run view <id> --log | grep -E "error:|BUILD SUCCEEDED|BUILD FAILED"
   ```
   Fertig ist es erst bei „BUILD SUCCEEDED“ und ohne `error:`. Der Schritt-Status reicht
   nicht, weil der Build-Schritt die Ausgabe filtert.
4. **Review** des ganzen Zweigs (superpowers:requesting-code-review). Critical und
   Important vor dem Merge beheben.
5. **Mergen und pushen:**
   ```bash
   git checkout main && git pull
   git merge --no-ff <zweig> -m "Merge <zweig>: <was>"
   git push
   ```
   Der Push auf main startet „iOS-App bauen“ mit SideStore-Release. Nicht darauf warten.
6. **Zu TestFlight hochladen** (öffentliches Repo, Minuten gratis):
   ```bash
   gh workflow run testflight.yml --ref main
   gh run list --workflow testflight.yml --limit 1     # Run-ID und Nummer <B>
   gh run watch <id> --exit-status   # bricht manchmal zu früh ab: Status mit gh run view prüfen
   ```
   Die Build-Nummer in TestFlight ist die Run-Nummer dieses Workflows: „1.0 (<B>)“.
   Danach braucht Apple meist 5–30 Minuten, bis der Build in der TestFlight-App erscheint.
   Auf Mac-Runner können Runs lange in der Warteschlange stehen. Ein älterer, noch
   wartender Lauf auf main darf abgebrochen werden, wenn ein neuerer ihn enthält.
7. **Luka Bescheid geben:** TestFlight-Build „1.0 (<B>)“, was er auf dem iPhone testen
   soll. In der TestFlight-App aktualisieren, sobald der Build dort auftaucht.
   SideStore nur noch erwähnen, wenn TestFlight nicht geht
   (`gh release list --repo lukaclaude2-star/geschenke-releases --limit 3`).

## Stolpersteine

- Swift-Dateien mit `\n` in String-Literalen nicht per Bash-Heredoc schreiben, denn er
  macht daraus einen echten Zeilenumbruch („unterminated string literal“). Lieber Edit
  oder ein Python-Skript als Datei.
- Neue Felder in `AppDaten` immer mit `decodeIfPresent` lesen, sonst landen alte Daten in
  `appdaten.kaputt-*.json`.
- Nach dem Merge den Zweig nur löschen, wenn `git branch --merged main` ihn zeigt.
