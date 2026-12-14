"""Reading: the tests of MiniERP's reader (ported, with invented data) plus credit notes, PDFs and the output contract."""
import json

import pytest

from samples import CII, CII_CONTRACT, CII_CONTRACT_RESULT, CREDIT_NOTE, TEST_IBANS, UBL, iban_ok, pdf
from werkbank_einvoice import EInvoiceError, check, read

PARTY_KEYS = {"name", "vat_id", "tax_number", "street", "zip", "city", "country", "email"}
LINE_KEYS = {"pos", "text", "description", "seller_item_id", "qty", "unit", "unit_price", "net", "tax_rate", "tax_category"}
TOP_KEYS = {"format", "profile", "number", "type_code", "issue_date", "due_date", "payment_terms", "currency", "seller", "buyer",
            "buyer_reference", "order_reference", "lines", "tax_groups", "totals", "source", "confidence"}


def assert_contract_shape(r: dict[str, object]) -> None:
    assert set(r) == TOP_KEYS or set(r) == TOP_KEYS | {"bad_amounts"}  # bad_amounts only when an amount is no number
    assert isinstance(r["seller"], dict) and set(r["seller"]) == PARTY_KEYS | {"iban", "bic"}
    assert isinstance(r["buyer"], dict) and set(r["buyer"]) == PARTY_KEYS
    assert isinstance(r["lines"], list) and all(set(line) == LINE_KEYS for line in r["lines"])
    assert isinstance(r["tax_groups"], list) and all(set(g) == {"rate", "basis", "tax", "category"} for g in r["tax_groups"])
    assert isinstance(r["totals"], dict) and set(r["totals"]) == {"net", "tax", "gross", "due"}


# --- ported from MiniERP (tests/test_einvoice_reader.py) ---------------------------------------------------------

def test_reads_a_facturx_xml_exactly() -> None:
    r = read(CII, "rechnung.xml")
    assert_contract_shape(r)
    assert r["format"] == "cii" and r["source"] == "xml" and r["confidence"] == 1.0
    assert r["number"] == "RE-2026-0001" and r["type_code"] == "380" and r["issue_date"] == "2026-09-30" and r["currency"] == "EUR"
    assert r["seller"]["name"] == "Muster Feinwerk GmbH" and r["seller"]["vat_id"] == "DE999999999" and r["seller"]["iban"] == "DE89370400440532013000"
    assert r["seller"]["tax_number"] == "12/345/67890" and r["seller"]["bic"] == "TESTDEFFXXX" and r["payment_terms"] == "30 Tage netto"
    assert r["buyer"]["name"] == "Kunde GmbH" and r["buyer"]["city"] == "Hannover"
    assert [(li["text"], li["qty"], li["unit"], li["unit_price"], li["net"]) for li in r["lines"]] == [
        ("Programmierung", 6.0, "HUR", 88.0, 528.0), ("Fahrt", 100.0, "KMT", 0.7, 70.0)]
    assert r["totals"] == {"net": 598.0, "tax": 113.62, "gross": 711.62, "due": 711.62} and r["tax_groups"][0]["rate"] == 19.0
    assert check(r) == []


def test_reads_the_xml_embedded_in_a_pdf() -> None:
    assert read(pdf({"factur-x.xml": CII}), "rechnung.pdf")["number"] == "RE-2026-0001"


def test_reads_an_xrechnung_ubl_and_flags_inconsistent_sums() -> None:
    r = read(UBL, "x.xml")
    assert_contract_shape(r)
    assert r["format"] == "ubl" and r["number"] == "R-2026-000123" and r["order_reference"] == "PO-2026-0007" and r["buyer_reference"] == "BR-4711"
    assert r["seller"]["name"] == "Beispiel Messtechnik AG" and r["seller"]["iban"] == "DE02120300000000202051" and r["due_date"] == "2026-08-31"
    assert r["seller"]["vat_id"] == "DE123456789" and r["seller"]["tax_number"] is None
    assert r["lines"][0]["seller_item_id"] == "DM-100-0815/7" and r["lines"][0]["qty"] == 4.0 and r["totals"]["gross"] == 597.38
    assert r["tax_groups"] == [{"rate": 19.0, "basis": 502.0, "tax": 95.38, "category": "S"}] and r["totals"]["tax"] == 95.3
    warnings = check(r)
    assert [w.code for w in warnings] == ["sum_mismatch"]  # header tax 95.30 instead of 95.38
    assert warnings[0].text("de") == "Netto plus Steuer ergibt nicht den Bruttobetrag."


