"""Read electronic invoices (XRechnung, ZUGFeRD, Factur-X; UBL and CII, also embedded in a PDF/A-3) into one dict.

    from werkbank_einvoice import read, check, EInvoiceError

    result = read(data, "invoice.pdf")   # dict, see README "Output"; EInvoiceError when there is no readable invoice
    warnings = check(result)             # [InvoiceWarning(code, values)], .text("de") for a translated text

The result is a proposal: an app shows it to a person, who confirms it before anything is booked.
"""
from typing import Any

from ._check import LANGUAGES, MESSAGES, WARNING_CODES, InvoiceWarning, check, language, messages
from ._errors import ERROR_CODES, EInvoiceError
from ._input import MAX_INPUT_BYTES, MAX_PDF_ATTACHMENTS, MAX_XML_BYTES, PDF_XML_NAMES, find_xml, parse_xml
from ._parse import localname, read_cii, read_ubl

__all__ = [
    "ERROR_CODES", "LANGUAGES", "MAX_INPUT_BYTES", "MAX_PDF_ATTACHMENTS", "MAX_XML_BYTES", "MESSAGES", "PDF_XML_NAMES",
    "WARNING_CODES", "EInvoiceError", "InvoiceWarning", "check", "language", "messages", "read",
]
__version__ = "0.1.1"


def read(data: bytes, filename: str | None = None) -> dict[str, Any]:
    """The invoice in an XML file or a PDF with the invoice XML attached, as a dict (README "Output").

    Raises EInvoiceError with code no_einvoice (no invoice XML found), unsupported_format (XML, but neither CII nor
    UBL) or unreadable_xml (broken, too large, or with a DTD/entities).
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes")
    root = parse_xml(find_xml(bytes(data), filename))
    name = localname(root)
    if name == "CrossIndustryInvoice":
        out = read_cii(root)
    elif name in ("Invoice", "CreditNote"):
        out = read_ubl(root)
    else:
        shown = name[:60]
        raise EInvoiceError("unsupported_format", f'The XML format "{shown}" is not supported (expected: CII or UBL).', root=shown)
    out["source"] = "xml"
    # structured data is exact; an amount that is no decimal number (listed in bad_amounts) makes the whole result doubtful
    out["confidence"] = 0.5 if out.get("bad_amounts") else 1.0
    return out
