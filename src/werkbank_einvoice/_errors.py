"""The one exception the library raises for input it cannot turn into an invoice."""

ERROR_CODES = frozenset({"no_einvoice", "unsupported_format", "unreadable_xml"})


class EInvoiceError(ValueError):
    """The input holds no electronic invoice, or one that cannot be read.

    `code` is stable and machine-readable (one of `ERROR_CODES`); apps answer it with HTTP 422. `message` is English.
    `params` holds the variable part of the message (`reason` for unreadable_xml, `root` for unsupported_format), so an
    app can build its own translated text from the code.
    """

    def __init__(self, code: str, message: str, **params: str) -> None:
        if code not in ERROR_CODES:
            raise ValueError(f"unknown error code: {code}")
        super().__init__(message)
        self.code = code
        self.message = message
        self.params: dict[str, str] = params

    def __repr__(self) -> str:
        return f"EInvoiceError({self.code!r}, {self.message!r})"
