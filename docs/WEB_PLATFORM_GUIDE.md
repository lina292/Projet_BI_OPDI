# Guide de la plateforme web — AirAnalytics / OPDI – Aviation Intelligence

## 1. Architecture de la plateforme

La plateforme web **AirAnalytics / OPDI – Aviation Intelligence** s'appuie directement sur les livrables existants du projet (`data/warehouse/airline_warehouse.duckdb`, `ml/data/`, `ml/results/`, `power_bi/projet_powerbi (1) (1).pbix`) sans modifier les pipelines ETL, dbt, Airflow, les modèles ML ni le fichier `.pbix`.

- **Backend (`backend/`)** : API REST Python / FastAPI connectée en lecture seule à DuckDB et aux artefacts Machine Learning, avec authentification JWT et contrôle d'accès par rôle (RBAC) stocké dans une base SQLite séparée (`backend/auth.db`).
  - `backend/main.py` : endpoints REST protégés par rôle et service du build frontend.
  - `backend/auth.py` & `backend/services/auth_service.py` : hachage `scrypt`, jetons JWT avec expiration, isolation par rôle et création sécurisée du premier administrateur (`backend/create_admin.py` ou formulaire initial).
  - `backend/services/bi_service.py` : KPI globaux et miroirs DuckDB pour les cinq pages du rapport.
  - `backend/services/role_space_service.py` : espaces isolés **Responsable d'aéroport** (`airport_code`) et **Responsable de compagnie aérienne** (`operator_code`).
  - `backend/services/powerbi_service.py` : inspection en lecture seule du `.pbix`, URL d'incorporation sécurisée et génération de jeton Power BI Embedded API (Service Principal Azure AD).
  - `backend/services/ml_service.py` : lecture des résultats Isolation Forest et Ridge Regression.
  - `backend/services/assistant_service.py` : assistant IA contrôlé (routeur d'intentions paramétré sans SQL libre, mode local par défaut ou LLM externe OpenAI / Gemini / Ollama).
- **Frontend (`frontend/`)** : Application React + Vite (Light Mode : `#F7F8FA`, `#FFFFFF`, `#7B1E2B`, `#922B3E`, police Open Sans) avec barre latérale dynamique selon le rôle.

---

## 2. Authentification et gestion des 4 rôles

| Rôle | Identifiant technique | Accès autorisés et vérifiés côté backend |
| :--- | :--- | :--- |
| **Visiteur** | `visiteur` (ou non connecté) | Accès direct aux 5 pages principales : `Accueil`, `Analyse BI`, `Assistant IA`, `Anticipation des perturbations`, `À propos`. Accès refusé (`401`/`403`) à `Administration`, `Espace Aéroport`, `Espace Compagnie` et `/api/powerbi/embed-token`. |
| **Administrateur** | `admin` | Gestion des utilisateurs et rôles (`Administration`), supervision système, génération de jeton Power BI Embedded, prévisualisation des espaces Aéroport/Compagnie, et les 5 pages principales. |
| **Responsable d'aéroport** | `responsable_aeroport` | `Espace Aéroport` strictement isolé sur son `airport_code`, `Assistant IA` restreint à son aéroport, et les 5 pages publiques. Refus `403` sur tout autre aéroport, espace compagnie ou administration. |
| **Responsable de compagnie** | `responsable_compagnie` | `Espace Compagnie` strictement isolé sur son `operator_code`, `Assistant IA` restreint à son opérateur, et les 5 pages publiques. Refus `403` sur toute autre compagnie, espace aéroport ou administration. |

### Procédure sécurisée de création du premier administrateur
Aucun mot de passe n'est codé en dur dans le code source :
- **Via le navigateur (au premier démarrage lorsque `auth.db` est vide) :** cliquer sur **Se connecter** → remplir le formulaire *Initialisation du premier administrateur* (verrouillé automatiquement dès qu'un premier compte existe).
- **Via le terminal (CLI) :**
  ```powershell
  cd C:\Users\dell\OneDrive\Desktop\Projet_BI
  .\.venv\Scripts\python -m backend.create_admin
  ```

---

## 3. Commandes d'installation et de lancement (Windows PowerShell)

### Installation des dépendances
```powershell
cd C:\Users\dell\OneDrive\Desktop\Projet_BI
.\.venv\Scripts\python -m pip install -r requirements.txt

cd frontend
npm.cmd install
```

### Option A — Mode développement (Backend + Frontend séparés)

**Terminal 1 — Backend FastAPI (port 8000) :**
```powershell
cd C:\Users\dell\OneDrive\Desktop\Projet_BI
.\.venv\Scripts\python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend React Vite (port 5173) :**
```powershell
cd C:\Users\dell\OneDrive\Desktop\Projet_BI\frontend
npm.cmd run dev
```
Accès web : `http://localhost:5173`

### Option B — Mode unifié (Backend FastAPI servant le build React)

```powershell
cd C:\Users\dell\OneDrive\Desktop\Projet_BI\frontend
npm.cmd run build
cd ..
.\.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Accès web : `http://127.0.0.1:8000`

### Option C — Conteneurisation Docker (sur un poste disposant de Docker)

```powershell
# Copier .env.example vers .env et renseigner JWT_SECRET (et vos clés optionnelles)
docker compose up --build
```
- Frontend Nginx : `http://localhost:8080` (proxy `/api` vers le conteneur `backend:8000`)
- Backend FastAPI direct : `http://localhost:8000/docs`

---

## 4. Configuration optionnelle (`.env`)

### Power BI Service (Analyse BI)
Sans configuration, le mode miroir DuckDB reste actif par défaut. Pour activer le véritable rapport Power BI interactif :
1. Publier `power_bi/projet_powerbi (1) (1).pbix` sur votre espace de travail Power BI Service.
2. **Option URL portail :** renseigner `POWERBI_EMBED_URL=...` (jamais *Publier sur le web* pour un rapport privé).
3. **Option Power BI Embedded API (Service Principal Microsoft Entra ID) :** renseigner `POWERBI_TENANT_ID`, `POWERBI_CLIENT_ID`, `POWERBI_CLIENT_SECRET`, `POWERBI_WORKSPACE_ID` et `POWERBI_REPORT_ID`.

### Assistant IA (LLM externe)
Sans clé API, le moteur analytique local relié à DuckDB et ML fonctionne par défaut. Pour activer un LLM externe (alimenté exclusivement par les données extraites, sans SQL libre) :
- `LLM_PROVIDER=openai` + `OPENAI_API_KEY=...` + `OPENAI_MODEL=gpt-4o-mini`
- `LLM_PROVIDER=gemini` + `GEMINI_API_KEY=...` + `GEMINI_MODEL=gemini-2.5-flash`
- `LLM_PROVIDER=ollama` + `OLLAMA_BASE_URL=http://localhost:11434` + `OLLAMA_MODEL=llama3.1`

---

## 5. Tests et CI/CD

```powershell
# Suite complète locale (ETL, qualité, DWH, Auth/RBAC, API web)
cd C:\Users\dell\OneDrive\Desktop\Projet_BI
.\.venv\Scripts\python -m pytest tests/ -v

# Build frontend
cd frontend
npm.cmd run build
```
Le workflow GitHub Actions [ci.yml](file:///C:/Users/dell/OneDrive/Desktop/Projet_BI/.github/workflows/ci.yml) exécute automatiquement la compilation Python, les tests CI et le build React à chaque `push` ou `pull_request`.
