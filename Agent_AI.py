import os
import time
from google import genai
from google.genai import types


def get_genai_client():
    # Force remove any conflicting environment variables
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("GOOGLE_API_KEY", None)

    # Initialize the Google GenAI client using the API key
    api_key = os.getenv("GEMINI_API_KEY", "")
    return genai.Client(api_key=api_key)


def get_valid_models(client):
    """Dynamically fetches models available to your specific API key"""
    valid_models = []
    try:
        for m in client.models.list():
            if 'generateContent' in m.supported_actions and 'gemini' in m.name.lower():
                valid_models.append(m.name.replace('models/', ''))
    except Exception as e:
        print(f"⚠️ Could not list models: {e}")
        valid_models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash"]

    valid_models.sort(reverse=True)
    return valid_models


def generate_test_scenarios(context_scenarios: str, target_scenario: str) -> str:
    """
    Generates functional, negative, edge, and regression test scenarios using an AI Agent.
    """
    client = get_genai_client()

    prompt = f"""
You are an expert QA Automation Engineer and Test Analyst working on the "Advantage" project.

Your task is to act as an AI Test Scenario Generator. I will provide you with some existing 
scenarios from the project as CONTEXT to understand the domain, system flow (VSS, FIN, VCUST, etc.). 
Then, I will provide a TARGET SCENARIO. 

You need to generate a comprehensive list of new test scenarios for the Target Scenario. 
Crucially, you MUST output EACH scenario in TWO formats:
1. Simplitool Gherkin Format (using Given, *, and Data Tables with |).
2. Normal / Robot Framework Format (using numbered steps 1., 2., 3., etc.).

Use the following as an EXACT reference for how your dual output should look for each scenario:

# Example Reference Format:
Feature: [Feature Name]
  
  Scenario: [Scenario Name]
  
  [Simplitool Gherkin Format]
    Given I am logged in to ADV
    * I navigate to ADV FIN "[Page Name]" page
    * I verify that "[Element]" is shown "[Value]"
    When I find and click "[Action Element]"
    * I create a new record with following values:
      | Field                       | Value     |
      | [Field Name 1]              | [Value 1] |
      | [Field Name 2]              | [Value 2] |
    * I run the Tracking Table to VCM chain job
    Then I verify that "[Element]" is shown "[Value]"
    
  [Normal Format]
    1. Login to ADV
    2. Navigate to ADV FIN "[Page Name]" page
    3. Verify that "[Element]" is shown "[Value]"
    4. Find and click "[Action Element]"
    5. Create a new record entering [Field Name 1] as [Value 1] and [Field Name 2] as [Value 2]
    6. Run the Tracking Table to VCM chain job
    7. Verify that "[Element]" is shown "[Value]"

CONTEXT (Existing Scenarios from Advantage Project):
{context_scenarios}

TARGET SCENARIO TO EXPAND:
{target_scenario}

Please generate a detailed list of new test scenarios for the Target Scenario. 
Organize your response STRICTLY into the following categories:
1. Positive / Functional Scenarios
2. Negative Scenarios
3. Edge Case Scenarios
4. Regression Scenarios

For EVERY scenario you generate, you MUST provide BOTH formats (Gherkin and Normal). 
Focus strictly on functional business logic and do not write automation code.
"""

    models_to_try = get_valid_models(client)
    if not models_to_try:
        models_to_try = ["gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash"]

    max_retries = 3
    for model_name in models_to_try:
        # Skip experimental or vision-only models
        if "vision" in model_name or "embedding" in model_name or "aqa" in model_name:
            continue

        print(f"Trying model: {model_name}...")
        for attempt in range(max_retries):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.7  # 0.7 gives a good balance of creativity for generating scenarios
                    )
                )
                return response.text
            except Exception as e:
                error_str = str(e)
                if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str or "Quota" in error_str:
                    print(
                        f"  ⚠️ Rate limit (429) hit on {model_name} (Attempt {attempt + 1}/{max_retries}). Sleeping for 15s...")
                    time.sleep(15)
                    continue
                elif "503" in error_str or "UNAVAILABLE" in error_str:
                    print(
                        f"  ⚠️ Service unavailable (503) on {model_name} (Attempt {attempt + 1}/{max_retries}). Sleeping for 10s...")
                    time.sleep(10)
                    continue
                else:
                    print(f"  ⚠️ Attempt with {model_name} failed: {e}. Trying next model...")
                    break  # Break retry loop, go to next model

    return "Error: Could not generate scenarios with any available model. Please check your API key or quota."


if __name__ == "__main__":
    # =====================================================================
    # USAGE EXAMPLE
    # =====================================================================

    # 1. Provide a few examples from the Advantage project for context
    advantage_context = """
    Feature: Vendor Creation
        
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

    # 2. Provide the scenario you want the AI to expand on
    target = "Update an existing Vendor's payment terms and billing address."

    print("=====================================================")
    print(f"🤖 ADVANTAGE AI AGENT - SCENARIO GENERATOR")
    print("=====================================================\n")
    print(f"Context Provided:\n{advantage_context.strip()}\n")
    print(f"Target Scenario: {target}\n")
    print("Generating comprehensive test scenarios... Please wait.\n")

    # 3. Call the agent
    result = generate_test_scenarios(advantage_context, target)

    print("================ GENERATED SCENARIOS ================")
    print(result)
    print("=====================================================")