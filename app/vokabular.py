"""Feste Schlagwörter, die Verschlagwortung, Profil und Ranking gemeinsam benutzen.

Nur was hier steht, darf in Katalog und Profil landen. So passen Produkt-Schlagwörter
und Gesprächs-Schlagwörter garantiert zusammen.
"""

import re

# Version des Vokabulars: steckt im Inhalts-Hash, damit der Katalog nach einer Änderung
# einmal komplett neu verschlagwortet wird.
VOKABULAR_VERSION = 4

# Oberbereiche: Gibt es zu einem Stichwort zu wenig, zählen Produkte aus demselben Bereich
# als schwächere Treffer (Whisky-Fan → auch Wein, Gin, Feinkost).
BEREICHE: dict[str, str] = {
    "kueche": "🍳 Küche & Kochen",
    "genuss": "🍷 Genuss & Getränke",
    "sport": "🏅 Sport & Ballsport",
    "outdoor": "🏔️ Outdoor & Natur",
    "fahrzeuge": "🚗 Fahrzeuge & Motor",
    "wellness": "🧘 Wellness & Gesundheit",
    "beauty": "💄 Beauty & Pflege",
    "mode": "👕 Kleidung & Mode",
    "wohnen": "🛋️ Wohnen & Zuhause",
    "garten": "🌱 Garten & Pflanzen",
    "handwerk": "🔨 Handwerk & DIY",
    "kreativ": "🎨 Kreativ",
    "musik": "🎵 Musik",
    "gaming": "🎮 Gaming & Technik",
    "popkultur": "🎬 Film & Popkultur",
    "franchises": "⭐ Franchises & Fanwelten",
    "spiele": "🎲 Spiele & Rätsel",
    "wissen": "📚 Wissen & Lesen",
    "tiere": "🐾 Tiere",
    "kultur": "🌍 Kultur & Reisen",
    "lebensstil": "💚 Lebensstil & Werte",
    "alltag": "💼 Arbeit & Alltag",
    "sammeln": "🗃️ Sammeln",
    "baby_kind": "🍼 Kinder & Baby",
}

