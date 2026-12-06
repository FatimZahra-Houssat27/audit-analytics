"""
generate_data.py - Audit Analytics
Génère les données fictives de l'entreprise de paiement « PayMaroc » (année 2026),
injecte un nombre connu d'anomalies, puis charge le tout dans Oracle.

Le fichier data/anomalies_injectees.csv sert de « corrigé » : il permettra de
calculer le taux de détection de chaque test d'audit (T1 à T7).

Exécution (venv activé, depuis la racine du projet) :
    python python/generate_data.py
"""

import csv
import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import oracledb
from faker import Faker

# ---------------------------------------------------------------------------
# Paramètres
# ---------------------------------------------------------------------------
SEED = 42                      # graine fixe : mêmes données à chaque exécution
random.seed(SEED)
Faker.seed(SEED)
fake = Faker("fr_FR")

DSN = os.getenv("ORACLE_DSN", "localhost:1521/FREEPDB1")
USER = os.getenv("ORACLE_USER", "auditeur")
PASSWORD = os.getenv("ORACLE_PASSWORD", "Audit123")

ANNEE = 2026
NB_TRANSACTIONS = 50_000
NB_COMPTES = 200
NB_ANOMALIES = {"T1": 40, "T2": 60, "T3": 25, "T4": 15, "T5": 30, "T6": 35, "T7": 10}

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TAILLE_LOT = 1_000


# ---------------------------------------------------------------------------
# Outils de dates
# ---------------------------------------------------------------------------
def jours_ouvres(annee):
    """Liste des jours du lundi au vendredi de l'année."""
    jour, jours = date(annee, 1, 1), []
    while jour.year == annee:
        if jour.weekday() < 5:
            jours.append(jour)
        jour += timedelta(days=1)
    return jours


JOURS = jours_ouvres(ANNEE)


def heure_bureau(jour):
    """Horodatage aléatoire entre 08:00 et 17:59 le jour donné."""
    return datetime(jour.year, jour.month, jour.day,
                    random.randint(8, 17), random.randint(0, 59), random.randint(0, 59))


def montant_normal():
    """Montant habituel : entre 500 et 40 000 MAD, le plus souvent autour de 8 000."""
    return round(random.triangular(500, 40_000, 8_000), 2)


# ---------------------------------------------------------------------------
# Données normales
# ---------------------------------------------------------------------------
def generer_utilisateurs():
    roles = ["SAISIE"] * 35 + ["VALIDATION"] * 20 + ["ADMIN"] * 5
    users = []
    for i, role in enumerate(roles, start=1):
        users.append({
            "id": i,
            "nom": fake.name(),
            "role": role,
            "statut": "ACTIF",
            "date_embauche": fake.date_between(date(2018, 1, 1), date(2025, 12, 31)),
            "date_depart": None,
        })
    # 6 agents de saisie quittent l'entreprise entre mars et septembre
    for u in random.sample([u for u in users if u["role"] == "SAISIE"], 6):
        u["statut"] = "INACTIF"
        u["date_depart"] = fake.date_between(date(ANNEE, 3, 1), date(ANNEE, 9, 30))
    return users


def generer_comptes():
    comptes = []
    for i in range(1, NB_COMPTES + 1):
        type_compte = "FOURNISSEUR" if i <= 150 else "CLIENT"
        libelle = fake.company() if type_compte == "FOURNISSEUR" else fake.name()
        comptes.append({"id": i, "libelle": libelle[:150], "type": type_compte})
    return comptes


def generer_transactions(users, comptes):
    saisie = [u for u in users if u["role"] == "SAISIE"]
    validateurs = [u["id"] for u in users if u["role"] == "VALIDATION"]
    # agents présents chaque jour (un employé parti ne saisit plus rien à partir de son départ)
    presents = {
        j: [u["id"] for u in saisie if u["date_depart"] is None or j < u["date_depart"]]
        for j in JOURS
    }
    transactions = []
    for i in range(1, NB_TRANSACTIONS + 1):
        jour = random.choice(JOURS)
        statut = random.choices(["VALIDEE", "EN_ATTENTE", "REJETEE"], weights=[90, 6, 4])[0]
        transactions.append({
            "id": i,
            "id_compte": random.choice(comptes)["id"],
            "montant": montant_normal(),
            "date_heure": heure_bureau(jour),
            "cree_par": random.choice(presents[jour]),
            "valide_par": None if statut == "EN_ATTENTE" else random.choice(validateurs),
            "statut": statut,
        })
    return transactions


