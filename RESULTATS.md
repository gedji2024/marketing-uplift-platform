# Résultats : Marketing propensity and uplift platform

Projet personnel réalisé avec l'aide de l'IA, sur données publiques. Ce n'est ni de la production ni un travail pour un employeur. Tous les chiffres viennent d'exécutions réelles du 28 décembre 2026.

## L'essentiel

- L'uplift « femmes » fait mieux que le hasard, **mais aucun gain n'est démontré face à la propension seule**. Le critère (b) du protocole n'est pas atteint.
- La régression logistique **bat** XGBoost sur les mois futurs. Le découpage au hasard disait le contraire.
- Deux modèles sur trois ont été **refusés** par le contrôle de promotion écrit d'avance.
- Quatre arrêts brutaux dans Kafka : 0 événement perdu, 0 décision en double.
- Relance complète depuis un clone vierge, sur la même machine : 81 chiffres comparés, 81 identiques, 22 tests réussis, 4 min 52 s (paquets Python déjà en cache).

## 1. Test A/B (Hillstrom, 64 000 clients)

Groupes conformes au tirage au hasard : tailles p = 0,90 ; plus grand écart de caractéristiques 0,012 écart-type (limite 0,10) ; test global p = 0,87.

| Courriel | Mesure | Sans courriel | Effet | IC 95 % | Plus petit effet détectable (80 %) |
|---|---|---|---|---|---|
| Hommes | Visite (points) | 10,62 | +7,66 | 7,00 à 8,32 | 0,84 |
| Hommes | Achat (points) | 0,57 | +0,68 | 0,50 à 0,86 | 0,20 |
| Hommes | Dépense par client | 0,65 $ | +0,77 $ | 0,49 à 1,05 | 0,31 $ |
| Femmes | Visite (points) | 10,62 | +4,52 | 3,89 à 5,16 | 0,84 |
| Femmes | Achat (points) | 0,57 | +0,31 | 0,15 à 0,47 | 0,20 |
| Femmes | Dépense par client | 0,65 $ | +0,42 $ | 0,17 à 0,68 | 0,31 $ |

Les six effets restent significatifs après correction de Holm. L'ajustement sur les caractéristiques réduit l'erreur type de 1,5 % au plus : il n'apporte presque rien ici.

## 2. Propension (UCI Bank, 41 188 appels)

Entraînement : mai 2008 à avril 2009 (30 430 appels). Validation : mai 2009 (5 794). Test : juin 2009 à novembre 2010 (4 964).
Taux de souscription : 6,3 %, 9,0 %, puis 44,5 %.

| Découpage | Modèle | AUC | IC 95 % | Erreur de calibration |
|---|---|---|---|---|
| Mois futurs | Logistique | 0,667 | 0,652 à 0,681 | 0,288 |
| Mois futurs | XGBoost | 0,644 | 0,629 à 0,658 | 0,279 |
| Au hasard | Logistique | 0,788 | 0,770 à 0,806 | 0,010 |
| Au hasard | XGBoost | 0,800 | 0,783 à 0,818 | 0,009 |

- XGBoost moins logistique : -0,023 (IC -0,031 à -0,013) sur les mois futurs ; +0,013 (IC 0,003 à 0,021) au hasard.
- Contrôle : **refusé**, erreur de calibration 0,288 pour une limite de 0,05.
- Fuite mesurée : avec la durée d'appel, l'AUC de XGBoost passe de 0,644 à 0,722. Le contrôle refuse ce modèle.

## 3. Uplift (test : 40 % des clients)

| Courriel | Modèle choisi en validation croisée | Qini | IC 95 % | Écart avec la propension | Promotion |
|---|---|---|---|---|---|
| Femmes | T-learner logistique | 0,0067 | 0,0037 à 0,0097 | 0,0000 (-0,0030 à 0,0033) | Oui |
| Hommes | S-learner XGBoost | 0,0024 | -0,0005 à 0,0057 | -0,0008 (-0,0022 à 0,0005) | **Refusée** |

Pour les hommes, deux autres méthodes ont un intervalle au-dessus de zéro sur le test (T et X avec XGBoost). Le protocole interdit de les choisir après coup.

## 4. Décision, courriel « femmes »

Valeur **supposée** de 2,00 par visite supplémentaire. Valeur nette par client :

| Coût supposé | Contactés | Uplift | Tout le monde | Propension, même taux | Hasard, même taux | Uplift moins tout le monde (IC 95 %) |
|---|---|---|---|---|---|---|
| 0,002 | 89 % | 0,090 | 0,094 | 0,092 | 0,084 | -0,004 (-0,012 à 0,004) |
| 0,02 | 82 % | 0,074 | 0,076 | 0,072 | 0,062 | -0,002 (-0,011 à 0,008) |
| 0,06 | 54 % | 0,049 | 0,036 | 0,038 | 0,019 | 0,013 (-0,002 à 0,026) |
| 0,10 | 50 % | 0,022 | -0,004 | 0,015 | -0,002 | 0,026 (0,012 à 0,040) |
| 0,14 | 37 % | -0,004 | -0,044 | 0,003 | -0,016 | 0,040 (0,024 à 0,057) |
| 0,20 | 0 % | 0,000 | -0,104 | 0,000 | 0,000 | 0,104 (0,084 à 0,125) |

