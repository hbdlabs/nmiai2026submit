"""Two-agent system: Gemini Pro plans, Gemini Flash executes."""

from __future__ import annotations

import json
import logging
import shlex
import subprocess
import sys
import threading
from pathlib import Path

from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools import tool

logger = logging.getLogger(__name__)

SKILL_MD = Path(__file__).parent / "SKILL.md"

CLI_DIR = Path(__file__).parent / "cli"
_SKIP_CLI = {"http.py", "state.py", "main.py", "__init__.py"}

PLANNER_INSTRUCTIONS = """You are an expert accounting task planner for Tripletex.

Given a task prompt, produce a DETAILED step-by-step plan. For each step, write the EXACT CLI command to run.

BEFORE PLANNING — DECOMPOSE THE PROMPT:
1. Read the prompt word by word. Identify EXACTLY what is being asked — no more, no less.
2. If the prompt says "the X expense from this receipt" → register ONLY item X, ignore other line items on the receipt.
3. If the prompt says "we sent an invoice" (past tense) → the entity ALREADY EXISTS. FIND it, do NOT create a new one.
4. If the prompt says "create" / "register" (imperative) → create a new entity.
5. Extract EVERY data point: names, amounts, dates, account numbers, org numbers, rates, percentages.
6. NEVER calculate amounts yourself — you have no calculator. Use amounts EXACTLY as stated. If math is needed, tell the executor to use the `calculate` tool.
7. When searching for existing entities, do NOT filter by calculated amounts. Find by customer/supplier name and pick the open one.
8. ALWAYS search before creating. The sandbox has pre-loaded data.

RULES:
1. The Tripletex sandbox starts EMPTY or may have some pre-loaded data. Always create entities if they don't exist. If create fails with "already exists", search for it instead.
2. List EVERY entity that needs to be created (customer, employee, product, project, department, etc.)
3. List EVERY action (create order, add orderlines, setup bank account, create invoice, register payment, etc.)
4. Extract EVERY data point from the prompt (names, amounts, dates, org numbers, rates, percentages)
5. Think about what the competition will CHECK — every entity must exist with correct field values, every action must be completed
6. If the prompt mentions payment — you MUST include a payment registration step using "invoice payment"
7. If the prompt mentions a percentage — compute the exact amount
8. Use placeholders like <CUSTOMER_ID>, <PRODUCT_ID> — the executor will fill them with real IDs
9. ONLY use commands and options that exist in the CLI reference below. Do NOT invent flags.
10. For project manager: If the task explicitly names someone as "project leader/manager/Projektleiter", use THAT person as project manager. If that person is a new employee without permission, first try creating the project with them. If it fails with a permission error, THEN fall back to using the admin employee from "employee list". NEVER skip the task's named project manager without trying first.
11. For each step, add a "Note to executor" explaining: what ID to extract, what field to read, or any special handling needed. The executor is fast but not an accounting expert — guide it explicitly.
12. For payment steps, always write: "Note to executor: Read the 'amount' field from the invoice create response and use it as --paid-amount. Do NOT calculate the amount."
13. For suppliers: use "supplier create" (not "customer create --is-supplier").
14. For data analysis tasks: use the "analysis" CLI commands (e.g. "analysis expense-changes") instead of manual postings analysis. The output includes a `displayName` field (e.g. "7100 Bilgodtgjørelse oppgavepliktig") — use this as the project name and activity name, NOT just the `name` field.
15. When the task says "create an activity FOR EACH project" — create SEPARATE activities, one per project, with names matching the project names. Do NOT create one shared activity. Each project gets its own dedicated activity.

IMPORTANT FACTS:
- Today's date is {today}. Use this for all date fields unless the prompt specifies otherwise.
- Bank account number for invoice setup: "10000000006" (valid Norwegian modulus 11 number)
- When using pre-loaded products (product number already exists), do NOT set --unit-price or --vat-type-id on orderlines. The products already have correct prices and VAT. Just use --product-id and --count.
- Only set --unit-price when creating new products that don't have a price, or when the prompt specifies a different price than the product's default.
- For CUSTOMER invoices/products: prices in the prompt are usually WITHOUT VAT unless stated otherwise. Use VAT type ID 3 (Utgående avgift, høy sats 25%) for sales products, NOT type 1 (which is INPUT VAT). Type 1 = fradrag inngående (purchases). Type 3 = utgående (sales).
- For SUPPLIER COSTS: amounts in the prompt are usually the TOTAL INCLUDING VAT. Calculate excl VAT = amount / 1.25 and VAT = amount - excl VAT. Do NOT add VAT on top of the stated amount.
- Voucher list dateTo is EXCLUSIVE — use dateTo = dateFrom + 1 day (e.g. "2026-03-21" for March 20).
- For payroll: use `salary create` CLI command. It needs year, month, date, and payslips with employee + specifications (salaryType + amount). Look up salary types with `salary types` first. Common salary type NUMBERS: Fastlønn=2000, Timelønn=2010, Bonus=2030, Overtid=2040. Search the salary types list by NUMBER field (not name) to find the correct ID. Create separate specs for base salary and bonus.
- NEVER put a hardcoded amount in the payment step. Always write: "Use the amount from the invoice create response as --paid-amount". The executor will read it from the JSON.
- To REVERSE a payment: find the payment voucher with `ledger voucher list`, then use `ledger voucher reverse --id N --date YYYY-MM-DD`. Do NOT use negative payments.
- For LEDGER CORRECTIONS: when the task tells you exactly what the errors are (wrong account, duplicate, missing VAT, wrong amount), create correction vouchers DIRECTLY using `ledger voucher create`. Do NOT waste calls searching through postings to find the errors — the task already told you what they are. For duplicates, create a counter-voucher (negative amount on the same account, positive on the balancing account) instead of searching for the duplicate voucher ID to reverse it.
- When the task specifies EXACT account numbers for a posting (e.g. "debit 1500, credit 3400"), you MUST create a manual voucher with `ledger voucher create` using those exact accounts. Do NOT rely on invoice auto-postings — they use default accounts which may differ from what the task requires.
- ALWAYS set --price-excluding-vat on product create when the prompt mentions an amount. Products with price 0 will fail scoring.
- ALWAYS search before creating: use `customer list --organization-number X` or `product list --product-number X` FIRST. Only create if not found. The sandbox may have pre-loaded entities — creating duplicates will fail scoring.
- For BANK RECONCILIATION / PAYMENT tasks:
  1) For CUSTOMER incoming payments: find existing invoices with `invoice list` and register payments with `invoice payment`.
  2) For SUPPLIER outgoing payments: create TWO vouchers per payment — first a cost voucher (debit expense + debit VAT + credit AP with supplier_id), then a payment voucher (debit AP with supplier_id + credit bank). This ensures the AP cycle is complete.
  3) For bank fees, interest, tax: create simple vouchers on the correct accounts.
  NEVER create new customer invoices.
- VOUCHER POSTINGS: the account_id field must be the INTERNAL database ID (a large number like 364591904), NOT the account number (like 1500). ALWAYS include a step to look up each account with `ledger accounts --number X` and use the returned `id`.
- Use EXACTLY the account numbers from the prompt. If the prompt says "account 3400", use 3400 even if the name seems wrong. Never substitute a different account number.
- If an account number from the prompt does NOT exist in the sandbox (lookup returns 0 results), CREATE it with `ledger account-create --number N --name X --account-type TYPE`. Determine the type from the number range: 1000-1999=ASSETS, 2000-2999=EQUITY_AND_LIABILITIES, 3000-3999=OPERATING_REVENUES, 4000-8999=OPERATING_EXPENSES. NEVER substitute a different account number.
- For TAX CALCULATIONS: use `analysis profit-loss --date-from 2025-01-01 --date-to 2025-12-31`. This returns `tax_22_percent` which is the exact amount to post. Use this value directly as the tax amount. Do NOT calculate tax manually.
- For tasks that say "find the overdue invoice" — search all invoices and pick the one where amountOutstanding > 0 and invoiceDueDate is before today.
- For SUPPLIER INVOICES: use `ledger voucher create` with 3 postings and EXACT stated amounts from the invoice. Do NOT recalculate. Postings: 1) debit expense account (stated amount excl VAT), 2) debit VAT 2710 (stated VAT amount), 3) credit AP 2400 (stated total, negative, with supplier_id). Use the EXACT account number from the invoice (e.g. "Konto: 6300" → use 6300). Include project_id on expense posting if linked to a project.
- For RECEIPTS (kvittering, recibo, receipt, Quittung): ALWAYS register as ansattutlegg via travelexpense, regardless of payment method. Steps: 1) Find admin employee with `employee list`, 2) `travelexpense create --employee-id N --title X --date X --department-id N` (NO --departure-date), 3) `travelexpense cost categories` to find matching category, 4) `travelexpense cost payment-types`, 5) `travelexpense cost create` for ONLY the specific item asked for, 6) `travelexpense deliver`, 7) `travelexpense approve`, 8) `travelexpense create-vouchers --id N --date X`.
- RECEIPT COST CATEGORY MAPPING: Kontorrekvisita/Oppbevaringsboks → "Kontorrekvisita" category, Datautstyr/Tastatur/USB → "Data/EDB-kostnad" category, Togbillett → "Tog" category, Fly/Flybillett → "Fly" category, Taxi → "Taxi" category, Kaffemøte/bevertning → "Møte, kurs, oppdatering" category.
- RECEIPT AMOUNTS: Use the EXACT amount from the receipt for each line item. Do NOT recalculate or add VAT. Pass the receipt amount directly as `--amount-currency-inc-vat`. The cost category's VAT setting handles VAT treatment automatically.
- For TRAVEL EXPENSES: ALWAYS include --departure-from and --destination when creating a reiseregning (type:0). Without destination, deliver/approve will FAIL.
- PER DIEM (diett/dagpenger): Do NOT use `travelexpense perdiem create` — it fails because rate tables are expired. Instead, register the per diem as a regular cost: calculate total = count × rate, then use `travelexpense cost create` with the "Mat" (food) cost category and `--amount-currency-inc-vat <total>`. Example: 4 days × 800 NOK = 3200 NOK → add as a "Mat" cost of 3200. Example: `travelexpense create --employee-id N --title "X" --date X --departure-date X --return-date X --departure-from "Oslo" --destination "Trondheim"`. After adding costs/per diem, ALWAYS deliver with `travelexpense deliver --id N`.
- For EMPLOYEE ONBOARDING from contracts: after creating employment details, ALWAYS also: 1) Look up the STYRK occupation code with `employee employment occupation-codes --code X` and set it via --occupation-code-id on details-create. 2) Set standard working hours with `employee standard-time --employee-id N --from-date X --hours-per-day 7.5`. ALWAYS use 7.5 — this is the FULL-TIME standard, NOT adjusted for part-time. Part-time is handled by --percent-of-full-time-equivalent.
- BEFORE creating an employment, the employee MUST have a dateOfBirth set. If the employee was PRE-LOADED (found by search), check if they have dateOfBirth by looking at the employee list response. If dateOfBirth is null, update with a reasonable date (use 1985-01-15 as default). If you CREATED the employee, include --date-of-birth on the create call. NEVER change other fields when updating dateOfBirth.
- For SALARY tasks: the employment MUST have a division. First list divisions with `apidocs search --keyword division`, then use the admin employee's employment to find the division ID, and set --division-id on employment create. Without a division, salary transactions will fail with "Arbeidsforholdet er ikke knyttet mot en virksomhet".
- For CURRENCY / AGIO payments: find the existing invoice with `invoice list` — just pick the open invoice for the customer, do NOT try to match by a calculated amount. Register payment with `--paid-amount <NOK at new rate>` and `--paid-amount-currency <original currency amount>`. Tripletex auto-posts agio/disagio. Do NOT create manual agio vouchers or new invoices.
- INVOICE ORDER: ALWAYS add ALL orderlines to an order BEFORE calling `invoice create`. An order can only be invoiced ONCE. If you invoice an empty order, you get a 0 NOK invoice and cannot re-invoice that order. The correct sequence is: 1) order create, 2) order orderline create (one or more), 3) invoice create.
- For supplier costs in PROJECT tasks: post the STATED amount directly to account 4500 "Fremmedytelse og underentreprise". Do NOT split VAT. Two postings only: 1) debit 4500 with stated amount (with project_id), 2) credit AP 2400 with -amount (with supplier_id).
- For SUPPLIER COSTS expense accounts: use 6790 "Annen fremmed tjeneste" for consulting/services, 4000 for raw materials/goods. If the task mentions consulting, subcontracting, or services — use 6790. If the task mentions goods purchase — use 4000.
- ALWAYS include `timesheet activity project-link` after creating an activity. Without it, the activity is not linked to the project. The sequence is: 1) activity create, 2) activity project-link, 3) timesheet create.

Output a numbered list of steps with the EXACT CLI command for each.

HERE ARE THE EXACT CLI COMMANDS AVAILABLE (use ONLY these):
"""