def generer_journal(users):
    """Une connexion le matin, 9 jours ouvrés sur 10, tant que l'employé est présent."""
    logs, i = [], 1
    for u in users:
        for jour in JOURS:
            if u["date_depart"] and jour >= u["date_depart"]:
                break
            if random.random() < 0.9:
                logs.append({
                    "id": i,
                    "id_utilisateur": u["id"],
                    "action": "CONNEXION",
                    "date_heure": datetime(jour.year, jour.month, jour.day,
                                           random.randint(8, 9), random.randint(0, 59)),
                    "adresse_ip": fake.ipv4_private(),
                })
                i += 1
    return logs


# ---------------------------------------------------------------------------
# Injection des anomalies
# ---------------------------------------------------------------------------
def injecter_anomalies(transactions, logs, users):
    injectees = []

    def noter(code, table, id_ref, description):
        injectees.append({"code_test": code, "table": table,
                          "id_ref": id_ref, "description": description})

    partis = [u for u in users if u["date_depart"]]
    ids_partis = {u["id"] for u in partis}
    validateurs = [u["id"] for u in users if u["role"] == "VALIDATION"]

    # On part de transactions validées d'employés toujours présents, toutes différentes,
    # pour qu'une anomalie injectée n'en déclenche pas une autre par accident.
    pool = [t for t in transactions if t["cree_par"] not in ids_partis and t["statut"] == "VALIDEE"]
    nb_modifiees = sum(NB_ANOMALIES[c] for c in ("T1", "T2", "T3", "T5", "T6"))
    choisies = iter(random.sample(pool, nb_modifiees))
    prochain_id = len(transactions) + 1

    # T1 - paiement en double : même compte, même montant, même jour, autre heure
    for _ in range(NB_ANOMALIES["T1"]):
        t = next(choisies)
        copie = dict(t, id=prochain_id,
                     date_heure=t["date_heure"].replace(hour=random.randint(8, 17),
                                                        minute=random.randint(0, 59)))
        transactions.append(copie)
        noter("T1", "TRANSACTIONS", copie["id"], f"Doublon de la transaction {t['id']}")
        prochain_id += 1

    # T2 - opération hors horaires (soir) ou le week-end
    for _ in range(NB_ANOMALIES["T2"]):
        t = next(choisies)
        d = t["date_heure"]
        samedi = d + timedelta(days=5 - d.weekday())
        if random.random() < 0.5 or samedi.year != ANNEE:
            t["date_heure"] = d.replace(hour=random.randint(19, 23))
            detail = "le soir"
        else:
            t["date_heure"] = samedi + timedelta(days=random.randint(0, 1))
            detail = "le week-end"
        noter("T2", "TRANSACTIONS", t["id"], f"Transaction passée {detail}")

    # T3 - séparation des tâches : la même personne crée et valide
    for _ in range(NB_ANOMALIES["T3"]):
        t = next(choisies)
        t["valide_par"] = t["cree_par"]
        noter("T3", "TRANSACTIONS", t["id"], f"Créée et validée par l'utilisateur {t['cree_par']}")

    # T5 - montant atypique (très au-dessus de la normale)
    for _ in range(NB_ANOMALIES["T5"]):
        t = next(choisies)
        t["montant"] = round(random.uniform(300_000, 600_000), 2)
        noter("T5", "TRANSACTIONS", t["id"], f"Montant atypique de {t['montant']} MAD")

    # T6 - montant juste sous le seuil d'approbation de 50 000 MAD
    for _ in range(NB_ANOMALIES["T6"]):
        t = next(choisies)
        t["montant"] = round(random.uniform(49_000, 49_999.99), 2)
        noter("T6", "TRANSACTIONS", t["id"], f"Montant de {t['montant']} MAD juste sous le seuil")

    # T4 - transaction saisie par un employé après son départ
    for _ in range(NB_ANOMALIES["T4"]):
        u = random.choice(partis)
        jour = random.choice([j for j in JOURS if j > u["date_depart"]])
        transactions.append({
            "id": prochain_id,
            "id_compte": random.choice(transactions)["id_compte"],
            "montant": montant_normal(),
            "date_heure": heure_bureau(jour),
            "cree_par": u["id"],
            "valide_par": random.choice(validateurs),
            "statut": "VALIDEE",
        })
        noter("T4", "TRANSACTIONS", prochain_id,
              f"Saisie par l'utilisateur {u['id']}, parti le {u['date_depart']}")
        prochain_id += 1

    # T7 - connexion d'un compte désactivé
    prochain_log = len(logs) + 1
    for _ in range(NB_ANOMALIES["T7"]):
        u = random.choice(partis)
        jour = random.choice([j for j in JOURS if j > u["date_depart"]])
        logs.append({
            "id": prochain_log,
            "id_utilisateur": u["id"],
            "action": "CONNEXION",
            "date_heure": heure_bureau(jour),
            "adresse_ip": fake.ipv4_private(),
        })
        noter("T7", "JOURNAL_ACCES", prochain_log,
              f"Connexion de l'utilisateur {u['id']}, inactif depuis le {u['date_depart']}")
        prochain_log += 1

    return injectees


