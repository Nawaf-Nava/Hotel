from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('authentication', '0010_encrypt_existing_2fa_secrets'),
    ]

    operations = [
        migrations.AlterField(
            model_name='loginauditlog',
            name='event_type',
            field=models.CharField(
                choices=[
                    ('login_success', 'Login Success'),
                    ('login_failed', 'Login Failed'),
                    ('account_locked', 'Account Locked'),
                    ('logout', 'Logout'),
                    ('token_refresh', 'Token Refresh'),
                    ('password_change', 'Password Change'),
                    ('profile_update', 'Profile Update'),
                    ('two_factor', 'Two-Factor Authentication'),
                ],
                db_index=True,
                max_length=20,
            ),
        ),
    ]
