"""
Modul za strojno prevođenje pomoću velikih jezičnih modela preko OpenRoutera.

OpenRouter je posrednik (engl. gateway) koji pod jednim, OpenAI-kompatibilnim
API-jem objedinjuje desetke modela različitih proizvođača. To znači da se isti
oblik zahtjeva može poslati za Gemmu, GPT, Claude i druge modele — mijenja se
samo polje "model". Komunikacija se odvija preko HTTP-a slanjem JSON poruka.

Ovaj modul sadrži:
  - dijeljenje dugačkog teksta na manje dijelove (chunkove),
  - izgradnju poruka (prompta) za model,
  - poziv OpenRouter API-ja,
  - čišćenje izlaza od uvodnih fraza tipa "Evo prijevoda:".
"""

import re
import requests
from django.conf import settings


# Najveći broj znakova po jednom dijelu teksta koji se šalje modelu.
# Dugački tekstovi dijele se na dijelove kako bi se izbjeglo prekoračenje
# konteksta modela i kako bi prijevod ostao stabilan i kvalitetan.
MAX_ZNAKOVA_PO_DIJELU = 3000

# Vremensko ograničenje (u sekundama) za čekanje odgovora od API-ja.
TIMEOUT_SEKUNDI = 120

# Načini prevođenja (odnose se na LLM modele preko OpenRoutera; NLLB ih ne koristi):
#   NACIN_OBICNO     - tekst se dijeli na dijelove koji se prevode neovisno.
#   NACIN_CIJELI     - cijeli tekst šalje se odjednom (model vidi sav kontekst).
#   NACIN_KONTEKSTNO - dvoprolazno: prvo se iz cijelog teksta izvuče bilješka
#                      konteksta i rječnik pojmova, a zatim se dijelovi prevode
#                      uz tu bilješku radi dosljednosti kroz cijeli dokument.
NACIN_OBICNO = "obicno"
NACIN_CIJELI = "cijeli"
NACIN_KONTEKSTNO = "kontekstno"


# ---------------------------------------------------------------------------
# 1. Dijeljenje dugačkog teksta na dijelove (chunkove)
# ---------------------------------------------------------------------------
def podijeli_na_dijelove(tekst, max_znakova=MAX_ZNAKOVA_PO_DIJELU):
    """Dijeli tekst na dijelove ne dulje od `max_znakova`, čuvajući odlomke.

    Tekst se prvo razdvaja po odlomcima (prazan red), a zatim se odlomci
    spajaju u dijelove sve dok ne bi prešli ograničenje. Time se izbjegava
    rezanje teksta usred rečenice, što čuva kontekst za kvalitetniji prijevod.
    """
    odlomci = tekst.split("\n\n")
    dijelovi = []
    trenutni = ""

    for odlomak in odlomci:
        # Ako je jedan odlomak sam po sebi predugačak, dodatno ga razbij na rečenice.
        if len(odlomak) > max_znakova:
            for recenica in _razbij_dugacki_odlomak(odlomak, max_znakova):
                if len(trenutni) + len(recenica) + 2 > max_znakova and trenutni:
                    dijelovi.append(trenutni.strip())
                    trenutni = ""
                trenutni += recenica + " "
            continue

        # Ako bi dodavanje ovog odlomka prešlo granicu, zatvori trenutni dio.
        if len(trenutni) + len(odlomak) + 2 > max_znakova and trenutni:
            dijelovi.append(trenutni.strip())
            trenutni = ""
        trenutni += odlomak + "\n\n"

    if trenutni.strip():
        dijelovi.append(trenutni.strip())

    return dijelovi


def _razbij_dugacki_odlomak(odlomak, max_znakova):
    """Pomoćna funkcija: razbija predugačak odlomak na rečenice."""
    recenice = re.split(r"(?<=[.!?])\s+", odlomak)
    return [r for r in recenice if r]


