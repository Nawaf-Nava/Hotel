"""Re-encrypt legacy Fernet field values with AES-256-GCM."""

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from core.encryption import decrypt_value, encrypt_value
from core.fields import EncryptedCharField, EncryptedTextField


class Command(BaseCommand):
    help = 'Upgrade legacy Fernet values in encrypted model fields to AES-256-GCM.'

    def add_arguments(self, parser):
        parser.add_argument('--database', default='default')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        alias = options['database']
        connection = connections[alias]
        dry_run = options['dry_run']
        total = 0

        try:
            for model in apps.get_models():
                for field in model._meta.local_concrete_fields:
                    if not isinstance(field, (EncryptedCharField, EncryptedTextField)):
                        continue
                    table = connection.ops.quote_name(model._meta.db_table)
                    column = connection.ops.quote_name(field.column)
                    primary_key = connection.ops.quote_name(model._meta.pk.column)
                    query = (
                        f'SELECT {primary_key}, {column} FROM {table} '
                        f'WHERE {column} LIKE %s'
                    )
                    update = f'UPDATE {table} SET {column} = %s WHERE {primary_key} = %s'
                    field_count = 0
                    with transaction.atomic(using=alias):
                        with connection.cursor() as cursor:
                            cursor.execute(query, ['gAAAAA%'])
                            while rows := cursor.fetchmany(500):
                                updates = [
                                    (encrypt_value(decrypt_value(stored)), pk)
                                    for pk, stored in rows
                                ]
                                field_count += len(updates)
                                if not dry_run:
                                    cursor.executemany(update, updates)
                    if field_count:
                        total += field_count
                        self.stdout.write(
                            f'{model._meta.label}.{field.name}: {field_count} legacy value(s)'
                        )
        except Exception as exc:
            raise CommandError(
                'Encryption upgrade stopped. No plaintext or ciphertext values were printed.'
            ) from exc

        prefix = 'Would upgrade' if dry_run else 'Upgraded'
        self.stdout.write(self.style.SUCCESS(f'{prefix} {total} legacy value(s).'))
