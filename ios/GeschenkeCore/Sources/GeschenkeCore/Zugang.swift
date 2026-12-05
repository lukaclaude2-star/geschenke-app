import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// Liefert die Sitzung, mit der sich die App bei jeder Anfrage ausweist.
public protocol Zugang: Sendable {
    func sitzung() async throws -> String
    /// Der Server hat diese Sitzung abgelehnt: Die nächste Anfrage holt eine neue.
    func verwerfen(_ sitzung: String) async
}

public enum EchtheitFehler: Error, Equatable {
    /// Apple ist gerade nicht erreichbar: später mit demselben Schlüssel nochmal.
    case spaeter
    /// Der Schlüssel taugt nicht (mehr): mit einem neuen nochmal.
    case ungueltig
    /// Dieses Gerät kann App Attest nicht: Nochmal versuchen hilft nicht.
    case nichtUnterstuetzt
}

/// Beweis, dass hier die echte App auf einem echten Gerät läuft (in der App: App Attest).
public protocol Echtheit: Sendable {
    var verfuegbar: Bool { get }
    func neuerSchluessel() async throws -> String
    func bestaetige(_ schluesselID: String, aufgabe: String) async throws -> Data
    func signiere(_ schluesselID: String, aufgabe: String) async throws -> Data
}

/// `ausweis` fehlt, solange Apple oder der Server den Schlüssel noch nicht bestätigt hat.
public struct AusweisStand: Equatable, Sendable {
    public let schluesselID: String
    public let ausweis: String?

    public init(schluesselID: String, ausweis: String?) {
        self.schluesselID = schluesselID
        self.ausweis = ausweis
    }
}

public protocol AusweisSpeicher: Sendable {
    func laden() -> AusweisStand?
    func sichern(_ stand: AusweisStand)
    func loeschen()
}