THEMEN_NACH_BEREICH: dict[str, dict[str, str]] = {
    "kueche": {
        "kochen": "🍳 Kochen", "backen": "🧁 Backen", "grillen": "🔥 Grillen", "pizza": "🍕 Pizza",
        "sushi": "🍣 Sushi", "asiatische_kueche": "🥢 Asiatische Küche",
        "italienische_kueche": "🍝 Italienische Küche", "vegetarisch": "🥗 Vegetarisch",
        "vegan": "🌱 Vegan", "gewuerze": "🧂 Gewürze", "chili": "🌶️ Chili & Scharf",
        "kochmesser": "🔪 Kochmesser", "kuechengeraete": "🥘 Küchengeräte",
        "fermentieren": "🫙 Fermentieren", "brot_backen": "🍞 Brot backen",
        "fondue_raclette": "🫕 Fondue & Raclette", "dutch_oven": "🍲 Dutch Oven",
        "nudeln_selbst_machen": "🍝 Nudeln selbst machen", "torten_verzieren": "🎂 Torten verzieren",
        "eis_machen": "🍦 Eis selbst machen", "einkochen": "🍓 Marmelade & Einkochen",
        "burger": "🍔 Burger", "mexikanische_kueche": "🌮 Mexikanische Küche",
        "indische_kueche": "🍛 Indische Küche", "desserts": "🍮 Desserts",
    },
    "genuss": {
        "tee": "🍵 Tee", "kaffee": "☕ Kaffee", "wein": "🍷 Wein", "bier": "🍺 Bier",
        "whisky": "🥃 Whisky", "gin": "🍸 Gin", "cocktails": "🍹 Cocktails", "sekt": "🥂 Sekt",
        "likoer": "🍶 Likör", "schokolade": "🍫 Schokolade", "suesses": "🍬 Süßes",
        "feinkost": "🧺 Feinkost", "olivenoel": "🫒 Olivenöl", "kaese": "🧀 Käse",
        "honig": "🍯 Honig", "alkoholfrei": "🧃 Alkoholfrei",
        "espresso": "☕ Espresso & Siebträger", "matcha": "🍵 Matcha", "rum": "🥃 Rum",
        "craft_beer": "🍺 Craft Beer", "pralinen": "🍫 Pralinen",
        "nuesse_trockenobst": "🥜 Nüsse & Trockenobst", "wurst_schinken": "🥓 Wurst & Schinken",
        "trueffel": "🍄 Trüffel", "lakritz": "🖤 Lakritz", "kakao": "🍫 Kakao & Trinkschokolade",
        "aperitif": "🍊 Aperitif & Spritz",
    },
    "sport": {
        "sport": "🏅 Sport", "fitness": "💪 Fitness", "laufen": "🏃 Laufen",
        "fussball": "⚽ Fußball", "basketball": "🏀 Basketball", "tennis": "🎾 Tennis",
        "tischtennis": "🏓 Tischtennis", "golf": "⛳ Golf", "american_football": "🏈 American Football",
        "boxen": "🥊 Boxen", "kampfsport": "🥋 Kampfsport", "darts": "🎯 Darts",
        "billard": "🎱 Billard", "bowling": "🎳 Bowling", "schwimmen": "🏊 Schwimmen",
        "volleyball": "🏐 Volleyball", "handball": "🤾 Handball", "eishockey": "🏒 Eishockey",
        "badminton": "🏸 Badminton", "padel": "🎾 Padel", "triathlon": "🏊 Triathlon",
        "crossfit": "🏋️ CrossFit", "krafttraining": "💪 Krafttraining",
        "inlineskaten": "🛼 Inlineskaten", "eislaufen": "⛸️ Eislaufen",
        "frisbee": "🥏 Frisbee & Disc Golf", "fanartikel": "🏟️ Fanartikel",
    },
    "outdoor": {
        "wandern": "🥾 Wandern", "outdoor": "🏕️ Outdoor", "camping": "⛺ Camping",
        "angeln": "🎣 Angeln", "klettern": "🧗 Klettern", "bouldern": "🪨 Bouldern",
        "ski": "⛷️ Ski", "snowboard": "🏂 Snowboard", "jagd": "🦌 Jagd",
        "vogelbeobachtung": "🐦 Vogelbeobachtung", "bushcraft": "🪓 Bushcraft", "kanu": "🛶 Kanu",
        "segeln": "⛵ Segeln", "surfen": "🏄 Surfen", "tauchen": "🤿 Tauchen",
        "trailrunning": "🏃 Trailrunning", "bergsteigen": "🏔️ Bergsteigen",
        "skitouren": "🎿 Skitouren", "sup": "🏄 Stand-up-Paddling", "kitesurfen": "🪁 Kitesurfen",
        "geocaching": "🧭 Geocaching", "pilze_sammeln": "🍄 Pilze sammeln",
        "gleitschirm": "🪂 Gleitschirmfliegen", "fliegenfischen": "🎣 Fliegenfischen",
    },
    "fahrzeuge": {
        "fahrrad": "🚲 Fahrrad", "auto": "🚗 Auto", "motorrad": "🏍️ Motorrad",
        "oldtimer": "🚙 Oldtimer", "mountainbike": "🚵 Mountainbike", "rennrad": "🚴 Rennrad",
        "motorsport": "🏁 Motorsport", "wohnmobil": "🚐 Wohnmobil", "luftfahrt": "✈️ Luftfahrt",
        "skateboard": "🛹 Skateboard",
        "e_bike": "⚡ E-Bike", "traktoren": "🚜 Traktoren", "eisenbahn": "🚆 Eisenbahn",
        "vespa": "🛵 Vespa & Roller", "autopflege": "🧽 Autopflege", "formel_1": "🏎️ Formel 1",
        "boote": "🚤 Boote", "gravelbike": "🚴 Gravelbike",
    },
    "wellness": {
        "yoga": "🧘 Yoga", "wellness": "🛁 Wellness", "meditation": "🕉️ Meditation",
        "sauna": "🧖 Sauna", "massage": "💆 Massage", "schlaf": "😴 Schlaf", "pilates": "🤸 Pilates",
        "aromatherapie": "🌿 Aromatherapie", "gesunde_ernaehrung": "🥦 Gesunde Ernährung",
        "ayurveda": "🪷 Ayurveda", "qigong": "☯️ Qigong & Tai-Chi",
        "baden": "🛀 Baden & Badezusätze", "entspannung": "😌 Entspannung",
        "digital_detox": "📵 Digital Detox", "gesundheit": "❤️ Gesundheit",
    },
    "beauty": {
        "beauty": "💄 Beauty", "make_up": "💋 Make-up", "hautpflege": "🧴 Hautpflege",
        "haarpflege": "💇 Haarpflege", "parfum": "🌸 Parfum", "bartpflege": "🧔 Bartpflege",
        "rasur": "🪒 Rasur",
        "naturkosmetik": "🌿 Naturkosmetik", "naegel": "💅 Nägel & Maniküre",
        "herrenpflege": "🧴 Herrenpflege", "seife": "🧼 Seife", "haarstyling": "💇 Haarstyling",
        "k_beauty": "🌸 K-Beauty", "tattoos": "🖋️ Tattoos",
    },
    "mode": {
        "mode": "👗 Mode", "schmuck": "💍 Schmuck", "uhren": "⌚ Uhren", "taschen": "👜 Taschen",
        "rucksaecke": "🎒 Rucksäcke", "sneaker": "👟 Sneaker", "sonnenbrillen": "🕶️ Sonnenbrillen",
        "streetwear": "🧢 Streetwear", "vintage": "🧥 Vintage", "huete": "🎩 Hüte",
        "socken": "🧦 Socken", "krawatten": "👔 Krawatten & Fliegen",
        "schals_muetzen": "🧣 Schals & Mützen", "geldboersen": "👛 Geldbörsen",
        "manschettenknoepfe": "🤵 Manschettenknöpfe", "tracht": "🥨 Tracht", "jacken": "🧥 Jacken",
        "schuhe": "👞 Schuhe", "pyjamas": "🩳 Pyjamas & Loungewear",
        "stiefel": "👢 Stiefel", "sandalen": "🩴 Sandalen", "pumps": "👠 Pumps & High Heels",
        "hausschuhe": "🥿 Hausschuhe", "laufschuhe": "👟 Laufschuhe", "ballerinas": "🩰 Ballerinas",
        "business_schuhe": "👞 Business-Schuhe",
        "winterjacken": "🧥 Winterjacken", "lederjacken": "🧥 Lederjacken",
        "regenjacken": "☔ Regenjacken", "jeansjacken": "🧥 Jeansjacken", "maentel": "🧥 Mäntel",
        "westen": "🦺 Westen",
        "oberteile": "👕 Oberteile & Shirts", "t_shirts": "👕 T-Shirts", "hemden": "👔 Hemden",
        "blusen": "👚 Blusen", "pullover": "🧶 Pullover", "hoodies": "🧥 Hoodies",
        "poloshirts": "👕 Poloshirts", "strickjacken": "🧶 Strickjacken",
        "hosen_roecke": "👖 Hosen & Röcke", "jeans": "👖 Jeans", "jogginghosen": "🩳 Jogginghosen",
        "shorts": "🩳 Shorts", "roecke": "👗 Röcke",
        "kleider": "👗 Kleider", "abendkleider": "👗 Abendkleider", "sommerkleider": "👗 Sommerkleider",
        "ketten": "📿 Ketten & Anhänger", "ringe": "💍 Ringe", "ohrringe": "✨ Ohrringe",
        "armbaender": "📿 Armbänder", "charms": "🍀 Charms",
        "handtaschen": "👜 Handtaschen", "umhaengetaschen": "👝 Umhängetaschen",
        "sporttaschen": "🎽 Sporttaschen",
        "kopfbedeckungen": "🧢 Kopfbedeckungen", "caps": "🧢 Caps", "beanies": "🧶 Beanies",
        "accessoires": "🕶️ Accessoires", "guertel": "🪢 Gürtel", "handschuhe": "🧤 Handschuhe",
        "waesche": "🩲 Wäsche & Bademode", "bademode": "👙 Bademode", "bademaentel": "🛁 Bademäntel",
    },
    "wohnen": {
        "deko": "🕯️ Deko", "wohnen": "🛋️ Wohnen", "smart_home": "🏠 Smart Home",
        "kerzen": "🕯️ Kerzen", "lampen": "💡 Lampen", "poster": "🖼️ Poster & Bilder",
        "ordnung": "🗂️ Ordnung", "boho": "🌾 Boho", "kuscheldecken": "🧣 Kuscheldecken",
        "kissen": "🛏️ Kissen", "bettwaesche": "🛌 Bettwäsche", "vasen": "🏺 Vasen",
        "geschirr": "🍽️ Geschirr", "glaeser": "🥂 Gläser", "raumduft": "🌸 Raumduft",
        "skandi": "🤍 Skandi-Stil", "bilderrahmen": "🖼️ Bilderrahmen", "kamin": "🔥 Kamin & Ofen",
        "weihnachtsdeko": "🎄 Weihnachtsdeko",
    },
    "garten": {
        "garten": "🌱 Garten", "pflanzen": "🪴 Pflanzen", "kraeuter": "🌿 Kräuter",
        "gemuesegarten": "🥕 Gemüsegarten", "kakteen": "🌵 Kakteen", "bonsai": "🌳 Bonsai",
        "balkon": "🌼 Balkon", "hochbeet": "🪵 Hochbeet", "insekten": "🐝 Insekten",
        "rosen": "🌹 Rosen", "obstbaeume": "🍎 Obstbäume", "gartenteich": "💧 Gartenteich",
        "gartenmoebel": "🪑 Gartenmöbel", "orchideen": "🌸 Orchideen",
        "gartengeraete": "🧑‍🌾 Gartengeräte", "vogelfutter": "🐦 Vogelhäuser & Futter",
        "tomaten": "🍅 Tomaten", "saatgut": "🌱 Saatgut",
    },
    "handwerk": {
        "technik": "🔧 Technik", "heimwerken": "🔨 Heimwerken", "werkzeug": "🧰 Werkzeug",
        "holzarbeiten": "🪚 Holzarbeiten", "druck_3d": "🖨️ 3D-Druck",
        "elektronik_basteln": "🔌 Elektronik basteln", "upcycling": "♻️ Upcycling",
        "schweissen": "🔥 Schweißen", "lasergravur": "🔆 Lasern & Gravieren",
        "schmieden": "⚒️ Schmieden", "drechseln": "🪵 Drechseln", "renovieren": "🖌️ Renovieren",
        "lederhandwerk": "👜 Lederhandwerk", "raspberry_pi": "🍓 Raspberry Pi & Arduino",
    },
    "kreativ": {
        "kunst": "🎨 Kunst", "basteln": "✂️ Basteln", "handarbeit": "🧶 Handarbeit",
        "fotografie": "📷 Fotografie", "zeichnen": "✏️ Zeichnen", "malen": "🖌️ Malen",
        "aquarell": "💧 Aquarell", "kalligrafie": "🖋️ Kalligrafie",
        "handlettering": "✍️ Handlettering", "toepfern": "🏺 Töpfern", "naehen": "🧵 Nähen",
        "stricken": "🧶 Stricken", "haekeln": "🪡 Häkeln", "sticken": "🪢 Sticken",
        "journaling": "📓 Journaling", "schreiben": "📝 Schreiben",
        "analogfotografie": "🎞️ Analogfotografie",
        "acrylmalerei": "🎨 Acrylmalerei", "makramee": "🪢 Makramee",
        "kerzen_giessen": "🕯️ Kerzen gießen", "schmuck_basteln": "📿 Schmuck basteln",
        "scrapbooking": "📒 Scrapbooking", "linoldruck": "🖨️ Linoldruck & Stempel",
        "resin": "💎 Resin & Epoxid", "origami": "📄 Origami & Papier",
        "video_drehen": "🎥 Videos drehen", "digitale_kunst": "🖊️ Digitale Kunst",
    },
    "musik": {
        "musik": "🎵 Musik", "gitarre": "🎸 Gitarre", "klavier": "🎹 Klavier",
        "schlagzeug": "🥁 Schlagzeug", "singen": "🎤 Singen", "vinyl": "💿 Vinyl",
        "konzerte": "🎫 Konzerte", "klassik": "🎻 Klassik", "rock": "🤘 Rock",
        "hip_hop": "🎧 Hip-Hop", "metal": "⚡ Metal", "jazz": "🎷 Jazz", "schlager": "🪗 Schlager",
        "musik_produzieren": "🎛️ Musik produzieren", "kopfhoerer": "🎧 Kopfhörer",
        "ukulele": "🪕 Ukulele", "geige": "🎻 Geige", "blasinstrumente": "🎺 Blasinstrumente",
        "dj": "🎚️ DJ", "bass": "🎸 Bass", "chor": "🎶 Chor", "elektro": "🎛️ Elektro & Techno",
        "pop": "🎤 Pop", "hifi": "📻 HiFi",
    },
    "gaming": {
        "gaming": "🎮 Gaming", "playstation": "🎮 PlayStation", "xbox": "🟩 Xbox",
        "nintendo": "🍄 Nintendo", "pc_gaming": "🖥️ PC-Gaming", "retro_gaming": "👾 Retro-Gaming",
        "virtual_reality": "🥽 Virtual Reality", "e_sport": "🏆 E-Sport", "gadgets": "🔋 Gadgets",
        "drohnen": "🚁 Drohnen", "programmieren": "💻 Programmieren", "smartphone": "📱 Smartphone",
        "smartwatch": "⌚ Smartwatch", "lautsprecher": "🔊 Lautsprecher",
        "gaming_setup": "🪑 Gaming-Setup",
        "streaming": "📹 Streaming", "simracing": "🏎️ Sim-Racing",
        "tastaturen": "⌨️ Mechanische Tastaturen", "robotik": "🤖 Robotik & KI",
        "e_reader": "📖 E-Reader",
    },
    "popkultur": {
        "film": "🎬 Film & Serien", "anime": "🎌 Anime", "manga": "📖 Manga", "comics": "💥 Comics",
        "superhelden": "🦸 Superhelden", "fantasy": "🐉 Fantasy", "science_fiction": "🚀 Science-Fiction",
        "horror": "👻 Horror", "true_crime": "🕵️ True Crime", "podcasts": "🎙️ Podcasts",
        "k_pop": "💜 K-Pop", "cosplay": "🎭 Cosplay", "achtziger_neunziger": "📼 80er & 90er",
        "kultfilme": "🎞️ Kultfilme", "sammelfiguren": "🗿 Sammelfiguren", "gothic": "🖤 Gothic",
        "steampunk": "⚙️ Steampunk", "wrestling": "🤼 Wrestling",
    },
    "franchises": {
        "harry_potter": "🪄 Harry Potter", "star_wars": "🌌 Star Wars",
        "herr_der_ringe": "💍 Herr der Ringe", "disney": "🏰 Disney", "star_trek": "🖖 Star Trek",
        "pokemon": "⚡ Pokémon", "minecraft": "⛏️ Minecraft",
        "hello_kitty": "🎀 Hello Kitty", "marvel": "🦸 Marvel", "dc_comics": "🦇 DC & Batman",
        "minions": "🍌 Minions", "barbie": "👛 Barbie", "super_mario": "🍄 Super Mario",
        "zelda": "🗡️ Zelda", "peanuts": "🐶 Peanuts & Snoopy", "simpsons": "🍩 Simpsons",
        "one_piece": "🏴‍☠️ One Piece", "stranger_things": "🔦 Stranger Things", "friends": "☕ Friends",
        "paw_patrol": "🐾 Paw Patrol", "peppa_wutz": "🐷 Peppa Wutz", "die_maus": "🐭 Die Maus",
        "sailor_moon": "🌙 Sailor Moon", "studio_ghibli": "🌳 Studio Ghibli", "naruto": "🍥 Naruto",
        "dragon_ball": "🐉 Dragon Ball", "fortnite": "🪂 Fortnite", "sonic": "🦔 Sonic",
        "game_of_thrones": "🐺 Game of Thrones", "winnie_puuh": "🍯 Winnie Puuh",
        "eiskoenigin": "❄️ Die Eiskönigin", "toy_story": "🤠 Toy Story",
        "jurassic_park": "🦖 Jurassic Park", "sesamstrasse": "🍪 Sesamstraße",
    },
    "spiele": {
        "spiele": "🎲 Spiele", "puzzle": "🧩 Puzzle", "kinder": "🧸 Kinder",
        "brettspiele": "♟️ Brettspiele", "kartenspiele": "🃏 Kartenspiele",
        "pen_and_paper": "🐲 Pen & Paper", "escape_raetsel": "🔐 Escape-Rätsel", "quiz": "❓ Quiz",
        "schach": "♞ Schach", "raetsel": "🧠 Rätsel", "zaubertricks": "🎩 Zaubertricks",
        "lego": "🧱 Lego", "modellbau": "✈️ Modellbau", "modelleisenbahn": "🚂 Modelleisenbahn",
        "tabletop": "⚔️ Tabletop",
        "sammelkarten": "🎴 Sammelkartenspiele", "partyspiele": "🎉 Partyspiele",
        "kooperative_spiele": "🤝 Kooperative Spiele", "strategiespiele": "♜ Strategiespiele",
        "rc_modelle": "🏎️ RC-Modelle", "playmobil": "🧍 Playmobil",
        "holzspielzeug": "🪀 Holzspielzeug", "experimentierkaesten": "🧪 Experimentierkästen",
    },
    "wissen": {
        "lesen": "📚 Lesen", "krimis": "🔍 Krimis", "sprachen": "🗣️ Sprachen",
        "geschichte": "🏛️ Geschichte", "astronomie": "🔭 Astronomie", "philosophie": "🤔 Philosophie",
        "psychologie": "🧠 Psychologie", "wissenschaft": "🔬 Wissenschaft", "politik": "🗳️ Politik",
        "finanzen": "📈 Finanzen & Börse", "mittelalter": "🏰 Mittelalter",
        "landkarten": "🗺️ Landkarten", "gedichte": "📜 Gedichte", "biografien": "👤 Biografien",
        "persoenlichkeitsentwicklung": "🌟 Persönlichkeitsentwicklung", "dinosaurier": "🦕 Dinosaurier",
        "kinderbuecher": "🧒 Kinderbücher", "sachbuecher": "📘 Sachbücher", "biologie": "🧬 Biologie",
        "mathematik": "➗ Mathematik", "geografie": "🌍 Geografie",
        "religion": "🙏 Religion & Spiritualität", "archaeologie": "⛏️ Archäologie",
        "hoerbuecher": "🎧 Hörbücher", "liebesromane": "💕 Liebesromane", "thriller": "🔪 Thriller",
    },
    "tiere": {
        "tiere": "🐾 Tiere", "hund": "🐶 Hund", "katze": "🐱 Katze", "pferde": "🐴 Pferde",
        "reiten": "🏇 Reiten", "aquaristik": "🐠 Aquaristik", "voegel": "🦜 Vögel",
        "kleintiere": "🐹 Kleintiere", "reptilien": "🦎 Reptilien", "imkern": "🐝 Imkern",
        "huehner": "🐔 Hühner",
        "hundetraining": "🦮 Hundetraining", "bauernhof": "🐄 Bauernhof",
        "alpakas": "🦙 Alpakas & Lamas", "meerestiere": "🐋 Meerestiere", "eulen": "🦉 Eulen",
        "einhoerner": "🦄 Einhörner", "tierschutz": "🐾 Tierschutz",
    },
    "kultur": {
        "reisen": "✈️ Reisen", "erlebnis": "🎟️ Erlebnisse", "staedtereisen": "🏙️ Städtereisen",
        "roadtrip": "🛣️ Roadtrip", "backpacking": "🎒 Backpacking", "theater": "🎭 Theater",
        "museen": "🖼️ Museen", "musicals": "🎶 Musicals", "oper_ballett": "🩰 Oper & Ballett",
        "tanzen": "💃 Tanzen", "festivals": "🎪 Festivals", "japan": "🗾 Japan",
        "italien": "🇮🇹 Italien", "frankreich": "🇫🇷 Frankreich", "skandinavien": "❄️ Skandinavien",
        "usa": "🇺🇸 USA", "spanien": "🇪🇸 Spanien", "griechenland": "🇬🇷 Griechenland",
        "england": "🇬🇧 England", "schottland": "🏴 Schottland", "alpen": "🏔️ Alpen",
        "strand_meer": "🏖️ Strand & Meer", "kino": "🍿 Kino", "comedy": "🎤 Comedy & Kabarett",
        "architektur": "🏛️ Architektur",
    },
    "lebensstil": {
        "nachhaltigkeit": "♻️ Nachhaltigkeit", "fair_trade": "🤝 Fair Trade", "regional": "🏡 Regional",
        "handgemacht": "🤲 Handgemacht", "personalisiert": "✍️ Personalisiert", "luxus": "💎 Luxus",
        "humor": "😂 Humor", "romantik": "❤️ Romantik", "achtsamkeit": "🌙 Achtsamkeit",
        "astrologie": "🔮 Astrologie",
        "zero_waste": "🫙 Zero Waste", "selbstversorgung": "🧺 Selbstversorgung", "retro": "📻 Retro",
        "nerd": "🤓 Nerd", "familie": "👨‍👩‍👧 Familie", "party": "🎉 Party", "queer": "🏳️‍🌈 Queer",
        "abenteuer": "🧗 Abenteuer",
    },
    "alltag": {
        "homeoffice": "💻 Homeoffice", "schreibwaren": "🖊️ Schreibwaren", "fueller": "🖋️ Füller",
        "planer": "📅 Planer",
        "notizbuecher": "📔 Notizbücher", "pendeln": "🚆 Pendeln", "lernen": "🎓 Lernen",
        "reisezubehoer": "🧳 Reisezubehör", "lunchbox": "🍱 Lunchbox & Trinkflaschen",
        "lehrkraefte": "🧑‍🏫 Lehrkräfte", "pflegeberufe": "🩺 Pflege & Medizinberufe",
        "feuerwehr": "🚒 Feuerwehr & Polizei",
    },
    "sammeln": {
        "muenzen": "🪙 Münzen", "briefmarken": "📮 Briefmarken",
        "mineralien": "🪨 Mineralien & Fossilien", "antiquitaeten": "🏺 Antiquitäten",
        "modellautos": "🚗 Modellautos", "taschenmesser": "🔪 Taschenmesser",
        "schneekugeln": "❄️ Schneekugeln",
    },
    "baby_kind": {
        "babyspielzeug": "🍼 Babyspielzeug", "kuscheltiere": "🧸 Kuscheltiere",
        "kinderzimmer": "🛏️ Kinderzimmer", "teenager": "🧑 Teenager", "puppen": "🪆 Puppen",
        "baby_erinnerungen": "👣 Baby-Erinnerungen", "draussen_spielen": "🪁 Draußen spielen",
    },
}

