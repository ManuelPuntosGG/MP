# Generated manually for MP Tech omnichannel publishing fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventario', '0015_alter_pago_estado_alter_pago_metodo_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='producto',
            name='caption_instagram',
            field=models.TextField(
                blank=True,
                help_text='Si se deja vacío, se genera automáticamente con la plantilla oficial de MP Tech.',
                verbose_name='Caption para Instagram',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='instagram_error',
            field=models.TextField(blank=True, verbose_name='Último error Instagram'),
        ),
        migrations.AddField(
            model_name='producto',
            name='instagram_estado',
            field=models.CharField(
                choices=[
                    ('NO_PUBLICADO', 'No publicado'),
                    ('PENDIENTE', 'Publicando...'),
                    ('PUBLICADO', 'Publicado'),
                    ('ERROR', 'Error'),
                ],
                db_index=True,
                default='NO_PUBLICADO',
                max_length=20,
                verbose_name='Estado Instagram',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='instagram_media_id',
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=100,
                verbose_name='ID Post Instagram',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='instagram_publicado_en',
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name='Publicado en Instagram',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='publicar_en_instagram',
            field=models.BooleanField(
                default=True,
                verbose_name='Publicar en Instagram',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='publicar_en_whatsapp',
            field=models.BooleanField(
                default=True,
                verbose_name='Sincronizar con WhatsApp Business',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='whatsapp_catalog_item_id',
            field=models.CharField(
                blank=True,
                editable=False,
                max_length=100,
                verbose_name='ID Catálogo WhatsApp',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='whatsapp_error',
            field=models.TextField(blank=True, verbose_name='Último error WhatsApp'),
        ),
        migrations.AddField(
            model_name='producto',
            name='whatsapp_estado',
            field=models.CharField(
                choices=[
                    ('NO_PUBLICADO', 'No publicado'),
                    ('PENDIENTE', 'Publicando...'),
                    ('PUBLICADO', 'Publicado'),
                    ('ERROR', 'Error'),
                ],
                db_index=True,
                default='NO_PUBLICADO',
                max_length=20,
                verbose_name='Estado WhatsApp',
            ),
        ),
        migrations.AddField(
            model_name='producto',
            name='whatsapp_sincronizado_en',
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name='Sincronizado en WhatsApp',
            ),
        ),
    ]
