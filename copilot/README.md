# Microsoft 365 Copilot path (planned)

Nothing here is built yet. Many hospitals cover Microsoft 365 for patient data
under their agreement with Microsoft, which makes it the likeliest place to
fill the sheet with real patients. Confirm coverage with IT and compliance
first, and use Copilot's default model: other models offered inside Copilot
may not fall under the same agreement.

Options, from simplest to most exact:

1. **Copilot in Word.** Keep the release .docx on your work OneDrive, open a
   copy each day, and ask Copilot to fill each block. It can shift the table
   layout, so check before printing. A prompt to paste would live here.
2. **Mail merge.** A version of the template with merge fields, filled from an
   Excel list. It stays in Word and Excel and keeps the layout exact.
3. **Power Automate "Populate a Word template".** Fills tagged content
   controls exactly. It needs a premium license.

Any of these would be generated from `rounding_sheet.py`, so the layouts stay
in step.