THEMEN: dict[str, str] = {tag: label for themen in THEMEN_NACH_BEREICH.values()
                          for tag, label in themen.items()}
THEMA_BEREICH: dict[str, str] = {tag: bereich for bereich, themen in THEMEN_NACH_BEREICH.items()
                                 for tag in themen}

# Dritte Stufe, bisher nur bei Kleidung: Gruppen-Stichwort → genauere Stichwörter darunter.
# Die KI vergibt das genaueste Stichwort; Ranking und Ausschluss ergänzen die Gruppe selbst
# (mit_gruppen), damit „Schuhe“ jeden Stiefel trifft, „Stiefel“ aber nicht jeden Sneaker.
GRUPPEN: dict[str, tuple[str, ...]] = {
    "schuhe": ("sneaker", "stiefel", "sandalen", "pumps", "hausschuhe", "laufschuhe", "ballerinas",
               "business_schuhe"),
    "jacken": ("winterjacken", "lederjacken", "regenjacken", "jeansjacken", "maentel", "westen"),
    "oberteile": ("t_shirts", "hemden", "blusen", "pullover", "hoodies", "poloshirts", "strickjacken"),
    "hosen_roecke": ("jeans", "jogginghosen", "shorts", "roecke"),
    "kleider": ("abendkleider", "sommerkleider"),
    "schmuck": ("ketten", "ringe", "ohrringe", "armbaender", "charms"),
    "taschen": ("rucksaecke", "geldboersen", "handtaschen", "umhaengetaschen", "sporttaschen"),
    "kopfbedeckungen": ("huete", "caps", "beanies"),
    "accessoires": ("uhren", "sonnenbrillen", "krawatten", "manschettenknoepfe", "schals_muetzen",
                    "socken", "guertel", "handschuhe"),
    "waesche": ("pyjamas", "bademode", "bademaentel"),
}
THEMA_GRUPPE: dict[str, str] = {tag: gruppe for gruppe, tags in GRUPPEN.items() for tag in tags}