def test_files_without_structured_data_are_reported() -> None:
    with pytest.raises(EInvoiceError, match="no electronic invoice") as no:
        read(pdf(), "scan.pdf")
    assert no.value.code == "no_einvoice"
    with pytest.raises(EInvoiceError, match="not supported") as unsupported:
        read(b"<?xml version='1.0'?><Foo/>", "x.xml")
    assert unsupported.value.code == "unsupported_format"
    assert str(unsupported.value) == 'The XML format "Foo" is not supported (expected: CII or UBL).' and unsupported.value.params == {"root": "Foo"}
    with pytest.raises(EInvoiceError, match="cannot be read") as broken:
        read(b"<?xml version='1.0'?><Invoice", "x.xml")
    assert broken.value.code == "unreadable_xml"
    assert broken.value.message.startswith("The embedded XML cannot be read: Couldn't find end of Start Tag Invoice")
    assert broken.value.message == f"The embedded XML cannot be read: {broken.value.params['reason']}"


# --- contract ----------------------------------------------------------------------------------------------------

def test_the_contract_example_is_read_exactly() -> None:
    r = read(CII_CONTRACT, "invoice.xml")
    assert r == CII_CONTRACT_RESULT
    assert check(r) == []


def test_results_are_plain_json_values() -> None:
    import json
    for data in (CII, CII_CONTRACT, UBL, CREDIT_NOTE):
        r = read(data)
        assert json.loads(json.dumps(r, allow_nan=False)) == r


def test_the_test_ibans_have_a_valid_checksum() -> None:
    assert all(iban_ok(i) for i in TEST_IBANS)
    assert not iban_ok("DE00370400440532013000")


# --- credit notes, PDFs, inputs ----------------------------------------------------------------------------------

def test_reads_a_ubl_credit_note() -> None:
    r = read(CREDIT_NOTE, "gutschrift.xml")
    assert_contract_shape(r)
    assert r["format"] == "ubl" and r["type_code"] == "381" and r["number"] == "GS-2026-0003" and r["issue_date"] == "2026-10-15"
    assert r["due_date"] == "2026-10-29"  # from PaymentMeans/PaymentDueDate: a UBL credit note has no cbc:DueDate
    assert r["seller"] == {"name": "Beispiel Messtechnik", "vat_id": "DE123456789", "tax_number": "12/345/67890", "street": "Industriestr. 7",
                           "zip": "12345", "city": "Musterstadt", "country": "DE", "email": "rechnung@example.com",
                           "iban": "DE89370400440532013000", "bic": "TESTDEFFXXX"}
    assert r["buyer"]["name"] == "Muster Handel GmbH" and r["buyer"]["zip"] == "54321"
    assert r["lines"] == [{"pos": "1", "text": "Druckmessumformer DM-100", "description": "Returned, damaged in transit", "seller_item_id": "DM-100-0815/7",
                           "qty": 1.0, "unit": "C62", "unit_price": 125.5, "net": 125.5, "tax_rate": 19.0, "tax_category": "S"}]
    assert r["totals"] == {"net": 125.5, "tax": 23.85, "gross": 149.35, "due": 149.35} and r["payment_terms"] == "Wird verrechnet"
    assert check(r) == []


def test_credit_note_type_code_is_read_and_defaults_to_381() -> None:
    r = read(CREDIT_NOTE.replace(b"<cbc:CreditNoteTypeCode>381<", b"<cbc:CreditNoteTypeCode>396<"))
    assert r["type_code"] == "396"
    r = read(CREDIT_NOTE.replace(b"<cbc:CreditNoteTypeCode>381</cbc:CreditNoteTypeCode>", b""))
    assert r["type_code"] == "381"
    r = read(UBL.replace(b"<cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>", b""))
    assert r["type_code"] == "380"


def test_reads_a_facturx_pdf_with_ubl_and_cii() -> None:
    assert read(pdf({"factur-x.xml": CII}))["format"] == "cii"  # no file name needed
    assert read(pdf({"xrechnung.xml": UBL}), "rechnung.pdf")["format"] == "ubl"
    assert read(pdf({"factur-x.xml": CREDIT_NOTE}), "rechnung.pdf")["type_code"] == "381"


