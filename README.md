# Mémo, l'assistant vocal étudiant

Mémo répond à tes questions à voix haute, comprend les reformulations, calcule ta moyenne pondérée et retient les réponses que tu lui apprends.

> Démo en ligne : ajoute ici le lien Vercel une fois le projet déployé.

![Aperçu de Mémo](docs/apercu.png)

## Ce que fait l'application

- **Conversation vocale.** Tu parles, Mémo transcrit, répond et lit sa réponse (dictée et synthèse vocale du navigateur). Tu peux aussi écrire.
- **Mémoire de 161 questions-réponses** livrée dans `data/memoire.json`.
- **Compréhension des reformulations.** « tu vas comment » retrouve « comment tu vas », « bonjours » retrouve « bonjour ».
- **Recherche par le sens et rédaction avec l'API Cohere.** Quand la question n'est pas dans la mémoire, Cohere Rerank cherche les extraits les plus proches, puis Cohere Chat rédige une réponse en s'appuyant dessus (architecture RAG).
- **Apprentissage.** Si Mémo ne sait pas, ou se trompe, tu lui donnes la bonne réponse. Elle est gardée dans ton navigateur et passe avant la mémoire d'origine.
- **Calcul de moyenne** pondérée par coefficients ou crédits, avec mention, validation, simulateur « quelle note me faut-il ? » et relevé téléchargeable.
- **Moyenne à la voix.** « J'ai 15 coef 2 et 11 coef 3, quelle est ma moyenne ? » est calculé directement.
- **Fonctionne sans clé.** Sans clé Cohere, Mémo répond avec sa mémoire locale et demande à apprendre le reste.

## Comment Mémo choisit sa réponse

Chaque question passe par les étapes ci-dessous, de la moins coûteuse à la plus coûteuse. La marge de la conversation indique d'où vient chaque réponse.

```mermaid
flowchart TD
    Q[Question dictée ou écrite] --> G{Des notes et des coefficients ?}
    G -- oui --> CALC[Calcul de la moyenne]
    G -- non --> L[Recherche locale : mots + trigrammes]
    L -- très proche --> MEM[Réponse de la mémoire]
    L -- incertain --> K{Clé Cohere et quota disponibles ?}
    K -- oui --> R[Cohere Rerank sur toute la mémoire]
    R -- score élevé --> MEM
    R -- sinon --> C[Cohere Chat avec les meilleurs extraits]
    C --> IA[Réponse rédigée par l'IA]
    K -- non --> F{Assez proche ?}
    F -- oui --> MEM
    F -- non --> APP[Mémo demande la réponse et la retient]
```

| Étape | Fichier | Rôle |
| --- | --- | --- |
| Calcul | `assistant/grades.py` | Moyenne pondérée, mention, note à obtenir, lecture des notes dans une phrase |
| Recherche locale | `assistant/retrieval.py` | Similarité TF-IDF sur les mots et sur les trigrammes de caractères, correction des fautes de frappe |
| Recherche par le sens | `assistant/cohere_client.py` | Appel à Cohere Rerank (`/v2/rerank`) |
| Rédaction | `assistant/cohere_client.py` | Appel à Cohere Chat (`/v2/chat`) avec les extraits retrouvés |
| Orchestration | `assistant/engine.py` | Ordre des étapes, seuils, repli si l'IA est indisponible |
| API | `main.py` | Routes FastAPI, validation, limite de débit (`dev.py` ajoute les fichiers statiques en local) |
| Interface | `public/` | HTML, CSS et JavaScript sans framework |

## Technologies

Python 3.12, FastAPI, httpx, API Cohere v2 (Rerank et Chat), Web Speech API, pytest, GitHub Actions, Vercel.

## Lancer le projet en local

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn dev:app --reload
```

Ouvre ensuite http://localhost:8000. La documentation interactive de l'API est sur http://localhost:8000/docs.

Pour activer l'IA en local, crée une clé d'essai gratuite sur le tableau de bord Cohere, puis lance :

```bash
COHERE_API_KEY="ta_cle" uvicorn dev:app --reload      # macOS, Linux
$env:COHERE_API_KEY="ta_cle"; uvicorn dev:app --reload  # Windows PowerShell
```

La dictée vocale demande Chrome ou Edge. Sur les autres navigateurs, la saisie au clavier reste disponible.

## Déployer sur Vercel

1. Pousse ce dépôt sur GitHub.
2. Sur Vercel, choisis **Add New > Project** et importe le dépôt. Aucun réglage n'est nécessaire : Vercel détecte FastAPI dans `main.py` et sert le dossier `public/`.
3. Dans **Settings > Environment Variables**, ajoute `COHERE_API_KEY` avec ta clé, puis redéploie.

La clé ne doit jamais être écrite dans le code ni dans le dépôt.

## Variables d'environnement

| Variable | Valeur par défaut | Rôle |
| --- | --- | --- |
| `COHERE_API_KEY` | aucune | Active la recherche par le sens et la rédaction par l'IA |
| `COHERE_CHAT_MODEL` | `command-a-03-2025` | Modèle de rédaction |
| `COHERE_RERANK_MODEL` | `rerank-v3.5` | Modèle de recherche |
| `MEMO_MAX_AI_CALLS_PER_DAY` | `30` | Plafond d'appels Cohere par jour et par instance |
| `MEMO_MAX_REQUESTS_PER_MINUTE` | `12` | Questions autorisées par minute et par adresse IP |

## Tests

```bash
pytest
```

46 tests couvrent la recherche, le calcul de moyenne, le pipeline complet et l'API. Les appels Cohere y sont simulés : la suite tourne sans clé et sans réseau. Elle est lancée à chaque push par GitHub Actions.

## Limites connues

- La clé d'essai Cohere est limitée à environ 1 000 appels par mois et n'autorise pas un usage commercial. Une question qui passe par l'IA consomme un ou deux appels.
- Les compteurs de quota et de débit vivent en mémoire : sur Vercel, ils repartent de zéro quand l'instance redémarre.
- Les réponses apprises restent dans le navigateur de chaque visiteur. C'est voulu : une mémoire partagée et publique pourrait être remplie de n'importe quoi.
- La reconnaissance vocale dépend du navigateur.

## Pistes d'évolution

- Comptes utilisateurs et mémoire apprise synchronisée entre appareils.
- Index d'embeddings pour une mémoire de plusieurs milliers d'entrées.
- Import d'un cours en PDF pour que Mémo réponde à partir de tes propres documents.

## Historique

La première version était un script Python de bureau (Tkinter, reconnaissance vocale, dictionnaire JSON) qui ne répondait qu'aux phrases reconnues mot pour mot. Cette version 2 reprend l'idée et la mémoire d'origine dans une application web testée et déployable.
