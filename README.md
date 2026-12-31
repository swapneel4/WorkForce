# WorkForce

## Cloud viva demo

This is the cloud edition of the WorkForce college project. Choose `honda-admin`, `shoei-admin`, or `brembo-admin` from the **Company ID** dropdown and enter the same sample password as the employee accounts to open the selected company's login page.

On the company login page, choose **CRM Management**, **CRM Employee**, **HRM Management**, or **HRM Employee**. Select an eligible employee and use the sample password `1234567890`. The company name appears in the sidebar after sign-in. **Sign out** returns to the company login. **Switch company** returns to the admin login.

The hosted sign-in lasts for the active Streamlit tab session. Reloading or reopening the app can require signing in again.

Each company's fictional dataset covers all 11 departments and is stored in a separate SQLite file. Shoei's data features helmet dealers, visor design, and rider support. Brembo's data features brake systems, caliper testing, and workshop partners. CRM has linked partners, project milestones and approval decisions. HRM has reporting lines, leave requests, attendance corrections, checklists, salary structures and six months of payroll examples. Select the next pay month in **Payroll → Prepare** to try payslip generation and deduction review.

The CRM sidebar includes the existing department dashboard, Work Queue, Department Records, Approvals, Projects & Tasks, Contacts & Partners, and Reports & Activity. Employees and managers see their assigned work. VPs and CXOs review records and assign work across their own department.

In Finance, save an invoice or expense claim under **Department Records**. Once the Finance VP or CFO approves it under **Approvals**, open the same record to log a partial or full payment. Its balance, dashboard figures, and history reflect the saved payment.

The HRM sidebar includes the Dashboard, HR Inbox, People, Time & Leave, Payroll, Onboarding & Offboarding, and Reports & Activity. HR staff can work with their own requests, payslips, and assigned tasks. HR leadership can review and manage company records.

**Onboarding workflows** in Onboarding & Offboarding tracks the session, training, project allocation and employee feedback in order. Project allocation creates an assigned handover task. HR Management reviews the submitted feedback to close the case.

CRM accounts can submit leave and work on assigned onboarding stages through **My Requests**. HR accounts submit leave through **Time & Leave**. HR Management reviews leave in **HR Inbox**. The requester receives an in-app notification with the outcome and reviewer note, and approved days update the leave balance.

The VP of HR or CHRO can set effective-month salary structures under **People → Compensation**, review exceptions and generate missing payslips under **Payroll → Prepare**, and record payments through the **Salary register**. Payslips are available as PDF downloads. The register records payment details and correction history, and **Reports** provides monthly totals.

Deploy `app.py` on Streamlit Community Cloud using Python 3.12. The app initializes a new SQLite database when its local files are reset. Keep the cloud workspace limited to fictional records.
