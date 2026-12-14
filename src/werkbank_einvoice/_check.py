"""Plausibility of a read invoice: line sums and tax against the invoice totals, missing key fields.

Each warning has a stable `code`; the texts come in seven languages (en, de, fr, es, it, zh, ja) so an app does not
need its own translations, but it may use the code with its own i18n instead.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

LANGUAGES = ("en", "de", "fr", "es", "it", "zh", "ja")

# Tolerances as in MiniERP's reader: the lines may differ from the net total by 5 cents (rounding per line),
# net plus tax from the gross total by 2 cents.
LINES_TOLERANCE = Decimal("0.05")
SUM_TOLERANCE = Decimal("0.02")

# code -> language -> text; {lines} and {net} are amounts formatted with two decimals ("1026.00")
MESSAGES: dict[str, dict[str, str]] = {
    "bad_amount": {
        "en": "An amount is not a number and was left out.",
        "de": "Ein Betrag ist keine Zahl und wurde weggelassen.",
        "fr": "Un montant n'est pas un nombre et a été ignoré.",
        "es": "Un importe no es un número y se ha omitido.",
        "it": "Un importo non è un numero ed è stato tralasciato.",
        "zh": "某个金额不是数字，已忽略。",
        "ja": "数値でない金額があり、省略しました。",
    },
    "lines_mismatch": {
        "en": "The lines add up to {lines}, but the invoice states a net amount of {net} (allowances, charges or extra costs?).",
        "de": "Die Positionen ergeben {lines}, die Rechnung nennt netto {net} (Zu-/Abschläge oder Nebenkosten?).",
        "fr": "Les lignes totalisent {lines}, mais la facture indique un montant HT de {net} (remises, majorations ou frais annexes ?).",
        "es": "Las líneas suman {lines}, pero la factura indica un importe neto de {net} (¿descuentos, recargos o gastos adicionales?).",
        "it": "Le righe danno {lines}, ma la fattura indica un imponibile di {net} (sconti, maggiorazioni o spese accessorie?).",
        "zh": "各行合计为 {lines}，但发票注明的净额为 {net}（是否有折扣、附加费或其他费用？）。",
        "ja": "明細の合計は {lines} ですが、請求書の税抜金額は {net} です（値引き、割増または諸費用はありませんか？）。",
    },
    "sum_mismatch": {
        "en": "Net plus tax does not give the gross amount.",
        "de": "Netto plus Steuer ergibt nicht den Bruttobetrag.",
        "fr": "Le montant HT plus la TVA ne donne pas le montant TTC.",
        "es": "El neto más el impuesto no da el importe bruto.",
        "it": "L'imponibile più l'imposta non dà l'importo lordo.",
        "zh": "净额加税额不等于总额。",
        "ja": "税抜金額と税額の合計が税込金額と一致しません。",
    },
    "no_number": {
        "en": "The invoice number is missing.",
        "de": "Die Rechnungsnummer fehlt.",
        "fr": "Le numéro de facture manque.",
        "es": "Falta el número de factura.",
        "it": "Manca il numero della fattura.",
        "zh": "缺少发票号码。",
        "ja": "請求書番号がありません。",
    },
    "no_issue_date": {
        "en": "The invoice date is missing.",
        "de": "Das Rechnungsdatum fehlt.",
        "fr": "La date de facture manque.",
        "es": "Falta la fecha de la factura.",
        "it": "Manca la data della fattura.",
        "zh": "缺少发票日期。",
        "ja": "請求日がありません。",
    },
    "no_seller": {
        "en": "The seller's name is missing.",
        "de": "Der Name des Verkäufers fehlt.",
        "fr": "Le nom du vendeur manque.",
        "es": "Falta el nombre del vendedor.",
        "it": "Manca il nome del venditore.",
        "zh": "缺少卖方名称。",
        "ja": "販売者名がありません。",
    },
    "no_currency": {
        "en": "The currency is missing.",
        "de": "Die Währung fehlt.",
        "fr": "La devise manque.",
        "es": "Falta la moneda.",
        "it": "Manca la valuta.",
        "zh": "缺少币种。",
        "ja": "通貨がありません。",
    },
    "no_gross": {
        "en": "The gross amount is missing.",
        "de": "Der Bruttobetrag fehlt.",
        "fr": "Le montant TTC manque.",
        "es": "Falta el importe bruto.",
        "it": "Manca l'importo lordo.",
        "zh": "缺少总额。",
        "ja": "税込金額がありません。",
    },
}
WARNING_CODES = tuple(MESSAGES)


def language(lang: str | None) -> str:
    """One of LANGUAGES for a tag such as "de", "de-CH" or "zh_Hans"; English when unknown."""
    tag = (lang or "").strip().replace("_", "-").split("-")[0].lower()
    return tag if tag in LANGUAGES else "en"


def messages(lang: str | None = "en") -> dict[str, str]:
    """All warning texts of one language as {code: template}; placeholders are filled from InvoiceWarning.values."""
    lang = language(lang)
    return {code: texts[lang] for code, texts in MESSAGES.items()}


@dataclass(frozen=True)
class InvoiceWarning:
    """One plausibility warning: a stable code, the values its text needs, and the text in any of LANGUAGES."""

    code: str
    values: dict[str, str] = field(default_factory=dict)

    def text(self, lang: str | None = "en") -> str:
        return MESSAGES[self.code][language(lang)].format(**self.values)

    @property
    def message(self) -> str:
        """The English text."""
        return self.text("en")

    def as_dict(self, lang: str | None = "en") -> dict[str, Any]:
        return {"code": self.code, "message": self.text(lang), "values": dict(self.values)}

    def __str__(self) -> str:
        return self.message

    def __hash__(self) -> int:
        return hash((self.code, tuple(sorted(self.values.items()))))


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def check(result: dict[str, Any]) -> list[InvoiceWarning]:
    """Plausibility warnings for a result of read(): line sums and taxes against the totals, missing key fields."""
    out: list[InvoiceWarning] = []
    if result.get("bad_amounts"):  # first: it explains the warnings about missing or mismatching amounts after it
        out.append(InvoiceWarning("bad_amount"))
    lines = result.get("lines") or []
    totals = result.get("totals") or {}
    net, tax, gross = totals.get("net"), totals.get("tax"), totals.get("gross")
    lines_net = sum((_dec(line["net"]) for line in lines if line.get("net") is not None), Decimal(0))
    if net is not None and lines and abs(lines_net - _dec(net)) > LINES_TOLERANCE:
        out.append(InvoiceWarning("lines_mismatch", {"lines": f"{lines_net:.2f}", "net": f"{net:.2f}"}))
    if net is not None and tax is not None and gross is not None and abs(_dec(net) + _dec(tax) - _dec(gross)) > SUM_TOLERANCE:
        out.append(InvoiceWarning("sum_mismatch"))
    if not result.get("number"):
        out.append(InvoiceWarning("no_number"))
    if not result.get("issue_date"):
        out.append(InvoiceWarning("no_issue_date"))
    if not (result.get("seller") or {}).get("name"):
        out.append(InvoiceWarning("no_seller"))
    if not result.get("currency"):
        out.append(InvoiceWarning("no_currency"))
    if gross is None:
        out.append(InvoiceWarning("no_gross"))
    return out
