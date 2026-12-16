from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0012_add_order_and_update_booking_room'),
    ]

    operations = [
        migrations.AlterField(
            model_name='booking',
            name='payment_status',
            field=models.CharField(
                choices=[
                    ('pending', 'Pending'),
                    ('paid', 'Paid'),
                    ('partial', 'Partial'),
                    ('refunded', 'Refunded'),
                ],
                default='paid',
                max_length=20,
            ),
        ),
    ]
