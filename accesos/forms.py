from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from .models import AccessGrant, ConsultationProfile
from .policy import available_permissions, permission_key, LABELS, teachers_for


class ConsultationAccountForm(UserCreationForm):
    email = forms.EmailField(label='Correo de recuperación', required=True)

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ['username', 'first_name', 'last_name', 'email']

    def clean_username(self):
        name = super().clean_username()
        if get_user_model().objects.filter(username__iexact=name).exists():
            raise ValidationError('El nombre de usuario ya existe.')
        return name

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            ConsultationProfile.objects.create(user=user)
        return user


class PermissionChoices(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return LABELS[permission_key(obj)]


class GrantForm(forms.ModelForm):
    permissions = PermissionChoices(queryset=available_permissions(), widget=forms.CheckboxSelectMultiple, required=False, label='Acciones autorizadas')

    class Meta:
        model = AccessGrant
        fields = ['profile', 'teacher', 'active', 'permissions']
        labels = {'profile': 'Usuario de consulta', 'teacher': 'Registros del profesor'}

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields['profile'].queryset = ConsultationProfile.objects.filter(user__is_active=True).select_related('user')
        self.fields['teacher'].queryset = teachers_for(actor)
        self.fields['permissions'].queryset = available_permissions()
        if not actor.is_superuser:
            ids = [p.pk for p in available_permissions() if actor.has_perm(permission_key(p))]
            self.fields['permissions'].queryset = available_permissions().filter(pk__in=ids)
            self.fields['teacher'].initial = actor.pk
        if self.instance.pk:
            self.fields['profile'].disabled = True
            self.fields['teacher'].disabled = True
        elif not self.is_bound:
            self.fields['permissions'].initial = self.fields['permissions'].queryset.filter(codename__startswith='view_')

    def clean(self):
        data = super().clean()
        permissions = data.get('permissions', [])
        teacher = data.get('teacher')
        if teacher and any(not teacher.has_perm(permission_key(p)) for p in permissions):
            self.add_error('permissions', 'No se puede delegar una capacidad que el profesor no tiene.')
        codes = {permission_key(p) for p in permissions}
        for code in codes:
            app, name = code.split('.')
            action, model = name.split('_', 1)
            if action != 'view' and f'{app}.view_{model}' not in codes:
                self.add_error('permissions', 'Para crear, editar o archivar debes habilitar también Consultar en esa sección.')
                break
        return data
