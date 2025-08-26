# Control Center – Personale / Startup / Attività (Locale)

Questa è una piccola applicazione **locale** in Python/Streamlit con database **SQLite**.
Permette di gestire **Tecnici, Clienti, Macchine/Progetti, Interventi** e visualizzare
un **calendario/Gantt** per tecnico e un **mini‑Gantt per macchina**.

## Installazione (Windows/Mac/Linux)
1. Installa Python 3.9+ (se non l'hai già).
2. Apri il terminale nella cartella del progetto.
3. (Opzionale ma consigliato) Crea un ambiente virtuale:
   - Windows: `python -m venv .venv && .venv\Scripts\activate`
   - macOS/Linux: `python -m venv .venv && source .venv/bin/activate`
4. Installa le dipendenze: `pip install -r requirements.txt`
5. Avvia l'app: `streamlit run app.py`

La prima esecuzione crea un file `crm.sqlite` nella cartella corrente.
Se vuoi dati di esempio, entra in **Impostazioni → Popola con dati di esempio**.

## Funzioni principali
- CRUD di Tecnici, Clienti, Macchine, Interventi (menu laterale)
- Calendario Gantt per Tecnico (matplotlib)
- Mini‑Gantt per Macchina (top 10 nel periodo)
- Esportazione CSV per ogni entità
- Backup del database in un file `.sqlite`

## Note
- Tutto resta in locale. Il DB è un singolo file `crm.sqlite`.
- Puoi cancellare la cache dalla sidebar con “Aggiorna cache” se non vedi subito
  gli aggiornamenti dopo un salvataggio.
- Per sicurezza, usa **Backup** prima di grosse modifiche.
