# Changelog

All notable changes to this library. Dates are `yyyy-mm-dd`; versions follow semantic versioning (the output dict
is the contract: a change of its field names or structure is a major version).

## 0.1.0 – unreleased

First version, taken over from MiniERP's e-invoice reader (`app/services/einvoice_reader.py`) by its author, so that
Docs and MiniERP share one reader.

- `read(data, filename=None)`: UBL `Invoice` and `CreditNote`, CII `CrossIndustryInvoice`, also attached to a PDF
  (ZUGFeRD, Factur-X, XRechnung in a PDF). Same output as MiniERP's reader, except for the differences below.
- `check(result)`: warnings with stable codes (`lines_mismatch`, `sum_mismatch`, `no_number`, as in MiniERP, plus
  `no_issue_date`, `no_seller`, `no_currency`, `no_gross`, as in Docs) and texts in en, de, fr, es, it, zh, ja.
- `EInvoiceError` with `code` `no_einvoice` | `unsupported_format` | `unreadable_xml` and an English message.
- Self-contained safety instead of MiniERP's file check: size limits, no DTD or entities, no network, pypdf limits
  against decompression bombs (for the call only).
- Differences from MiniERP's reader: UBL credit notes take `CreditNoteTypeCode` and, without `cbc:DueDate`, the
  due date from `PaymentMeans/PaymentDueDate`; in UBL a `PartyTaxScheme` other than `VAT` is the tax number, no
  longer the VAT ID; attachment names in a PDF are matched in any case; a PDF is recognised by its content even
  with an `.xml` name; XML with a byte order mark is recognised without a file name; amounts that are not finite
  numbers become `None`.
- Agreed with MiniERP on 2026-12-13 (also differences from MiniERP's reader): IBANs without any whitespace and in
  upper case (as MiniERP's `banking.normalize_iban`); UBL `totals.tax` from the `TaxTotal` whose `TaxAmount` is in
  the invoice currency, else the first `TaxTotal`; `totals.net` falls back to `LineExtensionAmount` (UBL) or
  `LineTotalAmount` (CII) only when `TaxExclusiveAmount` / `TaxBasisTotalAmount` is missing; CII seller and buyer
  `email` also from the contact (`DefinedTradeContact/EmailURIUniversalCommunication`) when there is no electronic
  address (`URIUniversalCommunication`).