def mit_gruppen(tags) -> set[str]:
    """Stichwörter plus ihre Gruppen: ["stiefel"] → {"stiefel", "schuhe"}."""
    return set(tags) | {THEMA_GRUPPE[t] for t in tags if t in THEMA_GRUPPE}


# Ein Ausschluss des Oberbegriffs sperrt auch die genaueren Stichwörter, die die KI oft ohne ihn vergibt
# (gemessen 05.12.2026: 839 von 1.559 Büchern ohne „lesen“). „Keine Kleidung“ wird thema:mode und sperrt
# weder Schmuck noch Taschen oder Uhren.
_KEINE_KLEIDUNG = {"mode", "accessoires", "uhren", "sonnenbrillen", "manschettenknoepfe",
                   "schmuck", *GRUPPEN["schmuck"], "taschen", *GRUPPEN["taschen"]}
UMFASST: dict[str, frozenset[str]] = {
    "mode": frozenset(THEMEN_NACH_BEREICH["mode"]) - _KEINE_KLEIDUNG,
    "lesen": frozenset({"krimis", "thriller", "liebesromane", "kinderbuecher", "sachbuecher", "biografien",
                        "gedichte"}),
    "beauty": frozenset(THEMEN_NACH_BEREICH["beauty"]) - {"beauty", "tattoos"},
    "deko": frozenset({"kerzen", "poster", "vasen", "bilderrahmen", "weihnachtsdeko"}),
}


