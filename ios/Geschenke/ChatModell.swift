import Foundation
import GeschenkeCore

/// Führt das Gespräch: holt die nächste Frage, fragt nach der ersten Antwort das Budget per
/// Regler ab (Grundbaustein 7, Ausnahme) und baut am Ende das Profil.
@MainActor
final class ChatModell: ObservableObject {
    static let budgetFrage = "Wie viel möchtest du ausgeben?"
    static let schlussfrage = "Gibt es sonst noch etwas, das ich wissen sollte?"

    @Published private(set) var nachrichten: [ChatNachricht] = []
    @Published private(set) var platzhalter = ""
    @Published private(set) var denkt = false
    @Published private(set) var wachtAuf = false
    @Published private(set) var fehler: String?
    @Published private(set) var profil: Profil?
    @Published private(set) var budgetOffen = false

    let laenge: String
    private let api: GeschenkeAPI
    private var letzteAktion: (() async -> Void)?
    private var budget: (min: Double?, max: Double?)?
    /// Profil mit Rückfrage: Gezeigt wird es erst nach der Antwort, bis dahin gilt die Sperre (Grundbaustein 3).
    private var vorlaeufig: Profil?

    init(laenge: String, api: GeschenkeAPI) {
        self.laenge = laenge
        self.api = api
    }

    var kannSenden: Bool {
        !denkt && !budgetOffen && fehler == nil && profil == nil && nachrichten.last?.rolle == "app"
    }

    func start() async {
        guard nachrichten.isEmpty, !denkt else { return }
        await naechsteFrage()
    }

    func senden(_ text: String) async {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, kannSenden else { return }
        nachrichten.append(ChatNachricht(rolle: "nutzer", text: text))
        if let vorlaeufig {
            await rueckfrageBeantworten(text, vorlaeufig: vorlaeufig)
            return
        }
        if budget == nil, nachrichten.filter({ $0.rolle == "nutzer" }).count == 1 {
            nachrichten.append(ChatNachricht(rolle: "app", text: Self.budgetFrage))
            platzhalter = ""
            budgetOffen = true
            return
        }
        await naechsteFrage()
    }

    /// Vom Regler: nil = keine Grenze auf dieser Seite.
    func budgetGewaehlt(von: Double?, bis: Double?) async {
        guard budgetOffen else { return }
        budgetOffen = false
        budget = (von, bis)
        nachrichten.append(ChatNachricht(rolle: "nutzer", text: BudgetSkala.text(von: von, bis: bis)))
        await naechsteFrage()
    }

    func nochmal() async {
        fehler = nil
        await letzteAktion?()
    }

    /// Die Budget-Frage stellt die App, nicht die KI – der Server soll sie nicht als KI-Frage zählen.
    private var fuerServer: [ChatNachricht] {
        nachrichten.filter { !($0.rolle == "app" && $0.text == Self.budgetFrage) }
    }

    private func naechsteFrage() async {
        letzteAktion = { [weak self] in await self?.naechsteFrage() }
        await mitWarten {
            let antwort = try await self.api.naechsteFrage(laenge: self.laenge, nachrichten: self.fuerServer)
            if antwort.fertig {
                await self.profilBauen()
            } else if let frage = antwort.frage, !frage.trimmingCharacters(in: .whitespaces).isEmpty {
                self.nachrichten.append(ChatNachricht(rolle: "app", text: frage))
                self.platzhalter = antwort.platzhalter ?? ""
            } else {
                // Server sagt „nicht fertig“, liefert aber keine Frage: nicht hängen bleiben.
                self.nachrichten.append(ChatNachricht(rolle: "app", text: Self.schlussfrage))
                self.platzhalter = ""
            }
        }
    }

    private func profilBauen() async {
        letzteAktion = { [weak self] in await self?.profilBauen() }
        await mitWarten {
            let neu = try await self.mitReglerBudget(self.api.profilAusGespraech(self.fuerServer))
            if let frage = neu.rueckfrage {
                self.vorlaeufig = neu
                self.nachrichten.append(ChatNachricht(rolle: "app", text: frage))
                self.platzhalter = ""
            } else {
                self.profil = neu
            }
        }
    }

    private func rueckfrageBeantworten(_ antwort: String, vorlaeufig: Profil) async {
        letzteAktion = { [weak self] in await self?.rueckfrageBeantworten(antwort, vorlaeufig: vorlaeufig) }
        await mitWarten {
            let neu = try await self.api.profilAendern(vorlaeufig, anweisung: antwort, rueckfrage: vorlaeufig.rueckfrage)
            // Erst nach Erfolg: Bei einem Netzfehler wiederholt „Nochmal“ dieselbe Antwort.
            self.vorlaeufig = nil
            self.profil = self.mitReglerBudget(neu)
        }
    }

    /// Der Regler gewinnt gegen das, was die KI aus dem Text liest.
    private func mitReglerBudget(_ profil: Profil) -> Profil {
        guard let budget else { return profil }
        var profil = profil
        profil.budgetMin = budget.min
        profil.budgetMax = budget.max
        return profil
    }

    /// Zeigt nach 5 Sekunden den Wartetext (`wachtAufText`) – Render Free braucht aus dem Schlaf bis zu einer Minute.
    private func mitWarten(_ arbeit: @escaping () async throws -> Void) async {
        denkt = true
        wachtAuf = false
        let hinweis = wachtAufUhr { [weak self] in self?.wachtAuf = true }
        do {
            try await arbeit()
        } catch {
            fehler = fehlerText(error)
        }
        hinweis.cancel()
        denkt = false
        wachtAuf = false
    }
}
