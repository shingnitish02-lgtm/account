# Business Ledger Pro

Single-user Flask + PostgreSQL business accounting/inventory app for sales, purchases, GST invoices, stock, party ledgers and bank/cash entries.

## Included
- Dashboard
- Multi-item sales invoices with GST and printable PDF
- Multi-item purchase bills
- Automatic stock increase/decrease
- Stock adjustment and low-stock view
- Customer and supplier masters
- Customer/supplier ledger
- Bank/Cash/UPI/Cheque receipt & payment entries
- Stock valuation and GST summary reports
- Business/GSTIN/invoice settings
- Change password
- Render-ready PostgreSQL configuration

## Local
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```
Default login: `admin` / `admin123`. Change it immediately after first login.

## Render
Create a PostgreSQL database, copy its internal `DATABASE_URL` into the web service environment, and set a strong `SECRET_KEY`.
Build command: `pip install -r requirements.txt`
Start command: `gunicorn app:app`

**Important:** This is an operational small-business ledger, not a statutory accounting/tax compliance system. Verify GST invoice/tax rules with your accountant before relying on reports for filing.
