import Foundation
import GeschenkeCore

struct URLSessionTransport: Transport {
    func senden(_ anfrage: URLRequest) async throws -> (Data, Int) {
        let (daten, antwort) = try await URLSession.shared.data(for: anfrage)
        return (daten, (antwort as? HTTPURLResponse)?.statusCode ?? 0)
    }
}

extension APIFehler {
    var meldung: String {
        switch self {
        case .nichtErreichbar: return "Der Server ist gerade nicht erreichbar. Prüf dein Internet und versuch es nochmal."
        case .kiUeberlastet: return "Die KI ist gerade ausgelastet. Versuch es gleich nochmal."
        case .server(401): return "Die App kann sich gerade nicht beim Server anmelden. Lade die neueste Version aus dem App Store."
        case .server(413): return "Die Anfrage ist zu groß für den Server. Wähl bei der Suche für mehrere Personen weniger aus und versuch es nochmal."
        case .server(409): return "Mehr als 30 Dinge, die nie vorkommen sollen, kann ich mir für eine Person nicht merken. Fass Ähnliches zusammen, zum Beispiel „keine Süßigkeiten“ statt einzelner Sorten."
        case .server(429): return "Gerade kommen sehr viele Anfragen. Warte eine Minute und versuch es dann nochmal."
        case .server(let status): return "Beim Server ist etwas schiefgelaufen. Versuch es in einer Minute nochmal."
        case .unlesbar: return "Die Antwort kam nicht richtig an. Versuch es nochmal."
        case .anmeldungGescheitert: return "Die Anmeldung bei Apple klappt gerade nicht. Versuch es in ein paar Minuten nochmal."
        case .geraetNichtUnterstuetzt: return "Auf diesem Gerät kann sich die App nicht sicher anmelden. Vorschläge gehen deshalb hier leider nicht."
        case .keineEinwilligung: return "Ohne deine Zustimmung zur KI kann die App nichts an den Server schicken."
        }
    }
}

func fehlerText(_ fehler: Error) -> String {
    (fehler as? APIFehler)?.meldung ?? "Das hat nicht geklappt. Versuch es nochmal."
}

/// Render Free schläft nach 15 Minuten und braucht bis zu einer Minute zum Aufwachen.
let wachtAufText = "Einen Moment, ich bin gleich bei dir. Beim ersten Mal kann das bis zu einer Minute dauern."

/// Ruft `melde` nach 5 Sekunden auf, damit `wachtAufText` erscheint. Abbrechen, sobald die Antwort da ist.
func wachtAufUhr(_ melde: @escaping @MainActor () -> Void) -> Task<Void, Never> {
    Task { @MainActor in
        try? await Task.sleep(nanoseconds: 5_000_000_000)
        if !Task.isCancelled { melde() }
    }
}
