"""
export_csv.py - Audit Analytics
Exporte les données nécessaires au tableau de bord Power BI en fichiers CSV,
puis calcule le taux de détection de chaque test à partir du fichier de contrôle.

Après cet export, Power BI n'a plus besoin d'Oracle : Docker peut être arrêté.

Exécution (venv activé, conteneur Oracle démarré, depuis la racine du projet) :
    python python/export_csv.py
"""

import os
from pathlib import Path

import oracledb
import pandas as pd

DSN = os.getenv("ORACLE_DSN", "localhost:1521/FREEPDB1")
USER = os.getenv("ORACLE_USER", "auditeur")
PASSWORD = os.getenv("ORACLE_PASSWORD", "Audit123")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
EXPORT_DIR = DATA_DIR / "powerbi"

# Format adapté à un Windows en français : séparateur « ; » et décimales « , »
CSV_OPTIONS = {"sep": ";", "decimal": ",", "index": False, "encoding": "utf-8-sig"}

REQUETES = {
    "anomalies_detail": """
        SELECT id_anomalie, code_test, libelle_test, famille_risque, niveau_risque,
               id_transaction, montant, date_transaction, id_utilisateur,
               nom_utilisateur, description
        FROM v_anomalies_detail
        ORDER BY code_test, id_anomalie""",
    "synthese_anomalies": """
        SELECT code_test, libelle_test, famille_risque, niveau_risque,
               nb_anomalies, montant_a_risque
        FROM v_synthese_anomalies
        ORDER BY code_test""",
    "transactions": """
        SELECT id_transaction, id_compte, montant, date_heure, cree_par, valide_par, statut
        FROM transactions""",
    "utilisateurs": """
        SELECT id_utilisateur, nom, role, statut, date_embauche, date_depart
        FROM utilisateurs""",
}


def lire(conn, sql):
    cur = conn.cursor()
    cur.execute(sql)
    colonnes = [c[0].lower() for c in cur.description]
    return pd.DataFrame(cur.fetchall(), columns=colonnes)


def taux_detection(detail):
    """Compare les anomalies détectées au fichier de contrôle anomalies_injectees.csv."""
    corrige = pd.read_csv(DATA_DIR / "anomalies_injectees.csv")
    lignes = []
    for code in sorted(corrige["code_test"].unique()):
        attendus = corrige[corrige["code_test"] == code]
        detectes = detail[detail["code_test"] == code]
        if code == "T7":
            # T7 porte sur le journal d'accès : comparaison sur le nombre de cas
            vrais_positifs = min(len(attendus), len(detectes))
        else:
            vrais_positifs = len(set(attendus["id_ref"]) & set(detectes["id_transaction"].dropna().astype(int)))
        lignes.append({
            "code_test": code,
            "nb_injectees": len(attendus),
            "nb_detectees": len(detectes),
            "vrais_positifs": vrais_positifs,
            "faux_positifs": len(detectes) - vrais_positifs,
            "taux_detection": round(vrais_positifs / len(attendus), 4),
        })
    return pd.DataFrame(lignes)


def main():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    with oracledb.connect(user=USER, password=PASSWORD, dsn=DSN) as conn:
        tables = {nom: lire(conn, sql) for nom, sql in REQUETES.items()}

    tables["taux_detection"] = taux_detection(tables["anomalies_detail"])

    for nom, df in tables.items():
        chemin = EXPORT_DIR / f"{nom}.csv"
        df.to_csv(chemin, **CSV_OPTIONS)
        print(f"  {nom:<20} {len(df):>6} lignes -> {chemin.name}")

    td = tables["taux_detection"]
    print(f"\nTaux de détection global : {td['vrais_positifs'].sum()}/{td['nb_injectees'].sum()} "
          f"({td['vrais_positifs'].sum() / td['nb_injectees'].sum():.0%}), "
          f"{td['faux_positifs'].sum()} faux positif(s)")
    print(f"Fichiers dans : {EXPORT_DIR}")
    print("Vous pouvez maintenant arrêter Docker : docker stop oracle-audit")


if __name__ == "__main__":
    main()