@pytest.mark.parametrize("name", ["factur-x.xml", "zugferd-invoice.xml", "ZUGFeRD-invoice.xml", "xrechnung.xml", "Factur-X.XML", "XRechnung.xml", "invoice.xml"])
def test_embedded_xml_names(name: str) -> None:
    assert read(pdf({"readme.txt": b"hello", name: CII}), "rechnung.pdf")["number"] == "RE-2026-0001"


def test_the_invoice_attachment_wins_over_other_xml() -> None:
    other = CII.replace(b"RE-2026-0001", b"OTHER")
    assert read(pdf({"metadata.xml": other, "factur-x.xml": CII}))["number"] == "RE-2026-0001"
    assert read(pdf({"a.xml": other, "XRECHNUNG.XML": CII}))["number"] == "RE-2026-0001"
    assert read(pdf({"a.xml": CII, "b.xml": other}))["number"] == "RE-2026-0001"  # otherwise the first *.xml
    assert read(pdf({"xrechnung.xml": other, "zugferd-invoice.xml": CII}))["number"] == "RE-2026-0001"  # order as in MiniERP


def test_xml_is_recognised_by_content_or_name() -> None:
    assert read(CII)["number"] == "RE-2026-0001"
    assert read(b"\n  " + CII[CII.index(b"<rsm:"):])["number"] == "RE-2026-0001"  # whitespace before the root, no declaration
    assert read(b"\xef\xbb\xbf" + CII)["number"] == "RE-2026-0001"  # UTF-8 byte order mark
    assert read(CII.decode().replace("UTF-8", "UTF-16").encode("utf-16"))["number"] == "RE-2026-0001"
    assert read(bytearray(CII))["number"] == "RE-2026-0001"  # type: ignore[arg-type]


def test_pdf_wins_over_an_xml_file_name() -> None:
    assert read(pdf({"factur-x.xml": CII}), "wrong-name.xml")["number"] == "RE-2026-0001"


@pytest.mark.parametrize("data", [b"", b"plain text, no invoice", b"\x89PNG\r\n\x1a\n\x00\x00", b"%PDF-1.7\n garbage without objects", pdf({"photo.jpg": b"\xff\xd8\xff"})])
def test_inputs_without_an_invoice(data: bytes) -> None:
    with pytest.raises(EInvoiceError) as exc:
        read(data, "upload.bin")
    assert exc.value.code == "no_einvoice" and exc.value.params == {}


def test_unsupported_roots() -> None:
    for xml in (b"<html><body>Invoice</body></html>", b'<Order xmlns="urn:oasis:names:specification:ubl:schema:xsd:Order-2"/>',
                b'<rsm:SCRDMCCBDACIOMessageStructure xmlns:rsm="urn:un:unece:uncefact:data:SCRDMCCBDACIOMessageStructure:100"/>'):
        with pytest.raises(EInvoiceError) as exc:
            read(xml)
        assert exc.value.code == "unsupported_format"
    with pytest.raises(EInvoiceError) as exc:
        read(b"<" + b"A" * 500 + b"/>")
    assert exc.value.params["root"] == "A" * 60  # long names are cut in the message


def test_broken_xml() -> None:
    for xml in (b"<Invoice><cbc:ID>1</cbc:ID></Invoice>", b"<Invoice>", b"<a></b>", b"<?xml version='1.0'?>", b"< not xml at all >"):
        with pytest.raises(EInvoiceError) as exc:
            read(xml, "x.xml")
        assert exc.value.code == "unreadable_xml"
    with pytest.raises(EInvoiceError) as exc:  # an XML file name, but no XML
        read(b"not xml", "x.xml")
    assert exc.value.code == "unreadable_xml"
    with pytest.raises(EInvoiceError) as exc:  # broken XML inside a PDF
        read(pdf({"factur-x.xml": b"<Invoice"}))
    assert exc.value.code == "unreadable_xml"


def test_only_bytes_are_accepted() -> None:
    with pytest.raises(TypeError):
        read(CII.decode())  # type: ignore[arg-type]


