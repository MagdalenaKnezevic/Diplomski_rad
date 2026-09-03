"""
Lokalno pokretanje Meta NLLB-200 modela preko Hugging Face `transformers`.

Za razliku od generativnih LLM-ova (Gemma) kojima se pristupa preko OpenRouter
API-ja, NLLB je specijalizirani enkoder-dekoder model za prevođenje koji se
pokreće izravno na ovom računalu, bez interneta i bez naknade.

Posebnosti NLLB-a:
  - jezik se ne zadaje slobodnim nazivom, nego FLORES-200 kodom (npr. hrv_Latn),
  - izvorni jezik je OBAVEZAN (model ga ne prepoznaje automatski),
  - model najbolje radi na razini rečenice, pa se tekst dijeli na rečenice.

Model se pri prvom korištenju automatski preuzima s Hugging Face Huba i sprema
lokalno, a zatim se učitava u memoriju (što traje, pa se radi samo jednom).
"""

import re
from functools import lru_cache


# Mapiranje naziva jezika (kako su prikazani u sučelju) na FLORES-200 kodove
# koje NLLB koristi. Kod se sastoji od oznake jezika i pisma (npr. Latn, Cyrl).
FLORES_KODOVI = {
    "hrvatski": "hrv_Latn",
    "engleski": "eng_Latn",
    "njemački": "deu_Latn",
    "talijanski": "ita_Latn",
    "španjolski": "spa_Latn",
    "francuski": "fra_Latn",
    "portugalski": "por_Latn",
    "nizozemski": "nld_Latn",
    "poljski": "pol_Latn",
    "češki": "ces_Latn",
    "slovenski": "slv_Latn",
    "slovački": "slk_Latn",
    "srpski": "srp_Cyrl",
    "bosanski": "bos_Latn",
    "makedonski": "mkd_Cyrl",
    "bugarski": "bul_Cyrl",
    "mađarski": "hun_Latn",
    "rumunjski": "ron_Latn",
    "grčki": "ell_Grek",
    "ruski": "rus_Cyrl",
    "ukrajinski": "ukr_Cyrl",
    "turski": "tur_Latn",
    "arapski": "arb_Arab",
    "hebrejski": "heb_Hebr",
    "kineski": "zho_Hans",
    "japanski": "jpn_Jpan",
    "korejski": "kor_Hang",
    "hindski": "hin_Deva",
    "vijetnamski": "vie_Latn",
    "indonezijski": "ind_Latn",
    "švedski": "swe_Latn",
    "norveški": "nob_Latn",
    "danski": "dan_Latn",
    "finski": "fin_Latn",
    "svahili": "swh_Latn",
    "zulu": "zul_Latn",
}

# Najveći broj tokena koje model generira po jednoj rečenici.
MAX_TOKENA = 512


@lru_cache(maxsize=2)
def _ucitaj_model(hf_id):
    """Učitava tokenizer i model (sprema u predmemoriju da se radi samo jednom).

    Uvozi se ovdje (a ne na vrhu datoteke) kako se teške biblioteke (torch,
    transformers) ne bi učitavale dok lokalni model nije stvarno zatražen.
    """
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    # Ograničavamo torch na jednu dretvu. Na ovoj kombinaciji (Windows,
    # Python 3.14, torch 2.12) višedretveni OpenMP put zna izazvati potpuni
    # zastoj (deadlock) pri generiranju; s jednom dretvom radi pouzdano.
    torch.set_num_threads(1)

    tokenizer = AutoTokenizer.from_pretrained(hf_id)
    model = AutoModelForSeq2SeqLM.from_pretrained(hf_id)
    return tokenizer, model


def _kod_jezika(naziv_jezika):
    """Pretvara naziv jezika u FLORES-200 kod ili podiže razumljivu grešku."""
    kod = FLORES_KODOVI.get((naziv_jezika or "").strip().lower())
    if not kod:
        raise ValueError(
            f"NLLB ne podržava jezik '{naziv_jezika}' u ovoj aplikaciji. "
            f"Podržani jezici: {', '.join(sorted(FLORES_KODOVI))}."
        )
    return kod


def _na_recenice(tekst):
    """Dijeli odlomak na rečenice (NLLB najbolje prevodi rečenicu po rečenicu)."""
    recenice = re.split(r"(?<=[.!?])\s+", tekst.strip())
    return [r for r in recenice if r.strip()]


def prevedi(tekst, izvorni_jezik, ciljni_jezik, hf_id):
    """Prevodi tekst lokalnim NLLB modelom i vraća prijevod.

    Izvorni jezik mora biti naveden (NLLB ga ne prepoznaje automatski).
    Tekst se obrađuje odlomak po odlomak, a unutar odlomka rečenica po rečenica,
    kako bi se sačuvalo izvorno oblikovanje.
    """
    if (izvorni_jezik or "").strip().lower() in ("auto", "automatski", ""):
        raise ValueError(
            "NLLB ne može automatski prepoznati jezik. Odaberi izvorni jezik "
            "iz padajućeg izbornika prije prevođenja."
        )

    src_kod = _kod_jezika(izvorni_jezik)
    tgt_kod = _kod_jezika(ciljni_jezik)

    tokenizer, model = _ucitaj_model(hf_id)
    tokenizer.src_lang = src_kod
    # Token kojim se modelu nalaže ciljni jezik pri generiranju.
    bos_token_id = tokenizer.convert_tokens_to_ids(tgt_kod)

    prevedeni_odlomci = []
    for odlomak in tekst.split("\n\n"):
        if not odlomak.strip():
            continue
        prevedene_recenice = []
        for recenica in _na_recenice(odlomak):
            ulaz = tokenizer(recenica, return_tensors="pt", truncation=True, max_length=MAX_TOKENA)
            izlaz = model.generate(
                **ulaz,
                forced_bos_token_id=bos_token_id,
                max_length=MAX_TOKENA,
            )
            prijevod = tokenizer.batch_decode(izlaz, skip_special_tokens=True)[0]
            prevedene_recenice.append(prijevod.strip())
        prevedeni_odlomci.append(" ".join(prevedene_recenice))

    return "\n\n".join(prevedeni_odlomci)
