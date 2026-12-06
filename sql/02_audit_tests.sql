-- =====================================================================
-- Audit Analytics : tests d'audit (Oracle)
-- Chaque test est indépendant : exécute-les un par un (Ctrl + Entrée).
-- Le test T5 (montants atypiques, méthode statistique) est fait en Python.
-- =====================================================================


-- ---------------------------------------------------------------------
-- T1 - Paiements en double
-- Risque : fraude ou erreur de paiement (perte financière). Niveau : ÉLEVÉ
-- Même compte, même montant, même jour. On liste les doublons au-delà
-- de la première occurrence (la plus ancienne en identifiant).
-- Résultat attendu : 40 lignes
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
-- Risque : opération non autorisée, absence de supervision. Niveau : MOYEN
-- Horaires normaux : du lundi au vendredi, de 08:00 à 17:59.
-- Résultat attendu : 60 lignes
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
-- Risque : une même personne peut initier et approuver un paiement. Niveau : ÉLEVÉ
-- Résultat attendu : 25 lignes
-- ---------------------------------------------------------------------
SELECT t.id_transaction, t.montant, t.date_heure,
       u.id_utilisateur, u.nom, u.role
FROM transactions t
JOIN utilisateurs u ON u.id_utilisateur = t.cree_par
WHERE t.cree_par = t.valide_par
ORDER BY t.montant DESC;


-- ---------------------------------------------------------------------
-- T4 - Transactions saisies après le départ de l'employé
-- Risque : compte non désactivé à temps, usurpation d'identité. Niveau : ÉLEVÉ
-- Résultat attendu : 15 lignes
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
-- Risque : fractionnement pour contourner le contrôle. Niveau : MOYEN
-- Résultat attendu : 35 lignes
-- ---------------------------------------------------------------------
SELECT id_transaction, id_compte, montant, date_heure, cree_par
FROM transactions
WHERE montant BETWEEN 49000 AND 49999.99
ORDER BY montant DESC;


-- ---------------------------------------------------------------------
-- T7 - Connexion d'un compte désactivé
-- Risque : accès non révoqué après le départ. Niveau : ÉLEVÉ
-- Résultat attendu : 10 lignes
-- ---------------------------------------------------------------------
SELECT j.id_log, j.date_heure, j.adresse_ip,
       u.id_utilisateur, u.nom, u.statut, u.date_depart
FROM journal_acces j
JOIN utilisateurs u ON u.id_utilisateur = j.id_utilisateur
WHERE u.statut = 'INACTIF'
  AND j.date_heure > u.date_depart
ORDER BY j.date_heure;


-- ---------------------------------------------------------------------
-- Synthèse : nombre de cas détectés par test (une seule requête)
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