# ---------------------------------------------------------------------------
# Chargement dans Oracle
# ---------------------------------------------------------------------------
def inserer_par_lots(cur, sql, lignes, **types):
    if types:
        cur.setinputsizes(**types)
    for debut in range(0, len(lignes), TAILLE_LOT):
        cur.executemany(sql, lignes[debut:debut + TAILLE_LOT])


def charger(users, comptes, transactions, logs):
    with oracledb.connect(user=USER, password=PASSWORD, dsn=DSN) as conn:
        cur = conn.cursor()

        # on vide les tables (ordre inverse des clés étrangères) pour pouvoir relancer le script
        for table in ("anomalies", "journal_acces", "transactions", "comptes", "utilisateurs"):
            cur.execute(f"DELETE FROM {table}")

        inserer_par_lots(cur,
            "INSERT INTO utilisateurs (id_utilisateur, nom, role, statut, date_embauche, date_depart) "
            "VALUES (:id, :nom, :role, :statut, :date_embauche, :date_depart)",
            users, date_depart=oracledb.DB_TYPE_DATE)

        inserer_par_lots(cur,
            "INSERT INTO comptes (id_compte, libelle, type) VALUES (:id, :libelle, :type)",
            comptes)

        inserer_par_lots(cur,
            "INSERT INTO transactions (id_transaction, id_compte, montant, date_heure, "
            "cree_par, valide_par, statut) "
            "VALUES (:id, :id_compte, :montant, :date_heure, :cree_par, :valide_par, :statut)",
            transactions, valide_par=oracledb.DB_TYPE_NUMBER)

        inserer_par_lots(cur,
            "INSERT INTO journal_acces (id_log, id_utilisateur, action, date_heure, adresse_ip) "
            "VALUES (:id, :id_utilisateur, :action, :date_heure, :adresse_ip)",
            logs)

        conn.commit()

        # les identifiants ont été fournis à la main : on recale les séquences d'identité
        for table, colonne in (("utilisateurs", "id_utilisateur"), ("comptes", "id_compte"),
                               ("transactions", "id_transaction"), ("journal_acces", "id_log")):
            cur.execute(f"ALTER TABLE {table} MODIFY {colonne} "
                        "GENERATED BY DEFAULT ON NULL AS IDENTITY (START WITH LIMIT VALUE)")


def exporter_corrige(injectees):
    DATA_DIR.mkdir(exist_ok=True)
    chemin = DATA_DIR / "anomalies_injectees.csv"
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["code_test", "table", "id_ref", "description"])
        writer.writeheader()
        writer.writerows(injectees)
    return chemin


# ---------------------------------------------------------------------------
def main():
    print("Génération des données...")
    users = generer_utilisateurs()
    comptes = generer_comptes()
    transactions = generer_transactions(users, comptes)
    logs = generer_journal(users)
    injectees = injecter_anomalies(transactions, logs, users)

    print("Chargement dans Oracle...")
    charger(users, comptes, transactions, logs)
    chemin = exporter_corrige(injectees)

    print("\nTerminé.")
    print(f"  Utilisateurs  : {len(users)}")
    print(f"  Comptes       : {len(comptes)}")
    print(f"  Transactions  : {len(transactions)}")
    print(f"  Journal accès : {len(logs)}")
    print(f"  Anomalies injectées : {len(injectees)} -> {chemin}")
    for code, nb in NB_ANOMALIES.items():
        print(f"    {code} : {nb}")


if __name__ == "__main__":
    main()