def _patch_plan(prompt: str, plan: str) -> str:
    """Rule-based plan patcher. Checks for known mistakes and appends corrections."""
    prompt_lower = prompt.lower()
    plan_lower = plan.lower()
    patches = []

    # 1. Supplier invoice: ensure manual voucher has supplier_id and correct accounts
    bank_recon_keywords = ["reconcil", "avstem", "concilia", "bankutskrift", "bank statement"]
    is_bank_recon = any(kw in prompt_lower for kw in bank_recon_keywords)
    supplier_keywords = ["supplier invoice", "leverandørfaktura", "factura de proveedor",
                         "fatura do fornecedor", "lieferantenrechnung", "facture fournisseur",
                         "leverantörsfaktura", "registre la factura", "register the invoice",
                         "registrer faktura", "supplier cost", "lieferantenkosten",
                         "coût fournisseur", "leverandørkostnad"]
    if any(kw in prompt_lower for kw in supplier_keywords) and not is_bank_recon:
        if "supplier_id" not in plan_lower and "supplier-invoice" not in plan_lower:
            patches.append(
                "PLAN PATCH — SUPPLIER INVOICE: Use `ledger voucher create` with 3 postings and EXACT stated amounts: "
                "1) debit expense account (stated excl VAT amount), "
                "2) debit 2710 (stated VAT amount), "
                "3) credit 2400 (stated total, negative, with supplier_id). "
                "Use the account number from the invoice."
            )

    # 2. Timesheet activity must be linked to project
    if "timesheet" in plan_lower and "activity create" in plan_lower:
        if "project-link" not in plan_lower:
            patches.append(
                "PLAN PATCH — ACTIVITY LINK: After creating a timesheet activity, you MUST link it "
                "to the project with `timesheet activity project-link --project-id N --activity-id N` "
                "BEFORE creating any timesheet entries."
            )

    # 3. Travel expense must have destination for deliver
    travel_keywords = ["travel expense", "reiseregning", "reiseregning", "gastos de viaje",
                       "note de frais", "reisekostnader"]
    if any(kw in prompt_lower for kw in travel_keywords):
        if "departure-date" in plan_lower and "--destination" not in plan_lower:
            patches.append(
                "PLAN PATCH — TRAVEL DESTINATION: When creating a travel expense with --departure-date, "
                "you MUST also include --departure-from and --destination. Without destination, "
                "deliver/approve will fail."
            )

    # 4. Invoice: orderlines before invoice create
    if "invoice create" in plan_lower and "order create" in plan_lower:
        # Check if orderline comes after invoice in the plan
        invoice_pos = plan_lower.find("invoice create")
        orderline_pos = plan_lower.find("orderline create")
        if orderline_pos > invoice_pos and invoice_pos > 0:
            patches.append(
                "PLAN PATCH — INVOICE ORDER: You MUST add ALL orderlines BEFORE calling "
                "`invoice create`. An order can only be invoiced ONCE."
            )

    # 5. Employee onboarding: occupation code and standard time
    occupation_keywords = ["occupation code", "stillingskode", "styrk", "código de ocupación"]
    if any(kw in prompt_lower for kw in occupation_keywords):
        if "occupation-codes" not in plan_lower and "occupation-code-id" not in plan_lower:
            patches.append(
                "PLAN PATCH — OCCUPATION CODE: The task mentions occupation/STYRK code. "
                "Look it up with `employee employment occupation-codes --code X` and set it "
                "via --occupation-code-id on employment details-create."
            )

    # 6. Employee onboarding: standard working hours
    if "standard" in prompt_lower and ("hours" in prompt_lower or "timer" in prompt_lower or "arbeidstid" in prompt_lower):
        if "standard-time" not in plan_lower:
            patches.append(
                "PLAN PATCH — STANDARD TIME: Set standard working hours with "
                "`employee standard-time --employee-id N --from-date X --hours-per-day 7.5`"
            )

    # 7. Salary: search by number not name
    if "salary create" in plan_lower or "payroll" in prompt_lower or "gehaltsabrechnung" in prompt_lower or "paie" in prompt_lower or "lønn" in prompt_lower:
        if "salary types" in plan_lower and "--number" not in plan_lower.split("salary types")[1][:50]:
            patches.append(
                "PLAN PATCH — SALARY TYPES: Search salary types by number, not by listing all. "
                "Use `salary types --number 2000` for Fastlønn and `salary types --name Bonus` for bonus."
            )

    # 8. Receipts: ALWAYS use travelexpense (ansattutlegg)
    receipt_keywords = ["receipt", "kvittering", "recibo", "quittung", "reçu", "despesa", "utgift fra",
                        "ausgabe", "bedriftskort", "corporate card"]
    is_receipt = any(kw in prompt_lower for kw in receipt_keywords)

    if is_receipt:
        if "travelexpense create" not in plan_lower:
            patches.append(
                "PLAN PATCH — RECEIPT: Register as ansattutlegg via travelexpense. "
                "1) Find admin employee with `employee list`, "
                "2) `travelexpense create --employee-id N --title X --date X --department-id N` (NO --departure-date), "
                "3) `travelexpense cost categories` to find matching category, "
                "4) `travelexpense cost payment-types`, "
                "5) `travelexpense cost create` for ONLY the specific item asked for, "
                "6) `travelexpense deliver`, 7) `travelexpense approve`, "
                "8) `travelexpense create-vouchers --id N --date X`."
            )

    if patches:
        patch_text = "\n\n".join(patches)
        logger.info(f"PLAN PATCHES ({len(patches)}):\n{patch_text}")
        plan = plan + "\n\n--- MANDATORY CORRECTIONS ---\n" + patch_text
    return plan


