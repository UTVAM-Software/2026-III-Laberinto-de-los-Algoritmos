"""Permisos Django por profesor: nunca se convierten en permisos globales del usuario."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import Q
from core.access import is_manager
from escuela.models import Classroom, Student
from preguntas.models import Question
from juego.models import Attempt
from .models import AccessGrant, ConsultationProfile

CATALOG = {
    'grupos': (Classroom, 'escuela', 'classroom', 'teacher', 'Grupos'),
    'alumnos': (Student, 'escuela', 'student', 'teacher', 'Alumnos'),
    'preguntas': (Question, 'preguntas', 'question', 'author', 'Preguntas'),
    'historial': (Attempt, 'juego', 'attempt', 'student__teacher', 'Historial y resultados'),
}
LABELS = {}
for key, (_, app, model, _, title) in CATALOG.items():
    for action, label in [('view', 'Consultar'), ('add', 'Crear'), ('change', 'Editar'), ('delete', 'Archivar / retirar')]:
        if key == 'historial' and action != 'view':
            continue
        LABELS[f'{app}.{action}_{model}'] = f'{title}: {label}'


def permission_key(permission):
    return f'{permission.content_type.app_label}.{permission.codename}'


def available_permissions():
    condition = Q(pk__in=[])
    for code in LABELS:
        app, name = code.split('.')
        condition |= Q(content_type__app_label=app, codename=name)
    return Permission.objects.filter(condition).select_related('content_type').order_by('content_type__app_label', 'codename')


def is_consultation(user):
    return user.is_authenticated and ConsultationProfile.objects.filter(user=user).exists()


def can_manage(user):
    return user.is_authenticated and user.is_active and not is_consultation(user) and (user.is_superuser or is_manager(user))


def teachers_for(actor):
    users = get_user_model().objects.filter(is_active=True, consultation_profile__isnull=True)
    if not actor.is_superuser:
        return users.filter(pk=actor.pk)
    return users.filter(Q(groups__permissions__codename='conduct_attempt', groups__permissions__content_type__app_label='juego') | Q(user_permissions__codename='conduct_attempt', user_permissions__content_type__app_label='juego') | Q(is_superuser=True)).distinct()


def allowed_codes(grant):
    if not grant.active or not grant.teacher.is_active or not is_manager(grant.teacher):
        return set()
    codes = {permission_key(p) for p in grant.permissions.select_related('content_type')}
    # Si el profesor pierde una capacidad, sus delegaciones también la pierden.
    return {c for c in codes if c in LABELS and grant.teacher.has_perm(c)}


def granted_codes(user, teacher_id):
    if not user.is_authenticated or not user.is_active or not is_consultation(user):
        return set()
    grant = AccessGrant.objects.select_related('teacher').filter(profile__user=user, teacher_id=teacher_id, active=True).first()
    return allowed_codes(grant) if grant else set()


def code_for(key, action):
    _, app, model, _, _ = CATALOG[key]
    return f'{app}.{action}_{model}'


def records_for(user, key):
    model, _, _, owner, _ = CATALOG[key]
    ids = []
    if user.is_authenticated and user.is_active and is_consultation(user):
        for grant in AccessGrant.objects.filter(profile__user=user, active=True).select_related('teacher'):
            if code_for(key, 'view') in allowed_codes(grant):
                ids.append(grant.teacher_id)
    return model.objects.filter(**{owner+'__in': ids}).order_by('pk')