LEBENSLAGEN: dict[str, str] = {
    "umzug": "📦 Umzug",
    "rente": "🌅 Rente",
    "abi": "🎓 Abi",
    "studium": "📖 Studium",
    "baby": "👶 Baby",
    "hochzeit": "💒 Hochzeit",
    "neuer_job": "💼 Neuer Job",
    "geburtstag_rund": "🎂 Runder Geburtstag",
    "erste_wohnung": "🏠 Erste Wohnung",
    "fuehrerschein": "🚘 Führerschein",
    "ausbildung": "🛠️ Ausbildung",
    "schwangerschaft": "🤰 Schwangerschaft",
    "jahrestag": "💑 Jahrestag",
    "gute_besserung": "🩹 Gute Besserung",
    "einschulung": "🎒 Einschulung",
    "konfirmation_kommunion": "⛪ Konfirmation & Kommunion",
    "abschied": "👋 Abschied",
    "dankeschoen": "🙏 Dankeschön",
}


def vokabular_text() -> str:
    """Themen für die Prompts, eine Zeile je Oberbereich – verwandte Stichwörter stehen
    beieinander, damit die KI das genaueste findet. Bewusst ohne Überschrift: Mit Schlüssel
    („baby_kind“) oder lesbarem Namen („Handwerk & DIY“) davor haben die gpt-oss-Modelle die
    Überschrift selbst als Stichwort vergeben (gemessen 03.11.2026)."""
    return "\n".join(f"  {', '.join(themen)}" for themen in THEMEN_NACH_BEREICH.values())


