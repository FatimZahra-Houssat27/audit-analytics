# Audit Analytics — Audit ITGC d'une plateforme de paiement

Simulation d'une mission d'audit des systèmes d'information sur **PayMaroc**, une plateforme de paiement fictive. Des tests de contrôle automatisés analysent un an de transactions et de journaux d'accès, détectent les anomalies, puis les résultats sont restitués dans un tableau de bord Power BI.

**Technologies :** Oracle Database (SQL, PL/SQL) · Python (pandas, Faker, matplotlib, python-oracledb) · Docker · Power BI

> Projet en cours : la partie analyse de données est terminée. La cartographie des risques ITGC, la matrice risques-contrôles et le rapport d'audit sont en préparation (voir [Avancement](#avancement)).

## Résultats

| Périmètre analysé (exercice 2026) | Volume |
|---|---:|
| Transactions | 50 055 |
| Utilisateurs | 60 |
| Connexions journalisées | 13 313 |

- **215 anomalies détectées sur 215 injectées (100 %)**, sans faux positif
- **17,98 M MAD** de transactions à risque
- **90 anomalies de niveau élevé**, toutes liées aux accès, à la séparation des tâches ou aux doublons de paiement

## Tests de contrôle

| Code | Test | Type de contrôle | Risque couvert | Niveau | Anomalies | Montant à risque (MAD) |
|---|---|---|---|---|---:|---:|
| T1 | Paiements en double | Applicatif | Fraude, perte financière | Élevé | 40 | 575 903 |
| T2 | Transactions hors horaires ou le week-end | Applicatif | Opération non autorisée | Moyen | 60 | 944 853 |
| T3 | Créateur = validateur | ITGC – Accès (ISO 27001 A.5.3) | Absence de séparation des tâches | Élevé | 25 | 319 912 |
| T4 | Transactions saisies après le départ de l'employé | ITGC – Accès (ISO 27001 A.5.18) | Droits d'accès non révoqués | Élevé | 15 | 289 512 |
| T5 | Montants atypiques (z-score > 3) | Applicatif | Fraude | Moyen | 30 | 14 120 840 |
| T6 | Montants juste sous le seuil d'approbation (50 000 MAD) | Applicatif | Contournement du circuit d'approbation | Moyen | 35 | 1 731 958 |
| T7 | Connexion d'un compte désactivé | ITGC – Accès (ISO 27001 A.5.18) | Accès maintenu après le départ | Élevé | 10 | — |

T1 à T4, T6 et T7 sont des requêtes SQL automatisées par une procédure PL/SQL. T5 repose sur une méthode statistique en Python : un montant est jugé atypique lorsqu'il dépasse la moyenne de plus de trois écarts-types.

![Distribution des montants et seuil du test T5](data/t5_distribution.png)

## Démarche

```mermaid
flowchart LR
    A["generate_data.py<br/>données fictives et anomalies injectées"] --> B[("Oracle<br/>utilisateurs, comptes,<br/>transactions, journal_acces")]
    B --> C["run_audit_tests (PL/SQL)<br/>T1-T4, T6, T7"]
    B --> D["outliers_detection.py<br/>T5 (z-score)"]
    C --> E[("Table ANOMALIES")]
    D --> E
    E --> F["Vues de synthèse"]
    F --> G["export_csv.py"]
    G --> H["Tableau de bord Power BI"]
```

**Validation des tests.** Les données sont générées avec une graine aléatoire fixe, et chaque anomalie injectée est enregistrée dans `data/anomalies_injectees.csv`. Le script `export_csv.py` compare ce fichier aux anomalies détectées pour calculer le taux de détection et le nombre de faux positifs de chaque test.

## Structure du dépôt

~~~
audit-analytics/
├── sql/
│   ├── 01_create_tables.sql      schéma de la base
│   ├── 02_audit_tests.sql        requêtes des tests, exécutables une par une
│   └── 03_run_audit_tests.sql    procédure PL/SQL et vues de synthèse
├── python/
│   ├── generate_data.py          génération des données et des anomalies
│   ├── outliers_detection.py     test T5 (z-score)
│   ├── export_csv.py             export pour Power BI et taux de détection
│   └── requirements.txt
└── data/
    ├── anomalies_injectees.csv   fichier de contrôle des anomalies injectées
    └── t5_distribution.png
~~~

## Reproduire le projet

Prérequis : Docker et Python 3.13 (commandes données pour Windows).

1. Démarrer Oracle Database Free :
   ~~~
   docker run -d --name oracle-audit -p 1521:1521 -e ORACLE_PASSWORD=Admin123 -e APP_USER=auditeur -e APP_USER_PASSWORD=Audit123 gvenzl/oracle-free
   ~~~
2. Créer les tables :
   ~~~
   docker cp sql oracle-audit:/tmp/sql
   docker exec -it oracle-audit sqlplus auditeur/Audit123@//localhost/FREEPDB1 @/tmp/sql/01_create_tables.sql
   ~~~
3. Installer les dépendances, générer les données et exécuter le test T5 :
   ~~~
   py -3.13 -m venv venv
   venv\Scripts\activate
   python -m pip install -r python\requirements.txt
   python python\generate_data.py
   python python\outliers_detection.py
   ~~~
4. Exécuter les autres tests et créer les vues :
   ~~~
   docker exec -it oracle-audit sqlplus auditeur/Audit123@//localhost/FREEPDB1 @/tmp/sql/03_run_audit_tests.sql
   ~~~
5. Exporter les résultats pour Power BI :
   ~~~
   python python\export_csv.py
   ~~~

Les identifiants ci-dessus sont ceux d'une base locale de démonstration. Les scripts Python les lisent dans les variables d'environnement `ORACLE_DSN`, `ORACLE_USER` et `ORACLE_PASSWORD` lorsqu'elles sont définies.

Toutes les données sont fictives (bibliothèque Faker) : le projet ne contient aucune donnée réelle ou personnelle.

## Avancement

- [x] Base Oracle et génération des données
- [x] Tests de contrôle T1 à T7 (SQL, PL/SQL, Python)
- [x] Tableau de bord Power BI des anomalies (fichier à publier)
- [ ] Extension aux domaines ITGC « gestion des changements » et « exploitation »
- [ ] Cartographie des risques ITGC (Excel)
- [ ] Matrice risques-contrôles référencée ISO 27001 (Excel)
- [ ] Rapport d'audit et plan d'action priorisé
- [ ] Suivi du plan d'action dans Power BI

## Auteure

Fatima Azzahra Houssat, élève-ingénieure en Ingénierie des Systèmes d'Information et Transformation Digitale à l'ESI Rabat · [LinkedIn](https://www.linkedin.com/in/fatima-azzahra-houssat-361255342/)