def test_amounts_that_are_no_numbers_are_none() -> None:
    r = read(UBL.replace(b"<cbc:PriceAmount>125.50<", b"<cbc:PriceAmount>12,50<").replace(b"<cbc:PayableAmount>597.38<", b"<cbc:PayableAmount>Infinity<")
             .replace(b"<cbc:TaxExclusiveAmount>502.00<", b"<cbc:TaxExclusiveAmount>NaN<").replace(b"<cbc:LineExtensionAmount>502.00<", b"<cbc:LineExtensionAmount>1E999999<"))
    assert_contract_shape(r)
    assert r["lines"][0]["unit_price"] is None and r["lines"][0]["net"] is None
    assert r["totals"]["due"] is None and r["totals"]["net"] is None
    assert r["bad_amounts"] == [{"field": "lines[0].unit_price", "raw": "12,50"}, {"field": "lines[0].net", "raw": "1E999999"},
                                {"field": "totals.net", "raw": "NaN"}, {"field": "totals.due", "raw": "Infinity"}]
    assert r["confidence"] == 0.5 and check(r)[0].code == "bad_amount"


def _amounts(tax: str, net: str, gross: str, due: str) -> bytes:
    return (UBL.replace(b"<cbc:TaxAmount>95.30<", f"<cbc:TaxAmount>{tax}<".encode()).replace(b"<cbc:TaxExclusiveAmount>502.00<", f"<cbc:TaxExclusiveAmount>{net}<".encode())
            .replace(b"<cbc:TaxInclusiveAmount>597.38<", f"<cbc:TaxInclusiveAmount>{gross}<".encode())
            .replace(b"<cbc:PayableAmount>597.38<", f"<cbc:PayableAmount>{due}<".encode()))


def test_amounts_are_xml_schema_decimals_only() -> None:
    # the lexical form of xs:decimal: sign, ASCII digits, a decimal point; whitespace around it is allowed
    r = read(_amounts("+95.", " 502.00\n", ".5", "-1"))
    assert r["totals"] == {"net": 502.0, "tax": 95.0, "gross": 0.5, "due": -1.0} and "bad_amounts" not in r and r["confidence"] == 1.0
    for raw in ("nan", "inf", "Infinity", "1e3", "1E400", "1_00", "\uff11\uff11\uff19", "\u0661\u0662", "1,190.00", "1 000", "0x10", "--1", ".", "+",
                "1" * 400):
        r = read(_amounts("95.30", "502.00", raw, "597.38"))
        assert r["totals"]["gross"] is None, raw
        assert r["bad_amounts"] == [{"field": "totals.gross", "raw": raw[:40]}] and r["confidence"] == 0.5, raw
        assert [w.code for w in check(r)] == ["bad_amount", "no_gross"], raw
        json.dumps(r, allow_nan=False)  # strict JSON, whatever came in
    assert read(_amounts("95.30", "502.00", "", "597.38"))["confidence"] == 1.0  # empty is missing, not bad


def test_bad_amounts_name_lines_and_tax_groups() -> None:
    r = read(CII.replace(b">6.0000</ram:BilledQuantity>", b">sechs</ram:BilledQuantity>").replace(b">19.00</ram:RateApplicablePercent>", b">19 %</ram:RateApplicablePercent>"))
    assert r["bad_amounts"] == [{"field": "lines[0].qty", "raw": "sechs"}, {"field": "lines[0].tax_rate", "raw": "19 %"},
                                {"field": "lines[1].tax_rate", "raw": "19 %"}, {"field": "tax_groups[0].rate", "raw": "19 %"}]
    assert r["lines"][0]["qty"] is None and r["tax_groups"][0]["rate"] is None


def test_numbers_keep_their_decimals() -> None:
    r = read(CII.replace(b"<ram:ChargeAmount>0.7000<", b"<ram:ChargeAmount>0.70125<"))
    assert r["lines"][1]["unit_price"] == 0.70125


def test_dates() -> None:
    r = read(UBL.replace(b"<cbc:IssueDate>2026-08-01<", b"<cbc:IssueDate>2026-08-01T10:00:00<").replace(b"<cbc:DueDate>2026-08-31<", b"<cbc:DueDate>31.08.2026<"))
    assert r["issue_date"] == "2026-08-01" and r["due_date"] is None
    r = read(CII.replace(b">20260930<", b">20260231<", 1))
    assert r["issue_date"] is None


# --- agreed with MiniERP on 2026-12-13: IBAN form, tax in the invoice currency, net fallback, CII contact e-mail ----

