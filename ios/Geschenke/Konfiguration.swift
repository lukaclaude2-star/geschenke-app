import Foundation
import GeschenkeCore

enum Konfiguration {
    static let serverURL = URL(string: "https://geschenke.onrender.com")!

    /// Geteilt, weil `api()` jedes Mal neu gebaut wird: Alle Anfragen nutzen dieselbe Anmeldung.
    static let zugang = AppZugang(basis: serverURL, transport: URLSessionTransport(),
                                  echtheit: AppAttestEchtheit(), speicher: UserDefaultsAusweis())

    /// Spiegel von `AppDaten.hatKiEinwilligung`, den `AppZustand` pflegt. Liegt in UserDefaults,
    /// damit `GeschenkeAPI` ihn von jedem Thread aus lesen kann.
    static let einwilligungSchluessel = "kiEinwilligungAktiv"

    static func api() -> GeschenkeAPI {
        GeschenkeAPI(basis: serverURL, zugang: zugang, transport: URLSessionTransport(),
                     darfSenden: { UserDefaults.standard.bool(forKey: einwilligungSchluessel) })
    }
}
