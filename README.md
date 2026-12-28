# UrbanOps AI
### Urban Development, Real Estate & Site Operations Intelligence Platform

UrbanOps AI is a Python-based application designed to demonstrate how data analytics, procurement intelligence, document processing, and generative AI can support urban development and site operations.

The project brings together operational data, vendor quotations, procurement analysis, and AI-assisted management insights in one interactive dashboard.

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
- **Data Processing:** Pandas, NumPy
- **Visualisation:** Plotly
- **Database:** SQLite
- **Database Toolkit:** SQLAlchemy
- **Generative AI:** Google Gemini API (`google-genai`)
- **PDF Processing:** pypdf
- **PDF Report Generation:** ReportLab
- **Development Tools:** Visual Studio Code, Git

## Project Structure

```text
urbanops-ai/
├── .streamlit/
│   └── secrets.toml
├── data/
├── database/
├── modules/
│   ├── ai_assistant.py
│   └── procurement_data.py
├── Reports/
├── sample_documents/
├── tests/
├── utils/
│   └── database.py
├── .gitignore
├── app.py
├── requirements.txt
└── README.md
```

## Setup Instructions

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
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

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure the Gemini API key

Create a file named `.streamlit/secrets.toml` and add:

```toml
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
```

Keep this file private. Never upload API keys or secrets to GitHub.

### 6. Run the application

```bash
streamlit run app.py
```

## Sample Data & Demonstration

The application includes fictional project, site, vendor, RFQ, and quotation records to demonstrate its features.

All sample organisations, individuals, ratings, and transactions are illustrative and should not be interpreted as verified real-world information.

## Current Project Status

UrbanOps AI is a portfolio-stage MVP. Its core project, site, procurement, document intelligence, and AI-assisted analysis workflows have been implemented and manually tested.

The AI verification features use structured and heuristic checks. They are intended to help identify inconsistencies, not to guarantee that every AI-generated statement is correct.

The application is not a production procurement approval system. Management decisions require independent review of source documents, vendor credentials, commercial terms, and contractual requirements.

## Author

Developed as an independent AI and business operations portfolio project.

**Focus Areas:** AI-enabled operations, procurement analytics, business intelligence, document intelligence, and workflow automation.