"""What went wrong, as a code the page puts into the user's language. Anything else is logged and shown as unexpected."""


class UserError(Exception):
    def __init__(self, code: str, **details):
        super().__init__(code)
        self.code, self.details = code, details
