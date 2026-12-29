# Accessibility policy

This project is primarily an HTTP API and does not contain a graphical user interface.

## API accessibility controls

- Stable, machine-readable JSON response shapes
- Explicit HTTP status codes
- Stable error codes: `INVALID_AMOUNT`, `INVALID_AMOUNT_PRECISION`, `INVALID_CURRENCY`, and `NOT_FOUND`
- `Content-Type: application/json` responses
- Locale-independent numeric values
- ASCII route and field names
- Terminal-readable PASS/FAIL output and JUnit reports

## Documentation accessibility

- Markdown headings and tables provide a linear reading structure.
- Case IDs connect test documentation, source collection, runner output, and reports.
- Evidence must avoid secrets and redact host-specific details.

## Limitations

No visual interface or assistive-technology testing is applicable until a UI is introduced. Any future UI must provide keyboard operation, visible focus, text alternatives, contrast verification, form labels, error association, and WCAG 2.2 AA review.
