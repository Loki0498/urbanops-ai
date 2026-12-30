# UrbanOps AI
### Urban Development, Real Estate & Site Operations Intelligence Platform

UrbanOps AI is a Python-based application demonstrating how data analytics, procurement intelligence, document processing, and generative AI can support urban development and site operations.

The application brings together operational data, vendor quotations, procurement analysis, and AI-assisted management insights in an interactive dashboard.


## Application Preview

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
├── modules/
│   ├── ai_assistant.py
│   ├── procurement_data.py
│   └── verification.py
├── utils/
│   ├── database.py
│   └── sample_data.py
├── tests/
│   ├── test_ai_verification.py
│   └── test_verification.py
├── .github/
│   └── workflows/
│       └── tests.yml
├── .gitignore
├── README.md
├── app.py
├── requirements.txt
├── requirements-dev.txt
└── test_database_context.py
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

Generated PDF reports are created from the app's report controls. The `Reports/` folder is not required to launch the application.

### 9. Run automated tests

```bash
python -m pytest -q
```

The AI verification regression tests are in `tests/test_ai_verification.py` and `tests/test_verification.py`. Database tests in `test_database_context.py` use an isolated temporary database, so they do not read or modify your local application database. The GitHub Actions workflow runs compilation, database setup, sample-data loading, and the test suite on Python 3.11 and 3.12.

## Sample Data & Demonstration

The application includes fictional project, site, vendor, RFQ, and quotation records to demonstrate its features.

All sample organisations, individuals, ratings, and transactions are illustrative and should not be interpreted as verified real-world information.

## Current Project Status

UrbanOps AI is a portfolio-stage MVP. Its core project, site, procurement, document intelligence, and AI-assisted analysis workflows have been implemented. Automated regression tests cover selected database, document extraction, payment-term, and AI-verification behaviours; the full application has not been independently validated end to end in every environment.

The AI verification features use structured and heuristic checks. Narrative ranking checks only verify supported claims that can be linked to one vendor in the same sentence. These checks are not a full natural-language fact checker and do not guarantee that every AI-generated statement is correct.

The application is not a production procurement approval system. Management decisions require independent review of source documents, vendor credentials, commercial terms, and contractual requirements.

## Author

Developed as an independent AI and business operations portfolio project.

**Focus Areas:** AI-enabled operations, procurement analytics, business intelligence, document intelligence, and workflow automation.