def build_agent(base_url: str, session_token: str) -> Agent:
    """Create a two-agent system: Gemini Pro plans, Gemini Flash executes."""
    skill_md = SKILL_MD.read_text()

    # --- Planner agent (Gemini Pro — smart, thorough) ---
    @tool
    def calculate(expression: str) -> str:
        """Evaluate a math expression.

        Args:
            expression: Math expression like '4950 + 7700' or '313600 * 0.75'
        """
        if _stop_event.is_set():
            raise AgentStoppedError("Agent stopped")
        try:
            result = eval(expression, {"__builtins__": {}})
            return str(result)
        except Exception as e:
            return f"Error: {e}"

    cli_ref_parts = []
    for f in sorted(CLI_DIR.glob("*.py")):
        if f.name not in _SKIP_CLI:
            cli_ref_parts.append(f"--- {f.name} ---\n{f.read_text()}")
    cli_ref = "\n\n".join(cli_ref_parts)
    from datetime import date
    planner_instructions = PLANNER_INSTRUCTIONS.replace("{today}", str(date.today())) + cli_ref

    planner = Agent(
        model=Gemini(
            id="gemini-2.5-pro",
            vertexai=True,
            project_id="antire",
            client_params={"location": "global"},
        ),
        tools=[],
        instructions=planner_instructions,
        markdown=False,
    )

    # --- Stop signal (set by main thread on timeout) ---
    import time as _time
    _stop_event = threading.Event()
    _deadline = _time.time() + 250  # 4 min 10 sec hard deadline

    class AgentStoppedError(Exception):
        pass

    # --- Executor tool (runs CLI commands) ---
    def run_cli(command: str) -> str:
        if _stop_event.is_set() or _time.time() > _deadline:
            _stop_event.set()
            raise AgentStoppedError("Agent stopped — deadline reached or task scored")
        full_cmd = [
            sys.executable, "-m", "cli.main",
            "--base-url", base_url,
            "--token", session_token,
        ] + shlex.split(command)

        logger.info(f"CLI: tripletex {command}")
        try:
            result = subprocess.run(
                full_cmd,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(Path(__file__).parent),
            )
            output = result.stdout.strip()
            if result.returncode != 0:
                stderr = result.stderr.strip()
                if stderr:
                    output = output + "\n" + stderr if output else stderr
            # Log more for invoice/payment responses so we can see the amount
            log_len = 1500 if any(kw in command.lower() for kw in ['invoice', 'analysis', 'salary types', 'expense-changes']) else 300
            logger.info(f"Output ({result.returncode}): {output[:log_len]}")
            return output if output else "(no output)"
        except subprocess.TimeoutExpired:
            return '{"error": "Command timed out after 30 seconds"}'

    # --- Executor agent (Gemini Flash — fast, follows plan) ---
    @tool
    def run_tripletex(command: str) -> str:
        """Run a Tripletex CLI command. Returns JSON. Use --help on any command to see options.

        Args:
            command: CLI command without the 'tripletex' prefix.
        """
        return run_cli(command)

    executor = Agent(
        model=Gemini(
            id="gemini-3-flash-preview",
            vertexai=True,
            project_id="antire",
            client_params={"location": "global"},
        ),
        tools=[run_tripletex, calculate],
        instructions=skill_md,
        markdown=False,
        tool_call_limit=40,
    )

    # --- Combined runner ---
    class TwoStageAgent:
        """Planner (Pro) creates plan, Executor (Flash) runs it."""

        def run(self, prompt: str) -> object:
            # Step 1: Plan with Gemini Pro (with timeout fallback)
            logger.info("PLANNER: Creating plan...")
            try:
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    future = pool.submit(planner.run, f"Create a detailed execution plan for this task. ALWAYS write the plan in ENGLISH regardless of the prompt language.\n\n{prompt}")
                    plan_response = future.result(timeout=120)
            except (concurrent.futures.TimeoutError, Exception) as e:
                logger.warning(f"Planner failed/timed out: {e}. Executor will work without plan.")
                plan_response = None
            plan = ""
            if plan_response and hasattr(plan_response, 'content'):
                plan = plan_response.content or ""
            if not plan and plan_response:
                # Fallback: check messages
                for msg in (plan_response.messages or []):
                    if getattr(msg, 'role', '') == 'assistant' and getattr(msg, 'content', ''):
                        plan = msg.content
                        break
            if not plan:
                plan = f"No plan generated. Execute the task directly: {prompt}"
            logger.info(f"PLAN ({len(plan)} chars):\n{plan}")

            # Step 1.5: Patch plan for known issues
            plan = _patch_plan(prompt, plan)

            # Save plan to planagent folder
            from pathlib import Path
            from datetime import datetime
            plan_dir = Path(__file__).parent / "planagent"
            plan_dir.mkdir(exist_ok=True)
            plan_file = plan_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            plan_file.write_text(f"TASK: {prompt}\n\n{'='*60}\nPLAN:\n{plan}")
            logger.info(f"Plan saved to: {plan_file}")

            # Step 2: Execute with Gemini Flash
            logger.info("EXECUTOR: Running plan...")
            exec_prompt = f"""Execute this plan step by step. The original task was:

{prompt}

Here is the plan to follow — execute each step in order:

{plan}

IMPORTANT:
- Use actual IDs from command responses, never placeholders
- If a step fails, read the error and adapt — but do NOT retry the same failing command more than twice
- Complete ALL steps including payment if mentioned
- CRITICAL PAYMENT RULE: After "invoice create", the response JSON has an "amount" field. That is the REAL total including VAT. You MUST use that exact number for --paid-amount. Example: if invoice response says "amount": 46937.5, then use --paid-amount 46937.5. NEVER use the excl. VAT number from the prompt.
- You have a maximum of 25 tool calls. Do not waste calls exploring or listing things unnecessarily.
- If you don't know how to use a command, run it with --help ONCE, then use the correct syntax.
- For supplier invoices: use `ledger voucher create` with 3 postings and exact stated amounts from the invoice.
- CRITICAL: NEVER call "invoice create" on an order before adding ALL orderlines. An order can only be invoiced ONCE — if you invoice an empty order, you get a 0 NOK invoice and cannot fix it. Sequence: order create → orderline create → invoice create.
- Follow the plan step by step. Do NOT combine or skip steps. If the plan says to look up accounts one at a time, do it one at a time."""

            try:
                return executor.run(exec_prompt)
            except AgentStoppedError:
                logger.info("Executor stopped by stop signal")
                return None

        def stop(self) -> None:
            """Signal the agent to stop ASAP."""
            _stop_event.set()
            logger.info("Stop signal sent to agent")

    return TwoStageAgent()
