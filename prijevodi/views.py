"""
Pogledi (engl. views) aplikacije za prevođenje.

Pogled je funkcija koja prima HTTP zahtjev i vraća HTTP odgovor (u našem
slučaju HTML stranicu). Glavni pogled `pocetna` prikazuje obrazac i, kada
korisnik pošalje tekst, vraća prijevod.
"""

from django.conf import settings
from django.shortcuts import render

from . import translator


# Jezici ponuđeni korisniku za odabir izvornog/ciljnog jezika prijevoda.
# Ovo je samo popis za sučelje — modeli podržavaju i mnoge druge jezike
# (Gemma 4 oko 140 jezika). Popis se po želji može slobodno proširiti.
PONUDENI_JEZICI = [
    "hrvatski",
    "engleski",
    "njemački",
    "talijanski",
    "španjolski",
    "francuski",
    "portugalski",
    "nizozemski",
    "poljski",
    "češki",
    "slovenski",
    "slovački",
    "srpski",
    "bosanski",
    "makedonski",
    "bugarski",
    "mađarski",
    "rumunjski",
    "grčki",
    "ruski",
    "ukrajinski",
    "turski",
    "arapski",
    "hebrejski",
    "kineski",
    "japanski",
    "korejski",
    "hindski",
    "vijetnamski",
    "indonezijski",
    "švedski",
    "norveški",
    "danski",
    "finski",
    "svahili", 
    "zulu",
]


def _procitaj_tekst_iz_datoteke(datoteka):
    """Čita tekstualni sadržaj iz učitane (.txt) datoteke."""
    sirovi_bajtovi = datoteka.read()
    # Pokušaj UTF-8, a ako ne uspije, probaj windows-1250 (često hrvatsko kodiranje).
    for kodiranje in ("utf-8", "windows-1250", "latin-1"):
        try:
            return sirovi_bajtovi.decode(kodiranje)
        except UnicodeDecodeError:
            continue
    # Krajnja sigurnost: dekodiraj uz zanemarivanje neispravnih znakova.
    return sirovi_bajtovi.decode("utf-8", errors="ignore")


def pocetna(request):
    """Glavna stranica: obrazac za unos i prikaz prijevoda."""
    # Načini prevođenja ponuđeni u sučelju (ključ -> prikazani naziv).
    nacini = {
        translator.NACIN_OBICNO: "Obično (dio po dio)",
        translator.NACIN_CIJELI: "Cijeli tekst odjednom",
        translator.NACIN_KONTEKSTNO: "Kontekstno (dvoprolazno)",
    }

    # Podaci koji se prosljeđuju predlošku (template).
    kontekst = {
        "modeli": settings.TRANSLATION_MODELS,
        "zadani_model": settings.DEFAULT_TRANSLATION_MODEL,
        "jezici": PONUDENI_JEZICI,
        "nacini": nacini,
        "izvorni_tekst": "",
        "prijevod": "",
        "ciljni_jezik": "engleski",
        "odabrani_model": settings.DEFAULT_TRANSLATION_MODEL,
        "odabrani_nacin": translator.NACIN_OBICNO,
        "greska": "",
    }

    if request.method == "POST":
        odabrani_model = request.POST.get("model", settings.DEFAULT_TRANSLATION_MODEL)
        ciljni_jezik = request.POST.get("ciljni_jezik", "engleski")
        izvorni_jezik = request.POST.get("izvorni_jezik", "auto")
        odabrani_nacin = request.POST.get("nacin", translator.NACIN_OBICNO)
        izvorni_tekst = request.POST.get("tekst", "")

        # Ako je korisnik priložio datoteku, njezin sadržaj ima prednost.
        ucitana = request.FILES.get("datoteka")
        if ucitana:
            izvorni_tekst = _procitaj_tekst_iz_datoteke(ucitana)

        kontekst.update({
            "izvorni_tekst": izvorni_tekst,
            "ciljni_jezik": ciljni_jezik,
            "odabrani_model": odabrani_model,
            "odabrani_nacin": odabrani_nacin,
        })

        try:
            prijevod = translator.prevedi_tekst(
                tekst=izvorni_tekst,
                ciljni_jezik=ciljni_jezik,
                izvorni_jezik=izvorni_jezik,
                model=odabrani_model,
                nacin=odabrani_nacin,
            )
            kontekst["prijevod"] = prijevod
        except ValueError as greska:
            kontekst["greska"] = str(greska)

    return render(request, "prijevodi/index.html", kontekst)
