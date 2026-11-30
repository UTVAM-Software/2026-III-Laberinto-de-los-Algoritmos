from django.conf import settings
from django.db import models


class ConsultationProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='consultation_profile')

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class AccessGrant(models.Model):
    profile = models.ForeignKey(ConsultationProfile, on_delete=models.CASCADE, related_name='grants')
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='delegated_access')
    permissions = models.ManyToManyField('auth.Permission', blank=True)
    active = models.BooleanField('Acceso habilitado', default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['profile', 'teacher'], name='one_access_per_teacher')]


class AccessEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    subject = models.CharField(max_length=150)
    action = models.CharField(max_length=80)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']
