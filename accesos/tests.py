from datetime import timedelta
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from escuela.models import Classroom, Student
from preguntas.models import Category, Question
from juego.services import game
from .models import ConsultationProfile, AccessGrant, AccessEvent
from .policy import available_permissions


@override_settings(SECURE_SSL_REDIRECT=False, STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'}, 'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}})
class AccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_initial', verbosity=0)
        User = get_user_model()
        cls.admin = User.objects.create_superuser('access_admin', '', 'Example-test-234!')
        cls.teacher = User.objects.create_user('access_teacher')
        cls.other = User.objects.create_user('other_teacher')
        for u in [cls.teacher, cls.other]:
            u.groups.add(Group.objects.get(name='Profesor'))
        cls.viewer = User.objects.create_user('viewer')
        cls.profile = ConsultationProfile.objects.create(user=cls.viewer)
        cls.grant = AccessGrant.objects.create(profile=cls.profile, teacher=cls.teacher)
        cls.grant.permissions.set(available_permissions().filter(codename__startswith='view_'))
        cls.category = Category.objects.get(code='ALFA')
        cls.student = Student.objects.create(name='Alumno asignado', teacher=cls.teacher, age=7, category=cls.category)
        cls.foreign = Student.objects.create(name='Alumno ajeno', teacher=cls.other, age=7, category=cls.category)
        cls.room = Classroom.objects.create(name='Grupo asignado', teacher=cls.teacher)
        cls.foreign_room = Classroom.objects.create(name='Grupo ajeno', teacher=cls.other)

    def setUp(self):
        self.client.force_login(self.viewer)

    def perm(self, code):
        return Permission.objects.get(content_type__app_label='escuela', codename=code)

    def url(self, name, entity='grupos', pk=None, teacher=None):
        kwargs = {'entity': entity}
        if pk is not None: kwargs['pk'] = pk
        if teacher is not None: kwargs['teacher'] = teacher
        return reverse('accesos:'+name, kwargs=kwargs)

    def test_consultation_home_and_scope(self):
        self.assertRedirects(self.client.get('/'), reverse('accesos:home'))
        response = self.client.get(self.url('records', 'alumnos'))
        self.assertContains(response, 'Alumno asignado')
        self.assertNotContains(response, 'Alumno ajeno')
        self.assertEqual(self.client.get(self.url('detail', 'alumnos', self.foreign.pk)).status_code, 404)
        detail = self.client.get(self.url('detail', pk=self.room.pk))
        self.assertNotContains(detail, self.room.invite_code)
        self.assertNotContains(detail, '>Editar<')

    def test_readonly_rejects_all_mutations_and_legacy_routes(self):
        before = self.room.name
        for action, kwargs in [('create', {'teacher':self.teacher.pk}), ('edit', {'pk':self.room.pk}), ('archive', {'pk':self.room.pk})]:
            for method in ['get', 'post']:
                response = getattr(self.client, method)(self.url(action, **kwargs), {'name':'No autorizado'})
                self.assertEqual(response.status_code, 403)
        self.room.refresh_from_db(); self.assertEqual(before, self.room.name)
        self.assertEqual(self.client.post(reverse('escuela:classroom_create'), {'name':'No'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('administracion:dashboard')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accesos:grants')).status_code, 403)

    def test_create_uses_assigned_owner_and_revocation_is_immediate(self):
        self.grant.permissions.add(self.perm('add_classroom'))
        url = self.url('create', teacher=self.teacher.pk)
        response = self.client.post(url, {'name':'Creado por colaborador', 'active':'on', 'teacher':self.other.pk})
        self.assertEqual(response.status_code, 302)
        room = Classroom.objects.get(name='Creado por colaborador')
        self.assertEqual(room.teacher_id, self.teacher.pk)
        self.assertTrue(AccessEvent.objects.filter(actor=self.viewer, action='Crear grupos').exists())
        self.assertEqual(self.client.post(self.url('create', teacher=self.other.pk), {'name':'Intruso'}).status_code, 404)
        self.grant.permissions.remove(self.perm('add_classroom'))
        self.assertEqual(self.client.post(url, {'name':'Revocado'}).status_code, 403)
        self.assertFalse(Classroom.objects.filter(name='Revocado').exists())

    def test_edit_and_archive_require_separate_permissions(self):
        self.grant.permissions.add(self.perm('change_classroom'))
        self.assertEqual(self.client.post(self.url('edit', pk=self.room.pk), {'name':'Modificado', 'active':'on'}).status_code,302)
        self.assertEqual(self.client.post(self.url('archive', pk=self.room.pk)).status_code,403)
        self.grant.permissions.add(self.perm('delete_classroom'))
        self.assertEqual(self.client.get(self.url('archive', pk=self.room.pk)).status_code,200)
        self.room.refresh_from_db();self.assertTrue(self.room.active)
        self.assertEqual(self.client.post(self.url('archive', pk=self.room.pk)).status_code,302)
        self.room.refresh_from_db();self.assertFalse(self.room.active)

    def test_teacher_can_manage_only_own_delegations(self):
        self.client.force_login(self.teacher)
        foreign = AccessGrant.objects.create(profile=self.profile, teacher=self.other)
        self.assertEqual(self.client.get(reverse('accesos:grant_edit', args=[foreign.pk])).status_code,404)
        response = self.client.post(reverse('accesos:grant_create'), {'profile':self.profile.pk, 'teacher':self.other.pk, 'active':'on'})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.context['form'].errors)
        self.assertEqual(self.client.get(reverse('accesos:account_create')).status_code,403)
        permission = Permission.objects.get(content_type__app_label='auth', codename='change_permission')
        response = self.client.post(reverse('accesos:grant_edit', args=[self.grant.pk]), {'profile':self.profile.pk, 'teacher':self.teacher.pk, 'active':'on', 'permissions':[permission.pk]})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.context['form'].errors)

    def test_grant_requires_view_and_revoke_form_works(self):
        self.client.force_login(self.teacher)
        url = reverse('accesos:grant_edit', args=[self.grant.pk])
        response = self.client.post(url, {'permissions':[self.perm('add_classroom').pk], 'active':'on'})
        self.assertTrue(response.context['form'].errors)
        response = self.client.post(url, {'permissions':[self.perm('view_classroom').pk]})
        self.assertEqual(response.status_code,302)
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.url('detail', pk=self.room.pk)).status_code,404)

    def test_csrf_enforced_on_grants_and_records(self):
        client=Client(enforce_csrf_checks=True);client.force_login(self.teacher)
        self.assertEqual(client.post(reverse('accesos:grant_edit',args=[self.grant.pk]),{}).status_code,403)
        self.grant.permissions.add(self.perm('add_classroom'))
        client.force_login(self.viewer)
        self.assertEqual(client.post(self.url('create',teacher=self.teacher.pk),{'name':'No CSRF'}).status_code,403)

    def test_consulting_expired_attempt_does_not_change_it(self):
        attempt=game.create_attempt(self.student,self.teacher,'mission')
        game.action(attempt.pk,'start');game.action(attempt.pk,'goal')
        attempt.refresh_from_db();attempt.deadline=timezone.now()-timedelta(minutes=1);attempt.save()
        before=list(attempt.items.values('selected','answered_at','correct'))
        response=self.client.get(self.url('detail','historial',attempt.pk))
        self.assertEqual(response.status_code,200)
        attempt.refresh_from_db();self.assertEqual(attempt.current,0)
        self.assertEqual(before,list(attempt.items.values('selected','answered_at','correct')))
        self.assertNotContains(response,str(attempt.display_token))
        self.assertEqual(self.client.post(self.url('edit','historial',attempt.pk)).status_code,403)

    def test_student_creation_cannot_create_group_without_permission(self):
        self.grant.permissions.add(self.perm('add_student'))
        response=self.client.post(self.url('create','alumnos',teacher=self.teacher.pk), {'name':'Nuevo','age':8,'new_group':'Grupo prohibido'})
        self.assertEqual(response.status_code,302)
        self.assertFalse(Classroom.objects.filter(name='Grupo prohibido').exists())
        self.assertEqual(Student.objects.get(name='Nuevo').teacher,self.teacher)

    def test_foreign_classroom_in_student_edit_rejected(self):
        self.grant.permissions.add(self.perm('change_student'))
        response=self.client.post(self.url('edit','alumnos',self.student.pk), {'name':'Cambio','age':7,'category':self.category.pk,'difficulty':1,'active':'on','classrooms':[self.foreign_room.pk]})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.context['form'].errors)
        self.assertFalse(self.student.classrooms.exists())

    def test_multi_teacher_scope_never_unions_write_permissions(self):
        other=AccessGrant.objects.create(profile=self.profile,teacher=self.other)
        other.permissions.add(self.perm('view_classroom'),self.perm('add_classroom'))
        self.assertEqual(self.client.post(self.url('create',teacher=self.teacher.pk),{'name':'No union'}).status_code,403)
        self.assertEqual(self.client.post(self.url('create',teacher=self.other.pk),{'name':'Permitido','active':'on'}).status_code,302)

    def test_disabled_teacher_disables_grants(self):
        self.teacher.is_active=False;self.teacher.save()
        self.assertEqual(self.client.get(self.url('detail',pk=self.room.pk)).status_code,404)

    def test_seed_preserves_customized_roles(self):
        group=Group.objects.get(name='Profesor');group.permissions.remove(self.perm('add_classroom'))
        call_command('seed_initial',verbosity=0)
        self.assertFalse(group.permissions.filter(pk=self.perm('add_classroom').pk).exists())

    def test_admin_creates_account_without_global_privileges(self):
        self.client.force_login(self.admin)
        response=self.client.post(reverse('accesos:account_create'), {'username':'consulta_nueva','email':'consulta@example.test','password1':'Unique-example-892!','password2':'Unique-example-892!','is_superuser':'on'})
        self.assertEqual(response.status_code,302)
        user=get_user_model().objects.get(username='consulta_nueva')
        self.assertFalse(user.is_superuser);self.assertFalse(user.groups.exists());self.assertTrue(ConsultationProfile.objects.filter(user=user).exists())
        self.assertFalse(AccessGrant.objects.filter(profile__user=user).exists())

    def test_admin_ui_cannot_accidentally_add_global_privileges_to_consultation(self):
        self.client.force_login(self.admin)
        url=reverse('administracion:update',args=['usuarios',self.viewer.pk])
        response=self.client.post(url, {'username':self.viewer.username,'is_active':'on','is_superuser':'on'})
        self.assertEqual(response.status_code,200)
        self.viewer.refresh_from_db();self.assertFalse(self.viewer.is_superuser)

    def test_malformed_identifiers_and_unknown_entities_return_404(self):
        self.assertEqual(self.client.get(self.url('detail',pk='bad')).status_code,404)
        self.assertEqual(self.client.get(self.url('detail','historial','bad')).status_code,404)
        self.assertEqual(self.client.get(self.url('records','usuarios')).status_code,404)

    def test_no_assignment_is_empty_not_public(self):
        self.grant.delete()
        self.assertContains(self.client.get(reverse('accesos:home')),'No tienes accesos')
        self.assertEqual(self.client.get(self.url('detail',pk=self.room.pk)).status_code,404)

    def test_edit_cannot_archive_by_forging_active_field(self):
        self.grant.permissions.add(self.perm('change_classroom'))
        response = self.client.post(self.url('edit', pk=self.room.pk), {'name': 'Sigue activo'})
        self.assertEqual(response.status_code, 302)
        self.room.refresh_from_db()
        self.assertTrue(self.room.active)

    def test_student_form_hides_groups_without_view_permission(self):
        self.grant.permissions.add(self.perm('change_student'))
        self.grant.permissions.remove(self.perm('view_classroom'))
        self.student.classrooms.add(self.room)
        response = self.client.get(self.url('edit', 'alumnos', self.student.pk))
        self.assertNotIn('classrooms', response.context['form'].fields)
        self.assertNotContains(response, self.room.name)
        response = self.client.post(self.url('edit', 'alumnos', self.student.pk), {'name': 'Editado', 'age': 7, 'category': self.category.pk, 'difficulty': 1, 'classrooms': [self.foreign_room.pk]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(list(self.student.classrooms.all()), [self.room])
