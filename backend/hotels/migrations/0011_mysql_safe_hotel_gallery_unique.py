from django.db import migrations, models


def populate_hotel_gallery_slots(apps, schema_editor):
    Gallery = apps.get_model('hotels', 'Gallery')
    alias = schema_editor.connection.alias
    Gallery.objects.using(alias).filter(gallery_type='hotel').update(
        hotel_gallery_key='hotel'
    )


def remove_legacy_partial_constraint(apps, schema_editor):
    Gallery = apps.get_model('hotels', 'Gallery')
    with schema_editor.connection.cursor() as cursor:
        constraints = schema_editor.connection.introspection.get_constraints(
            cursor, Gallery._meta.db_table
        )
    if 'unique_hotel_gallery' in constraints:
        schema_editor.remove_constraint(
            Gallery,
            models.UniqueConstraint(
                fields=('hotel',),
                condition=models.Q(gallery_type='hotel'),
                name='unique_hotel_gallery',
            ),
        )


class Migration(migrations.Migration):
    dependencies = [('hotels', '0010_alter_ancillaryservice_service_type')]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    remove_legacy_partial_constraint,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.RemoveConstraint(
                    model_name='gallery',
                    name='unique_hotel_gallery',
                ),
            ],
        ),
        migrations.AddField(
            model_name='gallery',
            name='hotel_gallery_key',
            field=models.CharField(blank=True, editable=False, max_length=10, null=True),
        ),
        migrations.RunPython(
            populate_hotel_gallery_slots,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name='gallery',
            constraint=models.UniqueConstraint(
                fields=('hotel', 'hotel_gallery_key'),
                name='unique_hotel_gallery_slot',
            ),
        ),
    ]
