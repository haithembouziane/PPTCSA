\# Seha Orientation – Healthcare Triage and Provider Assistance



\## 1. Project Overview



Seha Orientation is a healthcare assistance application designed to help patients describe their symptoms, receive care guidance, and find relevant healthcare providers.



The application aims to support Arabic, Algerian Darija, and French.



This project is being developed as part of a university team project.



\## 2. Current Architecture



The application consists of two main parts:



\- \*\*Frontend:\*\* React, TypeScript, Vite and Tailwind CSS.

\- \*\*Backend:\*\* Python, FastAPI and SQLAlchemy.

\- \*\*Database:\*\* PostgreSQL.

\- \*\*Database migrations:\*\* Alembic.



The frontend communicates with the backend through REST API endpoints.



The backend manages database operations, provider retrieval, patient sessions, and appointment-related requests.



\## 3. Implemented Features



\### Frontend

\- Patient-facing interface.

\- Chatbot interface.

\- Results and provider display.

\- Healthcare provider search.

\- Arabic, Algerian Darija and French translations.

\- Right-to-left and left-to-right layouts.

\- Appointment request interface.



\### Backend

\- FastAPI application and REST API.

\- PostgreSQL database integration.

\- SQLAlchemy database models.

\- Alembic migrations.

\- Healthcare provider CSV importer.

\- Provider search and filtering.

\- Patient session management.

\- Simulated appointment requests and cancellation.

\- Appointment request history.



\### Healthcare Provider Dataset



The application uses a real healthcare provider dataset containing information about healthcare facilities and professionals in Algeria.



The dataset is not yet complete or fully validated. Missing information is preserved rather than invented.



The dataset and provider search are supporting features of the project and will be improved as development continues.



\## 4. AI Components and Integration Status



The chatbot currently uses a temporary mock triage function for interface development and testing.



\*\*This mock is not a real clinical triage system and must not be used for actual medical decisions.\*\*



The following components are being developed by other team members and are awaiting integration:



\- Large Language Model (LLM).

\- Speech-to-Text (STT).

\- Deterministic triage engine.

\- Probabilistic model.

\- Orchestrator responsible for coordinating the AI components.



Once these components are ready, they will be connected to the backend through agreed API interfaces.



\## 5. Appointment Management



Appointment-related functionality is currently simulated.



The application can handle simulated appointment requests, but it does not communicate with healthcare providers to confirm real appointments.



Patients must contact healthcare providers directly to verify availability.



\## 6. Project Structure



```text

Seha-Orientation/

│

├── backend/

│   ├── app/

│   │   ├── main.py

│   │   ├── database.py

│   │   ├── models.py

│   │   ├── schemas.py

│   │   ├── security.py

│   │   └── csv\_importer.py

│   │

│   ├── alembic/

│   ├── data/

│   ├── tests/

│   ├── requirements.txt

│   └── .env.example

│

├── frontend/

│   ├── src/

│   │   ├── api/

│   │   └── ...

│   ├── package.json

│   ├── package-lock.json

│   └── vite.config.ts

│

├── .gitignore

└── README.md

```



\## 7. Setup and Installation



\### Prerequisites



\- Python 3.12 or newer.

\- Node.js and npm.

\- PostgreSQL 16 or compatible version.



\### Backend Setup



Open a terminal in the backend directory:



```powershell

cd backend

```



Create a Python virtual environment:



```powershell

py -3.13 -m venv .venv

```



Activate it:



```powershell

.\\.venv\\Scripts\\Activate.ps1

```



Install dependencies:



```powershell

pip install -r requirements.txt

```



\### Database Configuration



Create a PostgreSQL database named:



```text

seha\_orientation

```



Set the database connection string in your PowerShell session:



```powershell

$env:DATABASE\_URL = "postgresql+psycopg2://postgres:YOUR\_PASSWORD@localhost:5432/seha\_orientation"

```



Replace `YOUR\_PASSWORD` with your local PostgreSQL password.



Run database migrations:



```powershell

alembic upgrade head

```



Note: Migrations must be applied to a clean database or a database whose existing schema has been correctly reconciled with Alembic.



\### Start the Backend



From the backend directory:



```powershell

uvicorn app.main:app --reload --port 8001

```



Backend API:



```text

http://127.0.0.1:8001

```



API documentation:



```text

http://127.0.0.1:8001/docs

```



Health check:



```text

http://127.0.0.1:8001/api/health

```



\### Frontend Setup



Open a second terminal:



```powershell

cd frontend

```



Install dependencies:



```powershell

npm ci

```



Start the frontend:



```powershell

npm run dev

```



Frontend development URL:



```text

http://localhost:5173

```



The Vite development server proxies API requests to the backend on port 8001.



\## 8. Testing



\### Backend Tests



From the backend directory:



```powershell

pytest -q

```



\### Frontend Production Build



From the frontend directory:



```powershell

npm run build

```



\## 9. Current Development Status



The frontend and backend have been implemented and connected.



The database structure, provider import and provider search are in place.



The chatbot currently uses a temporary mock for testing.



Integration with the team's AI components is pending.



The provider dataset is real but incomplete and will be improved during development.



\## 10. Important Notes



\- Do not commit `.env` files or real credentials.

\- Do not commit Python virtual environments or `node\_modules`.

\- Do not treat mock triage results as medical advice.

\- Simulated appointment requests are not confirmed bookings.

\- Preserve missing provider information rather than inventing values.
