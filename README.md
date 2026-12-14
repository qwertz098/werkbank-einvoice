# werkbank-einvoice

A small Python library that reads electronic invoices into one plain dict, and checks the result for plausibility.
It is shared by two apps of the Werkbank suite: **Docs** (document management) and **MiniERP** (ERP), so both read
invoices the same way. Licence: Apache-2.0.

What it reads:

| Input | Syntax | Typical names |
|---|---|---|
| XML file | UBL 2.1 `Invoice` and `CreditNote` | XRechnung (UBL), Peppol BIS Billing |
| XML file | UN/CEFACT CII `CrossIndustryInvoice` | XRechnung (CII), ZUGFeRD 2.x, Factur-X |
| PDF (PDF/A-3) with the XML attached | either of the above | ZUGFeRD, Factur-X, XRechnung in a PDF |

In a PDF the attachment is chosen by name: `factur-x.xml`, `zugferd-invoice.xml`, `xrechnung.xml`,
`ZUGFeRD-invoice.xml` (ZUGFeRD 1.0), then the same names in any case, then the first other `*.xml` attachment.

The data is structured, not recognised: no OCR, no guessing. The result is still a **proposal**: an app shows it to a
person, who confirms it before anything is booked. Matching the seller to a supplier or the order reference to an
order is the app's job.

## Install

Until there is a release on PyPI, install from GitHub:

```sh
pip install "werkbank-einvoice @ git+https://github.com/qwertz098/werkbank-einvoice"
```