/// Meldet die App beim Server an. Ein Aktor, damit viele Anfragen zugleich nur eine Anmeldung auslösen.
public actor AppZugang: Zugang {
    private let basis: URL
    private let transport: Transport & Sendable
    private let echtheit: Echtheit
    private let speicher: AusweisSpeicher
    private var aktuell: String?
    private var laufend: Task<String, Error>?
    /// Zählt `vergiss()`: Eine Anmeldung von davor darf danach nichts mehr speichern.
    private var runde = 0
    private let uhr: @Sendable () -> Date
    /// Nach einer abgelehnten Anmeldung Ruhe: Sonst erzeugt jede Aktion einen neuen Schlüssel, und Apple drosselt.
    private var ruheBis: Date?
    static let ruhezeit: TimeInterval = 600

    public init(basis: URL, transport: Transport & Sendable, echtheit: Echtheit, speicher: AusweisSpeicher,
                uhr: @escaping @Sendable () -> Date = { Date() }) {
        self.basis = basis
        self.transport = transport
        self.echtheit = echtheit
        self.speicher = speicher
        self.uhr = uhr
    }

    public func sitzung() async throws -> String {
        if let aktuell { return aktuell }
        if let laufend { return try await laufend.value }
        if let ruheBis, uhr() < ruheBis { throw APIFehler.anmeldungGescheitert }
        let jetzt = runde
        // Eigener Task: Bricht eine wartende Ansicht ab, läuft die Anmeldung für die anderen weiter.
        let task = Task { try await self.anmelden(jetzt) }
        laufend = task
        do {
            let neu = try await task.value
            if runde == jetzt { aktuell = neu; laufend = nil }
            return neu
        } catch {
            if runde == jetzt { laufend = nil }
            throw error
        }
    }

    public func verwerfen(_ sitzung: String) {
        if aktuell == sitzung { aktuell = nil }
    }

    /// „Alle Daten löschen“.
    public func vergiss() {
        runde += 1
        aktuell = nil
        laufend = nil
        ruheBis = nil
        speicher.loeschen()
    }

    private func anmelden(_ runde: Int) async throws -> String {
        guard echtheit.verfuegbar else { throw APIFehler.geraetNichtUnterstuetzt }
        if let stand = speicher.laden(), let ausweis = stand.ausweis {
            if let sitzung = try await erneuern(stand.schluesselID, ausweis) { return sitzung }
            try pruefe(runde)
            speicher.loeschen()
        }
        return try await neuAnmelden(runde)
    }

    /// nil, wenn Schlüssel oder Ausweis nicht mehr gelten (neues iPhone, Geheimnis gewechselt).
    private func erneuern(_ schluesselID: String, _ ausweis: String) async throws -> String? {
        let frage = try await aufgabe()
        let signatur: Data
        do {
            signatur = try await echtheit.signiere(schluesselID, aufgabe: frage)
        } catch EchtheitFehler.ungueltig {
            return nil
        } catch EchtheitFehler.nichtUnterstuetzt {
            throw APIFehler.geraetNichtUnterstuetzt
        } catch {
            throw APIFehler.anmeldungGescheitert
        }
        do {
            let antwort: SitzungAntwort = try await post("sitzung", [
                "aufgabe": frage, "ausweis": ausweis, "signatur": signatur.base64EncodedString(),
            ])
            return antwort.sitzung
        } catch APIFehler.server(401) {
            return nil
        }
    }

    private func neuAnmelden(_ runde: Int) async throws -> String {
        // Zwei Versuche: der gespeicherte Schlüssel oder ein frischer, danach höchstens noch ein frischer.
        for _ in 0..<2 {
            let schluesselID: String
            if let alt = speicher.laden()?.schluesselID {
                schluesselID = alt
            } else {
                do {
                    schluesselID = try await echtheit.neuerSchluessel()
                } catch EchtheitFehler.nichtUnterstuetzt {
                    throw APIFehler.geraetNichtUnterstuetzt
                } catch {
                    throw APIFehler.anmeldungGescheitert
                }
                try pruefe(runde)
                // Vor der Bestätigung sichern: Ist Apple nicht erreichbar, geht es später mit demselben weiter.
                speicher.sichern(AusweisStand(schluesselID: schluesselID, ausweis: nil))
            }
            let frage = try await aufgabe()
            let bestaetigung: Data
            do {
                bestaetigung = try await echtheit.bestaetige(schluesselID, aufgabe: frage)
            } catch EchtheitFehler.ungueltig {
                try pruefe(runde)
                speicher.loeschen()
                continue
            } catch EchtheitFehler.nichtUnterstuetzt {
                throw APIFehler.geraetNichtUnterstuetzt
            } catch {
                throw APIFehler.anmeldungGescheitert
            }
            do {
                let antwort: AusweisAntwort = try await post("ausweis", [
                    "aufgabe": frage, "schluessel_id": schluesselID,
                    "bestaetigung": bestaetigung.base64EncodedString(),
                ])
                try pruefe(runde)
                speicher.sichern(AusweisStand(schluesselID: schluesselID, ausweis: antwort.ausweis))
                return antwort.sitzung
            } catch APIFehler.server(401) {
                try pruefe(runde)
                speicher.loeschen()
                ruheBis = uhr() + Self.ruhezeit
                throw APIFehler.server(401)
            }
        }
        ruheBis = uhr() + Self.ruhezeit
        throw APIFehler.anmeldungGescheitert
    }

    private func pruefe(_ runde: Int) throws {
        if runde != self.runde { throw APIFehler.anmeldungGescheitert }
    }

    private struct AufgabeAntwort: Decodable { let aufgabe: String }
    private struct AusweisAntwort: Decodable { let ausweis: String; let sitzung: String }
    private struct SitzungAntwort: Decodable { let sitzung: String }

    private func aufgabe() async throws -> String {
        let antwort: AufgabeAntwort = try await post("aufgabe", [:])
        return antwort.aufgabe
    }

    private func post<Antwort: Decodable>(_ pfad: String, _ inhalt: [String: String]) async throws -> Antwort {
        var anfrage = URLRequest(url: basis.appendingPathComponent("anmeldung/\(pfad)"),
                                 timeoutInterval: GeschenkeAPI.zeitlimit)
        anfrage.httpMethod = "POST"
        anfrage.setValue("application/json", forHTTPHeaderField: "Content-Type")
        anfrage.httpBody = try JSONEncoder().encode(inhalt)
        let daten: Data
        let status: Int
        do {
            (daten, status) = try await transport.senden(anfrage)
        } catch {
            throw APIFehler.nichtErreichbar
        }
        if status == 503 { throw APIFehler.anmeldungGescheitert }
        guard (200..<300).contains(status) else { throw APIFehler.server(status) }
        do {
            return try JSONDecoder().decode(Antwort.self, from: daten)
        } catch {
            throw APIFehler.unlesbar
        }
    }
}
