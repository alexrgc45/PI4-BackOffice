from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


class Command(BaseCommand):
    help = "Instala vistas, triggers e funções PostgreSQL do back office."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError(
                "Este comando só pode ser executado com PostgreSQL/Neon."
            )

        sql_path = (
            Path(__file__).resolve().parents[2]
            / "sql"
            / "postgresql_objects.sql"
        )
        if not sql_path.is_file():
            raise CommandError(f"Ficheiro SQL não encontrado: {sql_path}")

        sql = sql_path.read_text(encoding="utf-8")
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(sql)

        self.stdout.write(self.style.SUCCESS("Objetos PostgreSQL instalados."))