- Coût de base 0,10 : mieux que contacter tout le monde et mieux que le hasard. Pas de différence démontrée avec la propension (+0,007, IC -0,005 à 0,017).
- À 0,06, l'uplift dépasse la propension (IC 0,001 à 0,020). C'est un seul coût sur six, sans correction : indice faible.
- À 0,14, la valeur de l'uplift est légèrement négative (IC -0,017 à 0,010) : le modèle surestime l'effet de ses meilleurs clients (8,3 points prévus, 6,9 observés).
- À 0,20, le modèle ne contacte personne.

## 5. Flux Kafka (un courtier, une machine)

| Essai | Événements | Livraisons | Relivrés | Perdus | Décisions en double |
|---|---|---|---|---|---|
| Sans panne | 6 000 | 6 000 | 0 | 0 | 0 |
| 3 arrêts brutaux du consommateur, 1 du courtier | 6 000 | 6 300 | 300 | 0 | 0 |

- Latence à 300 événements/s, consommateur déjà démarré : p50 36 ms, p95 66 ms, p99 445 ms. Elle varie d'une exécution à l'autre.
- Si tout démarre ensemble, le p95 monte à 4,7 s, à cause du démarrage de Python.
- Scores du flux et scores calculés par lot : écart maximal de 2 × 10⁻¹⁶.

## 6. Airflow : panne provoquée et reprise

La tâche `uplift` échoue deux fois, puis trois tâches sont bloquées. Après correction et reprise : `ingest`, `dbt_build`, `ab_test` et `propensity` ne sont **pas** relancées ; `uplift`, `stream`, `drift` et `report` le sont. État final : succès.

## 7. Dérive

- Banque : 12 variables sur 18 en alerte, PSI du score de 1,39.
- Exploratoire, essayé après l'échec : une recalibration mensuelle ramène l'erreur de calibration de 0,295 à 0,040 (4 249 appels). À confirmer sur de nouvelles données.
- Contrôle négatif : aucune alerte sur les données découpées au hasard (PSI maximal 0,001).

## Outils

- **Utilisés :** Python, SQL, dbt-core avec DuckDB, Airflow, XGBoost, scikit-learn, MLflow, Kafka, SQLite, pytest. scikit-uplift sert seulement à vérifier ma courbe d'uplift dans un test.
- **Abandonnés :** Feast (aucun problème à résoudre avec une seule photo des données). Docker (absent du bac à sable ; Kafka tourne en binaire natif).
- **Non retenus dès le départ :** PostgreSQL, Redpanda, Dagster, Criteo Uplift (licence non commerciale, variables anonymes).

## Écarts au protocole et défauts corrigés

Tout est daté dans `PROTOCOL.md`. Le modèle bancaire enregistré n'était d'abord pas la version calibrée : corrigé, métriques inchangées. La mesure de latence a été refaite, consommateur démarré. L'évaluation de test a été relancée plusieurs fois pendant la mise au point, sans changer de modèle, de découpage ni de critère.

Ordre des étapes, d'après l'historique git local (non publié) :

```
fbe6044 15:31:03 UTC Protocol and config, before any model or test evaluation
d2adaf5 15:33:39 UTC dbt layers and model code, before first evaluation
```

La première évaluation a eu lieu après ces deux étapes.

## Commandes

```bash
./run_all.sh                # tout, avec Airflow, panne et reprise
./run_all.sh --no-airflow   # mêmes étapes sans Airflow
```

## Environnement

Ubuntu 26.04, Intel Xeon 2,90 GHz, 4 cœurs, 8 Go de mémoire, sans processeur graphique. Python 3.12.15. Environ 2 Go de disque.

Versions : dbt-core 1.12.8, dbt-duckdb 1.12.0, Airflow 3.4.1, Kafka 4.2.2 (Java 21), numpy 2.5.5, pandas 3.1.2, scikit-learn 1.10.0, xgboost 3.5.0, mlflow 3.19.0, duckdb 2.0.1, confluent-kafka 2.16.2, scikit-uplift 0.8.0. Graine : 20261228. Versions complètes : `requirements/ml.lock.txt`.

## Données et licences

- [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing) : CC BY 4.0.
- [MineThatData, Kevin Hillstrom, 2008](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) : publié avec invitation à analyser, **sans licence formelle**. Le fichier est téléchargé à l'exécution et n'est pas dans le zip.
