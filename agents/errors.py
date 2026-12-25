class AetherError(Exception):
    """AETHER servisinin istifadəçiyə göstərilə bilən xətası."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message
