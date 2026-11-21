import os
from dotenv import load_dotenv
from qa_analyzer import QAAnalyzer

# Load environment variables from .env file
load_dotenv()

def main():
    print("--- QA Analyzer (Jira & Gemini Pipeline) ---")
    
    # 1. Jira Configuration
    jira_url = os.getenv("JIRA_URL", "https://your-jira-url.com")
    jira_user = os.getenv("JIRA_USER", "your_email@example.com")
    jira_password = os.getenv("JIRA_PASSWORD", "your_password")
    
    # 2. Automation Repo Configuration (Where your test scripts are)
    repo_dir = os.getenv("REPO_PATH", "./automation_repo")
    
    # 3. Gemini API Key
    gemini_api_key = os.getenv("GEMINI_API_KEY", "")
    
    if not gemini_api_key:
        print("[!] WARNING: GEMINI_API_KEY not found in environment variables.")
        print("Please create a .env file based on .env.example and add your API key.")
    
    print("\nInitializing Analyzer and Connecting to Jira/Repository...")
    # Ensure default directories exist
    os.makedirs(repo_dir, exist_ok=True)
    
    analyzer = QAAnalyzer(repo_dir, jira_url, jira_user, jira_password, gemini_api_key)
    print(f"Successfully extracted human-readable steps from {len(analyzer.automation_repo)} automation scripts.")
    
    while True:
        jira_id = input("\nEnter JIRA ID to analyze (or 'q' to quit): ").strip()
        if jira_id.lower() == 'q':
            break
        if jira_id:
            analyzer.analyze_jira(jira_id)

if __name__ == "__main__":
    main()
