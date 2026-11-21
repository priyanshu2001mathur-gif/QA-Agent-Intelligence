# AI-QA Analyzer - Intelligent Test Scenario Generator

> **[!] NOTICE**: This project was developed as an **AI Hackathon Project**. It demonstrates the power of AI Agents in QA Automation and Test Design for enterprise applications.

An AI-powered agent designed to transform Jira requirements and user stories into structured, high-quality test scenarios. By analyzing existing test automation repositories and system documentation, this tool eliminates manual test-design overhead and prevents redundant automation.

## 🔴 The Problem
In complex enterprise systems (such as ERP and Financial platforms), QA teams face several critical challenges:
- **Manual Analysis Overhead**: It takes hours to break down a brief Jira ticket into Positive, Negative, and Edge scenarios.
- **Redundant Work**: Engineers often automate scenarios that are already covered elsewhere in the codebase because searching manually across large repositories is difficult.
- **Domain Knowledge Gaps**: Understanding mandatory fields, transaction codes, and backend setup for specific workflows requires constant referencing of massive PDF documentation.

## 🟢 Our Solution: The AI-QA Agent
Our project solves these bottlenecks by acting as an intelligent bridge between documentation and code:
- **Smart Requirement Expansion**: Takes a simple requirement or user flow and uses Gemini to generate a full suite of scenarios (Positive, Negative, and Edge).
- **Automated "Gap Analysis"**: Scans your current Python/Java automation repository and maps requirements to existing code, highlighting what is not yet automated.
- **RAG-Powered Domain Context**: Reads PDF **User Guides** to extract business constraints and mandatory fields, ensuring generated tests are technically accurate.

## 🚀 Key Features
- **Two-Format Output**: Generates scenarios in both **Simplitool Gherkin** and **Normal / Robot Framework** formats.
- **Model Fallback**: Smartly rotates between Gemini models based on availability and quota.
- **PDF Intelligence**: Integrated `PyPDF2` engine to extract context from system manuals.
- **Local Fallback Engine**: Operates reliably even without an active API connection by using logic-based scenario templates.

## 📁 Project Structure
- `main.py`: Entry point for the application.
- `qa_analyzer.py`: The core engine for Jira fetching, repo scanning, and AI orchestration.
- `Agent_AI.py`: Modularized AI prompt and generation logic.
- `knowledge.py`: Knowledge base for rule-based step validation.
- `data/`: Contains sample `steps.json` and `rules.json` for validation.
- `user_guides/`: Place system PDF manuals here for RAG-based context extraction.
- `inputs/`: Folder for local Jira scenario text files.
- `outputs/`: Folder for generated AI-QA Analysis reports.

## 🛠️ Setup & Usage
1. **Install Dependencies**: `pip install -r requirements.txt`
2. **Configure Env**: Create a `.env` file based on `.env.example`.
3. **Add Manuals (Optional)**: Drop your system documentation (PDFs) into the `/user_guides` folder.
4. **Run**: `python main.py` and enter a JIRA ID like `SAMPLE-ADV-001` or `LOGIN-101`.

---
*Note: Confidential data, credentials, and internal company references have been replaced with generic placeholders and environment variables for public demonstration.*