# ---------------------------------------------------------------------------
# 2. Izgradnja poruka (prompta) za model
# ---------------------------------------------------------------------------
def izgradi_poruke(tekst, izvorni_jezik, ciljni_jezik, kontekst=None):
    """Stvara listu poruka u formatu koji očekuje chat API.

    Šalju se dvije poruke:
      - "system": postavlja modelu ulogu i stroga pravila (vrati SAMO prijevod),
      - "user": sadrži tekst koji treba prevesti.

    Ako je predan `kontekst` (bilješka o cijelom dokumentu i rječnik pojmova),
    on se dodaje u sistemsku uputu kako bi prijevod dijela bio dosljedan cjelini.

    Snažna sistemska uputa glavni je način da model ne vraća suvišne uvode.
    """
    if izvorni_jezik and izvorni_jezik.lower() not in ("auto", "automatski", ""):
        opis_izvora = f"s jezika '{izvorni_jezik}'"
    else:
        # Prepuštamo modelu da sam prepozna izvorni jezik.
        opis_izvora = "s automatski prepoznatog jezika"

    sistemska_uputa = (
        f"Ti si profesionalni prevoditeljski sustav. Prevedi korisnikov tekst "
        f"{opis_izvora} na jezik '{ciljni_jezik}'. "
        "Vrati ISKLJUČIVO prevedeni tekst, bez ikakvog uvoda, objašnjenja, "
        "napomena, navodnika ili komentara. Nemoj pisati fraze poput "
        "'Evo prijevoda' ili 'Here is the translation'. "
        "Sačuvaj izvorno oblikovanje i podjelu na odlomke."
    )

    # Ako postoji bilješka konteksta, dodaj je da prijevod bude dosljedan cjelini.
    if kontekst:
        sistemska_uputa += (
            "\n\nPri prevođenju se obavezno drži sljedeće bilješke o cijelom "
            "dokumentu i rječnika pojmova radi dosljednosti (ton, stil, "
            "jednaki prijevodi istih pojmova):\n" + kontekst
        )

    return [
        {"role": "system", "content": sistemska_uputa},
        {"role": "user", "content": tekst},
    ]


