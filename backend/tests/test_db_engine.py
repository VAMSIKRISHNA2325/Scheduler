from app.db.engine import normalize_database_url


def test_postgres_urls_select_the_installed_psycopg3_dialect() -> None:
    assert normalize_database_url("postgresql://user:password@db.example/app") == (
        "postgresql+psycopg://user:password@db.example/app"
    )
    assert normalize_database_url("postgres://user:password@db.example/app") == (
        "postgresql+psycopg://user:password@db.example/app"
    )
    explicit = "postgresql+psycopg://user:password@db.example/app"
    assert normalize_database_url(explicit) == explicit
