# WorkForce

## Cloud viva demo

This is the cloud edition of the WorkForce college project. It creates its own fictional CRM and HRM records and offers the employee picker on first startup. Use the sample password `1234567890` with a fictional employee account.

The hosted sign-in lasts for the active Streamlit tab session. Reloading or reopening the app can require signing in again.

The HRM sidebar includes the Dashboard, HR Inbox, People, Time & Leave, Payroll, Onboarding & Offboarding, and Reports & Activity. HR staff can work with their own requests, payslips, and assigned tasks. HR leadership can review and manage company records.

The VP of HR or CHRO can complete a pending payslip from **Payroll → View or download payslip**, or save edited amounts and complete it from **Prepare or update a payslip**.

Deploy `app.py` on Streamlit Community Cloud using Python 3.12. The app initializes a new SQLite database when its local files are reset. Keep the cloud workspace limited to fictional records.