FARBEN: tuple[str, ...] = (
    "schwarz", "weiss", "grau", "rot", "rosa", "orange", "gelb",
    "gruen", "blau", "lila", "braun", "gold", "silber", "bunt",
)

FARB_LABELS: dict[str, str] = {
    "schwarz": "Schwarz", "weiss": "Weiß", "grau": "Grau", "rot": "Rot", "rosa": "Rosa",
    "orange": "Orange", "gelb": "Gelb", "gruen": "Grün", "blau": "Blau", "lila": "Lila",
    "braun": "Braun", "gold": "Gold", "silber": "Silber", "bunt": "Bunt",
}

EIGENSCHAFTEN: dict[str, str] = {
    "alkohol": "Alkohol",
    "suessigkeiten": "Süßigkeiten",
    "lebensmittel": "Lebensmittel",
    "leder": "Leder",
    "plastik": "Plastik",
    "duft": "Duft/Parfüm",
    "tierprodukt": "Tierprodukte",
    "elektronik": "Elektronik",
}


# Ausschluss für Personen ab KINDERSACHEN_UNTER Jahren ohne Kind. Er steht in der Ausschlussliste
# statt in einem eigenen Feld, damit auch ältere App-Versionen ihn speichern und zurückschicken.
KINDERSACHEN = "zielgruppe:kinder"
KINDERSACHEN_UNTER = 13
KINDER_TAGS = frozenset({
    "kinder", "kinderbuecher", "babyspielzeug", "kinderzimmer", "puppen", "draussen_spielen",
    "baby_erinnerungen", "paw_patrol", "peppa_wutz", "die_maus", "baby", "einschulung",
})


