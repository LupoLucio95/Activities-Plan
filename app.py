# app.py
# Mini Control Center: Technicians, Clients, Machines, Interventions
# Local-only Streamlit app with SQLite storage and matplotlib Gantt views.
# Run with: streamlit run app.py

import sqlite3
from pathlib import Path
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st
from dateutil.parser import parse as dtparse
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

APP_TITLE = "Control Center – Personale / Startup / Attività"
DB_PATH = Path("crm.sqlite")

# ---------- DB & SCHEMA ----------

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT,
    note TEXT,
    active INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    country TEXT,
    contact TEXT,
    email TEXT,
    phone TEXT,
    note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS machines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL,
    client_id INTEGER,
    status TEXT,
    note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS interventions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id INTEGER,
    client_id INTEGER,
    technician_id INTEGER,
    title TEXT,
    type TEXT,
    status TEXT,
    location TEXT,
    start_date DATE,
    end_date DATE,
    note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (machine_id) REFERENCES machines(id) ON DELETE SET NULL,
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE SET NULL,
    FOREIGN KEY (technician_id) REFERENCES technicians(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_interventions_dates ON interventions(start_date, end_date);
CREATE INDEX IF NOT EXISTS idx_interventions_tech ON interventions(technician_id);
CREATE INDEX IF NOT EXISTS idx_machines_code ON machines(code);
CREATE INDEX IF NOT EXISTS idx_clients_name ON clients(name);
CREATE INDEX IF NOT EXISTS idx_technicians_name ON technicians(name);
"""

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn

def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)

def to_date(x):
    if not x: 
        return None
    if isinstance(x, date):
        return x.isoformat()
    try:
        return dtparse(str(x)).date().isoformat()
    except Exception:
        return None

# ---------- CRUD HELPERS ----------

def read_df(sql, params=None):
    with get_conn() as conn:
        return pd.read_sql_query(sql, conn, params=params or [])

def execute(sql, params=None):
    with get_conn() as conn:
        cur = conn.execute(sql, params or [])
        conn.commit()
        return cur.lastrowid

def upsert(table, values, row_id=None):
    # values is a dict of column -> value (without id)
    cols = list(values.keys())
    if row_id is None:
        qs = ", ".join("?" for _ in cols)
        sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({qs})"
        return execute(sql, list(values.values()))
    else:
        sets = ", ".join([f"{c}=?" for c in cols])
        sql = f"UPDATE {table} SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE id=?"
        execute(sql, list(values.values()) + [row_id])
        return row_id

def delete_row(table, row_id):
    execute(f"DELETE FROM {table} WHERE id=?", [row_id])

# ---------- DATA LOADERS (cached) ----------

@st.cache_data(show_spinner=False)
def load_technicians():
    return read_df("SELECT * FROM technicians ORDER BY active DESC, name ASC")

@st.cache_data(show_spinner=False)
def load_clients():
    return read_df("SELECT * FROM clients ORDER BY name ASC")

@st.cache_data(show_spinner=False)
def load_machines():
    sql = """
    SELECT m.*, c.name AS client_name
    FROM machines m
    LEFT JOIN clients c ON c.id = m.client_id
    ORDER BY m.code ASC
    """
    return read_df(sql)

@st.cache_data(show_spinner=False)
def load_interventions(start=None, end=None):
    sql = """
    SELECT i.*, 
           t.name AS technician_name, 
           m.code AS machine_code, 
           c.name AS client_name
    FROM interventions i
    LEFT JOIN technicians t ON t.id = i.technician_id
    LEFT JOIN machines m ON m.id = i.machine_id
    LEFT JOIN clients c ON c.id = i.client_id
    WHERE 1=1
    """
    params = []
    if start:
        sql += " AND (date(i.end_date) >= date(?))"
        params.append(to_date(start))
    if end:
        sql += " AND (date(i.start_date) <= date(?))"
        params.append(to_date(end))
    sql += " ORDER BY COALESCE(i.start_date,'9999-12-31') ASC"
    return read_df(sql, params)

def clear_caches():
    load_technicians.clear()
    load_clients.clear()
    load_machines.clear()
    load_interventions.clear()

# ---------- UI HELPERS ----------

def hline():
    st.markdown("---")

def notify_success(msg):
    st.success(msg)

def notify_error(msg):
    st.error(msg)

def pick_id(label, df, idcol="id", labelcol="name"):
    options = ["—"] + [f"[{row[idcol]}] {row[labelcol]}" for _, row in df.iterrows()]
    sel = st.selectbox(label, options)
    if sel == "—":
        return None
    else:
        # extract id between brackets
        return int(sel.split("]")[0].split("[")[1])

# ---------- FORMS ----------

def form_technician(edit_id=None):
    df = load_technicians()
    data = {}
    if edit_id:
        row = df[df["id"] == edit_id].iloc[0]
        data = row.to_dict()

    name = st.text_input("Nome e cognome*", value=data.get("name", ""))
    role = st.text_input("Ruolo", value=data.get("role", ""))
    note = st.text_area("Note", value=data.get("note", ""))
    active = st.checkbox("Attivo", value=bool(data.get("active", 1)))

    col1, col2 = st.columns(2)
    if col1.button("💾 Salva tecnico"):
        if not name.strip():
            notify_error("Il nome è obbligatorio.")
        else:
            payload = {"name": name.strip(), "role": role.strip(), "note": note.strip(), "active": 1 if active else 0}
            upsert("technicians", payload, edit_id)
            clear_caches()
            notify_success("Tecnico salvato.")
    if edit_id and col2.button("🗑️ Elimina tecnico"):
        delete_row("technicians", edit_id)
        clear_caches()
        notify_success("Tecnico eliminato.")

def form_client(edit_id=None):
    df = load_clients()
    data = {}
    if edit_id:
        row = df[df["id"] == edit_id].iloc[0]
        data = row.to_dict()

    name = st.text_input("Ragione sociale*", value=data.get("name", ""))
    country = st.text_input("Paese", value=data.get("country", ""))
    contact = st.text_input("Referente", value=data.get("contact", ""))
    email = st.text_input("Email", value=data.get("email", ""))
    phone = st.text_input("Telefono", value=data.get("phone", ""))
    note = st.text_area("Note", value=data.get("note", ""))

    col1, col2 = st.columns(2)
    if col1.button("💾 Salva cliente"):
        if not name.strip():
            notify_error("La ragione sociale è obbligatoria.")
        else:
            payload = {"name": name.strip(), "country": country.strip(), "contact": contact.strip(),
                       "email": email.strip(), "phone": phone.strip(), "note": note.strip()}
            upsert("clients", payload, edit_id)
            clear_caches()
            notify_success("Cliente salvato.")
    if edit_id and col2.button("🗑️ Elimina cliente"):
        delete_row("clients", edit_id)
        clear_caches()
        notify_success("Cliente eliminato.")

def form_machine(edit_id=None):
    df = load_machines()
    data = {}
    if edit_id:
        row = df[df["id"] == edit_id].iloc[0]
        data = row.to_dict()

    code = st.text_input("Codice macchina/progetto*", value=data.get("code", ""))
    clients = load_clients()
    client_id = pick_id("Cliente", clients, idcol="id", labelcol="name")
    if client_id is None and edit_id:
        # Fill with existing
        client_id = int(data.get("client_id")) if pd.notna(data.get("client_id")) else None
    status = st.text_input("Stato", value=data.get("status", ""))
    note = st.text_area("Note", value=data.get("note", ""))

    col1, col2 = st.columns(2)
    if col1.button("💾 Salva macchina/progetto"):
        if not code.strip():
            notify_error("Il codice è obbligatorio.")
        else:
            payload = {"code": code.strip(), "client_id": client_id, "status": status.strip(), "note": note.strip()}
            upsert("machines", payload, edit_id)
            clear_caches()
            notify_success("Macchina/Progetto salvato.")
    if edit_id and col2.button("🗑️ Elimina macchina/progetto"):
        delete_row("machines", edit_id)
        clear_caches()
        notify_success("Macchina/Progetto eliminata.")

def form_intervention(edit_id=None):
    df = load_interventions()
    data = {}
    if edit_id:
        row = df[df["id"] == edit_id].iloc[0]
        data = row.to_dict()

    machines = load_machines()
    clients = load_clients()
    techs = load_technicians()

    machine_id = pick_id("Macchina/Progetto", machines, idcol="id", labelcol="code")
    if machine_id is None and edit_id:
        machine_id = int(data.get("machine_id")) if pd.notna(data.get("machine_id")) else None

    client_id = pick_id("Cliente", clients, idcol="id", labelcol="name")
    if client_id is None and edit_id:
        client_id = int(data.get("client_id")) if pd.notna(data.get("client_id")) else None

    technician_id = pick_id("Tecnico", techs, idcol="id", labelcol="name")
    if technician_id is None and edit_id:
        technician_id = int(data.get("technician_id")) if pd.notna(data.get("technician_id")) else None

    title = st.text_input("Titolo/Descrizione breve*", value=data.get("title", ""))
    itype = st.text_input("Tipo (ispezione/viaggio/training/ferie/...)", value=data.get("type", ""))
    status = st.text_input("Stato (pianificato/inviato/completato/...)", value=data.get("status", ""))
    location = st.text_input("Località/Sito", value=data.get("location", ""))

    sd = st.date_input("Data inizio", value=(dtparse(data["start_date"]).date() if data.get("start_date") else None))
    ed = st.date_input("Data fine", value=(dtparse(data["end_date"]).date() if data.get("end_date") else None))

    note = st.text_area("Note", value=data.get("note", ""))

    c1, c2 = st.columns(2)
    if c1.button("💾 Salva intervento"):
        if not title.strip():
            notify_error("Il titolo è obbligatorio.")
        else:
            payload = {
                "machine_id": machine_id,
                "client_id": client_id,
                "technician_id": technician_id,
                "title": title.strip(),
                "type": itype.strip(),
                "status": status.strip(),
                "location": location.strip(),
                "start_date": to_date(sd),
                "end_date": to_date(ed),
                "note": note.strip()
            }
            upsert("interventions", payload, edit_id)
            clear_caches()
            notify_success("Intervento salvato.")
    if edit_id and c2.button("🗑️ Elimina intervento"):
        delete_row("interventions", edit_id)
        clear_caches()
        notify_success("Intervento eliminato.")

# ---------- CHARTS (matplotlib) ----------

def color_for_type(itype: str):
    if not itype:
        return "#999999"
    t = itype.lower()
    if "ferie" in t or "vac" in t:
        return "#ff9999"
    if "viaggio" in t or "travel" in t:
        return "#c2dfff"
    if "ispez" in t or "insp" in t:
        return "#a3e6a1"
    if "start" in t or "collaudo" in t or "avvio" in t:
        return "#ffe08a"
    if "training" in t or "form" in t:
        return "#e0c3fc"
    if "malatt" in t:
        return "#f4a3c0"
    return "#bcd3f2"

def plot_gantt_by_technician(df, start, end):
    # df columns: technician_name, start_date, end_date, title, type
    if df.empty:
        st.info("Nessun intervento nel periodo selezionato.")
        return

    df = df.copy()
    df["start"] = pd.to_datetime(df["start_date"])
    df["end"] = pd.to_datetime(df["end_date"])
    df = df.sort_values(["technician_name", "start"])

    techs = list(df["technician_name"].fillna("—").unique())
    fig, ax = plt.subplots(figsize=(12, max(3, 0.6*len(techs))))

    for i, tech in enumerate(techs):
        sub = df[df["technician_name"].fillna("—") == tech]
        for _, r in sub.iterrows():
            s = r["start"] if pd.notna(r["start"]) else pd.to_datetime(start)
            e = r["end"] if pd.notna(r["end"]) else (s + pd.Timedelta(days=1))
            ax.barh(y=i, width=(e - s).days + 1, left=s, height=0.4,
                    align="center", edgecolor="black", color=color_for_type(str(r.get("type",""))))
            ax.text(s + (e - s) / 2, i, str(r.get("title","")), ha="center", va="center", fontsize=8)

    ax.set_yticks(range(len(techs)))
    ax.set_yticklabels(techs)
    ax.set_xlim(pd.to_datetime(start) - pd.Timedelta(days=0.5), pd.to_datetime(end) + pd.Timedelta(days=0.5))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.grid(True, axis="x", linestyle="--", alpha=0.3)
    ax.set_title("Calendario per Tecnico (Gantt)")

    st.pyplot(fig)

def plot_gantt_by_machine(df, start, end):
    # df columns: machine_code, start_date, end_date, title, type
    if df.empty:
        st.info("Nessun intervento nel periodo selezionato.")
        return

    df = df.copy()
    df["start"] = pd.to_datetime(df["start_date"])
    df["end"] = pd.to_datetime(df["end_date"])
    df["machine_code"] = df["machine_code"].fillna("—")
    # limit to top 10 machines in range by count
    top = df["machine_code"].value_counts().head(10).index.tolist()
    df = df[df["machine_code"].isin(top)]
    machines = list(df["machine_code"].unique())
    fig, ax = plt.subplots(figsize=(12, max(3, 0.6*len(machines))))

    for i, m in enumerate(machines):
        sub = df[df["machine_code"] == m]
        for _, r in sub.iterrows():
            s = r["start"] if pd.notna(r["start"]) else pd.to_datetime(start)
            e = r["end"] if pd.notna(r["end"]) else (s + pd.Timedelta(days=1))
            ax.barh(y=i, width=(e - s).days + 1, left=s, height=0.4,
                    align="center", edgecolor="black", color=color_for_type(str(r.get("type",""))))
            label = (str(r.get("title","")) + " – " + (r.get("technician_name") or ""))[:40]
            ax.text(s + (e - s) / 2, i, label, ha="center", va="center", fontsize=8)

    ax.set_yticks(range(len(machines)))
    ax.set_yticklabels(machines)
    ax.set_xlim(pd.to_datetime(start) - pd.Timedelta(days=0.5), pd.to_datetime(end) + pd.Timedelta(days=0.5))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.grid(True, axis="x", linestyle="--", alpha=0.3)
    ax.set_title("Mini‑Gantt per Macchina (top 10 nel periodo)")

    st.pyplot(fig)

# ---------- EXPORT / BACKUP ----------

def export_csv(table_name: str):
    if table_name == "technicians":
        df = load_technicians()
    elif table_name == "clients":
        df = load_clients()
    elif table_name == "machines":
        df = load_machines()
    elif table_name == "interventions":
        df = load_interventions()
    else:
        df = pd.DataFrame()
    return df.to_csv(index=False).encode("utf-8")

def backup_db():
    bkp = Path(f"backup_{date.today().isoformat()}.sqlite")
    if DB_PATH.exists():
        bkp.write_bytes(DB_PATH.read_bytes())
    return bkp

# ---------- APP ----------

st.set_page_config(page_title=APP_TITLE, page_icon="🗂️", layout="wide")
st.title("🗂️ " + APP_TITLE)

init_db()

with st.sidebar:
    st.header("Menu")
    page = st.radio("Vai a:", [
        "Dashboard",
        "Interventi",
        "Macchine/Progetti",
        "Clienti",
        "Tecnici",
        "Import/Export & Backup",
        "Impostazioni"
    ])

    st.markdown("---")
    st.caption("Suggerimento: dopo ogni salvataggio, se non vedi aggiornamenti, fai **Aggiorna** dalla sidebar o ricarica la pagina.")
    if st.button("🔄 Aggiorna cache"):
        clear_caches()
        st.toast("Cache svuotata.", icon="✅")

# ---------- PAGES ----------

if page == "Dashboard":
    st.subheader("📅 Calendario & Gantt")

    c1, c2, c3 = st.columns([1,1,2])
    start = c1.date_input("Dal", value=date.today() - timedelta(days=7))
    end   = c2.date_input("Al", value=date.today() + timedelta(days=21))

    # Filters
    techs = load_technicians()
    tech_filter = c3.multiselect("Filtra tecnici", techs["name"].tolist(), default=techs["name"].tolist())

    df_int = load_interventions(start, end)
    if tech_filter:
        df_int = df_int[df_int["technician_name"].isin(tech_filter) | df_int["technician_name"].isna()]

    st.markdown("**Calendario per Tecnico**")
    plot_gantt_by_technician(df_int[["technician_name","start_date","end_date","title","type"]], start, end)

    hline()
    st.markdown("**Mini‑Gantt per Macchina (top 10 nel periodo)**")
    plot_gantt_by_machine(df_int[["machine_code","start_date","end_date","title","type","technician_name"]], start, end)

    hline()
    st.markdown("**Tabella interventi nel periodo**")
    st.dataframe(df_int[["start_date","end_date","technician_name","machine_code","client_name","title","type","status","location"]],
                 use_container_width=True, hide_index=True)

elif page == "Interventi":
    st.subheader("✍️ Interventi (crea/modifica)")
    df = load_interventions()
    # selector row
    options = ["— nuovo —"] + [f"[{r['id']}] {r['start_date'] or ''} {r['title'] or ''} – {r['technician_name'] or ''}" for _, r in df.iterrows()]
    sel = st.selectbox("Seleziona intervento", options)
    edit_id = None if sel.startswith("—") else int(sel.split("]")[0].split("[")[1])
    form_intervention(edit_id=edit_id)

    hline()
    st.markdown("**Lista interventi**")
    st.dataframe(df[["id","start_date","end_date","technician_name","machine_code","client_name","title","type","status","location"]],
                 use_container_width=True)

elif page == "Macchine/Progetti":
    st.subheader("🛠️ Macchine / Progetti")
    df = load_machines()
    options = ["— nuova —"] + [f"[{r['id']}] {r['code']} – {r['client_name'] or ''}" for _, r in df.iterrows()]
    sel = st.selectbox("Seleziona macchina/progetto", options)
    edit_id = None if sel.startswith("—") else int(sel.split("]")[0].split("[")[1])
    form_machine(edit_id=edit_id)

    hline()
    st.markdown("**Elenco**")
    st.dataframe(df[["id","code","client_name","status","note"]], use_container_width=True)

elif page == "Clienti":
    st.subheader("🏢 Clienti")
    df = load_clients()
    options = ["— nuovo —"] + [f"[{r['id']}] {r['name']}" for _, r in df.iterrows()]
    sel = st.selectbox("Seleziona cliente", options)
    edit_id = None if sel.startswith("—") else int(sel.split("]")[0].split("[")[1])
    form_client(edit_id=edit_id)

    hline()
    st.markdown("**Elenco**")
    st.dataframe(df[["id","name","country","contact","email","phone"]], use_container_width=True)

elif page == "Tecnici":
    st.subheader("👷 Tecnici")
    df = load_technicians()
    options = ["— nuovo —"] + [f"[{r['id']}] {r['name']}" for _, r in df.iterrows()]
    sel = st.selectbox("Seleziona tecnico", options)
    edit_id = None if sel.startswith("—") else int(sel.split("]")[0].split("[")[1])
    form_technician(edit_id=edit_id)

    hline()
    st.markdown("**Elenco**")
    st.dataframe(df[["id","name","role","active"]], use_container_width=True)

elif page == "Import/Export & Backup":
    st.subheader("📤 Export CSV / 🧰 Backup")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.download_button("Tecnici → CSV", data=export_csv("technicians"), file_name="technicians.csv", mime="text/csv")
    with c2:
        st.download_button("Clienti → CSV", data=export_csv("clients"), file_name="clients.csv", mime="text/csv")
    with c3:
        st.download_button("Macchine → CSV", data=export_csv("machines"), file_name="machines.csv", mime="text/csv")
    with c4:
        st.download_button("Interventi → CSV", data=export_csv("interventions"), file_name="interventions.csv", mime="text/csv")

    if st.button("🧰 Crea backup del database"):
        bkp = backup_db()
        st.success(f"Backup creato: {bkp.name}")
        with open(bkp, "rb") as f:
            st.download_button("Scarica backup", f, file_name=bkp.name)

else:
    st.subheader("⚙️ Impostazioni")
    st.caption(f"Database: {DB_PATH.resolve()}")
    if st.button("Inizializza/ricrea tabelle"):
        init_db()
        clear_caches()
        st.success("Schema inizializzato.")
    if st.button("Popola con dati di esempio"):
        # sample data
        t1 = upsert("technicians", {"name":"FUlCINI","role":"SAT","note":"Senior","active":1})
        t2 = upsert("technicians", {"name":"TRAPASSO","role":"SAT","note":"","active":1})
        t3 = upsert("technicians", {"name":"NAKOV","role":"SAT","note":"","active":1})
        c1 = upsert("clients", {"name":"AMCOR","country":"COLOMBIA","contact":"John","email":"","phone":"","note":""})
        c2 = upsert("clients", {"name":"ZERMATT","country":"SPAGNA","contact":"","email":"","phone":"","note":""})
        m1 = upsert("machines", {"code":"4233","client_id":c1,"status":"PIANIFICATO","note":""})
        m2 = upsert("machines", {"code":"2766","client_id":c2,"status":"DA PIANIFICARE","note":""})
        today = date.today()
        upsert("interventions", {"machine_id":m1,"client_id":c1,"technician_id":t1,
                                 "title":"SERVICE VISIT","type":"ispezione","status":"pianificato",
                                 "location":"Bogotá","start_date":to_date(today+timedelta(days=1)),
                                 "end_date":to_date(today+timedelta(days=3)),"note":""})
        upsert("interventions", {"machine_id":m1,"client_id":c1,"technician_id":t2,
                                 "title":"COLLAUDO","type":"start-up","status":"pianificato",
                                 "location":"Bogotá","start_date":to_date(today+timedelta(days=7)),
                                 "end_date":to_date(today+timedelta(days=10)),"note":""})
        upsert("interventions", {"machine_id":m2,"client_id":c2,"technician_id":t3,
                                 "title":"TRAINING GARIGA?","type":"training","status":"bozza",
                                 "location":"Valencia","start_date":to_date(today+timedelta(days=5)),
                                 "end_date":to_date(today+timedelta(days=6)),"note":""})
        clear_caches()
        st.success("Dati demo inseriti.")
    st.caption("Suggerimento: fai backup del file crm.sqlite periodicamente.")
