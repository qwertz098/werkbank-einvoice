"""Untrusted input: no DTD or entities, no network, size limits, PDF decompression bombs."""
import io
import zlib
from typing import cast

import pypdf
import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, StreamObject

from samples import CII, pdf
from werkbank_einvoice import MAX_INPUT_BYTES, MAX_XML_BYTES, EInvoiceError, read
from werkbank_einvoice._input import parse_xml

BILLION_LAUGHS = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
 <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2">&lol3;</Invoice>"""
XXE_FILE = b"""<?xml version="1.0"?>
<!DOCTYPE Invoice [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"><ID>&xxe;</ID></Invoice>"""
XXE_NET = b"""<?xml version="1.0"?>
<!DOCTYPE Invoice SYSTEM "http://example.com/invoice.dtd">
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>"""


def _refused(data: bytes, filename: str | None = "x.xml") -> EInvoiceError:
    with pytest.raises(EInvoiceError) as exc:
        read(data, filename)
    return exc.value


@pytest.mark.parametrize("xml", [BILLION_LAUGHS, XXE_FILE, XXE_NET, b"<!doctype Invoice><Invoice/>", b"<! ENTITY x 'y'><Invoice/>"])
def test_doctype_and_entities_are_refused(xml: bytes) -> None:
    err = _refused(xml)
    assert err.code == "unreadable_xml" and "DTD or entity declaration is not allowed" in err.message


def test_doctype_is_refused_also_in_utf16_and_inside_a_pdf() -> None:
    utf16 = XXE_FILE.decode().replace('version="1.0"', 'version="1.0" encoding="UTF-16"').encode("utf-16")
    assert b"<!DOCTYPE" not in utf16  # the byte search cannot see it ...
    assert _refused(utf16).code == "unreadable_xml"  # ... the check after parsing does
    assert _refused(pdf({"factur-x.xml": BILLION_LAUGHS}), "r.pdf").code == "unreadable_xml"


def test_the_parser_itself_resolves_no_entities() -> None:
    """Even without the DOCTYPE checks, the parser would neither expand nor fetch entities."""
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False, huge_tree=False)
    root = etree.fromstring(XXE_FILE, parser)
    assert "root:" not in etree.tostring(root).decode()
    root = etree.fromstring(BILLION_LAUGHS, parser)
    assert len(etree.tostring(root)) < 1000


def test_xml_larger_than_the_limit() -> None:
    huge = CII.replace(b"<rsm:ExchangedDocumentContext>", b"<!--" + b" " * MAX_XML_BYTES + b"--><rsm:ExchangedDocumentContext>")
    err = _refused(huge, None)
    assert err.code == "unreadable_xml" and "larger than 20 MB" in err.message
    with pytest.raises(EInvoiceError):
        parse_xml(b"<" + b"a" * MAX_XML_BYTES + b"/>")


def test_pdf_larger_than_the_limit() -> None:
    big = pdf({"factur-x.xml": CII}) + b"\n%" + b"x" * MAX_INPUT_BYTES
    err = _refused(big, "r.pdf")
    assert err.code == "no_einvoice" and "larger than 50 MB" in err.message


def test_deeply_nested_xml_is_refused() -> None:
    deep = b"<Invoice>" + b"<a>" * 100_000 + b"</a>" * 100_000 + b"</Invoice>"
    assert _refused(deep).code == "unreadable_xml"


def _bomb_pdf(size: int) -> bytes:
    """A PDF whose attachment factur-x.xml inflates from a few kB to `size` bytes."""
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.add_attachment("factur-x.xml", b"<x/>")
    names = cast(DictionaryObject, writer.root_object["/Names"])
    tree = cast(DictionaryObject, names["/EmbeddedFiles"])
    filespec = cast(DictionaryObject, cast(ArrayObject, tree["/Names"])[1].get_object())
    bomb = StreamObject()
    bomb._data = zlib.compress(b"<" * size, 9)
    bomb[NameObject("/Type")] = NameObject("/EmbeddedFile")
    bomb[NameObject("/Filter")] = NameObject("/FlateDecode")
    cast(DictionaryObject, filespec["/EF"])[NameObject("/F")] = writer._add_object(bomb)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_decompression_bomb_in_a_pdf_is_stopped() -> None:
    data = _bomb_pdf(MAX_XML_BYTES * 2)
    assert len(data) < 1_000_000
    err = _refused(data, "r.pdf")
    assert err.code == "unreadable_xml" and "safety limit" in err.message


def test_pypdf_limits_apply_only_inside_read() -> None:
    before = pypdf.get_configuration()
    read(pdf({"factur-x.xml": CII}))
    with pytest.raises(EInvoiceError):
        read(_bomb_pdf(MAX_XML_BYTES * 2))
    assert pypdf.get_configuration() == before


def test_too_many_attachments() -> None:
    many = pdf({f"file{i}.txt": b"x" for i in range(150)} | {"factur-x.xml": CII})
    err = _refused(many, "r.pdf")
    assert err.code in ("no_einvoice", "unreadable_xml")
