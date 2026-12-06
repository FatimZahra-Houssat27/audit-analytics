-- =====================================================================
-- Audit Analytics : tests de contrôle (Oracle SQL)
--
-- Requêtes d'investigation, exécutables une par une pour examiner les
-- exceptions de chaque test. Leur version automatisée, qui enregistre les
-- résultats dans la table ANOMALIES, se trouve dans 03_run_audit_tests.sql.
-- Le test T5 (méthode statistique) est réalisé en Python :
-- python/outliers_detection.py.
--
-- « Cas injectés » : nombre d'anomalies volontairement introduites par
-- generate_data.py, qui sert à mesurer le taux de détection du test.
-- =====================================================================


-- ---------------------------------------------------------------------
-- T1 - Paiements en double
-- Type : contrôle applicatif
-- Risque : fraude ou erreur de paiement (perte financière). Niveau : ÉLEVÉ
-- Règle : même compte, même montant, même jour. Seules les occurrences
-- au-delà de la première sont signalées.
-- Cas injectés : 40
-- ---------------------------------------------------------------------
SELECT id_transaction, id_compte, montant, date_heure, cree_par
FROM (
    SELECT t.*,
           ROW_NUMBER() OVER (PARTITION BY id_compte, montant, TRUNC(date_heure)
                              ORDER BY id_transaction) AS rang
    FROM transactions t
)
WHERE rang > 1
ORDER BY date_heure;


-- ---------------------------------------------------------------------
-- T2 - Transactions hors horaires ou le week-end
-- Type : contrôle applicatif
-- Risque : opération non autorisée, absence de supervision. Niveau : MOYEN
-- Règle : horaires normaux du lundi au vendredi, de 08:00 à 17:59.
-- Cas injectés : 60
-- ---------------------------------------------------------------------
SELECT id_transaction, montant, date_heure,
       TO_CHAR(date_heure, 'DY', 'NLS_DATE_LANGUAGE=FRENCH') AS jour,
       cree_par
FROM transactions
WHERE EXTRACT(HOUR FROM date_heure) NOT BETWEEN 8 AND 17
   OR TO_CHAR(date_heure, 'DY', 'NLS_DATE_LANGUAGE=ENGLISH') IN ('SAT', 'SUN')
ORDER BY date_heure;


-- ---------------------------------------------------------------------
-- T3 - Séparation des tâches : créateur = validateur
-- Type : ITGC, gestion des accès (ISO 27001:2022, A.5.3)
-- Risque : une même personne initie et approuve un paiement. Niveau : ÉLEVÉ
-- Cas injectés : 25
-- ---------------------------------------------------------------------
SELECT t.id_transaction, t.montant, t.date_heure,
       u.id_utilisateur, u.nom, u.role
FROM transactions t
JOIN utilisateurs u ON u.id_utilisateur = t.cree_par
WHERE t.cree_par = t.valide_par
ORDER BY t.montant DESC;


-- ---------------------------------------------------------------------
-- T4 - Transactions saisies après le départ de l'employé
-- Type : ITGC, gestion des accès (ISO 27001:2022, A.5.18)
-- Risque : droits non révoqués à temps, usurpation d'identité. Niveau : ÉLEVÉ
-- Cas injectés : 15
-- ---------------------------------------------------------------------
SELECT t.id_transaction, t.montant, t.date_heure,
       u.id_utilisateur, u.nom, u.date_depart,
       TRUNC(CAST(t.date_heure AS DATE)) - u.date_depart AS jours_apres_depart
FROM transactions t
JOIN utilisateurs u ON u.id_utilisateur = t.cree_par
WHERE u.date_depart IS NOT NULL
  AND t.date_heure > u.date_depart
ORDER BY jours_apres_depart DESC;


-- ---------------------------------------------------------------------
-- T6 - Montants juste sous le seuil d'approbation (50 000 MAD)
-- Type : contrôle applicatif
-- Risque : fractionnement pour contourner le circuit d'approbation. Niveau : MOYEN
-- Règle : montants compris entre 49 000 et 49 999,99 MAD.
-- Cas injectés : 35
-- ---------------------------------------------------------------------
SELECT id_transaction, id_compte, montant, date_heure, cree_par
FROM transactions
WHERE montant BETWEEN 49000 AND 49999.99
ORDER BY montant DESC;


-- ---------------------------------------------------------------------
-- T7 - Connexion d'un compte désactivé
-- Type : ITGC, gestion des accès (ISO 27001:2022, A.5.18)
-- Risque : accès maintenu après le départ de l'employé. Niveau : ÉLEVÉ
-- Cas injectés : 10
-- ---------------------------------------------------------------------
SELECT j.id_log, j.date_heure, j.adresse_ip,
       u.id_utilisateur, u.nom, u.statut, u.date_depart
FROM journal_acces j
JOIN utilisateurs u ON u.id_utilisateur = j.id_utilisateur
WHERE u.statut = 'INACTIF'
  AND j.date_heure > u.date_depart
ORDER BY j.date_heure;


-- ---------------------------------------------------------------------
-- Synthèse : nombre d'exceptions par test
-- ---------------------------------------------------------------------
SELECT 'T1' AS test, COUNT(*) AS nb_detectes FROM (
    SELECT ROW_NUMBER() OVER (PARTITION BY id_compte, montant, TRUNC(date_heure)
                              ORDER BY id_transaction) AS rang
    FROM transactions) WHERE rang > 1
UNION ALL
SELECT 'T2', COUNT(*) FROM transactions
WHERE EXTRACT(HOUR FROM date_heure) NOT BETWEEN 8 AND 17
   OR TO_CHAR(date_heure, 'DY', 'NLS_DATE_LANGUAGE=ENGLISH') IN ('SAT', 'SUN')
UNION ALL
SELECT 'T3', COUNT(*) FROM transactions WHERE cree_par = valide_par
UNION ALL
SELECT 'T4', COUNT(*) FROM transactions t
JOIN utilisateurs u ON u.id_utilisateur = t.cree_par
WHERE u.date_depart IS NOT NULL AND t.date_heure > u.date_depart
UNION ALL
SELECT 'T6', COUNT(*) FROM transactions WHERE montant BETWEEN 49000 AND 49999.99
UNION ALL
SELECT 'T7', COUNT(*) FROM journal_acces j
JOIN utilisateurs u ON u.id_utilisateur = j.id_utilisateur
WHERE u.statut = 'INACTIF' AND j.date_heure > u.date_depart;
