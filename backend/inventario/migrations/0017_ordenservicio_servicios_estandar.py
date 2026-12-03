# Generated manually for MP Tech standard services rework

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventario', '0016_producto_redes_sociales'),
    ]

    operations = [
        migrations.AddField(
            model_name='ordenservicio',
            name='cliente_email',
            field=models.EmailField(blank=True, max_length=254, verbose_name='Correo electrónico'),
        ),
        migrations.AddField(
            model_name='ordenservicio',
            name='costo_estimado_usd',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=10,
                null=True,
                verbose_name='Estimado Inicial ($)',
            ),
        ),
        migrations.AddField(
            model_name='ordenservicio',
            name='detalles_servicio_json',
            field=models.TextField(blank=True, verbose_name='Detalles del Servicio (JSON)'),
        ),
        migrations.AddField(
            model_name='ordenservicio',
            name='tipo_servicio',
            field=models.CharField(
                choices=[
                    ('DIAGNOSTICO', 'Revisión y Diagnóstico Técnico'),
                    ('MANTENIMIENTO', 'Mantenimiento Preventivo'),
                    ('SOFTWARE', 'Formateo e Instalación de S.O. + Drivers'),
                    ('ARMADO', 'Armado de PC'),
                    ('UPGRADE', 'Upgrade de Componentes'),
                ],
                db_index=True,
                default='DIAGNOSTICO',
                max_length=20,
                verbose_name='Tipo de Servicio',
            ),
        ),
        migrations.AlterField(
            model_name='ordenservicio',
            name='falla_reportada',
            field=models.TextField(blank=True),
        ),
    ]
