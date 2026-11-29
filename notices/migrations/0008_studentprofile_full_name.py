from django.db import migrations, models


def populate_full_names(apps, schema_editor):
    StudentProfile = apps.get_model('notices', 'StudentProfile')
    for profile in StudentProfile.objects.select_related('user').iterator():
        full_name = ' '.join(filter(None, (
            profile.user.first_name,
            profile.user.last_name,
        ))).strip()
        if full_name:
            profile.full_name = full_name
            profile.save(update_fields=['full_name'])


class Migration(migrations.Migration):

    dependencies = [
        ('notices', '0007_student_semester'),
    ]

    operations = [
        migrations.AddField(
            model_name='studentprofile',
            name='full_name',
            field=models.CharField(blank=True, default='', max_length=120),
        ),
        migrations.RunPython(populate_full_names, migrations.RunPython.noop),
    ]
