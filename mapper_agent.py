import os
import json
import pandas as pd
from typing import List, Dict, Any
from pydantic import BaseModel, Field
from openai import OpenAI
from dotenv import load_dotenv


# 1. Pydantic Structured Output Schema
class AccountMappingResult(BaseModel):
    raw_account_code: str
    raw_account_name: str
    suggested_coa_code: str
    suggested_coa_name: str
    confidence_score: float = Field(..., description="Confidence score between 0.00 and 1.00")
    reasoning: str


class MappingBatchResponse(BaseModel):
    mappings: List[AccountMappingResult]


# 2. Main Agent Implementation
class TrialBalanceMapperAgent:
    def __init__(self, coa_filepath: str, confidence_threshold: float = 0.85):
        load_dotenv()
        self.confidence_threshold = confidence_threshold
        self.coa_df = pd.read_csv(coa_filepath)
        self.coa_context = self.coa_df.to_dict(orient="records")
        # Initialize OpenAI client using standard library
        self.client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", "your-openai-api-key"))

    def _build_system_prompt(self) -> str:
        return f"""
You are an expert AI Forensic Accountant. Your task is to map raw Trial Balance (TB) accounts to a standardized Chart of Accounts (COA).

AVAILABLE TARGET CHART OF ACCOUNTS:
{json.dumps(self.coa_context, indent=2)}

MAPPING RULES:
1. Evaluate the semantic meaning of the raw account name and match it to the closest valid COA node.
2. Assign a confidence_score between 0.00 and 1.00:
   - High confidence (> 0.90): Exact or unambiguous accounting match (e.g. "Cash and Cash Equivalents" -> Code 1110).
   - Medium confidence (0.70 - 0.89): Reasonable semantic match requiring validation.
   - Low confidence (< 0.70): Ambiguous, orphan, or unknown accounts (e.g., Code '9999').
3. For accounts that do not fit any COA node, map to the closest header/suspense category and set confidence < 0.70.
4. Return output strictly matching the provided JSON schema.
"""

    def process_trial_balance(self, tb_filepath: str) -> Dict[str, Any]:
        tb_df = pd.read_csv(tb_filepath)

        # --- Deterministic Gate 1: Check Duplicate Account Codes ---
        duplicates = tb_df[tb_df.duplicated(subset=['account_code'], keep=False)]
        deterministic_warnings = []
        if not duplicates.empty:
            dup_summary = duplicates.groupby('account_code')['currency'].apply(list).to_dict()
            deterministic_warnings.append(
                f"Detected duplicate account codes in raw TB: {dup_summary}"
            )

        # Extract unique accounts for semantic mapping
        unique_accounts = tb_df[['account_code', 'account_name']].drop_duplicates().astype(str).to_dict(orient="records")

        user_prompt = f"Map these raw trial balance accounts to the target COA:\n{json.dumps(unique_accounts, indent=2)}"

        # --- AI Reasoning Gate 2: Query LLM for Semantic Mapping ---
        try:
            completion = self.client.beta.chat.completions.parse(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": self._build_system_prompt()},
                    {"role": "user", "content": user_prompt}
                ],
                response_format=MappingBatchResponse
            )
            raw_mappings = completion.choices[0].message.parsed.mappings
        except Exception as e:
            print(f"[API Error / Fallback Mode]: {e}")
            # Fallback mock response for testing without active API key
            return self._mock_fallback_response(unique_accounts, deterministic_warnings)

        # --- Deterministic Gate 3: Thresholding & Escalation Routing ---
        approved_mappings = []
        human_escalations = []

        for item in raw_mappings:
            mapping_data = item.model_dump()
            if item.confidence_score >= self.confidence_threshold:
                approved_mappings.append(mapping_data)
            else:
                mapping_data["escalation_reason"] = (
                    f"Low confidence ({item.confidence_score:.2f} < threshold {self.confidence_threshold})"
                )
                human_escalations.append(mapping_data)

        return {
            "deterministic_warnings": deterministic_warnings,
            "approved_mappings": approved_mappings,
            "human_escalations": human_escalations
        }

    def _mock_fallback_response(self, unique_accounts: List[Dict], warnings: List[str]) -> Dict[str, Any]:
        """Provides a deterministic structure when testing offline."""
        approved = []
        escalations = []
        
        coa_codes = set(self.coa_df['account_code'].astype(str))

        for acc in unique_accounts:
            code = str(acc['account_code'])
            name = str(acc['account_name'])
            
            if code in coa_codes:
                approved.append({
                    "raw_account_code": code,
                    "raw_account_name": name,
                    "suggested_coa_code": code,
                    "suggested_coa_name": name,
                    "confidence_score": 0.98,
                    "reasoning": "Exact match found in COA."
                })
            else:
                escalations.append({
                    "raw_account_code": code,
                    "raw_account_name": name,
                    "suggested_coa_code": "1150",
                    "suggested_coa_name": "Other Current Assets",
                    "confidence_score": 0.45,
                    "reasoning": "Orphan account code not found in target COA.",
                    "escalation_reason": "Low confidence (0.45 < threshold 0.85)"
                })

        return {
            "deterministic_warnings": warnings,
            "approved_mappings": approved,
            "human_escalations": escalations
        }


# 3. Execution Entry Point
if __name__ == "__main__":
    # Ensure output directory exists
    os.makedirs("output", exist_ok=True)

    mapper = TrialBalanceMapperAgent(
        coa_filepath="chart_of_accounts.csv",
        confidence_threshold=0.85
    )

    print("Running Trial Balance Mapper Agent...")
    output = mapper.process_trial_balance(tb_filepath="trial_balance.csv")

    # Save outputs to JSON trace file
    with open("output/mapping_results.json", "w") as f:
        json.dump(output, f, indent=2)

    print("\n================ DETERMINISTIC WARNINGS ================")
    for w in output["deterministic_warnings"]:
        print(f"{w}")

    print(f"\n================ APPROVED MAPPINGS ({len(output['approved_mappings'])}) ================")
    print(f"Sample: {json.dumps(output['approved_mappings'][:2], indent=2)}")

    print(f"\n================ HUMAN ESCALATIONS ({len(output['human_escalations'])}) ================")
    print(json.dumps(output["human_escalations"], indent=2))
    
    print("\n Results successfully saved to output/mapping_results.json")