# Weitere Ausschlüsse, die der Server aus der Person ableitet. Wie KINDERSACHEN stehen sie in der
# Ausschlussliste, damit jede App-Version sie behält.
UNTER_16, UNTER_18 = "zielgruppe:unter_16", "zielgruppe:unter_18"
NICHT_HERREN, NICHT_DAMEN = "zielgruppe:herren", "zielgruppe:damen"
ZIELGRUPPEN: dict[str, str] = {
    KINDERSACHEN: "Kindersachen",
    UNTER_16: "Messer & Klingen",
    UNTER_18: "Alkohol (unter 18)",
    NICHT_HERREN: "Herrensachen",
    NICHT_DAMEN: "Damensachen",
}
ERNAEHRUNG: dict[str, str] = {
    "vegan": "Nicht-Veganes", "vegetarisch": "Fleisch & Fisch", "glutenfrei": "Gluten",
    "halal": "Schwein & Alkohol",
}
KLINGEN_TAGS = frozenset({"kochmesser", "taschenmesser", "jagd"})
ALKOHOL_TAGS = frozenset({"wein", "bier", "whisky", "gin", "rum", "sekt", "likoer", "craft_beer", "aperitif",
                          "cocktails"})
# Nie zeigen, egal für wen (App-Store-Regeln): Sexspielzeug, Erotik, Dessous, Tabak, Cannabis, Dampfer.
# Regex für Titel + Kategorie in Kleinbuchstaben; die Ausnahmen halten „Zigarettenanzünder“
# und die Farbe „tabakbraun“ drin. Als Text, damit auch der Katalogbau ihn nutzen kann.
# Dessous (Luka 03.12.2026, Altersfragebogen „erotische Anspielungen: nie“): bei Hunkemöller alles außer
# Bademode und Accessoires, sonst nur eindeutige Wörter. Normale Unterwäsche und Sport-BHs bleiben.
GESPERRT_MUSTER = (
    r"vibrator(?:en)?\b|\bdildo|\bg-(?:spot|punkt)|sex[ -]?(?:toy|spielzeug)|satisfyer|womanizer|liebeskugel"
    r"|penisring|\bbutt[ -]?plug|analplug|masturbat|gleitgel|\bkondom|\berotik|\berotisch|\bporno|kamasutra"
    r"|\bfetisch|bondage"
    r"|hunkemöller > home / (?!bademode|accessoires)|\bdessous|lingerie|negligee|negligé|babydoll|reizwäsche|strapse"
    r"|tabak(?!braun|farb)|zigarre|zigarill|zigarett(?!enanzünder)|\bcigar(?! ?box)|humidor|shisha|wasserpfeife"
    r"|e-zigarette|\bvapes?\b|vaporizer|\bsnus\b"
    r"|cannabis|marihuana|marijuana|\bcbd\b|\bthc\b|\bkiffen"
)
# REC-03, falls die KI die Regel dazu überliest: Diagnose oder Religion gehört nicht ins Profil.
# krank(e|en|er|es) nur als Wortende, damit Krankenschwester und Krankenpfleger bleiben (Beruf fürs Geschenk);
# kein \bms\b, das trifft „Ms.“ und Abkürzungen.
HEIKEL = re.compile(
    r"allergi|diabet|zöliakie|laktose|krebs|tumor|demenz|alzheimer|depress|epilep|arthros|arthritis|rheuma"
    r"|parkinson|sklerose|autis|adhs|\bblind(?:e[rn]?)?\b|gehörlos|\btaub\b|rollstuhl|behindert"
    r"|krank(?:e[nrs]?)?\b|krankheit|erkrank|schlaganf|asthma|gelähmt|lähmung|\bhiv\b"
    r"|\bmuslim|\bislam|\bjüdi|\bjude\b|\bchrist(?:in|en|lich\w*)?\b|\bkathol|\bevangel"
    r"|\bhindu|\bbuddhis|\breligi|\bglaube", re.I)


