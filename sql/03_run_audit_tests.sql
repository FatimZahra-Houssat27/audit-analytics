-- =====================================================================
-- Audit Analytics : automatisation des tests de contrôle (PL/SQL)
--
-- 1. run_audit_tests : exécute T1, T2, T3, T4, T6 et T7 et enregistre
--    chaque exception dans la table ANOMALIES. Les résultats de T5,
--    produits par python/outliers_detection.py, sont conservés.
-- 2. v_anomalies_detail : anomalies enrichies (montant, utilisateur,
--    famille de risque).
-- 3. v_synthese_anomalies : nombre d'anomalies et montant à risque par
--    test, utilisée par le tableau de bord Power BI.
--
-- Exécution (SQL*Plus ou SQL Developer) : @sql/03_run_audit_tests.sql
-- =====================================================================

CREATE OR REPLACE PROCEDURE run_audit_tests AS
    v_nb    PLS_INTEGER;
    v_total PLS_INTEGER := 0;
BEGIN
    -- Les tests SQL sont rejoués à chaque exécution ; T5 est géré par Python
    DELETE FROM anomalies WHERE code_test <> 'T5';

    -- T1 : paiements en double (même compte, même montant, même jour)
    INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque)
    SELECT 'T1', id_transaction, cree_par,
           'Paiement en double : compte ' || id_compte || ', ' || TO_CHAR(montant) || ' MAD le '
           || TO_CHAR(date_heure, 'DD/MM/YYYY'),
           'ELEVE'
    FROM (
        SELECT t.*,
               ROW_NUMBER() OVER (PARTITION BY id_compte, montant, TRUNC(date_heure)
                                  ORDER BY id_transaction) AS rang
        FROM transactions t
    )
    WHERE rang > 1;
    v_nb := SQL%ROWCOUNT; v_total := v_total + v_nb; DBMS_OUTPUT.PUT_LINE('T1 : ' || v_nb || ' anomalie(s)');

    -- T2 : transactions hors horaires ou le week-end
    INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque)
    SELECT 'T2', id_transaction, cree_par,
           'Transaction hors horaires : '
           || TO_CHAR(date_heure, 'Day DD/MM/YYYY HH24:MI', 'NLS_DATE_LANGUAGE=FRENCH'),
           'MOYEN'
    FROM transactions
    WHERE EXTRACT(HOUR FROM date_heure) NOT BETWEEN 8 AND 17
       OR TO_CHAR(date_heure, 'DY', 'NLS_DATE_LANGUAGE=ENGLISH') IN ('SAT', 'SUN');
    v_nb := SQL%ROWCOUNT; v_total := v_total + v_nb; DBMS_OUTPUT.PUT_LINE('T2 : ' || v_nb || ' anomalie(s)');

    -- T3 : séparation des tâches (créateur = validateur)
    INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque)
    SELECT 'T3', id_transaction, cree_par,
           'Transaction créée et validée par le même utilisateur (' || cree_par || ')',
           'ELEVE'
    FROM transactions
    WHERE cree_par = valide_par;
    v_nb := SQL%ROWCOUNT; v_total := v_total + v_nb; DBMS_OUTPUT.PUT_LINE('T3 : ' || v_nb || ' anomalie(s)');

    -- T4 : transaction saisie après le départ de l'employé
    INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque)
    SELECT 'T4', t.id_transaction, t.cree_par,
           'Saisie par ' || u.nom || ' après son départ le ' || TO_CHAR(u.date_depart, 'DD/MM/YYYY'),
           'ELEVE'
    FROM transactions t
    JOIN utilisateurs u ON u.id_utilisateur = t.cree_par
    WHERE u.date_depart IS NOT NULL
      AND t.date_heure > u.date_depart;
    v_nb := SQL%ROWCOUNT; v_total := v_total + v_nb; DBMS_OUTPUT.PUT_LINE('T4 : ' || v_nb || ' anomalie(s)');

    -- T6 : montant juste sous le seuil d'approbation de 50 000 MAD
    INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque)
    SELECT 'T6', id_transaction, cree_par,
           'Montant de ' || TO_CHAR(montant) || ' MAD juste sous le seuil de 50 000 MAD',
           'MOYEN'
    FROM transactions
    WHERE montant BETWEEN 49000 AND 49999.99;
    v_nb := SQL%ROWCOUNT; v_total := v_total + v_nb; DBMS_OUTPUT.PUT_LINE('T6 : ' || v_nb || ' anomalie(s)');

    -- T7 : connexion d'un compte désactivé
    INSERT INTO anomalies (code_test, id_transaction, id_utilisateur, description, niveau_risque)
    SELECT 'T7', NULL, j.id_utilisateur,
           'Connexion de ' || u.nom || ' (compte inactif depuis le '
           || TO_CHAR(u.date_depart, 'DD/MM/YYYY') || ') le '
           || TO_CHAR(j.date_heure, 'DD/MM/YYYY HH24:MI') || ' depuis ' || j.adresse_ip,
           'ELEVE'
    FROM journal_acces j
    JOIN utilisateurs u ON u.id_utilisateur = j.id_utilisateur
    WHERE u.statut = 'INACTIF'
      AND j.date_heure > u.date_depart;
    v_nb := SQL%ROWCOUNT; v_total := v_total + v_nb; DBMS_OUTPUT.PUT_LINE('T7 : ' || v_nb || ' anomalie(s)');

    COMMIT;
    DBMS_OUTPUT.PUT_LINE('Total tests SQL : ' || v_total || ' anomalie(s) enregistrée(s)');
EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK;
        DBMS_OUTPUT.PUT_LINE('Erreur : ' || SQLERRM);
        RAISE;
END run_audit_tests;
/


-- Vue détaillée : chaque anomalie avec son montant et l'utilisateur concerné
CREATE OR REPLACE VIEW v_anomalies_detail AS
SELECT a.id_anomalie,
       a.code_test,
       CASE a.code_test
            WHEN 'T1' THEN 'Paiements en double'
            WHEN 'T2' THEN 'Hors horaires / week-end'
            WHEN 'T3' THEN 'Séparation des tâches'
            WHEN 'T4' THEN 'Saisie après départ'
            WHEN 'T5' THEN 'Montants atypiques'
            WHEN 'T6' THEN 'Montants sous le seuil'
            WHEN 'T7' THEN 'Connexion compte inactif'
       END AS libelle_test,
       CASE WHEN a.code_test IN ('T4', 'T7') THEN 'Gestion des accès'
            WHEN a.code_test IN ('T3', 'T6') THEN 'Contournement des contrôles'
            ELSE 'Fraude ou erreur de paiement'
       END AS famille_risque,
       a.niveau_risque,
       a.id_transaction,
       t.montant,
       t.date_heure AS date_transaction,
       a.id_utilisateur,
       u.nom AS nom_utilisateur,
       a.description,
       a.date_detection
FROM anomalies a
LEFT JOIN transactions t ON t.id_transaction = a.id_transaction
LEFT JOIN utilisateurs u ON u.id_utilisateur = a.id_utilisateur;


-- Vue de synthèse : une ligne par test (alimentera Power BI)
CREATE OR REPLACE VIEW v_synthese_anomalies AS
SELECT code_test,
       libelle_test,
       famille_risque,
       niveau_risque,
       COUNT(*)                 AS nb_anomalies,
       NVL(SUM(montant), 0)     AS montant_a_risque
FROM v_anomalies_detail
GROUP BY code_test, libelle_test, famille_risque, niveau_risque;


-- Exécution et contrôle
-- Avec un client qui ne reconnaît pas EXEC (DBeaver, par exemple) :
-- BEGIN run_audit_tests; END;
SET SERVEROUTPUT ON;
EXEC run_audit_tests;

SELECT * FROM v_synthese_anomalies ORDER BY code_test;
