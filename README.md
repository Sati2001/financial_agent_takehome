# AI Agentic Engineer Take-Home Assignment

System architecture and working prototype slice for an AI-native financial reporting platform.

## Repository Structure

```text
.
├── architecture_doc.md       # Full System Architecture & Design
├── reflection.md             # 1-Page Engineering Reflection
├── mapper_agent.py           # Working Prototype (Slice 1: TB -> COA Mapper)
├── requirements.txt          # Dependencies
├── README.md                 # Setup & Run Instructions
│
├── chart_of_accounts.csv     # Input data
├── trial_balance.csv
├── manual_adjustments.json
├── prior_period_tb.csv
├── fx_rates.csv
│
└── output/                   # Execution outputs & logs
    └── mapping_results.json