def ohne_heikle_saetze(text: str) -> str:
    """Diagnose oder Religion fliegt samt Satz raus; was daraus folgt, steht in den Hinweisen.
    Vor dem Kürzen, sonst wird aus „krank“ am Schnitt „kran“ und rutscht durch."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if not HEIKEL.search(s))


# Was sich nicht in Stichwörter fassen lässt; filtert nicht selbst, sondern geht an gegencheck.py.
HINWEIS = "hinweis:"
MAX_HINWEIS = 80
# Wunsch nach einem konkreten Namen (Verein, Künstlerin, Marke): zählt nur über den Produkttitel.
NAME = "name:"


def ist_gueltiger_ausschluss(schluessel: str) -> bool:
    art, _, wert = schluessel.partition(":")
    if art == "thema":
        return wert in THEMEN or wert in LEBENSLAGEN
    if art == "farbe":
        return wert in FARBEN
    if art == "eigenschaft":
        return wert in EIGENSCHAFTEN
    if art == "wort":
        return bool(wert.strip())
    if art == "ernaehrung":
        return wert in ERNAEHRUNG
    if art == "hinweis":
        return bool(wert.strip()) and len(wert) <= MAX_HINWEIS
    return schluessel in ZIELGRUPPEN


def label_fuer(schluessel: str) -> str:
    art, _, wert = schluessel.partition(":")
    if art == "thema":
        return THEMEN.get(wert) or LEBENSLAGEN.get(wert, wert)
    if art == "farbe":
        return FARB_LABELS.get(wert, wert)
    if art == "eigenschaft":
        return EIGENSCHAFTEN.get(wert, wert)
    if art == "wort":
        return f"„{wert.strip()}“"
    if art == "ernaehrung":
        return ERNAEHRUNG.get(wert, wert)
    if art == "hinweis":
        return f"was nicht passt zu „{wert}“"
    return ZIELGRUPPEN.get(schluessel, schluessel)


def tag_label(tag: str) -> str:
    """Label eines Wunsch-Tags (Thema, Lebenslage oder Name)."""
    if tag.startswith(NAME):
        return tag.removeprefix(NAME).title()
    return THEMEN.get(tag) or LEBENSLAGEN.get(tag, tag)


# Wörter, an denen eine Eigenschaft im Text erkannt wird – zusätzlich zum KI-Tag, damit ein
# Ausschluss nicht allein an der Verschlagwortung hängt (Grundbaustein 3).
# Regex, geprüft am Wortanfang (\b davor); \b am Ende nur, wo kurze Wörter sonst zu viel treffen.
EIGENSCHAFT_MUSTER: dict[str, tuple[str, ...]] = {
    "alkohol": (r"alkohol", r"wein(?!acht)", r"sekt\b", r"bier", r"gin\b", r"whisk", r"cocktail",
                r"aperitif", r"aperol", r"lik[öo]r", r"schnaps", r"prosecco", r"champagner", r"rum\b",
                r"wodka", r"vodka", r"spirituose", r"cider", r"tasting", r"brauerei", r"weingut"),
    "suessigkeiten": (r"s[üu](ß|ss)igkeit", r"schoko", r"praline", r"bonbon", r"fruchtgummi",
                      r"lakritz", r"nasch", r"marzipan", r"tr[üu]ffel"),
    "leder": (r"leder",),
    "duft": (r"duft", r"parf[üu]m", r"eau de"),
    # „ohne Batterien“ und „plastikfrei“ sind gerade das Gewünschte.
    "elektronik": (r"elektron", r"digital(?!druck)", r"bluetooth", r"(?<!ohne )akku", r"(?<!ohne )batterie",
                   r"usb\b", r"wlan", r"wifi", r"wi-fi"),
    "plastik": (r"(?<!ohne )plastik(?!frei|müll|spar|vermeid)", r"(?<!ohne )kunststoff(?!frei)", r"folie",
                r"pvc\b"),
}
