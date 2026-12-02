from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_token: str = ""
    groq_api_key: str = ""
    # Jedes Modell hat bei Groq ein eigenes Gratis-Kontingent; ist eins ausgelastet
    # oder abgeschaltet, springt das nächste ein (siehe Vault: gratis-llm-apis).
    ki_modelle: list[str] = [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ]
    # Verschlagworter für den Katalog. Mit Schlüssel arbeitet nur NVIDIA, Groq springt nur ein, wenn
    # NVIDIA gar nichts schafft. NVIDIA NIM (build.nvidia.com, gratis ohne Karte).
    # Lauf 08.11.2026: minimax schaffte 4.461 Produkte, gemma 0; bei 8 Arbeitern gab es 30× Status 429.
    nvidia_api_key: str = ""
    nvidia_modelle: list[str] = ["minimaxai/minimax-m3.1-flash"]
    nvidia_arbeiter_je_modell: int = 3
    katalog_pfad: str = "katalog/katalog.json"
    amazon_tag: str = ""
    # Awin (nach der Annahme in Render eintragen, siehe docs/partnerlinks.md):
    # AWIN_PUBLISHER_ID=123456, AWIN_PROGRAMME={"bergfreunde.de": 12345, "mydays.de": 678}
    # Nur Programme eintragen, die Luka angenommen haben – sonst gibt es für Klicks keine Provision.
    awin_publisher_id: str = ""
    awin_programme: dict[str, int] = {}
    # Nur für scripts/lade_awin_feeds.py (Shop → Download-Adresse; enthält den Awin-API-Schlüssel).
    awin_feeds: dict[str, str] = {}

    # Impressum-Angaben (Name, Adresse, Telefon) als JSON-Objekt – nur in Render und als GitHub-Secret,
    # nie im Repo. rechtliches/rechtliches.json enthält nur Platzhalter, damit das Repo öffentlich sein kann.
    impressum_json: str = ""

    # Update per Fingertipp (SideStore-Quelle): beide Werte nur in Render, nie im Repo.
    # Die .ipa liegen in einem eigenen privaten Repo: Sie enthalten den App-Token.
    download_geheimnis: str = ""
    github_token: str = ""
    github_repo: str = "lukaclaude2-star/geschenke-releases"
    oeffentliche_url: str = "https://geschenke.onrender.com"

    # Drosselung der KI-Routen je Verbindung (app/drossel.py). Ein Gespräch braucht rund
    # 10 Anfragen, zügiges Wischen etwa 5 pro Minute, ein langer Tag unter 100. Groq gratis hat
    # je Modell nur 1.000 Anfragen und 200.000 Token am Tag für alle zusammen: Eine Verbindung
    # soll davon höchstens einen kleinen Teil verbrauchen können.
    drossel_pro_minute: int = 15
    drossel_pro_tag: int = 200
    # Zusätzlich strenger für Chat und Profil, die bei jeder Anfrage die KI fragen. Ein gründliches
    # Gespräch braucht bis zu 9 Chat-Anfragen und eine fürs Profil, mit ein paar Änderungen per Chat
    # etwa 12; schneller als alle 6 Sekunden tippt niemand eine Antwort. 40 am Tag reichen für drei
    # gründliche oder fünf normale Gespräche. Eine Profil-Anfrage kostet rund 3.500 Token: Das
    # Gratis-Kontingent reicht für alle zusammen nur für wenige Dutzend Gespräche am Tag.
    ki_drossel_pro_minute: int = 10
    ki_drossel_pro_tag: int = 40

    # Ramsch-Filter, Stufe 1 und 2
    min_preis: float = 8.0
    min_note: int = 6
    min_beschreibung: int = 60
    min_bildbreite: int = 300


settings = Settings()
