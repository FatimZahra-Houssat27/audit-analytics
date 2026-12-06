"""
outliers_detection.py - Audit Analytics, test T5
Détecte les montants atypiques par la méthode du z-score :
    z = (montant - moyenne) / écart-type
Une transaction est atypique si z > 3 (montant à plus de 3 écarts-types au-dessus de la moyenne).

Le script :
  1. lit les transactions dans Oracle ;
  2. calcule le z-score et repère les montants atypiques ;
  3. enregistre les résultats dans la table ANOMALIES (code_test = 'T5') ;
  4. compare avec data/anomalies_injectees.csv (taux de détection) ;
  5. sauvegarde un graphique de la distribution dans data/t5_distribution.png.

Exécution (venv activé, depuis la racine du projet) :
    python python/outliers_detection.py
"""

import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")          # enregistrement du graphique sans ouvrir de fenêtre
import matplotlib.pyplot as plt
import oracledb
import pandas as pd

DSN = os.getenv("ORACLE_DSN", "localhost:1521/FREEPDB1")
USER = os.getenv("ORACLE_USER", "auditeur")
PASSWORD = os.getenv("ORACLE_PASSWORD", "Audit123")

SEUIL_Z = 3
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def lire_transactions(conn):
    cur = conn.cursor()
    cur.execute("SELECT id_transaction, cree_par, montant, date_heure FROM transactions")
    colonnes = [c[0].lower() for c in cur.description]
    return pd.DataFrame(cur.fetchall(), columns=colonnes)


def detecter(df):
    moyenne = df["montant"].mean()
    ecart_type = df["montant"].std()
    df["z_score"] = (df["montant"] - moyenne) / ecart_type
    atypiques = df[df["z_score"] > SEUIL_Z].sort_values("z_score", ascending=False)
    return atypiques, moyenne, ecart_type


def enregistrer(conn, atypiques):
    cur = conn.cursor()
    cur.execute("DELETE FROM anomalies WHERE code_test = 'T5'")
    lignes = [
        (int(r.id_transaction), int(r.cree_par),
         f"Montant atypique de {r.montant:,.2f} MAD (z-score = {r.z_score:.1f})".replace(",", " "))
        for r in atypiques.itertuples()
    ]
    cur.executemany(
        "INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque) "
        "VALUES ('T5', :1, :2, :3, 'MOYEN')",
        lignes,
    )
    conn.commit()


def comparer_avec_corrige(atypiques):
    corrige = pd.read_csv(DATA_DIR / "anomalies_injectees.csv")
    attendus = set(corrige.loc[corrige["code_test"] == "T5", "id_ref"])
    detectes = set(atypiques["id_transaction"])
    vrais_positifs = len(attendus & detectes)
    faux_positifs = len(detectes - attendus)
    taux = vrais_positifs / len(attendus) * 100 if attendus else 0
    return len(attendus), vrais_positifs, faux_positifs, taux


def tracer(df, moyenne, ecart_type):
    seuil = moyenne + SEUIL_Z * ecart_type
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.hist(df["montant"], bins=120, color="#4C78A8", log=True)
    ax.axvline(seuil, color="#D62728", linestyle="--",
               label=f"Seuil z > {SEUIL_Z} ({seuil:,.0f} MAD)".replace(",", " "))
    ax.set_title("T5 - Distribution des montants des transactions (échelle log)")
    ax.set_xlabel("Montant (MAD)")
    ax.set_ylabel("Nombre de transactions")
    ax.legend()
    fig.tight_layout()
    chemin = DATA_DIR / "t5_distribution.png"
    fig.savefig(chemin, dpi=150)
    return chemin


def main():
    with oracledb.connect(user=USER, password=PASSWORD, dsn=DSN) as conn:
        df = lire_transactions(conn)
        atypiques, moyenne, ecart_type = detecter(df)
        enregistrer(conn, atypiques)

    attendus, vp, fp, taux = comparer_avec_corrige(atypiques)
    graphique = tracer(df, moyenne, ecart_type)

    print("Test T5 - Montants atypiques (z-score)")
    print(f"  Transactions analysées : {len(df)}")
    print(f"  Moyenne                : {moyenne:,.2f} MAD".replace(",", " "))
    print(f"  Écart-type             : {ecart_type:,.2f} MAD".replace(",", " "))
    print(f"  Seuil (z > {SEUIL_Z})          : {moyenne + SEUIL_Z * ecart_type:,.2f} MAD".replace(",", " "))
    print(f"  Montants atypiques     : {len(atypiques)}")
    print(f"  Détection              : {vp}/{attendus} anomalies injectées ({taux:.0f} %), "
          f"{fp} faux positif(s)")
    print(f"  Graphique              : {graphique}")
    print("\nTop 5 :")
    print(atypiques.head(5)[["id_transaction", "cree_par", "montant", "z_score"]]
          .to_string(index=False))


if __name__ == "__main__":
    main()
