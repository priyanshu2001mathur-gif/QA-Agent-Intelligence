import os
import re
import json
import difflib
import time
from typing import List, Dict

try:
    import requests
except ImportError:
    requests = None

try:
    from google import genai
    from google.genai import types
except ImportError:
    print("WARNING: 'google-genai' package not found. Please run: pip install google-genai")

class QAAnalyzer:
    def __init__(self, repo_dir: str, jira_url: str = "", jira_user: str = "", jira_password: str = "", gemini_api_key: str = ""):
        self.repo_dir = repo_dir
        self.jira_url = jira_url.rstrip('/')
        self.jira_user = jira_user
        self.jira_password = jira_password
        self.auth = (jira_user, jira_password) if jira_user else None
        self.gemini_api_key = gemini_api_key
        
        self.automation_repo = self._scan_automation_repo()

    def _scan_automation_repo(self) -> List[Dict]:
        """Scans the given directory for test files and extracts test names as scenarios."""
        tests = []
        if not os.path.exists(self.repo_dir):
            return tests

        for root, _, files in os.walk(self.repo_dir):
            for file in files:
                if file.startswith('test_') or file.endswith('Test.java') or file.endswith('.py'):
                    file_path = os.path.join(root, file)
                    file_name = os.path.basename(file_path)
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                            
                        if file.endswith('.py'):
                            chunks = re.split(r'\n\s*def\s+(test_[a-zA-Z0-9_]+)\s*\(', "\n" + content)
                            for i in range(1, len(chunks), 2):
                                test_id = chunks[i]
                                body = chunks[i+1]
                                docstrings = re.findall(r'\"\"\"(.*?)\"\"\"|\'\'\'(.*?)\'\'\'', body, re.DOTALL)
                                docs_text = " ".join([d[0] or d[1] for d in docstrings])
                                comments = re.findall(r'#(.*)', body)
                                comments_text = " ".join(comments)
                                human_readable = test_id.replace('test_', '').replace('_', ' ') + " " + docs_text + " " + comments_text
                                human_readable = re.sub(r'\s+', ' ', human_readable).strip()
                                tests.append({
                                    "test_id": f"{file_name} :: {test_id}",
                                    "description": human_readable,
                                    "file": file_path
                                })
                                
                        elif file.endswith('.java'):
                            chunks = content.split('@Test')
                            for chunk in chunks[1:]:
                                match = re.search(r'void\s+([a-zA-Z0-9_]+)\s*\(', chunk)
                                if match:
                                    test_id = match.group(1)
                                    comments = re.findall(r'//(.*)|/\*(.*?)\*/', chunk, re.DOTALL)
                                    comments_text = " ".join([c[0] or c[1] for c in comments])
                                    human_readable = test_id.replace('test_', '').replace('_', ' ') + " " + comments_text
                                    human_readable = re.sub(r'\s+', ' ', human_readable).strip()
                                    tests.append({
                                        "test_id": f"{file_name} :: {test_id}",
                                        "description": human_readable,
                                        "file": file_path
                                    })
                    except Exception:
                        pass
        return tests

    def find_existing_test(self, scenario_title: str, scenario_steps: List[str]) -> str:
        best_match = None
        highest_score = 0.0
        
        scenario_text = scenario_title.lower()
        prefixes_to_remove = [
            "verify successful execution:", 
            "validate error handling/access denial for:", 
            "validate error handling for:",
            "complete end-to-end verification workflow:"
        ]
        for prefix in prefixes_to_remove:
            scenario_text = scenario_text.replace(prefix, "")
        scenario_text = scenario_text.strip()
        
        if not scenario_text:
            return ""

        for test in self.automation_repo:
            repo_text = test["description"].lower()
            seq_ratio = difflib.SequenceMatcher(None, scenario_text, repo_text).ratio()
            if seq_ratio > highest_score:
                highest_score = seq_ratio
                best_match = test["test_id"]
                
        if highest_score >= 0.70:
            return best_match
        return ""

    def search_jira_for_similar_cases(self, scenario_title: str) -> List[str]:
        """Uses Jira's JQL via REST API to find related cases across configured projects."""
        clean_title = scenario_title
        prefixes_to_remove = [
            "Verify successful execution: ", 
            "Validate error handling/access denial for: ", 
            "Complete End-to-End Verification Workflow: ",
            "Verify boundary/edge conditions for workflow: ",
            "Validate error handling for: "
        ]
        for prefix in prefixes_to_remove:
            clean_title = clean_title.replace(prefix, "")
            
        clean_title = clean_title.replace('...', '').strip()
        words = [w for w in re.findall(r'\b[a-zA-Z]{4,}\b', clean_title)]
        
        if not words:
             return []

        search_words = words[:4]
        text_queries = " AND ".join([f'text ~ "{word}"' for word in search_words])
        jira_projects = os.getenv("JIRA_PROJECTS", "PROJ1, PROJ2")
        jql = f'project in ({jira_projects}) AND {text_queries} ORDER BY created DESC'
        
        url = f"{self.jira_url}/rest/api/2/search"
        headers = {"Accept": "application/json"}
        
        if not self.auth:
            headers["Authorization"] = f"Bearer {self.jira_password}"
            req_auth = None
        else:
            req_auth = self.auth
            
        params = {
            "jql": jql,
            "maxResults": 3,
            "fields": "summary"
        }
        
        try:
            response = requests.get(url, auth=req_auth, headers=headers, params=params, timeout=10, verify=False)
            if response.status_code == 200:
                data = response.json()
                issues = data.get("issues", [])
                results = []
                for issue in issues:
                    key = issue.get("key")
                    summary = issue.get("fields", {}).get("summary", "")
                    results.append(f"{key} ({summary[:40]}...)")
                return results
            else:
                 return []
        except requests.exceptions.RequestException:
             return []

    def _extract_text_from_jira_field(self, field_data) -> str:
        """Safely extracts text from Jira fields (handles ADF format)."""
        if not field_data:
            return ""
        if isinstance(field_data, str):
            return field_data
        text = ""
        if isinstance(field_data, dict):
            if field_data.get('type') == 'text':
                return field_data.get('text', '') + "\n"
            if 'content' in field_data:
                for item in field_data['content']:
                    text += self._extract_text_from_jira_field(item)
            elif 'value' in field_data:
                return str(field_data['value']) + "\n"
            else:
                try:
                    return json.dumps(field_data) + "\n"
                except Exception:
                    return str(field_data) + "\n"
        elif isinstance(field_data, list):
            for item in field_data:
                text += self._extract_text_from_jira_field(item)
        return text

    def get_jira_details(self, jira_id: str) -> Dict:
        """Fetches issue details via REST API, falls back to manual entry on 401/403."""
        url = f"{self.jira_url}/rest/api/2/issue/{jira_id}?expand=names"
        
        headers = {
            "Accept": "application/json"
        }
        
        if not self.auth:
            headers["Authorization"] = f"Bearer {self.jira_password}"
            req_auth = None
        else:
            req_auth = self.auth
            
        try:
            response = requests.get(url, auth=req_auth, headers=headers, timeout=10, verify=False)
        except requests.exceptions.RequestException as e:
            print(f"Error connecting to JIRA: {e}")
            response = None
        
        if response and response.status_code == 200:
            try:
                data = response.json()
                fields = data.get("fields", {})
                names = data.get("names", {})
                summary = fields.get("summary", "")
                
                custom_field_id = os.getenv("JIRA_TEST_DETAILS_FIELD", "customfield_10001")
                custom_field_text = self._extract_text_from_jira_field(fields.get(custom_field_id))
                
                test_details_text = ""
                for field_key, field_name in names.items():
                    if field_name and "test details" in field_name.lower():
                        test_details_text += self._extract_text_from_jira_field(fields.get(field_key))

                full_text = f"{custom_field_text}\n{test_details_text}"
                
                if not full_text.strip():
                    full_text = self._extract_text_from_jira_field(fields.get("description"))
                
                raw_steps = []
                for line in full_text.split('\n'):
                    line = line.strip()
                    if len(line) < 2: 
                        continue
                        
                    if line.lower() in ["acceptance criteria", "test details", "description", "steps", "test steps"]:
                        continue
                        
                    clean_line = re.sub(r'^(\*|-|\d+[.)]|[a-zA-Z]\.|#|step\s*\d+:?)\s*', '', line, flags=re.IGNORECASE).strip()
                    if clean_line and clean_line not in raw_steps:
                        raw_steps.append(clean_line)
                            
                if not raw_steps:
                    raw_steps = [summary]
                    
                return {
                    "summary": summary,
                    "test_steps": raw_steps,
                    "raw_text": full_text
                }
            except ValueError:
                print("Failed to decode JSON from Jira response.")
        else:
            if response:
                print(f"\n[!] Jira API Error {response.status_code}: Forbidden / Unauthorized.")
            else:
                print(f"\n[!] Failed to connect to Jira.")
            
            return self._manual_entry_mode(jira_id)
            
        return {}

    def _manual_entry_mode(self, jira_id: str) -> Dict:
        """Fallback to manual entry if API is blocked."""
        print("\n=========================================================================")
        print("                       MANUAL DATA ENTRY MODE                            ")
        print("=========================================================================")
        print(f"Since the API is blocked, please copy the Test Steps for {jira_id} from your browser and paste them below.")
        print("When you are done pasting, type the word 'DONE' on a new line and press Enter.")
        print("-------------------------------------------------------------------------")
        
        lines = []
        while True:
            try:
                line = input()
                if line.strip().upper() == 'DONE':
                    break
                lines.append(line)
            except EOFError:
                break
                
        if not lines:
            return {}
            
        summary = f"Workflow for {jira_id}"
        if lines and not re.match(r'^(\*|-|\d+[.)]|[a-zA-Z]\.|#|step\s*\d+:?)\s*', lines[0], flags=re.IGNORECASE):
            summary = lines[0].strip()
            lines = lines[1:]
            
        raw_steps = []
        for line in lines:
            line = line.strip()
            if len(line) < 2: 
                continue
            if line.lower() in ["acceptance criteria", "test details", "description", "steps", "test steps"]:
                continue
            clean_line = re.sub(r'^(\*|-|\d+[.)]|[a-zA-Z]\.|#|step\s*\d+:?)\s*', '', line, flags=re.IGNORECASE).strip()
            if clean_line and clean_line not in raw_steps:
                raw_steps.append(clean_line)
                
        if not raw_steps:
            raw_steps = [summary]

        return {
            "summary": summary,
            "test_steps": raw_steps,
            "raw_text": "\n".join(lines)
        }

    def generate_scenarios_fallback(self, jira_id: str, jira_details: Dict) -> List[Dict]:
        scenarios = []
        summary = jira_details.get("summary", "No Summary Provided")
        raw_steps = jira_details.get("test_steps", [])

        if not raw_steps:
             return scenarios

        gherkin_steps = []
        normal_steps = []
        if len(raw_steps) > 0:
            gherkin_steps.append(f"Given {raw_steps[0]}")
            normal_steps.append(f"1. {raw_steps[0]}")
        for i, step in enumerate(raw_steps[1:], 1):
            gherkin_steps.append(f"* {step}")
            normal_steps.append(f"{i+1}. {step}")

        scenarios.append({
            "scenario_id": f"{jira_id}-SCEN-001",
            "type": "Positive",
            "title": f"Verify successful execution: {summary[:50]}...",
            "priority": "High",
            "pre_conditions": "Application is accessible. User has valid privileges.",
            "gherkin_steps": gherkin_steps,
            "normal_steps": normal_steps,
            "expected_result": "Workflow executes successfully without errors.",
            "automation_status": "Candidate for Automation",
            "related_jira_cases": []
        })

        # Simple Negative Scenario Fallback
        scenarios.append({
            "scenario_id": f"{jira_id}-SCEN-002",
            "type": "Negative",
            "title": f"Validate error handling for: {summary[:50]}...",
            "priority": "Medium",
            "pre_conditions": "Application is accessible.",
            "gherkin_steps": ["Given I am on the login page", "When I enter invalid credentials", "Then I verify an error message is shown"],
            "normal_steps": ["1. Navigate to login page", "2. Enter incorrect username/password", "3. Click Login", "4. Verify error message"],
            "expected_result": "System prevents access and displays appropriate error message.",
            "automation_status": "Candidate for Automation",
            "related_jira_cases": []
        })

        # Simple Edge Case Fallback
        scenarios.append({
            "scenario_id": f"{jira_id}-SCEN-003",
            "type": "Edge",
            "title": f"Verify boundary conditions for: {summary[:50]}...",
            "priority": "Low",
            "pre_conditions": "Application is accessible.",
            "gherkin_steps": ["Given I am performing the workflow", "When I enter maximum allowed characters in fields", "Then I verify the system handles the data correctly"],
            "normal_steps": ["1. Start the workflow", "2. Input 255+ characters in text fields", "3. Submit form", "4. Verify no truncation errors"],
            "expected_result": "System handles large data inputs without crashing or data loss.",
            "automation_status": "Candidate for Automation",
            "related_jira_cases": []
        })
                
        return scenarios

    def get_valid_models(self, client):
        valid_models = []
        try:
            for m in client.models.list():
                if 'generateContent' in m.supported_actions and 'gemini' in m.name.lower():
                    valid_models.append(m.name.replace('models/', ''))
        except Exception as e:
            print(f"(!) Could not list models: {e}")
            valid_models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash"]
        valid_models.sort(reverse=True)
        return valid_models

    def read_user_guides(self) -> str:
        """Reads PDF user guides for extra context to feed into Gemini."""
        guides_dir = os.getenv("USER_GUIDE_PATH", "./user_guides")
        if not os.path.exists(guides_dir):
            return ""
            
        pdf_text = ""
        try:
            # pyrefly: ignore [missing-import]
            import PyPDF2
            for file in os.listdir(guides_dir):
                if file.endswith(".pdf"):
                    try:
                        print(f"📖 Analyzing user guide: {file}...")
                        with open(os.path.join(guides_dir, file), "rb") as f:
                            reader = PyPDF2.PdfReader(f)
                            # Limit to first 10 pages per PDF to avoid blowing up memory/API limits
                            num_pages = min(len(reader.pages), 10)
                            for i in range(num_pages):
                                text = reader.pages[i].extract_text()
                                if text:
                                    pdf_text += text + "\n"
                    except Exception as e:
                        print(f"Could not read {file}: {e}")
        except ImportError:
            print("(!) WARNING: PyPDF2 not installed. Cannot extract text from User Guides. Please run: pip install PyPDF2")
        return pdf_text

    def generate_scenarios_with_gemini(self, jira_id: str, jira_details: Dict) -> List[Dict]:
        existing_tests = "\n".join([f"- {t['description']}" for t in self.automation_repo])
        if not existing_tests:
            existing_tests = "None found."
            
        test_steps_str = "\n".join(jira_details.get("test_steps", []))
        
        user_guides_text = self.read_user_guides()
        user_guides_context = ""
        if user_guides_text:
            # We limit to 10,000 characters to prevent API payload from being too huge and causing latency
            user_guides_context = f"\n\nKNOWLEDGE FROM USER GUIDES:\n{user_guides_text[:10000]}\n"
        
        advantage_context = """
        Component: Vendor Creation
        Scenario: E2E - Alternative Stale Process Chain with SCF configuration (50/50 split)
            [Simplitool Gherkin Format]
            Given I am logged in to ADV as an administrator
            * I navigate to ADV FIN "System Options (SOPT)" page
            * I search for "FY 2025"
            * I navigate to "Disbursement" section
            * I set the field "Stale Days" to "2"
            * I save the record
            * I navigate to ADV FIN "Stale Check Fund (SCF)" page
            * I create a new record with following values:
              | Field                       | Value     |
              | Fund Class                  | FC01      |
              | Fund                        | F001      |
              | Dept                        | D001      |
              | Unit                        | U001      |
              | Appr Unit                   | AU01      |
              | Effective From              | 09/01/2024|
              | Effective To                | 11/30/2024|
              | State Funding Percentage    | 50.00%    |
              | Federal Funding Percentage  | 50.00%    |
              | Stale Date State Accounting Template | TMPL001 |
            * I save the record
            * I verify that a record exists in "Check Reconciliation (CHREC)" table for a disbursement with Issue Date prior to "09/18/2024" (more than 2 days old) and Status "Disbursed"
            When I run the "Alternative Stale Process Chain Job" from "Job Manager" with following parameters:
              | Parameter           | Value      |
              | Job Name            | Job_Test_01|
              | App Server ID       | <Select server> |
              | Transaction Code    | DISB_CANCEL|
              | Dept Code           | D001       |
              | Unit Code           | U001       |
              | Transaction Prefix  | PRE01      |
              | Event Type State    | EV_STATE_01|
              | Event Type Federal  | EV_FED_01  |
              | State Accounting Template | TMPL001    |
            Then I verify the job completes with return code "Successful (1)"
            * I verify that "Disbursement Cancellation" transactions are generated for the eligible CHREC records
            * I verify that the generated transactions contain accounting lines split based on the "State Funding Percentage" and "Federal Funding Percentage" defined in the SCF record.

            [Normal Format]
            1. Login to ADV as an administrator
            2. Navigate to ADV FIN "System Options (SOPT)" page
            3. Search for "FY 2025"
            4. Navigate to "Disbursement" section
            5. Set the field "Stale Days" to "2"
            6. Save the record
            7. Navigate to ADV FIN "Stale Check Fund (SCF)" page
            8. Create a new record entering Fund Class as FC01, Fund as F001, Dept as D001, Unit as U001, Appr Unit as AU01, Effective From as 09/01/2024, Effective To as 11/30/2024, State Funding Percentage as 50.00%, Federal Funding Percentage as 50.00%, Stale Date State Accounting Template as TMPL001
            9. Save the record
            10. Verify that a record exists in "Check Reconciliation (CHREC)" table for a disbursement with Issue Date prior to "09/18/2024" (more than 2 days old) and Status "Disbursed"
            11. Run the "Alternative Stale Process Chain Job" from "Job Manager" entering Job Name as Job_Test_01, App Server ID as <Select server>, Transaction Code as DISB_CANCEL, Dept Code as D001, Unit Code as U001, Transaction Prefix as PRE01, Event Type State as EV_STATE_01, Event Type Federal as EV_FED_01, State Accounting Template as TMPL001
            12. Verify the job completes with return code "Successful (1)"
            13. Verify that "Disbursement Cancellation" transactions are generated for the eligible CHREC records
            14. Verify that the generated transactions contain accounting lines split based on the "State Funding Percentage" and "Federal Funding Percentage" defined in the SCF record.
        """
            
        prompt = f"""
You are an expert QA Automation Engineer and Test Analyst working on the "Advantage" project.
The Advantage application is a comprehensive suite designed to manage and integrate various business processes and functionalities. It includes features for security administration, enterprise content management (ECM), personnel management, financial transactions, workflow management, vendor self service and background processing. 

Your task is to act as an AI Test Scenario Generator. I will provide you with some existing 
scenarios from the project as CONTEXT to understand the domain, system flow (VSS, FIN, VCUST, etc.), 
and the required step-by-step format. Then, I will provide a TARGET SCENARIO along with KNOWLEDGE FROM USER GUIDES. 

You need to generate a comprehensive list of new test scenarios for the Target Scenario. 
Crucially, you MUST output EACH scenario in TWO formats:
1. Simplitool Gherkin Format (using Given, *, and Data Tables with |).
2. Normal / Robot Framework Format (using numbered steps 1., 2., 3., etc.).

Use the KNOWLEDGE FROM USER GUIDES to ensure correctness of navigation, transaction codes, and configurations.

CONTEXT (Existing Scenarios from Advantage Project):
{advantage_context}

TARGET SCENARIO TO EXPAND (JIRA ID: {jira_id}):
Summary: {jira_details.get('summary')}
Steps:
{test_steps_str}
{user_guides_context}

Existing Automation Tests to SKIP:
{existing_tests}

Output MUST be exactly in this JSON format as a list of objects, without markdown code blocks (```json) or extra text:
[
  {{
    "scenario_id": "{jira_id}-SCEN-001",
    "type": "Positive | Negative | E2E | Edge",
    "title": "Clear scenario title...",
    "pre_conditions": "Advantage application module is accessible...",
    "gherkin_steps": [
        "Given I am logged in to ADV as an administrator", 
        "* I navigate to ADV FIN...", 
        "* I create a new record with following values:\\n  | Field | Value |\\n  | User | Test |", 
        "When I click...", 
        "Then I verify..."
    ],
    "normal_steps": [
        "1. Login to ADV as an administrator",
        "2. Navigate to ADV FIN...",
        "3. Create a new record entering User as Test",
        "4. Click...",
        "5. Verify..."
    ],
    "expected_result": "Specific expected result...",
    "automation_status": "Candidate for Automation | Not Covered",
    "priority": "High | Medium | Low"
  }}
]
"""
        try:
            print("[AI] Calling ADVANTAGE AI AGENT (Gemini) to generate comprehensive scenarios...")
            os.environ.pop("GEMINI_API_KEY", None)
            os.environ.pop("GOOGLE_API_KEY", None)
            
            client = genai.Client(api_key=self.gemini_api_key)
            models_to_try = self.get_valid_models(client)
            if not models_to_try:
                 models_to_try = ["gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash"]
                 
            max_retries = 3
            result_text = None
            
            for model_name in models_to_try:
                if "vision" in model_name or "embedding" in model_name or "aqa" in model_name:
                    continue
                    
                print(f"Trying model: {model_name}...")
                for attempt in range(max_retries):
                    try:
                        response = client.models.generate_content(
                            model=model_name,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                temperature=0.7 
                            )
                        )
                        result_text = response.text
                        break
                    except Exception as e:
                        error_str = str(e)
                        if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str or "Quota" in error_str:
                            print(f"  (!) Rate limit (429) hit on {model_name} (Attempt {attempt + 1}/{max_retries}). Sleeping for 15s...")
                            time.sleep(15)
                            continue
                        elif "503" in error_str or "UNAVAILABLE" in error_str:
                            print(f"  (!) Service unavailable (503) on {model_name} (Attempt {attempt + 1}/{max_retries}). Sleeping for 10s...")
                            time.sleep(10)
                            continue
                        else:
                            print(f"  (!) Attempt with {model_name} failed: {e}. Trying next model...")
                            break 
                if result_text:
                    break
                    
            if not result_text:
                 print("Error: Could not generate scenarios with any available Gemini model.")
                 return self.generate_scenarios_fallback(jira_id, jira_details)
                 
            content = result_text
            
            if "```json" in content:
                content = content.replace("```json", "")
            if "```" in content:
                content = content.replace("```", "")
            
            start = content.find('[')
            end = content.rfind(']') + 1
            if start != -1 and end != -1:
                scenarios = json.loads(content[start:end])
                
                for scenario in scenarios:
                    existing_match = self.find_existing_test(scenario.get("title", ""), scenario.get("gherkin_steps", []))
                    if existing_match:
                        scenario["automation_status"] = existing_match
                    else:
                        scenario["automation_status"] = "No such cases present"
                        
                    if "related_jira_cases" not in scenario:
                         scenario["related_jira_cases"] = self.search_jira_for_similar_cases(scenario.get("title", ""))
                return scenarios
            else:
                print("Failed to parse JSON response from Gemini")
                return self.generate_scenarios_fallback(jira_id, jira_details)
        except Exception as e:
            print(f"Gemini API Error: {e}")
            return self.generate_scenarios_fallback(jira_id, jira_details)

    def analyze_jira(self, jira_id: str):
        # First, try to read from local input folder
        input_dir = os.getenv("INPUT_FOLDER", "./inputs")
        input_file_path = os.path.join(input_dir, f"{jira_id}.txt")
        jira_details = {}
        
        if os.path.exists(input_file_path):
            print(f"(+) Found local input file for {jira_id}: {input_file_path}")
            try:
                with open(input_file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                
                lines = content.split('\n')
                raw_steps = []
                for line in lines:
                    line = line.strip()
                    if line:
                        raw_steps.append(line)
                
                jira_details = {
                    "summary": f"Local Scenario Input for {jira_id}",
                    "test_steps": raw_steps,
                    "raw_text": content
                }
            except Exception as e:
                print(f"(-) Error reading local input file: {e}")
                return
        else:
            print(f"(Jira) No local input file found. Fetching from Jira API for {jira_id}...")
            jira_details = self.get_jira_details(jira_id)
            
        if not jira_details:
            return

        output_lines = []

        output_lines.append(f"\n==================================================")
        output_lines.append(f"JIRA ANALYSIS REPORT: {jira_id}")
        output_lines.append(f"==================================================")
        output_lines.append(f"- Summary: {jira_details.get('summary', '')}")
        
        output_lines.append(f"\n--- EXACT STEPS PARSED FROM INPUT ---")
        for i, step in enumerate(jira_details.get('test_steps', []), 1):
            output_lines.append(f"{i}. {step}")
        output_lines.append("--------------------------------------------------")

        if self.gemini_api_key:
             scenarios = self.generate_scenarios_with_gemini(jira_id, jira_details)
        else:
             scenarios = self.generate_scenarios_fallback(jira_id, jira_details)
        
        if not scenarios:
            output_lines.append("No scenarios were generated.")
            print("\n".join(output_lines))
            return

        output_lines.append(f"\n==================================================")
        output_lines.append(f"GENERATED TEST SCENARIOS")
        output_lines.append(f"==================================================\n")

        for res in scenarios:
            output_lines.append(f"Feature: {jira_id} Test Scenarios")
            output_lines.append(f"  Scenario: {res.get('title')} ({res.get('type')})")
            
            related_cases = res.get('related_jira_cases', [])
            if related_cases:
                 output_lines.append(f"  # Related Jira Cases: {', '.join(related_cases)}")
            else:
                 output_lines.append(f"  # Related Jira Cases: None found")
                 
            output_lines.append(f"  # Pre-Conditions: {res.get('pre_conditions')}")
            
            # Print Simplitool Gherkin Format
            output_lines.append(f"\n  [Simplitool Gherkin Format]")
            for step in res.get('gherkin_steps', []):
                if '\n' in step:
                    for line in step.split('\n'):
                        output_lines.append(f"    {line}")
                else:
                    output_lines.append(f"    {step}")
                    
            # Print Normal Robot Framework Format
            output_lines.append(f"\n  [Normal Format]")
            for step in res.get('normal_steps', []):
                if '\n' in step:
                    for line in step.split('\n'):
                        output_lines.append(f"    {line}")
                else:
                    output_lines.append(f"    {step}")

            output_lines.append(f"\n  # Expected Result: {res.get('expected_result')}")
            
            status = res.get('automation_status')
            if status == "No such cases present":
                output_lines.append(f"  # Automation Status: {status}")
            else:
                output_lines.append(f"  # Automation ID: {status}")
                
            output_lines.append(f"  # Priority: {res.get('priority')}")
            output_lines.append("")

        final_output = "\n".join(output_lines)
        print(final_output)

        output_dir = os.getenv("OUTPUT_FOLDER", "./outputs")
        os.makedirs(output_dir, exist_ok=True)
        file_path = os.path.join(output_dir, f"{jira_id}.txt")
        
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(final_output)
            print(f"\n(+) Output successfully saved to: {file_path}")
        except Exception as e:
            print(f"\n(-) Error saving output to file: {e}")
