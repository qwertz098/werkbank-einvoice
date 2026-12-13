"""Map the two invoice syntaxes of EN 16931 onto one result dict.

- CII: UN/CEFACT Cross Industry Invoice (XRechnung CII, ZUGFeRD 2.x / Factur-X, also the XML of ZUGFeRD 1.0 where the
  paths match);
- UBL: OASIS UBL 2.1 Invoice and CreditNote (XRechnung UBL, Peppol BIS Billing).

Structured data is exact: there is no text recognition involved, so the result carries source "xml" and confidence 1.0.
Numbers are floats (or None), dates ISO 8601 strings (or None).
"""
import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from lxml import etree

type Result = dict[str, Any]

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}


def _dec(text: str | None) -> Decimal | None:
    if text is None or text == "":
        return None
    try:
        value = Decimal(str(text).strip())
    except (InvalidOperation, ValueError):
        return None
    return value if value.is_finite() else None


def _num(value: Decimal | None) -> float | None:
    if value is None:
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def _amount(text: str | None) -> float | None:
    return _num(_dec(text))


def _date(text: str | None) -> str | None:
    """CII format 102 (YYYYMMDD) or ISO (YYYY-MM-DD, also with a time after it) as an ISO date."""
    text = (text or "").strip()
    for fmt, size in (("%Y%m%d", 8), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(text[:size], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _iban(text: str | None) -> str | None:
    """An IBAN without any whitespace, upper case (as MiniERP's banking.normalize_iban)."""
    return re.sub(r"\s+", "", text or "").upper() or None


def _t(el: etree._Element, path: str) -> str | None:
    """Stripped text of the first hit of an XPath, None when there is no hit or it is empty."""
    hit = el.xpath(path, namespaces=NS)
    if not hit:
        return None
    return (hit[0].text or "").strip() or None


def localname(root: etree._Element) -> str:
    return str(etree.QName(root).localname)


# --- CII ---------------------------------------------------------------------------------------------------------

def read_cii(root: etree._Element) -> Result:
    def x(path: str) -> str | None:
        return _t(root, path)

    def party(base: str) -> dict[str, str | None]:
        return {"name": x(f"{base}/ram:Name"),
                "vat_id": x(f"{base}/ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']"),
                "tax_number": x(f"{base}/ram:SpecifiedTaxRegistration/ram:ID[@schemeID='FC']"),
                "street": x(f"{base}/ram:PostalTradeAddress/ram:LineOne"),
                "zip": x(f"{base}/ram:PostalTradeAddress/ram:PostcodeCode"),
                "city": x(f"{base}/ram:PostalTradeAddress/ram:CityName"),
                "country": x(f"{base}/ram:PostalTradeAddress/ram:CountryID"),
                "email": x(f"{base}/ram:URIUniversalCommunication/ram:URIID")
                or x(f"{base}/ram:DefinedTradeContact/ram:EmailURIUniversalCommunication/ram:URIID")}

    agreement = "//ram:ApplicableHeaderTradeAgreement"
    lines = []
    for li in root.xpath("//ram:IncludedSupplyChainTradeLineItem", namespaces=NS):
        qty = li.xpath("ram:SpecifiedLineTradeDelivery/ram:BilledQuantity", namespaces=NS)
        lines.append({"pos": _t(li, "ram:AssociatedDocumentLineDocument/ram:LineID"),
                      "text": _t(li, "ram:SpecifiedTradeProduct/ram:Name"),
                      "description": _t(li, "ram:SpecifiedTradeProduct/ram:Description"),
                      "seller_item_id": _t(li, "ram:SpecifiedTradeProduct/ram:SellerAssignedID"),
                      "qty": _amount(qty[0].text) if qty else None,
                      "unit": qty[0].get("unitCode") if qty else None,
                      "unit_price": _amount(_t(li, "ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice/ram:ChargeAmount")),
                      "net": _amount(_t(li, "ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount")),
                      "tax_rate": _amount(_t(li, "ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax/ram:RateApplicablePercent")),
                      "tax_category": _t(li, "ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax/ram:CategoryCode")})
    groups = [{"rate": _amount(_t(t, "ram:RateApplicablePercent")), "basis": _amount(_t(t, "ram:BasisAmount")),
               "tax": _amount(_t(t, "ram:CalculatedAmount")), "category": _t(t, "ram:CategoryCode")}
              for t in root.xpath("//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", namespaces=NS)]
    sums = "//ram:SpecifiedTradeSettlementHeaderMonetarySummation"
    return {"format": "cii",
            "profile": x("//rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID"),
            "number": x("//rsm:ExchangedDocument/ram:ID"),
            "type_code": x("//rsm:ExchangedDocument/ram:TypeCode"),
            "issue_date": _date(x("//rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString")),
            "due_date": _date(x("//ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/udt:DateTimeString")),
            "payment_terms": x("//ram:SpecifiedTradePaymentTerms/ram:Description"),
            "currency": x("//ram:ApplicableHeaderTradeSettlement/ram:InvoiceCurrencyCode"),
            "seller": {**party(f"{agreement}/ram:SellerTradeParty"),
                       "iban": _iban(x("//ram:PayeePartyCreditorFinancialAccount/ram:IBANID") or x("//ram:PayeeSpecifiedCreditorFinancialAccount/ram:IBANID")),
                       "bic": x("//ram:PayeeSpecifiedCreditorFinancialInstitution/ram:BICID")},
            "buyer": party(f"{agreement}/ram:BuyerTradeParty"),
            "buyer_reference": x(f"{agreement}/ram:BuyerReference"),
            "order_reference": x(f"{agreement}/ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID"),
            "lines": lines,
            "tax_groups": groups,
            # net: the tax basis total; only when it is missing, the sum of the line totals
            "totals": {"net": _amount(x(f"{sums}/ram:TaxBasisTotalAmount") or x(f"{sums}/ram:LineTotalAmount")), "tax": _amount(x(f"{sums}/ram:TaxTotalAmount")),
                       "gross": _amount(x(f"{sums}/ram:GrandTotalAmount")), "due": _amount(x(f"{sums}/ram:DuePayableAmount"))}}


# --- UBL ---------------------------------------------------------------------------------------------------------

def read_ubl(root: etree._Element) -> Result:
    def x(path: str, el: etree._Element | None = None) -> str | None:
        return _t(el if el is not None else root, path)

    def party(base: str) -> dict[str, str | None]:
        # VAT identifier: the PartyTaxScheme with TaxScheme/ID "VAT" (or none given); any other scheme is the tax number
        vat_id = tax_number = None
        for scheme in root.xpath(f"{base}/cac:PartyTaxScheme", namespaces=NS):
            company_id, kind = x("cbc:CompanyID", scheme), (x("cac:TaxScheme/cbc:ID", scheme) or "").upper()
            if kind in ("", "VAT"):
                vat_id = vat_id or company_id
            else:
                tax_number = tax_number or company_id
        return {"name": x(f"{base}/cac:PartyLegalEntity/cbc:RegistrationName") or x(f"{base}/cac:PartyName/cbc:Name"),
                "vat_id": vat_id,
                "tax_number": tax_number,
                "street": x(f"{base}/cac:PostalAddress/cbc:StreetName"),
                "zip": x(f"{base}/cac:PostalAddress/cbc:PostalZone"),
                "city": x(f"{base}/cac:PostalAddress/cbc:CityName"),
                "country": x(f"{base}/cac:PostalAddress/cac:Country/cbc:IdentificationCode"),
                "email": x(f"{base}/cac:Contact/cbc:ElectronicMail")}

    credit = localname(root) == "CreditNote"
    lines = []
    for li in root.xpath("//cac:InvoiceLine | //cac:CreditNoteLine", namespaces=NS):
        qty = li.xpath("cbc:InvoicedQuantity | cbc:CreditedQuantity", namespaces=NS)
        lines.append({"pos": x("cbc:ID", li),
                      "text": x("cac:Item/cbc:Name", li),
                      "description": x("cac:Item/cbc:Description", li),
                      "seller_item_id": x("cac:Item/cac:SellersItemIdentification/cbc:ID", li),
                      "qty": _amount(qty[0].text) if qty else None,
                      "unit": qty[0].get("unitCode") if qty else None,
                      "unit_price": _amount(x("cac:Price/cbc:PriceAmount", li)),
                      "net": _amount(x("cbc:LineExtensionAmount", li)),
                      "tax_rate": _amount(x("cac:Item/cac:ClassifiedTaxCategory/cbc:Percent", li)),
                      "tax_category": x("cac:Item/cac:ClassifiedTaxCategory/cbc:ID", li)})
    groups = [{"rate": _amount(x("cac:TaxCategory/cbc:Percent", t)), "basis": _amount(x("cbc:TaxableAmount", t)),
               "tax": _amount(x("cbc:TaxAmount", t)), "category": x("cac:TaxCategory/cbc:ID", t)}
              for t in root.xpath("//cac:TaxTotal/cac:TaxSubtotal", namespaces=NS)]
    type_code = x("cbc:CreditNoteTypeCode") if credit else x("cbc:InvoiceTypeCode")
    # A CreditNote has no cbc:DueDate in UBL 2.1; its due date is in the payment means.
    due = x("cbc:DueDate") or x("cac:PaymentMeans/cbc:PaymentDueDate")
    account = "cac:PaymentMeans/cac:PayeeFinancialAccount"
    currency = x("cbc:DocumentCurrencyCode")
    # The tax total in the invoice currency (a second TaxTotal may hold the tax in the tax currency), else the first one
    tax = next((t for t in root.xpath("cac:TaxTotal/cbc:TaxAmount", namespaces=NS) if currency and t.get("currencyID") == currency), None)
    tax_text = ((tax.text or "").strip() or None) if tax is not None else x("cac:TaxTotal/cbc:TaxAmount")
    monetary = "cac:LegalMonetaryTotal"
    return {"format": "ubl",
            "profile": x("cbc:CustomizationID"),
            "number": x("cbc:ID"),
            "type_code": type_code or ("381" if credit else "380"),
            "issue_date": _date(x("cbc:IssueDate")),
            "due_date": _date(due),
            "payment_terms": x("cac:PaymentTerms/cbc:Note"),
            "currency": currency,
            "seller": {**party("cac:AccountingSupplierParty/cac:Party"),
                       "iban": _iban(x(f"{account}/cbc:ID")),
                       "bic": x(f"{account}/cac:FinancialInstitutionBranch/cbc:ID")},
            "buyer": party("cac:AccountingCustomerParty/cac:Party"),
            "buyer_reference": x("cbc:BuyerReference"),
            "order_reference": x("cac:OrderReference/cbc:ID"),
            "lines": lines,
            "tax_groups": groups,
            # net: TaxExclusiveAmount; only when it is missing, the sum of the line amounts
            "totals": {"net": _amount(x(f"{monetary}/cbc:TaxExclusiveAmount") or x(f"{monetary}/cbc:LineExtensionAmount")), "tax": _amount(tax_text),
                       "gross": _amount(x(f"{monetary}/cbc:TaxInclusiveAmount")),
                       "due": _amount(x(f"{monetary}/cbc:PayableAmount"))}}
