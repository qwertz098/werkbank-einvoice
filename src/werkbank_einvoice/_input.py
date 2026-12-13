"""Find the invoice XML in the input (an XML file or a PDF with the XML attached) and parse it safely.

Safety, self-contained (no checks of the calling app are assumed):
- size limits for a PDF and for the XML;
- XML: no DTD (a DOCTYPE or ENTITY declaration is refused, before and after parsing), entities are never resolved,
  no network access, libxml2's normal limits for depth and node size (no huge_tree);
- PDF: pypdf runs with tighter limits than its defaults (decompressed stream size, decoding work, number of
  attachments), set only for this call (pypdf's context-local configuration), so the app's own use of pypdf is untouched.
"""
import io
import math
import re
from typing import Any

from lxml import etree
from pypdf import PdfReader, apply_configuration
from pypdf.errors import LimitReachedError

from ._errors import EInvoiceError

MIB = 1024 * 1024
MAX_INPUT_BYTES = 50 * MIB
"""Largest PDF that is searched for an invoice attachment (larger: no_einvoice)."""
MAX_XML_BYTES = 20 * MIB
"""Largest invoice XML, given directly or decompressed out of a PDF (larger: unreadable_xml)."""
MAX_PDF_ATTACHMENTS = 100
"""Most attachments of a PDF that are looked at."""

# Names of the invoice XML in a PDF, in this order: Factur-X / ZUGFeRD 2.x, ZUGFeRD 2.0, XRechnung in a PDF, ZUGFeRD 1.0.
# Exact names first, then the same names in any case, then the first other *.xml attachment.
PDF_XML_NAMES = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml", "ZUGFeRD-invoice.xml")

_PDF_LIMITS: dict[str, Any] = {
    "maximum_declared_stream_length": MAX_INPUT_BYTES,
    "array_based_stream_maximum_output_length": MAX_XML_BYTES,
    "zlib_maximum_output_length": MAX_XML_BYTES,
    "lzw_maximum_output_length": MAX_XML_BYTES,
    "run_length_maximum_output_length": MAX_XML_BYTES,
    "brotli_maximum_output_length": MAX_XML_BYTES,
    "jbig2_maximum_output_length": MAX_XML_BYTES,
    "stream_decoding_work_maximum_length": 4 * MAX_XML_BYTES,
    "embedded_files_maximum_count": MAX_PDF_ATTACHMENTS,
    "embedded_files_maximum_output_length": MAX_XML_BYTES,
}
_DECLARATION = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)", re.IGNORECASE)
_BOMS = (b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")


def _unreadable(reason: str) -> EInvoiceError:
    return EInvoiceError("unreadable_xml", f"The embedded XML cannot be read: {reason}", reason=reason)


def _no_einvoice() -> EInvoiceError:
    return EInvoiceError("no_einvoice", "The file contains no electronic invoice (embedded XML).")


def _is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def _looks_xml(data: bytes) -> bool:
    head = data[:64]
    for bom in _BOMS:
        if head.startswith(bom):
            return True
    return head.lstrip().startswith(b"<")


def find_xml(data: bytes, filename: str | None = None) -> bytes:
    """The invoice XML of an input: the input itself (XML) or the invoice attachment of a PDF. EInvoiceError if none."""
    if _is_pdf(data):
        if len(data) > MAX_INPUT_BYTES:
            raise EInvoiceError("no_einvoice", f"The PDF is larger than {MAX_INPUT_BYTES // MIB} MB and is not searched for an electronic invoice.")
        xml = _pdf_xml(data)
        if xml is None:
            raise _no_einvoice()
        return xml
    if (filename or "").lower().endswith(".xml") or _looks_xml(data):
        return data
    raise _no_einvoice()


def _rank(name: str, position: int) -> float:
    if name in PDF_XML_NAMES:
        return PDF_XML_NAMES.index(name)
    lowered = [n.lower() for n in PDF_XML_NAMES]
    if name.lower() in lowered:
        return len(PDF_XML_NAMES) + lowered.index(name.lower())
    if name.lower().endswith(".xml"):
        return 2 * len(PDF_XML_NAMES) + position
    return math.inf


def _pdf_xml(data: bytes) -> bytes | None:
    """The invoice XML a PDF carries as an attachment (ZUGFeRD, Factur-X, XRechnung in a PDF), or None."""
    with apply_configuration(**_PDF_LIMITS):
        try:
            reader = PdfReader(io.BytesIO(data))
            best, best_rank, position = None, math.inf, 0
            for entry in reader.attachment_list:
                for name in dict.fromkeys(n for n in (entry.name, entry.alternative_name) if n):
                    rank = _rank(name, position)
                    position += 1
                    if rank < best_rank:
                        best, best_rank = entry, rank
            return best.content if best is not None else None
        except LimitReachedError as exc:
            raise _unreadable(f"the PDF exceeds a safety limit ({exc})") from exc
        except Exception:  # noqa: BLE001  an unreadable PDF has no invoice we can read
            return None


def parse_xml(xml: bytes) -> etree._Element:
    """Parse untrusted invoice XML: no DTD, no entities, no network, size-limited."""
    if len(xml) > MAX_XML_BYTES:
        raise _unreadable(f"larger than {MAX_XML_BYTES // MIB} MB.")
    if _DECLARATION.search(xml):
        raise _unreadable("a DTD or entity declaration is not allowed.")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False, huge_tree=False)
    try:
        root = etree.fromstring(xml, parser)
    except (etree.XMLSyntaxError, ValueError) as exc:
        raise _unreadable(str(exc)) from exc
    if root is None:
        raise _unreadable("no root element.")
    if root.getroottree().docinfo.doctype:  # e.g. a DOCTYPE in UTF-16, which the byte search above cannot see
        raise _unreadable("a DTD or entity declaration is not allowed.")
    return root
