"""Repository layer: plain functions that read/write the database.

Repositories only run queries and add/flush entities. They never validate,
apply business rules or commit - services own that and the transaction.
"""
