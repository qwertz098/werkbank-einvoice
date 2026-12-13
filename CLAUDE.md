# werkbank-einvoice – notes for agents

Follow the conventions in `qwertz098/Konventionen` (README). This file lists what is specific to this library.

- **What it is:** a small public Python library (Apache-2.0, `NOTICE`: Kristian Krause) that reads electronic
  invoices (UBL, CII, attached to a PDF) into one dict; used by Docs and MiniERP. No app code, no I/O beyond the bytes
  it is given, no logging of invoice content.
- **Layout:** `src/werkbank_einvoice/` (`__init__.py` API and `read`, `_input.py` finding and safe parsing, `_parse.py`
  CII/UBL mapping, `_check.py` warnings and their texts, `_errors.py`), `tests/` (`samples.py` holds the invoices),
  `tools/check_licences.py`.
- **Language:** English everywhere (code, comments, commit messages, README). Warning texts come in en, de, fr, es,
  it, zh, ja; a new code needs all seven (a test checks it).
- **Contract stability:** the field names and structure of `read()`'s result, the error codes and the warning codes
  are relied on by Docs and MiniERP. Do not rename or remove any; additions only, and a change needs a major version
  and a CHANGELOG entry. Keep MiniERP's German warning texts word for word.
- **Test data rule:** this repo is public. Only invented companies, addresses and numbers, example VAT IDs
  (`DE123456789`, `DE999999999`) and test IBANs with a valid checksum (`DE89370400440532013000`,
  `DE02120300000000202051`). Never copy invoice data from MiniERP, Docs or a real document; before committing, grep
  the diff for real-looking names, VAT IDs and IBANs.
- **Safety:** every input is hostile. Keep the XML parser settings and the DOCTYPE refusal, keep pypdf's limits
  context-local (`apply_configuration`), never touch global state of lxml or pypdf.
- **Dependencies:** lxml and pypdf only, newest versions, lower bounds only (no caps). Licences MIT, Apache-2.0, BSD,
  ISC, Zlib (`python tools/check_licences.py`).
- **Before committing:** `ruff check .`, `mypy`, `pytest`, `python tools/check_licences.py`. CI runs by hand only;
  actions are pinned by commit SHA with the version in a comment.
- **Secrets:** none in this repo, no personal e-mail addresses.
