from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import TemplateEtapa, TipoTrabalho


GENERIC_STAGES = (
    "Planeamento técnico",
    "Preparação do modelo",
    "Modelação da prótese",
    "Fabrico da prótese",
    "Acabamento e polimento",
    "Controlo de qualidade",
    "Embalamento e expedição",
)

CROWN_STAGES = (
    "Planeamento técnico",
    "Preparação do modelo",
    "Modelação CAD/CAM",
    "Fabrico da coroa",
    "Acabamento e polimento",
    "Controlo de qualidade",
    "Embalamento e expedição",
)


class Command(BaseCommand):
    help = "Adiciona etapas padrão aos tipos de trabalho ativos sem etapas."

    def handle(self, *args, **options):
        created_count = 0
        configured_types = []

        with transaction.atomic():
            work_types = TipoTrabalho.objects.select_for_update().filter(
                ativo=True
            ).order_by("pk")
            for work_type in work_types:
                if TemplateEtapa.objects.filter(tipo_trabalho=work_type).exists():
                    continue

                stage_names = (
                    CROWN_STAGES
                    if "coroa" in work_type.nome.casefold()
                    else GENERIC_STAGES
                )
                for order, stage_name in enumerate(stage_names, start=1):
                    TemplateEtapa.objects.create(
                        tipo_trabalho=work_type,
                        nome_etapa=stage_name,
                        ordem=order,
                        ativa=True,
                    )
                created_count += len(stage_names)
                configured_types.append(work_type.nome)

        if configured_types:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Foram criadas {created_count} etapas para: "
                    f"{', '.join(configured_types)}."
                )
            )
        else:
            self.stdout.write("Todos os tipos ativos já têm etapas configuradas.")
