"""check(): warnings with stable codes, tolerances as in MiniERP, texts in seven languages."""
import copy
import re
import string
from typing import Any

import pytest

from samples import CII, UBL
from werkbank_einvoice import LANGUAGES, MESSAGES, WARNING_CODES, InvoiceWarning, check, language, messages, read


def _invoice(**totals: float | None) -> dict[str, Any]:
    r = copy.deepcopy(read(CII))
    r["totals"].update(totals)
    return r


def codes(r: dict[str, Any]) -> list[str]:
    return [w.code for w in check(r)]


def test_inconsistent_totals() -> None:
    assert codes(_invoice(tax=113.00)) == ["sum_mismatch"]
    assert codes(_invoice(gross=700.00)) == ["sum_mismatch"]


def test_lines_that_do_not_add_up_to_the_net_amount() -> None:
    r = _invoice(net=600.00, gross=713.62)
    warnings = check(r)
    assert [w.code for w in warnings] == ["lines_mismatch"]
    assert warnings[0].values == {"lines": "598.00", "net": "600.00"}
    # the German text is MiniERP's text, word for word
    assert warnings[0].text("de") == "Die Positionen ergeben 598.00, die Rechnung nennt netto 600.00 (Zu-/Abschläge oder Nebenkosten?)."
    assert warnings[0].message.startswith("The lines add up to 598.00, but the invoice states a net amount of 600.00")


def test_rounding_tolerances() -> None:
    # net + tax may differ from gross by up to 0.02, the lines from net by up to 0.05 (as in MiniERP)
    assert codes(_invoice(gross=711.64)) == []
    assert codes(_invoice(gross=711.65)) == ["sum_mismatch"]
    assert codes(_invoice(net=598.05, gross=711.67)) == []
    assert codes(_invoice(net=598.06, gross=711.68)) == ["lines_mismatch"]


def test_float_noise_does_not_warn() -> None:
    r = _invoice(net=0.3, tax=0.06, gross=0.36)
    r["lines"] = [{**r["lines"][0], "net": 0.1}, {**r["lines"][1], "net": 0.2}]
    assert 0.1 + 0.2 != 0.3 and codes(r) == []


def test_missing_values_are_skipped_or_reported() -> None:
    r = _invoice(net=None, tax=None)
    assert codes(r) == []
    r = _invoice(gross=None)
    assert codes(r) == ["no_gross"]
    r = copy.deepcopy(read(CII))
    r["lines"][0]["net"] = None  # the other lines are summed
    assert codes(r) == ["lines_mismatch"]
    r["lines"] = []
    assert codes(r) == []


def test_missing_key_fields() -> None:
    r = copy.deepcopy(read(CII))
    r.update(number=None, issue_date=None, currency=None)
    r["seller"]["name"] = None
    assert codes(r) == ["no_number", "no_issue_date", "no_seller", "no_currency"]
    assert codes({}) == ["no_number", "no_issue_date", "no_seller", "no_currency", "no_gross"]


def test_order_of_warnings() -> None:
    r = _invoice(net=600.0, tax=1.0)
    r["number"] = ""
    assert codes(r) == ["lines_mismatch", "sum_mismatch", "no_number"]
    assert [w.text("de") for w in check(r)][1:] == ["Netto plus Steuer ergibt nicht den Bruttobetrag.", "Die Rechnungsnummer fehlt."]


def test_bad_amount_comes_first() -> None:
    r = _invoice(gross=None)
    r["bad_amounts"] = [{"field": "totals.gross", "raw": "nan"}]
    assert codes(r) == ["bad_amount", "no_gross"]
    assert check(r)[0].text("de") == "Ein Betrag ist keine Zahl und wurde weggelassen."
    r["bad_amounts"] = []
    assert codes(r) == ["no_gross"]


def test_ubl_warning_as_dict() -> None:
    (w,) = check(read(UBL))
    assert w == InvoiceWarning("sum_mismatch") and hash(w) == hash(InvoiceWarning("sum_mismatch"))
    assert w.as_dict("fr") == {"code": "sum_mismatch", "message": "Le montant HT plus la TVA ne donne pas le montant TTC.", "values": {}}
    assert str(w) == "Net plus tax does not give the gross amount."


def test_every_text_exists_in_every_language_with_the_same_placeholders() -> None:
    assert set(WARNING_CODES) == set(MESSAGES) and LANGUAGES == ("en", "de", "fr", "es", "it", "zh", "ja")
    for code, texts in MESSAGES.items():
        assert set(texts) == set(LANGUAGES), code
        fields = {lang: {f for _, f, _, _ in string.Formatter().parse(t) if f} for lang, t in texts.items()}
        assert all(f == fields["en"] for f in fields.values()), code
        assert all(t.strip() and not re.search(r"\s$", t) for t in texts.values()), code


@pytest.mark.parametrize("lang", LANGUAGES)
def test_messages_per_language(lang: str) -> None:
    texts = messages(lang)
    assert set(texts) == set(WARNING_CODES)
    w = InvoiceWarning("lines_mismatch", {"lines": "1.00", "net": "2.00"})
    assert "1.00" in w.text(lang) and "2.00" in w.text(lang)
    assert w.text(lang) == texts["lines_mismatch"].format(lines="1.00", net="2.00")


def test_language_tags() -> None:
    assert language("de-CH") == "de" and language("zh_Hans") == "zh" and language("JA") == "ja"
    assert language("pt") == "en" and language(None) == "en" and language("") == "en"
    assert messages("xx") == messages("en")