def test_ibans_lose_whitespace_and_are_upper_case() -> None:
    r = read(UBL.replace(b"<cbc:ID>DE02120300000000202051<", b"<cbc:ID> de02 1203 0000\t0000 2020 51\n<"))
    assert r["seller"]["iban"] == "DE02120300000000202051"
    r = read(CII.replace(b"<ram:IBANID>DE89370400440532013000<", b"<ram:IBANID>de89 3704 0044 0532 0130 00<"))
    assert r["seller"]["iban"] == "DE89370400440532013000"
    r = read(CII.replace(b"<ram:IBANID>DE89370400440532013000<", b"<ram:IBANID>  <"))
    assert r["seller"]["iban"] is None


def test_ubl_tax_total_in_the_invoice_currency() -> None:
    # XRechnung with a tax currency (BT-6): a second TaxTotal holds the tax in that currency, without subtotals
    two = UBL.replace(b"<cac:TaxTotal><cbc:TaxAmount>95.30</cbc:TaxAmount>",
                      b'<cac:TaxTotal><cbc:TaxAmount currencyID="CHF">88.10</cbc:TaxAmount></cac:TaxTotal>'
                      b'<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">95.38</cbc:TaxAmount>')
    r = read(two)
    assert r["totals"]["tax"] == 95.38 and check(r) == []
    assert r["tax_groups"] == [{"rate": 19.0, "basis": 502.0, "tax": 95.38, "category": "S"}]
    # no TaxTotal in the invoice currency: the first one
    r = read(two.replace(b'currencyID="EUR">95.38<', b'currencyID="USD">95.38<'))
    assert r["totals"]["tax"] == 88.1
    # no currencyID at all: the first one (as before)
    assert read(UBL)["totals"]["tax"] == 95.3


def test_net_falls_back_to_the_line_total_only_when_missing() -> None:
    ubl = UBL.replace(b"<cac:LegalMonetaryTotal>", b"<cac:LegalMonetaryTotal><cbc:LineExtensionAmount>500.00</cbc:LineExtensionAmount>")
    assert read(ubl)["totals"]["net"] == 502.0  # TaxExclusiveAmount wins
    assert read(ubl.replace(b"<cbc:TaxExclusiveAmount>502.00</cbc:TaxExclusiveAmount>", b""))["totals"]["net"] == 500.0
    assert read(UBL.replace(b"<cbc:TaxExclusiveAmount>502.00</cbc:TaxExclusiveAmount>", b""))["totals"]["net"] is None
    cii = CII.replace(b"<ram:LineTotalAmount>598.00</ram:LineTotalAmount><ram:ChargeTotalAmount>", b"<ram:LineTotalAmount>597.00</ram:LineTotalAmount><ram:ChargeTotalAmount>")
    assert read(cii)["totals"]["net"] == 598.0  # TaxBasisTotalAmount wins
    assert read(cii.replace(b"<ram:TaxBasisTotalAmount>598.00</ram:TaxBasisTotalAmount>", b""))["totals"]["net"] == 597.0


def test_cii_contact_email() -> None:
    contact = b"<ram:DefinedTradeContact><ram:PersonName>Max Mustermann</ram:PersonName>"
    with_mail = contact + b"<ram:EmailURIUniversalCommunication><ram:URIID>buchhaltung@example.com</ram:URIID></ram:EmailURIUniversalCommunication>"
    cii = CII.replace(contact, with_mail).replace(
        b"<ram:Name>Kunde GmbH</ram:Name>",
        b"<ram:Name>Kunde GmbH</ram:Name><ram:DefinedTradeContact><ram:EmailURIUniversalCommunication><ram:URIID>einkauf@example.org</ram:URIID>"
        b"</ram:EmailURIUniversalCommunication></ram:DefinedTradeContact>")
    r = read(cii)
    assert r["seller"]["email"] == "buchhaltung@example.com" and r["buyer"]["email"] == "einkauf@example.org"
    # the electronic address (BT-34 / BT-49) comes first, as before
    uri = b'<ram:URIUniversalCommunication><ram:URIID schemeID="EM">rechnung@example.com</ram:URIID></ram:URIUniversalCommunication>'
    r = read(cii.replace(b"<ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">", uri + b"<ram:SpecifiedTaxRegistration><ram:ID schemeID=\"VA\">"))
    assert r["seller"]["email"] == "rechnung@example.com"
    assert read(CII)["seller"]["email"] is None
