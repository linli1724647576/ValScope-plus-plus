"""Round connection ownership and bounded recovery after a failed candidate."""


class SessionRecoveryError(RuntimeError):
    """The current round cannot safely continue on a replacement session."""


class RoundSession:
    def __init__(self, connector, config, connection, schema):
        self.connector = connector
        self.config = config
        self.connection = connection
        self.schema = tuple(schema)
        self.statements = []

    def execute_setup(self, statement):
        self.connector.execute_setup(self.connection, statement)
        self.statements.append(statement)

    def recover(self, error):
        """Discard the failed pair; restore a session for the NEXT candidate."""
        if not self.connector.is_connection_error(error):
            return None
        old = self.connection
        self.connector.close_connection(old)
        self.connection = None
        try:
            self.connection, restored = self.connector.restore_round_connection(
                self.config, self.schema, self.statements)
        except Exception as cause:
            self.connector.close_connection(self.connection)
            self.connection = None
            raise SessionRecoveryError(f"Cannot restore round session: {cause}") from cause
        return {"status": "succeeded", "database": self.config.get("database"),
                "restored_statements": restored}