# ---------------------------------------------------------------------------
# 3. Poziv OpenRouter API-ja
# ---------------------------------------------------------------------------
def pozovi_model(poruke, model):
    """Šalje poruke modelu preko OpenRoutera i vraća tekst odgovora.

    Podiže iznimku (ValueError) s razumljivom porukom ako nešto pođe po zlu,
    kako bi pogled (view) mogao korisniku prikazati jasnu obavijest.
    """
    if not settings.OPENROUTER_API_KEY or "ovdje-ide" in settings.OPENROUTER_API_KEY:
        raise ValueError(
            "API ključ nije postavljen. Upiši svoj OpenRouter ključ u datoteku .env "
            "(polje OPENROUTER_API_KEY)."
        )

    zaglavlja = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    podaci = {
        "model": model,
        "messages": poruke,
        # Niska temperatura -> manje "kreativnosti", dosljedniji prijevod.
        "temperature": 0.3,
    }

    try:
        odgovor = requests.post(
            settings.OPENROUTER_API_URL,
            headers=zaglavlja,
            json=podaci,
            timeout=TIMEOUT_SEKUNDI,
        )
    except requests.exceptions.RequestException as greska:
        raise ValueError(f"Greška u komunikaciji s API-jem: {greska}")

    if odgovor.status_code != 200:
        raise ValueError(
            f"API je vratio grešku (status {odgovor.status_code}): {odgovor.text[:300]}"
        )

    rezultat = odgovor.json()
    try:
        return rezultat["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        raise ValueError(f"Neočekivan oblik odgovora od API-ja: {rezultat}")


# ---------------------------------------------------------------------------
# 4. Čišćenje izlaza od suvišnih uvoda
# ---------------------------------------------------------------------------
# Uzorci uvodnih fraza koje modeli znaju dodati ispred prijevoda.
_UVODNE_FRAZE = re.compile(
    r"^\s*(naravno|svakako|u redu|sure|of course|certainly)?[,!.]*\s*"
    r"(evo|ovdje (je|su)|here (is|are)|this is)?\s*"
    r"(tvoj|vaš|the|your)?\s*"
    r"(prijevod[a]?|prevedeni tekst|translation|translated text)"
    r"[^\n:]*:\s*",
    re.IGNORECASE,
)


def ocisti_prijevod(tekst):
    """Uklanja suvišne uvode, navodnike i oznake koda iz odgovora modela.

    Iako sistemska uputa traži samo prijevod, modeli ponekad ipak dodaju
    uvodnu rečenicu ili tekst zatvore u navodnike / oznake koda. Ova funkcija
    služi kao sigurnosna mreža da korisnik dobije čist prijevod.
    """
    tekst = tekst.strip()

    # 1. Ukloni oznake koda (```), ako je model zatvorio prijevod u njih.
    if tekst.startswith("```"):
        tekst = re.sub(r"^```[a-zA-Z]*\n?", "", tekst)
        tekst = re.sub(r"\n?```\s*$", "", tekst)
        tekst = tekst.strip()

    # 2. Ukloni uvodnu frazu tipa "Evo prijevoda:" s početka.
    tekst = _UVODNE_FRAZE.sub("", tekst, count=1).strip()

    # 3. Ukloni okolne navodnike ako je cijeli tekst u njima.
    if len(tekst) >= 2 and tekst[0] in "\"'“”„" and tekst[-1] in "\"'“”„":
        tekst = tekst[1:-1].strip()

    return tekst


# ---------------------------------------------------------------------------
# 4b. Izvlačenje konteksta cijelog dokumenta (prvi prolaz dvoprolaznog načina)
# ---------------------------------------------------------------------------
def izvuci_kontekst(cijeli_tekst, ciljni_jezik, model):
    """Iz cijelog teksta izvlači kratku bilješku konteksta i rječnik pojmova.

    Ovo je prvi prolaz "kontekstnog" načina prevođenja: model pročita cijeli
    tekst i sažme njegovu temu, ton i ključne pojmove s preporučenim prijevodom.
    Ta se bilješka zatim prosljeđuje u drugom prolazu pri prevođenju svakog
    dijela, čime se postiže dosljednost kroz cijeli dokument.
    """
    sistemska_uputa = (
        "Ti pomažeš u prevođenju dužeg teksta. Pročitaj cijeli tekst i napravi "
        f"kratku bilješku konteksta koja će pomoći da prijevod na jezik "
        f"'{ciljni_jezik}' bude dosljedan. Bilješka neka sadrži: (1) temu i "
        "namjenu teksta, (2) ton i stil (formalno/neformalno), (3) rječnik "
        "ključnih ili stručnih pojmova s preporučenim prijevodom na ciljni "
        "jezik. Budi sažet (najviše 15 redaka). NEMOJ prevoditi cijeli tekst."
    )
    poruke = [
        {"role": "system", "content": sistemska_uputa},
        {"role": "user", "content": cijeli_tekst},
    ]
    return pozovi_model(poruke, model).strip()


# ---------------------------------------------------------------------------
# 5. Glavna funkcija: prevedi cijeli tekst
# ---------------------------------------------------------------------------
def prevedi_tekst(tekst, ciljni_jezik, izvorni_jezik="auto", model=None,
                  nacin=NACIN_OBICNO):
    """Prevodi cijeli (po potrebi dugački) tekst i vraća čist prijevod.

    Ovisno o odabranom modelu bira se put prevođenja:
      - lokalni modeli (npr. NLLB) prevode se na ovom računalu (način se ne
        primjenjuje jer NLLB radi rečenicu po rečenicu),
      - ostali modeli prevode se preko OpenRouter API-ja prema odabranom načinu:
          * NACIN_OBICNO     - tekst se dijeli na dijelove i svaki se prevodi
                               neovisno,
          * NACIN_CIJELI     - cijeli tekst šalje se modelu odjednom,
          * NACIN_KONTEKSTNO - prvo se izvuče kontekst cijelog teksta, a zatim
                               se dijelovi prevode uz tu bilješku.
    """
    if model is None:
        model = settings.DEFAULT_TRANSLATION_MODEL

    tekst = (tekst or "").strip()
    if not tekst:
        raise ValueError("Tekst za prijevod je prazan.")

    # Ako je odabran lokalni model, prepusti prevođenje lokalnom NLLB backendu.
    # NLLB ne podržava načine rada s kontekstom (radi rečenicu po rečenicu).
    if model in settings.LOCAL_MODELS:
        from . import nllb
        return nllb.prevedi(
            tekst=tekst,
            izvorni_jezik=izvorni_jezik,
            ciljni_jezik=ciljni_jezik,
            hf_id=settings.LOCAL_MODELS[model],
        )

    # NAČIN "cijeli tekst odjednom": jedan poziv, model vidi sav kontekst.
    if nacin == NACIN_CIJELI:
        poruke = izgradi_poruke(tekst, izvorni_jezik, ciljni_jezik)
        return ocisti_prijevod(pozovi_model(poruke, model))

    # NAČIN "kontekstno": prvi prolaz izvuče bilješku konteksta iz cijelog teksta.
    kontekst = None
    if nacin == NACIN_KONTEKSTNO:
        kontekst = izvuci_kontekst(tekst, ciljni_jezik, model)

    # NAČIN "obično" i drugi prolaz "kontekstnog": prevođenje dio po dio.
    dijelovi = podijeli_na_dijelove(tekst)
    prevedeni_dijelovi = []

    for dio in dijelovi:
        poruke = izgradi_poruke(dio, izvorni_jezik, ciljni_jezik, kontekst=kontekst)
        sirovi_odgovor = pozovi_model(poruke, model)
        prevedeni_dijelovi.append(ocisti_prijevod(sirovi_odgovor))

    return "\n\n".join(prevedeni_dijelovi)