The same line works in a `requirements.txt`; add `@<tag>` to the URL to take a given release. Python 3.15 or newer.
Dependencies: [lxml](https://lxml.de/) and [pypdf](https://pypdf.readthedocs.io/) (both BSD-3-Clause), newest
versions, lower bounds only.

## Use

```python
from werkbank_einvoice import EInvoiceError, check, read

try:
    result = read(data, "invoice.pdf")      # bytes of an XML file or a PDF; the file name is optional
except EInvoiceError as exc:
    ...                                     # exc.code, exc.message (English) -> answer 422
warnings = check(result)                    # [InvoiceWarning]
for w in warnings:
    print(w.code, w.text("de"))             # sum_mismatch Netto plus Steuer ergibt nicht den Bruttobetrag.
```

### API

| Name | What it does |
|---|---|
| `read(data: bytes, filename: str \| None = None) -> dict` | The invoice as a dict (see [Output](#output)). Raises `EInvoiceError`. |
| `check(result: dict) -> list[InvoiceWarning]` | Plausibility warnings for a result of `read()`. |
| `InvoiceWarning` | `code` (stable), `values` (the amounts its text shows, as strings), `text(lang)`, `message` (English), `as_dict(lang)` → `{code, message, values}`; `str(w)` is the English text. |
| `messages(lang) -> dict[str, str]` | All warning texts of one language, `{code: template}`; fill with `template.format(**w.values)`. |
| `language(tag) -> str` | One of `LANGUAGES` for a tag such as `de-CH` or `zh_Hans`; English when unknown. |
| `EInvoiceError` | Subclass of `ValueError` with `code`, `message` (English) and `params` (the variable part of the message). |
| `LANGUAGES`, `WARNING_CODES`, `ERROR_CODES`, `MESSAGES` | The constants below. |
| `MAX_INPUT_BYTES`, `MAX_XML_BYTES`, `MAX_PDF_ATTACHMENTS`, `PDF_XML_NAMES` | The limits and attachment names (see [Safety](#safety)). |

### Errors

`EInvoiceError.code` is one of these; apps answer all of them with HTTP 422.

| Code | When | `message` | `params` |
|---|---|---|---|
| `no_einvoice` | Neither XML nor a PDF; a PDF without an invoice XML attachment; an unreadable or encrypted PDF; a PDF over 50 MB. | `The file contains no electronic invoice (embedded XML).` (over 50 MB: says so) | – |
| `unsupported_format` | XML, but the root is neither `CrossIndustryInvoice` nor `Invoice`/`CreditNote`. | `The XML format "Foo" is not supported (expected: CII or UBL).` | `root` (at most 60 characters) |
| `unreadable_xml` | Broken XML; XML over 20 MB; a DOCTYPE or ENTITY declaration; a PDF attachment that exceeds a safety limit (decompression bomb). | `The embedded XML cannot be read: <reason>` | `reason` |

The messages are English. An app with its own i18n translates by `code` and fills in `params`.

### Warnings

`check()` returns the warnings in this order; each `code` is stable.

| Code | When | English text |
|---|---|---|
| `bad_amount` | An amount, quantity or rate is there but no decimal number (see `bad_amounts`). | An amount is not a number and was left out. |
| `lines_mismatch` | The line totals differ from the net total by more than 0.05. | The lines add up to {lines}, but the invoice states a net amount of {net} (allowances, charges or extra costs?). |
| `sum_mismatch` | Net plus tax differs from the gross total by more than 0.02. | Net plus tax does not give the gross amount. |
| `no_number` | The invoice number is missing. | The invoice number is missing. |
| `no_issue_date` | The invoice date is missing. | The invoice date is missing. |
| `no_seller` | The seller's name is missing. | The seller's name is missing. |
| `no_currency` | The currency is missing. | The currency is missing. |
| `no_gross` | The gross total is missing. | The gross amount is missing. |

Texts exist in English, German, French, Spanish, Italian, Chinese and Japanese (`en de fr es it zh ja`); an unknown
language falls back to English. `{lines}` and `{net}` are amounts with two decimals and a decimal point (`1026.00`).

## Output

`read()` returns this dict. **Field names and structure are a contract** that Docs and MiniERP rely on; changing
them needs a new major version. Numbers are floats (or `null`), dates ISO 8601 strings `yyyy-mm-dd` (or `null`),
every other value a string or `null`.

```jsonc
{
  "format": "cii",                      // "cii" or "ubl"
  "profile": "urn:cen.eu:en16931:2017", // CII guideline / UBL CustomizationID
  "number": "RE-2026-0815",
  "type_code": "380",                   // UNTDID 1001: 380 invoice, 381 credit note, ...; UBL default 380 / 381
  "issue_date": "2026-12-01",
  "due_date": "2026-12-31",
  "payment_terms": null,
  "currency": "EUR",
  "seller": {"name": "Muster Armaturen GmbH", "vat_id": "DE123456789", "tax_number": null, "street": "Hauptstr. 1",
             "zip": "70173", "city": "Stuttgart", "country": "DE", "email": null,
             "iban": "DE02120300000000202051", "bic": null},
  "buyer": {"name": "Beispiel Technik GmbH", "vat_id": null, "tax_number": null, "street": null, "zip": null,
            "city": null, "country": null, "email": null},
  "buyer_reference": "04011000-12345-34", // e.g. the Leitweg-ID
  "order_reference": "B-2026-0042",
  "lines": [{"pos": "1", "text": "Kugelventil DN25", "description": null, "seller_item_id": "KV-100", "qty": 2.0,
             "unit": "C62", "unit_price": 50.0, "net": 100.0, "tax_rate": 19.0, "tax_category": "S"}],
  "tax_groups": [{"rate": 19.0, "basis": 100.0, "tax": 19.0, "category": "S"}],
  "totals": {"net": 100.0, "tax": 19.0, "gross": 119.0, "due": 119.0},
  "source": "xml",                      // always "xml": structured data, not OCR
  "confidence": 1.0                     // 1.0; 0.5 when an amount is no decimal number (bad_amounts)
}
```

Only when an amount, quantity or rate is there but is no decimal number, the result has one more key (since 0.1.1):

```jsonc
  "bad_amounts": [{"field": "totals.gross", "raw": "1,190.00"}, {"field": "lines[0].qty", "raw": "zwei"}]
```

`field` is the place in the result (`totals.<name>`, `lines[<index>].<name>`, `tax_groups[<index>].<name>`, indexes
from 0), `raw` the text as written (at most 40 characters); the value itself is `null`, `confidence` is 0.5 and
`check()` starts with `bad_amount`.

Where each field comes from:

| Field | CII | UBL |
|---|---|---|
| `number`, `type_code`, `issue_date` | `ExchangedDocument/ID`, `TypeCode`, `IssueDateTime` | `cbc:ID`, `InvoiceTypeCode` / `CreditNoteTypeCode`, `IssueDate` |
| `due_date`, `payment_terms` | `SpecifiedTradePaymentTerms/DueDateDateTime`, `Description` | `cbc:DueDate` (else `PaymentMeans/PaymentDueDate`), `PaymentTerms/Note` |
| `seller`, `buyer` | `SellerTradeParty`, `BuyerTradeParty`; VAT ID scheme `VA`, tax number `FC`; `email` from `URIUniversalCommunication`, else the contact's `EmailURIUniversalCommunication` | `AccountingSupplierParty`, `AccountingCustomerParty`; a `PartyTaxScheme` with scheme `VAT` (or none) is the VAT ID, any other scheme the tax number |
| `seller.iban`, `seller.bic` | `PayeePartyCreditorFinancialAccount/IBANID`, `PayeeSpecifiedCreditorFinancialInstitution/BICID` | `PaymentMeans/PayeeFinancialAccount/ID`, `.../FinancialInstitutionBranch/ID` |
| `totals` | `TaxBasisTotalAmount` (missing: `LineTotalAmount`), `TaxTotalAmount`, `GrandTotalAmount`, `DuePayableAmount` | `TaxExclusiveAmount` (missing: `LineExtensionAmount`), `TaxTotal/TaxAmount` in the invoice currency (none: the first `TaxTotal`), `TaxInclusiveAmount`, `PayableAmount` |

IBANs come without whitespace and in upper case. Amounts, quantities and rates are read as XML Schema `xs:decimal`
only: an optional sign, ASCII digits and an optional decimal point, whitespace around it allowed. Anything else
(`NaN`, `INF`, `1e3`, `1_00`, `1,190.00`, `1 000`, digits of other scripts) and numbers no float holds (400 digits)
become `null` and are listed in `bad_amounts`; an empty element is just missing. Amounts are taken as written (no
rounding).

## Safety

Invoices come from outside, so the library treats every input as hostile, on its own, without relying on checks of
the calling app:

- **XML:** a DOCTYPE or ENTITY declaration is refused (searched in the bytes before parsing and checked again after
  parsing, which also catches UTF-16); the lxml parser never resolves entities (`resolve_entities=False`), never loads
  a DTD, never uses the network (`no_network=True`) and keeps libxml2's limits for depth and node size
  (`huge_tree=False`). This rules out XXE, entity expansion ("billion laughs") and fetching remote files.
- **Size:** XML over 20 MB (`MAX_XML_BYTES`, also when decompressed out of a PDF) and PDFs over 50 MB
  (`MAX_INPUT_BYTES`) are refused.
- **PDF:** pypdf runs with tighter limits than its defaults: at most 20 MB decompressed output per stream, limited
  decoding work, at most 100 attachments (`MAX_PDF_ATTACHMENTS`). The limits are set with pypdf's context-local
  configuration for the duration of the call only, so the app's own use of pypdf is untouched. Only the chosen
  attachment is decompressed. Nothing in the PDF is executed or rendered.

What the **app must still do itself**:

- scan uploads for malware (e.g. ClamAV) and decide about quarantine; the library does not judge whether a PDF is
  otherwise dangerous (JavaScript, launch actions, other attachments);
- limit the upload size before the bytes reach `read()`, and run `read()` with a time and memory limit, ideally in a
  sandbox process or container (parsing a hostile PDF is the riskiest step, as with any PDF library);
- authorisation: who may read which file;
- treat the result as untrusted text (escape it in HTML, never use names from it as file paths);
- let a person confirm the result before booking.

## How the apps use it

- **Docs** (`file.inspect`, op `einvoice`): reads an uploaded or stored file without storing anything, in its
  sandbox process when one is set up, and answers `{result, warnings, warning_codes}`; the warnings are
  `w.text(lang)` in the reader's language, the codes `w.code`. An `EInvoiceError` becomes
  422 `{"detail": exc.message, "code": exc.code}`.
- **MiniERP** (incoming invoices, mail inbox): `read()` proposes the purchase invoice, `check()` adds notes; MiniERP
  translates errors and warnings by code with its own i18n, or takes the library's texts.

## Development

```sh
python3.15 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check . && .venv/bin/mypy && .venv/bin/pytest
.venv/bin/python tools/check_licences.py     # runtime dependencies: MIT, Apache-2.0, BSD, ISC or Zlib only
```

CI (`.github/workflows/ci.yml`) runs the same checks, by hand only (Actions › CI › Run workflow). Test data is
invented: no real companies, VAT IDs or bank accounts (see `CLAUDE.md`).

## Licence

Apache License 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
