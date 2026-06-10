# Strojno prevođenje primjenom velikih jezičnih modela

Web aplikacija za strojno prevođenje dugačkih tekstova izrađena u sklopu
diplomskog rada. Korisnik bira jezični model i prevodi tekst (ili učitanu
`.txt` datoteku) s jednog jezika na drugi.

Aplikacija podržava dva pristupa:
- **Komercijalne / hostane modele** preko [OpenRouter](https://openrouter.ai)
  API-ja (npr. Google Gemma 4),
- **Lokalno pokretanje** open-source modela [Meta NLLB-200](https://huggingface.co/facebook/nllb-200-distilled-600M)
  preko Hugging Face `transformers` (radi bez interneta).

## Mogućnosti

- Odabir modela za prevođenje
- Odabir izvornog i ciljnog jezika (34 jezika u sučelju)
- Unos teksta ili učitavanje `.txt` datoteke
- Tri načina prevođenja: *obično*, *cijeli tekst odjednom*, *kontekstno (dvoprolazno)*
- Automatsko dijeljenje dugačkih tekstova na dijelove (chunking)
- Čišćenje suvišnih uvoda iz odgovora modela ("Evo prijevoda…")

## Tehnologije

- Python 3.14, Django 6
- OpenRouter API (Chat Completions)
- PyTorch + Hugging Face Transformers (lokalni NLLB)

## Pokretanje

1. **Stvori i aktiviraj virtualno okruženje te instaliraj biblioteke:**
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Postavi API ključ** — kopiraj `.env.example` u `.env` i upiši svoj
   OpenRouter ključ (dobiva se na <https://openrouter.ai/keys>):
   ```
   OPENROUTER_API_KEY=sk-or-v1-tvoj-kljuc
   ```

3. **Pokreni migracije i server:**
   ```
   python manage.py migrate
   python manage.py runserver
   ```

4. Otvori <http://127.0.0.1:8000> u pregledniku.

> Napomena: lokalni NLLB model preuzima se automatski pri prvom korištenju
> (~2.4 GB) i sprema u predmemoriju.

## Struktura

```
skripta/
├── manage.py
├── prevoditelj/      # postavke Django projekta
└── prijevodi/        # aplikacija za prevođenje
    ├── views.py
    ├── translator.py # poziv OpenRoutera, chunking, čišćenje, načini
    ├── nllb.py       # lokalni NLLB backend
    └── templates/
```
