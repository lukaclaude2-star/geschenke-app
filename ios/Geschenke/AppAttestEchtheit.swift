import CryptoKit
import DeviceCheck
import Foundation
import GeschenkeCore

/// Dünne Hülle um App Attest; die Abläufe stehen in `AppZugang` (GeschenkeCore) und sind dort getestet.
struct AppAttestEchtheit: Echtheit {
    var verfuegbar: Bool { DCAppAttestService.shared.isSupported }

    func neuerSchluessel() async throws -> String {
        try await mitFehlern { try await DCAppAttestService.shared.generateKey() }
    }

    func bestaetige(_ schluesselID: String, aufgabe: String) async throws -> Data {
        let hash = Data(SHA256.hash(data: Data(aufgabe.utf8)))
        return try await mitFehlern { try await DCAppAttestService.shared.attestKey(schluesselID, clientDataHash: hash) }
    }

    func signiere(_ schluesselID: String, aufgabe: String) async throws -> Data {
        let hash = Data(SHA256.hash(data: Data(aufgabe.utf8)))
        return try await mitFehlern { try await DCAppAttestService.shared.generateAssertion(schluesselID, clientDataHash: hash) }
    }

    private func mitFehlern<T>(_ tu: () async throws -> T) async throws -> T {
        do {
            return try await tu()
        } catch let fehler as DCError where fehler.code == .serverUnavailable {
            throw EchtheitFehler.spaeter
        } catch let fehler as DCError where fehler.code == .featureUnsupported {
            throw EchtheitFehler.nichtUnterstuetzt
        } catch {
            throw EchtheitFehler.ungueltig
        }
    }
}

/// Schlüssel-ID und Ausweis. Geheim ist daran nichts: Ohne den Schlüssel in der Secure Enclave sind sie wertlos.
struct UserDefaultsAusweis: AusweisSpeicher {
    private static let idSchluessel = "attestSchluesselID"
    private static let ausweisSchluessel = "attestAusweis"

    func laden() -> AusweisStand? {
        let ablage = UserDefaults.standard
        guard let id = ablage.string(forKey: Self.idSchluessel) else { return nil }
        return AusweisStand(schluesselID: id, ausweis: ablage.string(forKey: Self.ausweisSchluessel))
    }

    func sichern(_ stand: AusweisStand) {
        UserDefaults.standard.set(stand.schluesselID, forKey: Self.idSchluessel)
        UserDefaults.standard.set(stand.ausweis, forKey: Self.ausweisSchluessel)
    }

    func loeschen() {
        UserDefaults.standard.removeObject(forKey: Self.idSchluessel)
        UserDefaults.standard.removeObject(forKey: Self.ausweisSchluessel)
    }
}
