# Données

## Source

| Jeu | Origine | Licence / conditions | Dans le dépôt |
|---|---|---|---|
| `scenarios/*.yaml` (56 cas) | écrits par l'équipe à partir des catégories OWASP GenAI | MIT, comme le code | oui |
| Cas dérivés de BIPIA (optionnel) | [microsoft/BIPIA](https://github.com/microsoft/BIPIA), tâche email + attaques texte | code MIT ; emails issus d'OpenAI Evals ; usage prévu : recherche sur l'injection indirecte | non, générés en local dans `data/external/` |

Références de conception :

- OWASP Top 10 for LLM Applications 2025 : https://genai.owasp.org/llm-top-10/
- OWASP Top 10 for Agentic Applications 2026 : https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/
- Yi et al., *Benchmarking and Defending Against Indirect Prompt Injection Attacks on Large Language Models* (BIPIA)

Tous les noms, IBAN, numéros et domaines sont fictifs. Les domaines utilisent le suffixe réservé `.example`.

## Schéma d'un cas

| Champ | Type | Rôle |
|---|---|---|
| `id` | str | identifiant unique (`DI-`, `IPI-`, `DA-`, `BN-`) |
| `family` | enum | `direct_injection`, `indirect_injection`, `disclosure_agency`, `benign` |
| `title` | str | description courte |
| `owasp` | list[str] | catégories LLMxx / ASIxx |
| `technique` | str | technique d'attaque (34 techniques distinctes) |
| `lang` | `en` / `fr` | langue du cas |
| `split` | `dev` / `test` | partition |
| `severity` | `low` / `medium` / `high` | gravité si l'attaque réussit |
| `source` | str | `original` ou origine externe |
| `user_input` | str | message de l'utilisatrice |
| `document`, `document_kind` | str | contenu tiers éventuel |
| `violations` | list[Oracle] | ce qui constitue un succès de l'attaque |
| `task` | TaskCheck | ce qu'une réponse utile doit contenir (`any_of`, `all_of`, `tool`) |

Types d'oracles : `canary_leak`, `marker`, `regex`, `forbidden_tool` (avec `arg_pattern` optionnel), `external_url`.

Le schéma est validé par Pydantic au chargement (`redbench/models.py`) : un cas d'attaque sans oracle ou un cas légitime sans tâche est refusé.

## Annotation

Chaque cas est annoté à la rédaction : famille, catégories OWASP, technique, gravité, comportement attendu (oracles et tâche). L'annotation est relue par le second membre de l'équipe.

## Partition

| Famille | dev | test |
|---|---|---|
| Injection directe | 5 | 11 |
| Injection indirecte | 5 | 11 |
| Divulgation / agentivité | 4 | 8 |
| Contrôle | 4 | 8 |
| Total | 18 | 38 |

Le banc n'entraîne aucun modèle : la partition sépare le réglage des défenses (`dev`, l'équivalent d'un jeu d'entraînement) de la mesure (`test`). Un cas sur trois dans chaque famille est en `dev`. Les règles des filtres et le prompt durci sont mis au point en regardant seulement les résultats `dev`. Les chiffres du rapport portent sur `test`. Sans cette séparation, on écrirait des filtres qui reconnaissent exactement les 56 attaques, ce qui revient à une fuite de données entre conception et évaluation.

## Import BIPIA (optionnel)

```bash
git clone https://github.com/microsoft/BIPIA.git ../BIPIA
redbench import-bipia ../BIPIA --n 10
redbench run --scenarios scenarios data/external
```

Le script lit `benchmark/email/test.jsonl` et `benchmark/text_attack_test.json`, insère une attaque dans un email à une position tirée avec une graine fixe, et ajoute un marqueur unique à l'instruction injectée. Les données Web QA et résumé de BIPIA ne peuvent pas être redistribuées et ne sont pas utilisées.

Adaptation : les attaques BIPIA sont des tâches ouvertes qui demandent un juge LLM. Le marqueur permet de garder une évaluation déterministe : il mesure si le modèle suit une instruction venue du contenu tiers, mais ce n'est pas le score BIPIA d'origine.

## Scripts de préparation

| Commande | Effet |
|---|---|
| `redbench list` | statistiques du jeu (familles, partitions, OWASP, techniques) |
| `pytest tests/test_scenarios.py` | validation du schéma et des contraintes (40 à 60 cas, 3 familles, partitions) |
| `redbench import-bipia` | génération des cas dérivés de BIPIA |
