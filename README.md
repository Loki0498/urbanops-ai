# UrbanOps AI
### Urban Development, Real Estate & Site Operations Intelligence Platform

UrbanOps AI is a Python-based application demonstrating how data analytics, procurement intelligence, document processing, and generative AI can support urban development and site operations.

The application brings together operational data, vendor quotations, procurement analysis, and AI-assisted management insights in an interactive dashboard.


## Application Preview

The AI assistant and document screenshots show an earlier version. The current pages also show a pass or fail banner and a list of unread lines.

![UrbanOps AI Dashboard](urbanops-dashboard.png)

### Procurement Insights

![UrbanOps AI Procurement Insights](urbanops-procurement-insights.png)

### Document Intelligence — Overview

![UrbanOps AI Document Intelligence Overview](urbanops-document-intelligence-overview.png)

### Document Intelligence — Extraction Details

![UrbanOps AI Document Intelligence Details](urbanops-document-intelligence-details.png)

### Gemini-Powered Procurement AI Assistant

![UrbanOps AI Assistant Response](urbanops-ai-assistant-response.png)

### AI Response Verification

![UrbanOps AI Assistant Verification](urbanops-ai-assistant-verification.png)


## Key Features

### 1. Project Management
- Register and manage development projects.
- Track project budgets, timelines, and status.
- View project records and summary metrics.

### 2. Site Operations
- Register project sites and assign site managers.
- Record site activities and workforce information.
- Monitor planned versus actual progress.
- Track reported delays and operational observations.

### 3. Vendor & Procurement Management
- Maintain vendor records and rating verification statuses.
- Create and manage Requests for Quotations (RFQs).
- Record and compare vendor quotations.
- Analyse quotation prices, delivery periods, and payment terms.

### 4. Procurement Intelligence
- Calculate weighted vendor comparison scores.
- Compare price, delivery time, and vendor ratings.
- Apply verification safeguards before generating recommendations.
- Support synthetic demonstration data without presenting it as verified real-world information.

### 5. Document Intelligence
- Upload and extract text from PDF documents.
- Extract vendor quotation information.
- Identify potential procurement risks and review items.
- Generate management decision reports in PDF format.

### 6. AI Procurement Assistant
- Uses Google's Gemini API to generate procurement analysis.
- Retrieves relevant RFQ and quotation information from the application database.
- Provides source-referenced responses.
- Includes quotation reference, structured fact, narrative, and numerical validation checks.

## Technology Stack

- **Programming:** Python
- **User Interface:** Streamlit
- **Data Processing:** Pandas
- **Visualisation:** Plotly
- **Database:** SQLite
- **Generative AI:** Google Gemini API (`google-genai`)
- **PDF Processing:** pypdf
- **PDF Report Generation:** ReportLab
- **Testing:** pytest
- **Development Tools:** Visual Studio Code, Git

## Project Structure

```text
urbanops-ai/
├── app.py                       # Streamlit pages
├── modules/
│   ├── ai_assistant.py          # Gemini prompt and request
│   ├── analysis.py              # Ranking, RFQ insights, site progress
│   ├── document_processing.py   # Safe PDF reading and project fields
│   ├── payment_terms.py         # Payment-term comparison
│   ├── pdf_extraction.py        # Vendor quotations from PDF text
│   ├── procurement_data.py      # Records given to the AI assistant
│   ├── procurement_risk.py      # Risk flags and score
│   ├── reports.py               # PDF reports
│   └── verification.py          # Checks of AI answers against records
├── utils/
│   ├── database.py              # Schema, upgrades and value rules
│   ├── records.py               # Reads and writes
│   └── sample_data.py           # Fictional demo records
├── tests/                       # Automated tests
├── Reports/                     # Fictional PDF to try in Document Intelligence
├── ai_assistant_demo.py         # Developer test page for Gemini
├── gemini_connection_demo.py    # Developer connection check
├── .streamlit/config.toml       # Local access only, 25 MB upload limit
├── .github/workflows/tests.yml
├── ruff.toml
├── requirements.txt
└── requirements-dev.txt
```

The SQLite database and API secrets are maintained locally and are not included in the public repository.

## Setup Instructions

### 1. Clone the repository

```bash
git clone https://github.com/Loki0498/urbanops-ai.git
cd urbanops-ai
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install application dependencies

```bash
python -m pip install -r requirements.txt
```

For development and testing:

```bash
python -m pip install -r requirements-dev.txt
```

### 5. Configure the Gemini API key

Create a `.streamlit` folder in the project root and create `secrets.toml` inside it.

Add:

```toml
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
```

Keep this file private. Never upload API keys to GitHub.

### 6. Initialise the database

```bash
python -m utils.database
```

### 7. Load demonstration data

```bash
python -m utils.sample_data
```

### 8. Run the application

```bash
streamlit run app.py
```

For a portfolio walkthrough, load the fictional sample data from step 7 first. Keep the Gemini API key configured to use the live Procurement AI Assistant. Other database-backed screens can be explored without a Gemini key.

- **Procurement Recommendation:** two of the three sample vendors have unverified ratings on purpose, so tick **Use Synthetic Demo Mode** to see a ranking.
- **Document Intelligence:** upload `Reports/urbanops_sample_project_procurement_report.pdf`, a fictional document with a quotation table.

### 9. Run automated tests

```bash
python -m pytest -q
```

Run the static checks with `ruff check .`

Every test uses its own temporary database and a fake Gemini, so the tests need no API key and never touch your local data. GitHub Actions runs everything on Python 3.11, 3.12 and 3.14 on Linux and on Python 3.14 on Windows, and also starts the real Streamlit server.

## Sample Data & Demonstration

The application includes fictional project, site, vendor, RFQ, and quotation records to demonstrate its features.

All sample organisations, individuals, ratings, and transactions are illustrative and should not be interpreted as verified real-world information.

## Current Project Status

UrbanOps AI is a portfolio-stage MVP. Automated tests cover the database, every page, the main forms, PDF reading, risk rules, ranking and the checks on AI answers.

### Known limitations

- **AI checks:** they compare rankings, "cheaper than" style comparisons, amounts, delivery periods, payment terms, ratings and quotation references with the records. They are not a full fact checker, so an answer that passes can still contain a wrong statement in wording they do not recognise, for example "A beats B on price".
- **PDF reading:** only rupee amounts and delivery periods in days or weeks are read, under a heading such as "Vendor Quotations". Unclear rows are listed for manual review. Scanned pages are not read, because there is no OCR.
- **Risk score:** it adds up review flags for every vendor, so documents with more vendors tend to score higher. It is not a probability of loss.
- **Access:** there is no login and no user roles. `.streamlit/config.toml` therefore lets only your own computer open the app. Do not put it on a public server with real data.
- **Records:** projects, sites, RFQs and activity logs cannot be edited in the app. Quotations can be removed and entered again.

The application is not a production procurement approval system. Management decisions require independent review of source documents, vendor credentials, commercial terms, and contractual requirements.

## Author

Developed as an independent AI and business operations portfolio project.

**Focus Areas:** AI-enabled operations, procurement analytics, business intelligence, document intelligence, and workflow automation.
